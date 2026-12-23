import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

import jwt
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import secret
from app.models import Customer, InventoryMovement, Invoice, InvoiceDetail, InvoiceSequence, Product, User
from app.schemas.invoice import InvoiceCreate, PreviewRequest

MAX_CENTS = 99999999999999


def normalize_items(items):
    combined = {}
    for line in items:
        current = combined.setdefault(line.product_id, {"quantity": Decimal("0"), "discount": 0})
        current["quantity"] += line.quantity
        current["discount"] += line.discount
        if current["quantity"] > Decimal("99999999999.999") or current["discount"] > MAX_CENTS:
            raise HTTPException(status_code=422, detail="La cantidad o el descuento excede el máximo permitido")
    return [{"product_id": product_id, "quantity": format(values["quantity"].normalize(), "f"), "discount": values["discount"]}
            for product_id, values in sorted(combined.items())]


def input_fingerprint(customer_id, items, payment_method=None, payment_received=None):
    payload = {"customer_id": customer_id, "items": items}
    if payment_method is not None:
        payload.update(payment_method=payment_method, payment_received=payment_received)
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def calculate(db: Session, customer_id: int, items: list[dict]):
    customer = db.get(Customer, customer_id)
    if not customer or not customer.is_active:
        raise HTTPException(status_code=400, detail="El cliente no existe o está inactivo")
    lines = []
    quote_prices = []
    for requested in items:
        product = db.get(Product, requested["product_id"])
        if not product or not product.is_active:
            raise HTTPException(status_code=400, detail="Hay un producto inexistente o inactivo")
        quantity = Decimal(requested["quantity"])
        if product.stock < quantity:
            raise HTTPException(status_code=400, detail=f"Inventario insuficiente para {product.name}")
        price = int(product.sale_price)
        gross = int((Decimal(price) * quantity).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        discount = requested["discount"]
        if discount > gross:
            raise HTTPException(status_code=400, detail=f"El descuento supera el importe de {product.name}")
        net = gross - discount
        tax = int((Decimal(net) * product.tax_rate / Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if gross > MAX_CENTS or tax > MAX_CENTS or net + tax > MAX_CENTS:
            raise HTTPException(status_code=400, detail="El importe de la línea excede el máximo permitido")
        lines.append({"product_id": product.id, "product_name": product.name, "quantity": quantity,
                      "unit_price": price, "tax_rate": product.tax_rate, "tax_amount": tax,
                      "discount": discount, "total": net + tax, "gross": gross})
        quote_prices.append({"product_id": product.id, "price": price, "tax_rate": format(product.tax_rate.normalize(), "f"), "version": product.price_version})
    subtotal = sum(line["gross"] for line in lines)
    discount = sum(line["discount"] for line in lines)
    tax_amount = sum(line["tax_amount"] for line in lines)
    total = subtotal - discount + tax_amount
    if max(subtotal, discount, tax_amount, total) > MAX_CENTS:
        raise HTTPException(status_code=400, detail="El importe de la factura excede el máximo permitido")
    return customer, lines, quote_prices, {"subtotal": subtotal, "discount": discount, "tax_amount": tax_amount, "total": total}


def validate_line_discounts(requested_items, prices):
    prices_by_id = {item["product_id"]: item["price"] for item in prices}
    for item in requested_items:
        gross = int((Decimal(prices_by_id[item.product_id]) * item.quantity).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if item.discount > gross:
            raise HTTPException(status_code=400, detail="El descuento supera el importe de una línea")


def preview(db: Session, user: User, body: PreviewRequest):
    items = normalize_items(body.items)
    customer, lines, prices, totals = calculate(db, body.customer_id, items)
    validate_line_discounts(body.items, prices)
    now = datetime.now(timezone.utc)
    quote = jwt.encode({"type": "sale_quote", "sub": str(user.id), "fingerprint": input_fingerprint(body.customer_id, items),
                        "prices": prices, "iat": now, "exp": now + timedelta(minutes=10)}, secret(), algorithm="HS256")
    return {"customer_id": customer.id, "customer_name": customer.name, "lines": lines, **totals, "quote": quote}


def serialize(invoice: Invoice):
    return {"id": invoice.id, "invoice_number": invoice.invoice_number, "customer_id": invoice.customer_id,
            "customer_name": invoice.customer_name or "Cliente", "customer_document": invoice.customer_document,
            "customer_phone": invoice.customer_phone, "customer_email": invoice.customer_email, "customer_address": invoice.customer_address,
            "user_id": invoice.user_id, "cashier_name": invoice.cashier_name or "Usuario",
            "establishment_name": invoice.establishment_name or "Punto de venta", "issued_at": invoice.issued_at,
            "payment_method": invoice.payment_method, "payment_received": invoice.payment_received, "change_due": invoice.change_due,
            "status": invoice.status, "subtotal": int(invoice.subtotal), "discount": int(invoice.discount),
            "tax_amount": int(invoice.tax_amount), "total": int(invoice.total),
            "lines": [{"product_id": row.product_id, "product_name": row.product_name, "quantity": row.quantity,
                       "unit_price": int(row.unit_price), "tax_rate": row.tax_rate, "tax_amount": int(row.tax_amount),
                       "discount": int(row.discount), "total": int(row.total)} for row in invoice.details]}


def authorized_invoice(db: Session, user: User, invoice_id: int):
    invoice = db.get(Invoice, invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Factura no encontrada")
    if user.role != "admin" and invoice.user_id != user.id:
        raise HTTPException(status_code=403, detail="No tiene acceso a esta factura")
    return invoice


def emit(db: Session, actor: User, body: InvoiceCreate, idempotency_key: str):
    actor_id, actor_version = actor.id, actor.session_version
    if db.bind.dialect.name != "sqlite":
        raise RuntimeError("La emisión transaccional está configurada para SQLite")
    db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    db.expire_all()
    user = db.get(User, actor_id)
    if not user or not user.is_active or user.session_version != actor_version:
        raise HTTPException(status_code=401, detail="Sesión inválida o expirada")
    items = normalize_items(body.items)
    fingerprint = input_fingerprint(body.customer_id, items, body.payment_method, body.payment_received)
    existing = db.scalar(select(Invoice).where(Invoice.idempotency_key == idempotency_key))
    if existing:
        if existing.user_id != user.id or existing.request_hash != fingerprint:
            raise HTTPException(status_code=409, detail="La clave de idempotencia ya corresponde a otra operación")
        return serialize(existing)
    try:
        quote = jwt.decode(body.quote, secret(), algorithms=["HS256"], options={"require": ["sub", "iat", "exp", "type", "fingerprint", "prices"]})
        if quote["type"] != "sale_quote" or quote["sub"] != str(user.id) or quote["fingerprint"] != input_fingerprint(body.customer_id, items):
            raise ValueError("quote mismatch")
    except (jwt.InvalidTokenError, ValueError, KeyError, TypeError):
        raise HTTPException(status_code=409, detail="La vista previa no es válida o caducó; vuelva a revisar la venta")
    customer, lines, prices, totals = calculate(db, body.customer_id, items)
    validate_line_discounts(body.items, prices)
    if quote["prices"] != prices:
        raise HTTPException(status_code=409, detail="Cambió el precio o impuesto; vuelva a revisar la venta")
    if body.payment_method == "cash" and body.payment_received < totals["total"]:
        raise HTTPException(status_code=400, detail="El monto recibido es insuficiente")
    sequence = db.get(InvoiceSequence, 1)
    if sequence is None:
        raise HTTPException(status_code=503, detail="Debe aplicar las migraciones de facturación")
    while True:
        sequence.last_number += 1
        if sequence.last_number > 999999999:
            raise HTTPException(status_code=400, detail="Se agotó la numeración interna")
        invoice_number = f"FAC-{sequence.last_number:06d}"
        if not db.scalar(select(Invoice.id).where(Invoice.invoice_number == invoice_number)):
            break
    name = os.getenv("ESTABLISHMENT_NAME", "Punto de venta").strip()[:200] or "Punto de venta"
    invoice = Invoice(invoice_number=invoice_number, customer_id=customer.id, user_id=user.id, **totals,
                      payment_method=body.payment_method, status="issued", idempotency_key=idempotency_key,
                      request_hash=fingerprint, payment_received=body.payment_received,
                      change_due=body.payment_received - totals["total"] if body.payment_method == "cash" else None,
                      customer_name=customer.name, customer_document=customer.document_number, customer_phone=customer.phone,
                      customer_email=customer.email, customer_address=customer.address, cashier_name=user.full_name, establishment_name=name)
    db.add(invoice)
    db.flush()
    for line in lines:
        product = db.get(Product, line["product_id"])
        previous = product.stock
        product.stock = previous - line["quantity"]
        db.add(InvoiceDetail(invoice_id=invoice.id, **{key: value for key, value in line.items() if key != "gross"}))
        db.add(InventoryMovement(product_id=product.id, user_id=user.id, invoice_id=invoice.id, movement_type="exit",
                                 quantity=line["quantity"], previous_stock=previous, resulting_stock=product.stock,
                                 reason=f"Venta {invoice_number}"))
    db.commit()
    db.refresh(invoice)
    return serialize(invoice)
