export interface SaleItem { product_id: number; quantity: string; discount: number }
export interface SaleLine extends SaleItem { product_name: string; unit_price: number; tax_rate: string; tax_amount: number; total: number }
export interface Preview { customer_id: number; customer_name: string; lines: SaleLine[]; subtotal: number; discount: number; tax_amount: number; total: number; quote: string }
export type PaymentMethod = "cash" | "card" | "transfer";
export interface SaleRequest { customer_id: number; items: SaleItem[]; quote: string; payment_method: PaymentMethod; payment_received: number | null }
export interface Invoice extends Omit<Preview, "quote"> { id: number; invoice_number: string; issued_at: string; user_id: number; cashier_name: string; customer_document: string | null; customer_phone: string | null; customer_email: string | null; customer_address: string | null; establishment_name: string; payment_method: PaymentMethod; payment_received: number | null; change_due: number | null; status: string }
