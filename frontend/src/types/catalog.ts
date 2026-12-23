export interface Category { id: number; name: string; description: string | null; is_active: boolean; product_count: number; created_at: string; updated_at: string }
export type Availability = "out_of_stock" | "low_stock" | "available";
export interface Product { id: number; code: string; name: string; description: string | null; category_id: number; category_name: string; purchase_price?: number; sale_price: number; stock: string; minimum_stock: string; tax_rate: string; availability: Availability; is_active: boolean; created_at: string; updated_at: string }
export interface Movement { id: number; product_id: number; invoice_id: number | null; user_id: number; movement_type: "initial" | "entry" | "exit" | "correction"; quantity: string; previous_stock: string; resulting_stock: string; reason: string; created_at: string }
export interface Page<T> { items: T[]; total: number; page: number; page_size: number }
export const availabilityLabel: Record<Availability, string> = { out_of_stock: "Agotado", low_stock: "Stock bajo", available: "Disponible" };
export const movementLabel: Record<Movement["movement_type"], string> = { initial: "Inventario inicial", entry: "Entrada", exit: "Salida", correction: "Corrección" };
export function formatMoney(cents: number) { return new Intl.NumberFormat("es-DO", { style: "currency", currency: "DOP" }).format(cents / 100); }
export function formatDate(value: string) { return new Date(value + (value.endsWith("Z") ? "" : "Z")).toLocaleString("es-DO"); }
