from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy import String, cast, func, select

from app.models import Category, Customer, Invoice, InvoiceDetail, Product
from app.services.invoices import DOMINICAN_TIME


def conditions(date_from, date_to, user=None):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "La fecha inicial no puede ser posterior a la final")
    if date_to == date.max:
        raise HTTPException(422, "La fecha final está fuera del rango permitido")
    filters = [Invoice.is_sealed.is_(True)]
    if user is not None and user.role != "admin":
        filters.append(Invoice.user_id == user.id)
    if date_from:
        start = datetime.combine(date_from, time.min, DOMINICAN_TIME).astimezone(timezone.utc)
        filters.append(cast(Invoice.issued_at, String) >= start.strftime("%Y-%m-%d %H:%M:%S"))
    if date_to:
        end = datetime.combine(date_to + timedelta(days=1), time.min, DOMINICAN_TIME).astimezone(timezone.utc)
        filters.append(cast(Invoice.issued_at, String) < end.strftime("%Y-%m-%d %H:%M:%S"))
    return filters


def amounts():
    return [func.count(Invoice.id), func.coalesce(func.sum(Invoice.subtotal), 0),
            func.coalesce(func.sum(Invoice.discount), 0), func.coalesce(func.sum(Invoice.tax_amount), 0),
            func.coalesce(func.sum(Invoice.total), 0)]


def summary(db, date_from, date_to, user=None):
    filters = conditions(date_from, date_to, user)
    count, subtotal, discount, tax, total = db.execute(select(*amounts()).where(*filters, Invoice.status == "issued")).one()
    cancelled = db.scalar(select(func.count(Invoice.id)).where(*filters, Invoice.status == "cancelled"))
    result = {"invoice_count": count, "subtotal": int(subtotal), "discount": int(discount), "tax_amount": int(tax),
              "total": int(total), "average_ticket": round_cents(Decimal(total) / count) if count else 0, "cancelled_count": cancelled}
    result.update(active_customers=db.scalar(select(func.count(Customer.id)).where(Customer.is_active.is_(True))),
                  active_products=db.scalar(select(func.count(Product.id)).where(Product.is_active.is_(True))),
                  low_stock=db.scalar(select(func.count(Product.id)).where(Product.is_active.is_(True), Product.stock > 0, Product.stock <= Product.minimum_stock)),
                  out_of_stock=db.scalar(select(func.count(Product.id)).where(Product.is_active.is_(True), Product.stock == 0)))
    return result


def round_cents(value):
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def sales(db, date_from, date_to, group, user=None):
    # SQLite has no IANA timezone database. Register a conversion on this
    # connection so grouping follows historical as well as current offsets.
    connection = db.connection().connection.driver_connection
    def local_day(value):
        if value is None:
            return None
        utc = datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
        return utc.astimezone(DOMINICAN_TIME).date().isoformat()
    connection.create_function("report_local_day", 1, local_day, deterministic=True)
    local_date = func.report_local_day(Invoice.issued_at)
    if group == "month":
        period = func.substr(local_date, 1, 7)
    elif group == "week":
        # Monday is the first day of the week.
        period = func.date(local_date, "-6 days", "weekday 1")
    else:
        period = local_date
    rows = db.execute(select(period.label("period"), *amounts()).where(*conditions(date_from, date_to, user), Invoice.status == "issued").group_by(period).order_by(period)).all()
    return [{"period": p, "invoice_count": count, "subtotal": int(subtotal), "discount": int(discount),
             "tax_amount": int(tax), "total": int(total)} for p, count, subtotal, discount, tax, total in rows]


def top_products(db, date_from, date_to, user=None, limit=None):
    filters = conditions(date_from, date_to, user)
    net = func.coalesce(func.sum(InvoiceDetail.total - InvoiceDetail.tax_amount), 0)
    total_net = db.scalar(select(func.coalesce(func.sum(Invoice.subtotal - Invoice.discount), 0)).where(*filters, Invoice.status == "issued"))
    statement = (select(Product.id, Product.code, Product.name, func.sum(InvoiceDetail.quantity), net)
                 .join(InvoiceDetail, InvoiceDetail.product_id == Product.id).join(Invoice, Invoice.id == InvoiceDetail.invoice_id)
                 .where(*filters, Invoice.status == "issued").group_by(Product.id, Product.code, Product.name)
                 .order_by(func.sum(InvoiceDetail.quantity).desc(), Product.id))
    if limit:
        statement = statement.limit(limit)
    return [{"product_id": ident, "code": code, "product": name, "quantity": float(qty), "net_revenue": int(value),
             "percentage": float(Decimal(value) * 100 / Decimal(total_net)) if total_net else 0}
            for ident, code, name, qty, value in db.execute(statement)]


def customers(db, date_from, date_to):
    statement = (select(Customer.id, Customer.name, func.count(Invoice.id), func.sum(Invoice.total))
                 .join(Invoice, Invoice.customer_id == Customer.id)
                 .where(*conditions(date_from, date_to), Invoice.status == "issued")
                 .group_by(Customer.id, Customer.name).order_by(func.sum(Invoice.total).desc(), Customer.id))
    return [{"customer": name, "invoice_count": count, "total": int(total), "average_ticket": round_cents(Decimal(total) / count)}
            for _, name, count, total in db.execute(statement)]


def payments(db, date_from, date_to, user=None):
    filters = conditions(date_from, date_to, user)
    total = db.scalar(select(func.coalesce(func.sum(Invoice.total), 0)).where(*filters, Invoice.status == "issued"))
    statement = select(Invoice.payment_method, func.count(Invoice.id), func.sum(Invoice.total)).where(*filters, Invoice.status == "issued").group_by(Invoice.payment_method).order_by(Invoice.payment_method)
    return [{"method": method, "invoice_count": count, "total": int(value),
             "percentage": float(Decimal(value) * 100 / Decimal(total)) if total else 0}
            for method, count, value in db.execute(statement)]


def inventory(db):
    statement = select(Product, Category.name).join(Category).order_by(Product.name, Product.id)
    rows = []
    for product, category in db.execute(statement):
        stock = product.stock
        rows.append({"code": product.code, "product": product.name, "category": category,
                     "stock": float(stock), "minimum_stock": float(product.minimum_stock),
                     "purchase_price": int(product.purchase_price), "sale_price": int(product.sale_price),
                     "inventory_value": round_cents(stock * product.purchase_price),
                     "availability": "Agotado" if stock == 0 else "Stock bajo" if stock <= product.minimum_stock else "Disponible",
                     "active": product.is_active})
    return rows
