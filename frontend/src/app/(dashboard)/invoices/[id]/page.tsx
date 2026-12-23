"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Download, Printer, XCircle } from "lucide-react";
import { CancelInvoiceDialog, dominicanDate, InvoiceBadge } from "@/components/invoices/invoice-ui";
import { Button, DataTable, ErrorState, LoadingState, PageHeader, Toast } from "@/components/ui";
import type { Column } from "@/components/ui";
import { useSession } from "@/hooks/session-context";
import { ApiError } from "@/services/api";
import { getInvoice, printReceipt, saveReceipt } from "@/services/invoices";
import { formatMoney } from "@/types/catalog";
import { paymentLabel } from "@/types/invoice";
import type { Invoice, SaleLine } from "@/types/invoice";

export default function InvoiceDetailPage() {
  const params = useParams<{ id: string }>(); const id = Number(params.id); const { user } = useSession();
  const [invoice, setInvoice] = useState<Invoice | null>(null); const [error, setError] = useState(""); const [loading, setLoading] = useState(true);
  const [cancel, setCancel] = useState(false); const [toast, setToast] = useState<{message: string; type: "success" | "error"} | null>(null);
  const load = useCallback(async () => {
    setLoading(true); setError("");
    try { if (!Number.isSafeInteger(id) || id <= 0) throw new Error("Factura no encontrada"); setInvoice(await getInvoice(id)); }
    catch (e) { setError(e instanceof ApiError || e instanceof Error ? e.message : "No se pudo consultar la factura"); }
    finally { setLoading(false); }
  }, [id]);
  useEffect(() => { const timer = setTimeout(() => void load(), 0); return () => clearTimeout(timer); }, [load]);
  async function receipt(print: boolean) { if (!invoice) return; try { if (print) await printReceipt(invoice.id); else await saveReceipt(invoice.id, invoice.invoice_number); } catch (e) { setToast({ message: e instanceof ApiError ? e.message : "No se pudo obtener el comprobante", type: "error" }); } }
  const columns: Column<SaleLine>[] = [
    { key: "product", header: "Producto", render: l => l.product_name }, { key: "quantity", header: "Cantidad", render: l => l.quantity },
    { key: "price", header: "Precio unitario", render: l => formatMoney(l.unit_price) }, { key: "discount", header: "Descuento", render: l => formatMoney(l.discount) },
    { key: "tax", header: "Impuesto", render: l => formatMoney(l.tax_amount) }, { key: "total", header: "Total", render: l => formatMoney(l.total) },
  ];
  return <><div className="mb-4"><Link href="/invoices" className="inline-flex items-center gap-2 text-sm text-blue-800 hover:underline"><ArrowLeft className="h-4 w-4" />Volver al historial</Link></div>
    {loading ? <LoadingState /> : error || !invoice ? <ErrorState message={error || "Factura no encontrada"} onRetry={() => void load()} /> : <>
      <PageHeader title={invoice.invoice_number} description={dominicanDate(invoice.issued_at)} action={<div className="flex flex-wrap gap-2"><Button variant="secondary" onClick={() => void receipt(false)}><Download className="h-4 w-4" />Descargar PDF</Button><Button variant="secondary" onClick={() => void receipt(true)}><Printer className="h-4 w-4" />Imprimir</Button>{user?.role === "admin" && invoice.status === "issued" && <Button variant="danger" onClick={() => setCancel(true)}><XCircle className="h-4 w-4" />Anular</Button>}</div>} />
      <section className="mb-5 rounded border border-slate-200 bg-white p-4"><dl className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-3">
        <div><dt className="text-slate-500">Estado</dt><dd className="mt-1"><InvoiceBadge status={invoice.status} /></dd></div>
        {([["Cliente", invoice.customer_name], ["Documento", invoice.customer_document], ["Teléfono", invoice.customer_phone], ["Correo", invoice.customer_email], ["Dirección", invoice.customer_address], ["Cajero", invoice.cashier_name], ["Método de pago", paymentLabel[invoice.payment_method]], ["Monto recibido", invoice.payment_received == null ? null : formatMoney(invoice.payment_received)], ["Devuelta", invoice.change_due == null ? null : formatMoney(invoice.change_due)]] as [string, string | null][]).map(([label, value]) => <div key={label}><dt className="text-slate-500">{label}</dt><dd className="mt-1 break-words">{value || "—"}</dd></div>)}
      </dl></section>
      {invoice.status === "cancelled" && <section className="mb-5 rounded border border-red-200 bg-red-50 p-4 text-sm text-red-900"><h2 className="font-semibold">Información de anulación</h2><p className="mt-2">Fecha: {invoice.cancelled_at ? dominicanDate(invoice.cancelled_at) : "—"}</p><p>Responsable: {invoice.cancelled_by_name || "—"}</p><p className="break-words">Motivo: {invoice.cancellation_reason || "—"}</p></section>}
      <h2 className="mb-3 font-semibold">Productos facturados</h2><DataTable columns={columns} rows={invoice.lines} rowKey={l => l.product_id} />
      <dl className="ml-auto mt-4 max-w-sm space-y-2 rounded border border-slate-200 bg-white p-4 text-sm">{([["Subtotal", invoice.subtotal], ["Descuentos", invoice.discount], ["Impuestos", invoice.tax_amount], ["Total", invoice.total]] as [string, number][]).map(([label, value]) => <div key={label} className={`flex justify-between gap-4 ${label === "Total" ? "border-t border-slate-200 pt-2 font-semibold" : ""}`}><dt>{label}</dt><dd>{formatMoney(value)}</dd></div>)}</dl>
      <CancelInvoiceDialog invoice={cancel ? invoice : null} onClose={() => setCancel(false)} onCancelled={result => { setInvoice(result); setCancel(false); setToast({ message: "Factura anulada; inventario reintegrado", type: "success" }); }} />
    </>}{toast && <Toast {...toast} onClose={() => setToast(null)} />}</>;
}

