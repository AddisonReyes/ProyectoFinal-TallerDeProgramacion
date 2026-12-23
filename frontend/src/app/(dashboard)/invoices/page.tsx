"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Download, Eye, Printer, XCircle } from "lucide-react";
import { CancelInvoiceDialog, dominicanDate, InvoiceBadge } from "@/components/invoices/invoice-ui";
import { Button, DataTable, EmptyState, ErrorState, Input, LoadingState, PageHeader, Pagination, SearchInput, Select, Toast } from "@/components/ui";
import type { Column } from "@/components/ui";
import { useSession } from "@/hooks/session-context";
import { ApiError } from "@/services/api";
import { listInvoices, printReceipt, saveReceipt } from "@/services/invoices";
import { formatMoney } from "@/types/catalog";
import { paymentLabel } from "@/types/invoice";
import type { InvoicePage, InvoiceSummary } from "@/types/invoice";

export default function InvoicesPage() {
  const { user } = useSession();
  const [data, setData] = useState<InvoicePage | null>(null);
  const [search, setSearch] = useState(""); const [dateFrom, setDateFrom] = useState(""); const [dateTo, setDateTo] = useState("");
  const [status, setStatus] = useState(""); const [payment, setPayment] = useState(""); const [cashier, setCashier] = useState("");
  const [sort, setSort] = useState("issued_at"); const [order, setOrder] = useState("desc"); const [page, setPage] = useState(1);
  const [error, setError] = useState(""); const [loading, setLoading] = useState(true); const [selected, setSelected] = useState<InvoiceSummary | null>(null);
  const [toast, setToast] = useState<{message: string; type: "success" | "error"} | null>(null); const latest = useRef(0);
  const load = useCallback(async () => {
    const seq = ++latest.current; setLoading(true); setError("");
    if (dateFrom && dateTo && dateFrom > dateTo) { setError("La fecha inicial no puede ser posterior a la final."); setLoading(false); return; }
    try { const result = await listInvoices({ search, date_from: dateFrom, date_to: dateTo, status, payment_method: payment, user_id: user?.role === "admin" ? cashier : "", page, page_size: 20, sort, order }); if (seq === latest.current) setData(result); }
    catch (e) { if (seq === latest.current) setError(e instanceof ApiError ? e.message : "No se pudo cargar el historial"); }
    finally { if (seq === latest.current) setLoading(false); }
  }, [search, dateFrom, dateTo, status, payment, cashier, page, sort, order, user]);
  useEffect(() => { const request = latest; const timer = setTimeout(() => void load(), 250); return () => { clearTimeout(timer); request.current++; }; }, [load]);
  async function receipt(invoice: InvoiceSummary, print: boolean) { try { if (print) await printReceipt(invoice.id); else await saveReceipt(invoice.id, invoice.invoice_number); } catch (e) { setToast({ message: e instanceof ApiError ? e.message : "No se pudo obtener el comprobante", type: "error" }); } }
  function clear() { setSearch(""); setDateFrom(""); setDateTo(""); setStatus(""); setPayment(""); setCashier(""); setSort("issued_at"); setOrder("desc"); setPage(1); }
  const columns: Column<InvoiceSummary>[] = [
    { key: "number", header: "Factura", render: i => <Link className="font-medium text-blue-800 underline" href={`/invoices/${i.id}`}>{i.invoice_number}</Link> },
    { key: "date", header: "Fecha", render: i => dominicanDate(i.issued_at) }, { key: "customer", header: "Cliente", render: i => i.customer_name },
    { key: "cashier", header: "Cajero", render: i => i.cashier_name }, { key: "payment", header: "Pago", render: i => paymentLabel[i.payment_method] },
    { key: "total", header: "Total", render: i => formatMoney(i.total) }, { key: "status", header: "Estado", render: i => <InvoiceBadge status={i.status} /> },
    { key: "actions", header: "Acciones", render: i => <div className="flex whitespace-nowrap"><Link href={`/invoices/${i.id}`} aria-label={`Ver ${i.invoice_number}`} title="Ver detalle" className="rounded p-2 text-slate-600 hover:bg-slate-100"><Eye className="h-4 w-4" /></Link><Button variant="ghost" title="Descargar PDF" aria-label={`Descargar ${i.invoice_number}`} onClick={() => void receipt(i, false)}><Download className="h-4 w-4" /></Button><Button variant="ghost" title="Imprimir" aria-label={`Imprimir ${i.invoice_number}`} onClick={() => void receipt(i, true)}><Printer className="h-4 w-4" /></Button>{user?.role === "admin" && i.status === "issued" && <Button variant="ghost" title="Anular" aria-label={`Anular ${i.invoice_number}`} onClick={() => setSelected(i)}><XCircle className="h-4 w-4 text-red-700" /></Button>}</div> },
  ];
  return <><PageHeader title="Facturas" description="Consulte el historial de facturas." /><div className="mb-5 grid gap-3 rounded border border-slate-200 bg-white p-4 sm:grid-cols-2 xl:grid-cols-4">
    <SearchInput placeholder="Número, cliente o documento" value={search} onChange={e => { setSearch(e.target.value); setPage(1); }} />
    <Input label="Desde" type="date" value={dateFrom} onChange={e => { setDateFrom(e.target.value); setPage(1); }} /><Input label="Hasta" type="date" value={dateTo} onChange={e => { setDateTo(e.target.value); setPage(1); }} />
    <Select label="Estado" value={status} onChange={e => { setStatus(e.target.value); setPage(1); }}><option value="">Todos</option><option value="issued">Emitida</option><option value="cancelled">Anulada</option></Select>
    <Select label="Método de pago" value={payment} onChange={e => { setPayment(e.target.value); setPage(1); }}><option value="">Todos</option><option value="cash">Efectivo</option><option value="card">Tarjeta</option><option value="transfer">Transferencia</option></Select>
    {user?.role === "admin" && <Input label="ID del cajero" type="number" min="1" value={cashier} onChange={e => { setCashier(e.target.value); setPage(1); }} />}
    <Select label="Ordenar por" value={sort} onChange={e => { setSort(e.target.value); setPage(1); }}><option value="issued_at">Fecha</option><option value="total">Total</option></Select><Select label="Orden" value={order} onChange={e => { setOrder(e.target.value); setPage(1); }}><option value="desc">Descendente</option><option value="asc">Ascendente</option></Select><div className="flex items-end"><Button variant="secondary" onClick={clear}>Limpiar filtros</Button></div></div>
    {error ? <ErrorState message={error} onRetry={() => void load()} /> : loading || !data ? <LoadingState /> : <><DataTable columns={columns} rows={data.items} rowKey={i => i.id} empty={<EmptyState title="No se encontraron facturas" description="Pruebe con otros filtros." />} /><Pagination page={data.page} pageSize={data.page_size} total={data.total} onPageChange={setPage} /></>}
    <CancelInvoiceDialog invoice={selected} onClose={() => setSelected(null)} onCancelled={() => { setSelected(null); setToast({ message: "Factura anulada; inventario reintegrado", type: "success" }); void load(); }} />{toast && <Toast {...toast} onClose={() => setToast(null)} />}</>;
}
