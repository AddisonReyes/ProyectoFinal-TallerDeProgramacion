"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { Download } from "lucide-react";
import { PrivatePage } from "@/components/private-page";
import { initialPeriod, PeriodFilter } from "@/components/reports/period-filter";
import { Button, DataTable, EmptyState, ErrorState, LoadingState, PageHeader, Select, Toast } from "@/components/ui";
import type { Column } from "@/components/ui";
import { ApiError } from "@/services/api";
import { exportReport, getReport } from "@/services/reports";
import type { ReportKind, Row } from "@/services/reports";
import { formatMoney } from "@/types/catalog";
import { paymentLabel } from "@/types/invoice";

type Field = { key: string; label: string; type?: "money" | "percent" | "method" | "state" | "number" };
const tabs: { id: ReportKind; label: string; fields: Field[] }[] = [
  { id: "sales", label: "Ventas", fields: [{ key: "period", label: "Período" }, { key: "invoice_count", label: "Facturas", type: "number" }, { key: "subtotal", label: "Subtotal", type: "money" }, { key: "discount", label: "Descuentos", type: "money" }, { key: "tax_amount", label: "Impuestos", type: "money" }, { key: "total", label: "Total", type: "money" }] },
  { id: "top-products", label: "Productos más vendidos", fields: [{ key: "code", label: "Código" }, { key: "product", label: "Producto" }, { key: "quantity", label: "Cantidad", type: "number" }, { key: "net_revenue", label: "Neto antes de impuestos", type: "money" }, { key: "percentage", label: "Participación", type: "percent" }] },
  { id: "customers", label: "Clientes", fields: [{ key: "customer", label: "Cliente" }, { key: "invoice_count", label: "Facturas", type: "number" }, { key: "total", label: "Total", type: "money" }, { key: "average_ticket", label: "Ticket promedio", type: "money" }] },
  { id: "payment-methods", label: "Métodos de pago", fields: [{ key: "method", label: "Método", type: "method" }, { key: "invoice_count", label: "Transacciones", type: "number" }, { key: "total", label: "Total", type: "money" }, { key: "percentage", label: "Participación", type: "percent" }] },
  { id: "inventory", label: "Inventario", fields: [{ key: "code", label: "Código" }, { key: "product", label: "Producto" }, { key: "category", label: "Categoría" }, { key: "stock", label: "Existencias", type: "number" }, { key: "minimum_stock", label: "Mínimo", type: "number" }, { key: "purchase_price", label: "Compra", type: "money" }, { key: "sale_price", label: "Venta", type: "money" }, { key: "inventory_value", label: "Valor al costo", type: "money" }, { key: "availability", label: "Disponibilidad" }, { key: "active", label: "Estado", type: "state" }] },
];
function render(value: Row[string], type?: Field["type"]) {
  if (type === "money") return formatMoney(Number(value));
  if (type === "percent") return `${Number(value).toFixed(2)} %`;
  if (type === "method") return paymentLabel[value as keyof typeof paymentLabel] || String(value);
  if (type === "state") return value ? "Activo" : "Inactivo";
  return String(value);
}
function ReportsContent() {
  const [period, setPeriod] = useState(initialPeriod); const [kind, setKind] = useState<ReportKind>("sales"); const [group, setGroup] = useState("day");
  const [rows, setRows] = useState<Row[]>([]); const [loading, setLoading] = useState(true); const [error, setError] = useState("");
  const [toast, setToast] = useState<{message: string; type: "error" | "success"} | null>(null); const latest = useRef(0);
  const load = useCallback(async () => {
    const seq = ++latest.current; setLoading(true); setError("");
    if (kind !== "inventory" && period.from && period.to && period.from > period.to) { setError("La fecha inicial no puede ser posterior a la final."); setLoading(false); return; }
    try { const result = await getReport(kind, period, group); if (seq === latest.current) setRows(result); }
    catch (e) { if (seq === latest.current) setError(e instanceof ApiError ? e.message : "No se pudo cargar el reporte"); }
    finally { if (seq === latest.current) setLoading(false); }
  }, [kind, period, group]);
  useEffect(() => { const request = latest; const timer = setTimeout(() => void load(), 0); return () => { clearTimeout(timer); request.current++; }; }, [load]);
  async function download(format: "csv" | "pdf") { try { await exportReport(kind, period, group, format); } catch (e) { setToast({ message: e instanceof ApiError ? e.message : "No se pudo exportar el reporte", type: "error" }); } }
  const selected = tabs.find(tab => tab.id === kind)!;
  const columns: Column<Row>[] = selected.fields.map(field => ({ key: field.key, header: field.label, className: ["money", "percent", "number"].includes(field.type || "") ? "text-right" : "", render: row => render(row[field.key], field.type) }));
  return <><PageHeader title="Reportes" description="Informes de ventas e inventario." />
    <div className="mb-5 flex flex-wrap gap-1 border-b border-slate-200" role="tablist">{tabs.map(tab => <button key={tab.id} type="button" role="tab" aria-selected={kind === tab.id} onClick={() => setKind(tab.id)} className={`border-b-2 px-3 py-2 text-sm ${kind === tab.id ? "border-blue-800 font-semibold text-blue-900" : "border-transparent text-slate-600 hover:text-blue-800"}`}>{tab.label}</button>)}</div>
    {kind !== "inventory" ? <PeriodFilter value={period} onChange={setPeriod} /> : <p className="rounded border border-slate-200 bg-white p-4 text-sm text-slate-600">Existencias y precios al estado actual, incluidos productos inactivos.</p>}
    <div className="my-4 flex flex-wrap items-end justify-between gap-3">{kind === "sales" && <Select label="Agrupar por" value={group} onChange={e => setGroup(e.target.value)}><option value="day">Día</option><option value="week">Semana (lunes)</option><option value="month">Mes</option></Select>}<div className="ml-auto flex gap-2"><Button variant="secondary" disabled={loading || !!error} onClick={() => void download("csv")}><Download className="h-4 w-4" />CSV</Button><Button variant="secondary" disabled={loading || !!error} onClick={() => void download("pdf")}><Download className="h-4 w-4" />PDF</Button></div></div>
    {error ? <ErrorState message={error} onRetry={() => void load()} /> : loading ? <LoadingState /> : <DataTable columns={columns} rows={rows} rowKey={row => String(row.code ?? row.period ?? row.customer ?? row.method)} empty={<EmptyState title="No hay datos para mostrar" />} />}
    {toast && <Toast {...toast} onClose={() => setToast(null)} />}
  </>;
}
export default function ReportsPage() { return <PrivatePage admin>{() => <ReportsContent />}</PrivatePage>; }
