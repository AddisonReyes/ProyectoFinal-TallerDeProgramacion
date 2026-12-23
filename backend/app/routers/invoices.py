from typing import Annotated

from fastapi import APIRouter, Depends, Header
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_csrf
from app.database import get_db
from app.models import User
from app.schemas.invoice import InvoiceCreate, InvoiceOut, PreviewOut, PreviewRequest
from app.services import invoices
from app.services.receipt import make_receipt

router = APIRouter()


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


@router.get("/{invoice_id}/pdf")
def get_pdf(invoice_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    invoice = invoices.authorized_invoice(db, user, invoice_id)
    return Response(content=make_receipt(invoice), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="factura-{invoice.id}.pdf"', "Cache-Control": "no-store"})
