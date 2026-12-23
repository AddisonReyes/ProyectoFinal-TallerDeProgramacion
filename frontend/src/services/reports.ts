import { apiBlob, apiRequest } from "@/services/api";
import type { Period } from "@/components/reports/period-filter";

export type Summary = { invoice_count: number; total: number; average_ticket: number; cancelled_count: number; active_customers: number; active_products: number; low_stock: number; out_of_stock: number };
export type Row = Record<string, string | number | boolean>;
export type DashboardData = { summary: Summary; sales: Row[]; products: Row[]; payments: Row[] };
export type ReportKind = "sales" | "top-products" | "customers" | "payment-methods" | "inventory";
function params(period: Period, group?: string) {
  const query = new URLSearchParams();
  if (period.from) query.set("date_from", period.from);
  if (period.to) query.set("date_to", period.to);
  if (group) query.set("group", group);
  return query;
}
export function getDashboard(period: Period) { return apiRequest<DashboardData>(`/api/dashboard?${params(period)}`); }
export function getReport(kind: ReportKind, period: Period, group: string) { return apiRequest<Row[]>(`/api/reports/${kind}?${params(period, group)}`); }
export async function exportReport(kind: ReportKind, period: Period, group: string, format: "csv" | "pdf") {
  const query = params(period, group); query.set("kind", kind); query.set("format", format);
  const blob = await apiBlob(`/api/reports/export?${query}`);
  const url = URL.createObjectURL(blob); const link = document.createElement("a");
  link.href = url; link.download = `reporte-${kind}.${format}`; link.click(); setTimeout(() => URL.revokeObjectURL(url), 60000);
}
