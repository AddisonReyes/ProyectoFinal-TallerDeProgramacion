"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { dominicanDate, InvoiceBadge } from "@/components/invoices/invoice-ui";
import { linksForRole } from "@/components/layout/navigation";
import { initialPeriod, PeriodFilter } from "@/components/reports/period-filter";
import { DataTable, EmptyState, ErrorState, LoadingState, PageHeader } from "@/components/ui";
import type { Column } from "@/components/ui";
import { useSession } from "@/hooks/session-context";
import { ApiError } from "@/services/api";
import { listInvoices } from "@/services/invoices";
import { getDashboard } from "@/services/reports";
import type { DashboardData } from "@/services/reports";
import { formatMoney } from "@/types/catalog";
import { paymentLabel } from "@/types/invoice";
import type { InvoiceSummary } from "@/types/invoice";

export default function Dashboard() {
  const { user } = useSession(); const [period, setPeriod] = useState(initialPeriod);
  const [data, setData] = useState<DashboardData | null>(null); const [recent, setRecent] = useState<InvoiceSummary[]>([]);
  const [loading, setLoading] = useState(true); const [error, setError] = useState(""); const latest = useRef(0);
  const load = useCallback(async () => {
    const seq = ++latest.current; setLoading(true); setError("");
    if (period.from && period.to && period.from > period.to) { setError("La fecha inicial no puede ser posterior a la final."); setLoading(false); return; }
    try {
      const [dashboard, invoices] = await Promise.all([getDashboard(period), listInvoices({ date_from: period.from, date_to: period.to, page: 1, page_size: 5, sort: "issued_at", order: "desc" })]);
      if (seq === latest.current) { setData(dashboard); setRecent(invoices.items); }
    } catch (e) { if (seq === latest.current) setError(e instanceof ApiError ? e.message : "No se pudo cargar el dashboard"); }
    finally { if (seq === latest.current) setLoading(false); }
  }, [period]);
  useEffect(() => { const request = latest; const timer = setTimeout(() => void load(), 0); return () => { clearTimeout(timer); request.current++; }; }, [load]);
  const columns: Column<InvoiceSummary>[] = [
    { key: "number", header: "Factura", render: i => <Link className="text-blue-800 underline" href={`/invoices/${i.id}`}>{i.invoice_number}</Link> },
    { key: "date", header: "Fecha", render: i => dominicanDate(i.issued_at) }, { key: "customer", header: "Cliente", render: i => i.customer_name },
    { key: "total", header: "Total", className: "text-right", render: i => formatMoney(i.total) }, { key: "status", header: "Estado", render: i => <InvoiceBadge status={i.status} /> },
  ];
  return <><PageHeader title="Dashboard" description={user?.role === "cashier" ? "Sus ventas en el período seleccionado." : "Ventas del período seleccionado."} />
    {user?.role === "cashier" && <nav aria-label="Accesos directos" className="mb-5 flex flex-wrap gap-3">{linksForRole(user.role).filter(link => ["/pos", "/customers", "/products", "/invoices"].includes(link.href)).map(link => <Link key={link.href} href={link.href} className="rounded border border-slate-200 bg-white px-3 py-2 text-sm text-blue-800 hover:bg-slate-50">{link.label}</Link>)}</nav>}
    <PeriodFilter value={period} onChange={setPeriod} />
    <div className="mt-5">{error ? <ErrorState message={error} onRetry={() => void load()} /> : loading || !data ? <LoadingState /> : <>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{([["Ventas totales", formatMoney(data.summary.total)], ["Facturas vigentes", data.summary.invoice_count], ["Ticket promedio", formatMoney(data.summary.average_ticket)], ["Facturas anuladas", data.summary.cancelled_count]] as [string, string | number][]).map(([label, value]) => <div key={label} className="rounded border border-slate-200 bg-white p-4"><p className="text-sm text-slate-500">{label}</p><p className="mt-2 text-xl font-semibold text-slate-900">{value}</p></div>)}</div>
      <h2 className="mb-3 mt-6 text-sm font-semibold text-slate-700">Estado actual de registros e inventario</h2>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{([["Clientes activos", data.summary.active_customers], ["Productos activos", data.summary.active_products], ["Stock bajo", data.summary.low_stock], ["Agotados", data.summary.out_of_stock]] as [string, number][]).map(([label, value]) => <div key={label} className="rounded border border-slate-200 bg-white p-4"><p className="text-sm text-slate-500">{label}</p><p className="mt-2 text-lg font-semibold">{value}</p></div>)}</div>
      <div className="mt-5 grid gap-4 xl:grid-cols-2">
        <section className="min-w-0 rounded border border-slate-200 bg-white p-4"><h2 className="mb-3 text-sm font-semibold">Evolución de ventas</h2>{data.sales.length ? <div className="h-72"><ResponsiveContainer width="100%" height="100%"><LineChart data={data.sales} margin={{ left: 15, right: 15 }}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="period" tick={{ fontSize: 11 }} /><YAxis tickFormatter={value => String(Number(value) / 100)} tick={{ fontSize: 11 }} /><Tooltip formatter={value => formatMoney(Number(value))} /><Line type="monotone" dataKey="total" name="Ventas" stroke="#183a66" strokeWidth={2} dot={false} isAnimationActive={false} /></LineChart></ResponsiveContainer></div> : <EmptyState title="Sin ventas en este período" />}</section>
        <section className="min-w-0 rounded border border-slate-200 bg-white p-4"><h2 className="mb-3 text-sm font-semibold">Productos más vendidos</h2>{data.products.length ? <div className="h-72"><ResponsiveContainer width="100%" height="100%"><BarChart data={data.products} layout="vertical" margin={{ left: 15, right: 15 }}><CartesianGrid strokeDasharray="3 3" /><XAxis type="number" /><YAxis type="category" dataKey="product" width={120} tick={{ fontSize: 11 }} /><Tooltip /><Bar dataKey="quantity" name="Cantidad" fill="#315d8c" isAnimationActive={false} /></BarChart></ResponsiveContainer></div> : <EmptyState title="Sin productos vendidos en este período" />}</section>
        <section className="min-w-0 rounded border border-slate-200 bg-white p-4"><h2 className="mb-3 text-sm font-semibold">Ventas por método de pago</h2>{data.payments.length ? <div className="h-64"><ResponsiveContainer width="100%" height="100%"><BarChart data={data.payments.map(row => ({ ...row, method: paymentLabel[row.method as keyof typeof paymentLabel] }))}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="method" tick={{ fontSize: 11 }} /><YAxis tickFormatter={value => String(Number(value) / 100)} tick={{ fontSize: 11 }} /><Tooltip formatter={value => formatMoney(Number(value))} /><Bar dataKey="total" name="Total" fill="#315d8c" isAnimationActive={false} /></BarChart></ResponsiveContainer></div> : <EmptyState title="Sin pagos en este período" />}</section>
      </div>
      <h2 className="mb-3 mt-6 text-sm font-semibold">Últimas facturas del período</h2><DataTable columns={columns} rows={recent} rowKey={i => i.id} empty={<EmptyState title="Sin facturas en este período" />} />
    </>}</div>
  </>;
}
