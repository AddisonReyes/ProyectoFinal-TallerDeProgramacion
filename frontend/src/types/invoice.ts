export interface SaleItem { product_id: number; quantity: string; discount: number }
export interface SaleLine extends SaleItem { product_name: string; unit_price: number; tax_rate: string; tax_amount: number; total: number }
export interface Preview { customer_id: number; customer_name: string; lines: SaleLine[]; subtotal: number; discount: number; tax_amount: number; total: number; quote: string }
export type PaymentMethod = "cash" | "card" | "transfer";
export type InvoiceStatus = "issued" | "cancelled";
export interface SaleRequest { customer_id: number; items: SaleItem[]; quote: string; payment_method: PaymentMethod; payment_received: number | null }
export interface Invoice extends Omit<Preview, "quote"> { id: number; invoice_number: string; issued_at: string; user_id: number; cashier_name: string; customer_document: string | null; customer_phone: string | null; customer_email: string | null; customer_address: string | null; establishment_name: string; payment_method: PaymentMethod; payment_received: number | null; change_due: number | null; status: InvoiceStatus; cancelled_at: string | null; cancellation_reason: string | null; cancelled_by_user_id: number | null; cancelled_by_name: string | null }
export interface InvoiceSummary { id: number; invoice_number: string; issued_at: string; customer_name: string; customer_document: string | null; user_id: number; cashier_name: string; total: number; payment_method: PaymentMethod; status: InvoiceStatus }
export interface InvoicePage { items: InvoiceSummary[]; total: number; page: number; page_size: number }
export const paymentLabel: Record<PaymentMethod, string> = { cash: "Efectivo", card: "Tarjeta", transfer: "Transferencia" };
