from datetime import timezone
from decimal import Decimal
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.invoices import DOMINICAN_TIME, serialize


def money(cents):
    return f"RD$ {Decimal(cents) / Decimal(100):,.2f}"


def make_receipt(invoice):
    data = serialize(invoice)
    stream = BytesIO()
    doc = SimpleDocTemplate(stream, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm)
    styles = getSampleStyleSheet()
    normal = styles["BodyText"]
    right = ParagraphStyle("RightReceipt", parent=normal, alignment=TA_RIGHT)
    small = ParagraphStyle("SmallReceipt", parent=normal, fontSize=8, leading=10)
    table_right = ParagraphStyle("TableRightReceipt", parent=small, alignment=TA_RIGHT)
    def text(value, style=normal):
        return Paragraph(escape(str(value)).replace("\n", "<br/>"), style)
    story = [text(data["establishment_name"], styles["Title"]), text("COMPROBANTE INTERNO NO FISCAL", styles["Heading3"]), Spacer(1, 5 * mm)]
    issued = data["issued_at"].replace(tzinfo=timezone.utc).astimezone(DOMINICAN_TIME)
    header = [[text("Factura"), text(data["invoice_number"]), text("Fecha (RD)"), text(issued.strftime("%d/%m/%Y %H:%M"))],
              [text("Cliente"), text(data["customer_name"]), text("Documento"), text(data["customer_document"] or "—")],
              [text("Cajero"), text(data["cashier_name"]), text("Pago"), text({"cash": "Efectivo", "card": "Tarjeta", "transfer": "Transferencia"}[data["payment_method"]])]]
    header_table = Table(header, colWidths=[22 * mm, 70 * mm, 25 * mm, 55 * mm], hAlign="LEFT")
    header_table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story.append(header_table)
    if data["status"] == "cancelled":
        cancelled_at = data["cancelled_at"]
        local_date = cancelled_at.replace(tzinfo=timezone.utc).astimezone(DOMINICAN_TIME).strftime("%d/%m/%Y %H:%M") if cancelled_at else "No disponible"
        story.extend([Spacer(1, 3 * mm), text("ANULADA", styles["Heading2"]),
                      text(f"Fecha de anulación (RD): {local_date}"),
                      text(f"Responsable: {data['cancelled_by_name'] or 'No disponible'}"),
                      text(f"Motivo: {data['cancellation_reason'] or 'No disponible'}")])
    if data["customer_phone"] or data["customer_email"]:
        story.append(text(f"Teléfono: {data['customer_phone'] or '—'}   |   Correo: {data['customer_email'] or '—'}"))
    if data["customer_address"]:
        story.append(text(f"Dirección: {data['customer_address']}"))
    story.append(Spacer(1, 5 * mm))
    rows = [[text("Producto", small), text("Cant.", small), text("Precio", small), text("Desc.", small), text("Impuesto", small), text("Total", small)]]
    for line in data["lines"]:
        rows.append([text(line["product_name"], small), text(line["quantity"], table_right), text(money(line["unit_price"]), table_right),
                     text(money(line["discount"]), table_right), text(f"{line['tax_rate']}% · {money(line['tax_amount'])}", table_right), text(money(line["total"]), table_right)])
    details = Table(rows, colWidths=[49 * mm, 15 * mm, 25 * mm, 25 * mm, 32 * mm, 26 * mm], repeatRows=1, hAlign="LEFT")
    details.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9eef5")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#17365d")),
                                 ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.HexColor("#b6c3d2")), ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.HexColor("#e1e6ed")),
                                 ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story.extend([details, Spacer(1, 5 * mm)])
    totals = [[text(label), text(money(data[key]), right)] for label, key in (("Subtotal", "subtotal"), ("Descuentos", "discount"), ("Impuestos", "tax_amount"), ("Total", "total"))]
    if data["payment_received"] is not None:
        totals.extend([[text("Monto recibido"), text(money(data["payment_received"]), right)], [text("Devuelta"), text(money(data["change_due"]), right)]])
    table = Table(totals, colWidths=[35 * mm, 40 * mm], hAlign="RIGHT")
    table.setStyle(TableStyle([("LINEABOVE", (0, 3), (-1, 3), 0.7, colors.HexColor("#17365d")), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story.append(table)
    doc.build(story)
    return stream.getvalue()
