from io import BytesIO
from datetime import datetime, timezone

from pypdf import PdfReader
from sqlalchemy import text

from test_customers import authenticate, client
from test_catalog import create_category, create_product
from test_invoice_history import make_invoice
from app.services.invoices import DOMINICAN_TIME


def test_reports_sales_cancellations_and_permissions(client):
    http, _ = client
    assert http.get("/api/reports/summary").status_code == 401
    admin = authenticate(http, "admin")
    product = create_product(http, admin, create_category(http, admin))
    first = make_invoice(http, admin, product["id"], key="report-admin-00001", quantity="2")
    cashier = authenticate(http, "cashier")
    second = make_invoice(http, cashier, product["id"], key="report-cashier-001", quantity="1")
    assert http.get("/api/dashboard").json()["summary"]["total"] == second["total"]
    for path in ("summary", "sales", "top-products", "customers", "payment-methods", "inventory", "export?kind=sales&format=csv"):
        assert http.get("/api/reports/" + path).status_code == 403
    admin = authenticate(http, "admin")
    before = http.get("/api/reports/summary").json()
    assert before["total"] == first["total"] + second["total"]
    assert before["invoice_count"] == 2 and before["average_ticket"] == (first["total"] + second["total"] + 1) // 2
    cancelled = http.post(f"/api/invoices/{first['id']}/cancel", headers=admin, json={"reason": "Error"})
    assert cancelled.status_code == 200
    today = datetime.now(timezone.utc).astimezone(DOMINICAN_TIME).date().isoformat()
    params = {"date_from": today, "date_to": today}
    summary = http.get("/api/reports/summary", params=params).json()
    assert summary["total"] == second["total"] and summary["invoice_count"] == 1
    assert summary["cancelled_count"] == 1 and summary["average_ticket"] == second["total"]
    sales = http.get("/api/reports/sales", params=params).json()
    assert len(sales) == 1 and sales[0]["period"] == today and sales[0]["total"] == second["total"]
    for group in ("day", "week", "month"):
        assert http.get("/api/reports/sales", params={**params, "group": group}).json()[0]["total"] == second["total"]
    products = http.get("/api/reports/top-products", params=params).json()
    assert products[0]["quantity"] == 1 and products[0]["net_revenue"] == second["total"] - second["tax_amount"]
    assert products[0]["percentage"] == 100
    customers = http.get("/api/reports/customers", params=params).json()
    assert customers[0]["total"] == second["total"] and customers[0]["average_ticket"] == second["total"]
    payments = http.get("/api/reports/payment-methods", params=params).json()
    assert payments == [{"method": "cash", "invoice_count": 1, "total": second["total"], "percentage": 100.0}]
    inventory = http.get("/api/reports/inventory").json()
    assert inventory[0]["stock"] == 9 and inventory[0]["inventory_value"] == 4500
    empty = http.get("/api/reports/summary", params={"date_from": "2000-01-01", "date_to": "2000-01-01"}).json()
    assert empty["invoice_count"] == empty["total"] == empty["average_ticket"] == 0
    assert http.get("/api/reports/sales", params={"date_from": "2000-01-01", "date_to": "2000-01-01"}).json() == []
    assert http.get("/api/reports/sales", params={"date_from": "2026-02-02", "date_to": "2026-02-01"}).status_code == 422
    for kind in ("sales", "top-products", "customers", "payment-methods", "inventory"):
        csv = http.get("/api/reports/export", params={"kind": kind, "format": "csv", **params})
        assert csv.status_code == 200 and csv.content.startswith(bytes.fromhex("efbbbf")) and "Totales" in csv.text
        pdf = http.get("/api/reports/export", params={"kind": kind, "format": "pdf", **params})
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
        assert "Totales" in " ".join(page.extract_text() for page in PdfReader(BytesIO(pdf.content)).pages)


def test_dates_grouping_and_csv_formula_protection(client):
    http, sessions = client
    admin = authenticate(http, "admin")
    category = create_category(http, admin)
    create_product(http, admin, category, code="=FORMULA", name="+Producto", initial_stock="0")
    with sessions() as db:
        db.execute(text("INSERT INTO invoices (invoice_number, customer_id, user_id, issued_at, subtotal, tax_amount, total, payment_method) VALUES ('A', 1, 1, '2026-01-02 03:59:59', 200, 0, 200, 'card'), ('B', 1, 1, '2026-01-02 04:00:00', 300, 0, 300, 'cash'), ('C', 1, 1, '1970-01-01 04:15:00', 400, 0, 400, 'cash')"))
        db.commit()
    params = {"date_from": "2026-01-01", "date_to": "2026-01-01"}
    assert http.get("/api/reports/summary", params=params).json()["total"] == 200
    assert http.get("/api/reports/sales", params={**params, "group": "day"}).json()[0]["period"] == "2026-01-01"
    assert http.get("/api/reports/sales", params={**params, "group": "week"}).json()[0]["period"] == "2025-12-29"
    assert http.get("/api/reports/sales", params={**params, "group": "month"}).json()[0]["period"] == "2026-01"
    historical = http.get("/api/reports/sales", params={"date_from": "1969-12-31", "date_to": "1969-12-31"}).json()
    assert historical[0]["period"] == "1969-12-31" and historical[0]["total"] == 400
    csv = http.get("/api/reports/export", params={"kind": "inventory", "format": "csv"})
    assert "'=FORMULA" in csv.text and "'+Producto" in csv.text
