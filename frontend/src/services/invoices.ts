import { apiBlob, apiRequest } from "@/services/api";
import type { Invoice, InvoicePage, Preview, SaleItem, SaleRequest } from "@/types/invoice";

export function previewSale(customer_id: number, items: SaleItem[]) { return apiRequest<Preview>("/api/invoices/preview", { method: "POST", body: JSON.stringify({ customer_id, items }) }); }
export function emitSale(body: SaleRequest, key: string) { return apiRequest<Invoice>("/api/invoices", { method: "POST", headers: { "Idempotency-Key": key }, body: JSON.stringify(body) }); }
export function downloadReceipt(id: number) { return apiBlob(`/api/invoices/${id}/pdf`); }
export function getInvoice(id: number) { return apiRequest<Invoice>(`/api/invoices/${id}`); }
export function cancelInvoice(id: number, reason: string) { return apiRequest<Invoice>(`/api/invoices/${id}/cancel`, { method: "POST", body: JSON.stringify({ reason }) }); }
export function listInvoices(values: Record<string, string | number | undefined>) {
  const params = new URLSearchParams();
  Object.entries(values).forEach(([key, value]) => { if (value !== undefined && value !== "") params.set(key, String(value)); });
  return apiRequest<InvoicePage>(`/api/invoices?${params}`);
}

export async function saveReceipt(id: number, invoiceNumber: string) {
  const blob = await downloadReceipt(id);
  const url = URL.createObjectURL(blob); const link = document.createElement("a");
  link.href = url; link.download = `${invoiceNumber}.pdf`; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

export async function printReceipt(id: number) {
  const blob = await downloadReceipt(id);
  const url = URL.createObjectURL(blob); const frame = document.createElement("iframe");
  frame.title = "Comprobante para imprimir";
  frame.style.cssText = "position:fixed;width:1px;height:1px;left:-10000px;top:0;border:0";
  frame.onload = () => { frame.contentWindow?.focus(); frame.contentWindow?.print(); };
  frame.src = url; document.body.appendChild(frame);
  setTimeout(() => { frame.remove(); URL.revokeObjectURL(url); }, 120000);
}
