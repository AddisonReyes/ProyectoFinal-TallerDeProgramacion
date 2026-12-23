import csv
import io
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_admin
from app.database import get_db
from app.models import User
from app.services import reports
from app.services.invoices import DOMINICAN_TIME

router = APIRouter()
dashboard_router = APIRouter()
Group = Literal["day", "week", "month"]
Kind = Literal["sales", "top-products", "customers", "payment-methods", "inventory"]

# Keys, labels and formats are shared by CSV and PDF.
COLUMNS = {
    "sales": [("period", "Período", "text"), ("invoice_count", "Facturas", "number"), ("subtotal", "Subtotal", "money"), ("discount", "Descuentos", "money"), ("tax_amount", "Impuestos", "money"), ("total", "Total", "money")],
    "top-products": [("code", "Código", "text"), ("product", "Producto", "text"), ("quantity", "Cantidad", "number"), ("net_revenue", "Neto sin impuestos", "money"), ("percentage", "Participación", "percent")],
    "customers": [("customer", "Cliente", "text"), ("invoice_count", "Facturas", "number"), ("total", "Total", "money"), ("average_ticket", "Ticket promedio", "money")],
    "payment-methods": [("method", "Método", "text"), ("invoice_count", "Transacciones", "number"), ("total", "Total", "money"), ("percentage", "Participación", "percent")],
    "inventory": [("code", "Código", "text"), ("product", "Producto", "text"), ("category", "Categoría", "text"), ("stock", "Existencias", "number"), ("minimum_stock", "Mínimo", "number"), ("purchase_price", "Compra", "money"), ("sale_price", "Venta", "money"), ("inventory_value", "Valor al costo", "money"), ("availability", "Disponibilidad", "text"), ("active", "Estado", "text")],
}
NAMES = {"sales": "Ventas", "top-products": "Productos más vendidos", "customers": "Ventas por cliente", "payment-methods": "Métodos de pago", "inventory": "Inventario"}
METHODS = {"cash": "Efectivo", "card": "Tarjeta", "transfer": "Transferencia"}


def data(db, kind, date_from, date_to, group):
    if kind == "inventory":
        return reports.inventory(db)
    if kind == "sales":
        return reports.sales(db, date_from, date_to, group)
    if kind == "top-products":
        return reports.top_products(db, date_from, date_to)
    if kind == "customers":
        return reports.customers(db, date_from, date_to)
    return reports.payments(db, date_from, date_to)


@router.get("/summary")
def summary(date_from: date | None = None, date_to: date | None = None, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    return reports.summary(db, date_from, date_to)


@router.get("/sales")
def sales(date_from: date | None = None, date_to: date | None = None, group: Group = "day", db: Session = Depends(get_db), user: User = Depends(require_admin)):
    return reports.sales(db, date_from, date_to, group)


@router.get("/top-products")
def products(date_from: date | None = None, date_to: date | None = None, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    return reports.top_products(db, date_from, date_to)


@router.get("/customers")
def customers(date_from: date | None = None, date_to: date | None = None, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    return reports.customers(db, date_from, date_to)


@router.get("/payment-methods")
def payment_methods(date_from: date | None = None, date_to: date | None = None, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    return reports.payments(db, date_from, date_to)


@router.get("/inventory")
def inventory(db: Session = Depends(get_db), user: User = Depends(require_admin)):
    return reports.inventory(db)


@dashboard_router.get("")
def dashboard(date_from: date | None = None, date_to: date | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {"summary": reports.summary(db, date_from, date_to, user),
            "sales": reports.sales(db, date_from, date_to, "day", user),
            "products": reports.top_products(db, date_from, date_to, user, limit=5),
            "payments": reports.payments(db, date_from, date_to, user)}


def formatted(value, kind, key):
    if key == "method":
        return METHODS.get(value, value)
    if key == "active":
        return "Activo" if value else "Inactivo"
    if kind == "money":
        return f"RD$ {Decimal(value) / 100:,.2f}"
    if kind == "percent":
        return f"{value:.2f}%"
    return str(value)


def totals(kind, rows):
    keys = {"sales": ["invoice_count", "subtotal", "discount", "tax_amount", "total"],
            "top-products": ["quantity", "net_revenue"], "customers": ["invoice_count", "total"],
            "payment-methods": ["invoice_count", "total"], "inventory": ["inventory_value"]}[kind]
    return {key: sum(row[key] for row in rows) for key in keys}


def safe_csv(value):
    text = str(value)
    # Excel can interpret leading whitespace and control characters before a formula.
    return "'" + text if text.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")) else text


@router.get("/export")
def export(kind: Kind, format: Literal["csv", "pdf"], date_from: date | None = None, date_to: date | None = None,
           group: Group = "day", db: Session = Depends(get_db), user: User = Depends(require_admin)):
    # Validate date ranges even for a report whose data represent the current state.
    reports.conditions(date_from, date_to)
    rows = data(db, kind, date_from, date_to, group)
    columns = COLUMNS[kind]
    generated = datetime.now(DOMINICAN_TIME).strftime("%d/%m/%Y %H:%M")
    period = f"{date_from or 'Inicio'} a {date_to or 'Actualidad'}" if kind != "inventory" else "Estado actual"
    values = [[formatted(row[key], fmt, key) for key, _, fmt in columns] for row in rows]
    sums = totals(kind, rows)
    total_row = [formatted(sums[key], fmt, key) if key in sums else ("Totales" if index == 0 else "") for index, (key, _, fmt) in enumerate(columns)]
    if format == "csv":
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["Reporte", safe_csv(NAMES[kind])])
        writer.writerow(["Período", safe_csv(period)])
        writer.writerow(["Generado", generated])
        writer.writerow([label for _, label, _ in columns])
        writer.writerows([[safe_csv(value) for value in row] for row in values])
        writer.writerow([safe_csv(value) for value in total_row])
        return Response(content="\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="reporte-{kind}.csv"'})
    output = io.BytesIO()
    doc = SimpleDocTemplate(output, pagesize=landscape(A4), leftMargin=12*mm, rightMargin=12*mm, topMargin=14*mm, bottomMargin=15*mm)
    styles = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=styles["BodyText"], fontSize=7, leading=9, wordWrap="CJK")
    right = ParagraphStyle("right", parent=small, alignment=TA_RIGHT)
    def cells(row):
        return [Paragraph(escape(str(value)), right if columns[index][2] in ("money", "number", "percent") else small) for index, value in enumerate(row)]
    table = LongTable([cells([label for _, label, _ in columns])] + [cells(row) for row in values] + [cells(total_row)], repeatRows=1, colWidths=[doc.width / len(columns)] * len(columns))
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e7edf5")), ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#f1f5f9")), ("GRID", (0, 0), (-1, -1), .3, colors.HexColor("#cbd5e1")), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("PADDING", (0, 0), (-1, -1), 4)]))
    def footer(canvas, document):
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(285*mm, 8*mm, f"Página {document.page}")
    doc.build([Paragraph(escape(NAMES[kind]), styles["Title"]), Paragraph(escape(f"Período: {period} · Generado: {generated}"), styles["Normal"]), Spacer(1, 5*mm), table], onFirstPage=footer, onLaterPages=footer)
    return Response(content=output.getvalue(), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="reporte-{kind}.pdf"'})
