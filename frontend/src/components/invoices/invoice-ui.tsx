"use client";
import { useState } from "react";
import type { FormEvent } from "react";
import { Button, ErrorState, Modal, Textarea } from "@/components/ui";
import { ApiError } from "@/services/api";
import { cancelInvoice } from "@/services/invoices";
import { formatMoney } from "@/types/catalog";
import type { Invoice, InvoiceStatus, InvoiceSummary } from "@/types/invoice";

export function dominicanDate(value: string) {
  const withZone = /(?:Z|[+-]\d{2}:\d{2})$/i.test(value) ? value : `${value}Z`;
  return new Intl.DateTimeFormat("es-DO", { timeZone: "America/Santo_Domingo", dateStyle: "short", timeStyle: "short", hour12: false }).format(new Date(withZone));
}
export function InvoiceBadge({ status }: { status: InvoiceStatus }) {
  return <span className={`inline-flex rounded px-2 py-1 text-xs font-medium ${status === "issued" ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"}`}>{status === "issued" ? "Emitida" : "Anulada"}</span>;
}
export function CancelInvoiceDialog({ invoice, onClose, onCancelled }: { invoice: Invoice | InvoiceSummary | null; onClose: () => void; onCancelled: (invoice: Invoice) => void }) {
  const [reason, setReason] = useState(""); const [busy, setBusy] = useState(false); const [error, setError] = useState("");
  function close() { if (!busy) { setReason(""); setError(""); onClose(); } }
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!reason.trim()) { setError("Indique el motivo de anulación"); return; }
    if (!invoice || busy) return;
    setBusy(true); setError("");
    try { const result = await cancelInvoice(invoice.id, reason); setReason(""); onCancelled(result); }
    catch (e) { setError(e instanceof ApiError ? e.message : "No se pudo anular la factura"); }
    finally { setBusy(false); }
  }
  return <Modal open={!!invoice} title="Anular factura" onClose={close}>{invoice && <form onSubmit={submit} className="space-y-4"><dl className="grid gap-2 text-sm"><div className="flex justify-between gap-4"><dt className="text-slate-500">Factura</dt><dd>{invoice.invoice_number}</dd></div><div className="flex justify-between gap-4"><dt className="text-slate-500">Cliente</dt><dd className="text-right">{invoice.customer_name}</dd></div><div className="flex justify-between gap-4 font-semibold"><dt>Total</dt><dd>{formatMoney(invoice.total)}</dd></div></dl><p className="rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">El inventario vendido se reintegrará. Esta operación es interna y no realiza reembolsos.</p><Textarea label="Motivo de anulación" required maxLength={1000} rows={3} value={reason} onChange={e => setReason(e.target.value)} />{error && <ErrorState message={error} />}<div className="flex justify-end gap-2"><Button variant="secondary" disabled={busy} onClick={close}>Cancelar</Button><Button type="submit" variant="danger" loading={busy}>Confirmar anulación</Button></div></form>}</Modal>;
}
