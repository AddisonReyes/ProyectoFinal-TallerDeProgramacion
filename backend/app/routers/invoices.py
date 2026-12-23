from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_admin_csrf, require_csrf
from app.database import get_db
from app.models import User
from app.schemas.invoice import CancelInvoice, InvoiceCreate, InvoiceOut, InvoicePage, PreviewOut, PreviewRequest
from app.services import cancellation, invoices
from app.services.receipt import make_receipt

router = APIRouter()


@router.get("", response_model=InvoicePage)
def list_invoices(search: str = Query(default="", max_length=200), date_from: date | None = None, date_to: date | None = None,
                  status: Literal["issued", "cancelled"] | None = None, payment_method: Literal["cash", "card", "transfer"] | None = None,
                  user_id: int | None = Query(default=None, gt=0), page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=100),
                  sort: Literal["issued_at", "total"] = "issued_at", order: Literal["asc", "desc"] = "desc",
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return invoices.list_invoices(db, user, search, date_from, date_to, status, payment_method, user_id, page, page_size, sort, order)


@router.post("/preview", response_model=PreviewOut)
def preview(body: PreviewRequest, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    return invoices.preview(db, user, body)


@router.post("", response_model=InvoiceOut, status_code=201)
def create_invoice(body: InvoiceCreate, idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=16, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")],
                   user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    return invoices.emit(db, user, body, idempotency_key)


@router.get("/{invoice_id}", response_model=InvoiceOut)
def get_invoice(invoice_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return invoices.serialize(invoices.authorized_invoice(db, user, invoice_id))


@router.post("/{invoice_id}/cancel", response_model=InvoiceOut)
def cancel_invoice(invoice_id: int, body: CancelInvoice, user: User = Depends(require_admin_csrf), db: Session = Depends(get_db)):
    return cancellation.cancel_invoice(db, user, invoice_id, body.reason)


@router.get("/{invoice_id}/pdf")
def get_pdf(invoice_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    invoice = invoices.authorized_invoice(db, user, invoice_id)
    return Response(content=make_receipt(invoice), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="factura-{invoice.id}.pdf"', "Cache-Control": "no-store"})
