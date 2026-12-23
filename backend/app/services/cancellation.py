from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import InventoryMovement, Invoice, Product, User
from app.services.invoices import serialize


def cancel_invoice(db: Session, actor: User, invoice_id: int, reason: str):
    actor_id, actor_version = actor.id, actor.session_version
    if db.bind.dialect.name != "sqlite":
        raise RuntimeError("La anulación transaccional está configurada para SQLite")
    db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    db.expire_all()
    user = db.get(User, actor_id)
    if not user or not user.is_active or user.role != "admin" or user.session_version != actor_version:
        raise HTTPException(status_code=403, detail="Acceso denegado")
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail="Factura no encontrada")
    if invoice.status != "issued" or not invoice.is_sealed:
        raise HTTPException(status_code=409, detail="La factura ya fue anulada o no está lista para anulación")

    sold = defaultdict(Decimal)
    for line in invoice.details:
        sold[line.product_id] += line.quantity
    movements = db.scalars(select(InventoryMovement).where(InventoryMovement.invoice_id == invoice.id)).all()
    exits = defaultdict(Decimal)
    for movement in movements:
        if movement.movement_type != "exit" or movement.previous_stock - movement.resulting_stock != movement.quantity:
            raise HTTPException(status_code=409, detail="Los movimientos de venta no permiten una anulación automática")
        exits[movement.product_id] += movement.quantity
    if not sold or dict(sold) != dict(exits):
        raise HTTPException(status_code=409, detail="La factura no tiene salidas de inventario completas; requiere revisión manual")

    for product_id, quantity in sorted(sold.items()):
        product = db.get(Product, product_id)
        if product is None:
            raise HTTPException(status_code=409, detail="No se encontró un producto de la factura")
        previous = product.stock
        result = previous + quantity
        if result > Decimal("99999999999.999"):
            raise HTTPException(status_code=400, detail=f"El reintegro excede el máximo de inventario para {product.name}")
        product.stock = result
        db.add(InventoryMovement(product_id=product.id, user_id=user.id, invoice_id=invoice.id, movement_type="entry",
                                 quantity=quantity, previous_stock=previous, resulting_stock=result,
                                 reason=f"Anulación {invoice.invoice_number}: {reason}"))
    invoice.status = "cancelled"
    invoice.cancelled_at = datetime.now(timezone.utc).replace(tzinfo=None)
    invoice.cancellation_reason = reason
    invoice.cancelled_by_user_id = user.id
    invoice.cancelled_by_name = user.full_name
    db.commit()
    db.refresh(invoice)
    return serialize(invoice)
