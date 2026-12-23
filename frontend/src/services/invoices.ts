import { apiBlob, apiRequest } from "@/services/api";
import type { Invoice, Preview, SaleItem, SaleRequest } from "@/types/invoice";

export function previewSale(customer_id: number, items: SaleItem[]) { return apiRequest<Preview>("/api/invoices/preview", { method: "POST", body: JSON.stringify({ customer_id, items }) }); }
export function emitSale(body: SaleRequest, key: string) { return apiRequest<Invoice>("/api/invoices", { method: "POST", headers: { "Idempotency-Key": key }, body: JSON.stringify(body) }); }
export function downloadReceipt(id: number) { return apiBlob(`/api/invoices/${id}/pdf`); }
