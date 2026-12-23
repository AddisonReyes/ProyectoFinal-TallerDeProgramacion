import { apiRequest } from "@/services/api";
import type { Category, Movement, Page, Product } from "@/types/catalog";

export type CategoryValues = { name: string; description: string };
export type ProductValues = { category_id: number; code: string; name: string; description: string; purchase_price: number; sale_price: number; minimum_stock: string; tax_rate: string; initial_stock?: string };
function query(path: string, values: Record<string, string | number | boolean | undefined>) {
  const params = new URLSearchParams();
  Object.entries(values).forEach(([key, value]) => { if (value !== undefined && value !== "") params.set(key, String(value)); });
  return `${path}?${params}`;
}
export function listCategories(values: Record<string, string | number | boolean | undefined>) { return apiRequest<Page<Category>>(query("/api/categories", values)); }
export async function allCategories() {
  const items: Category[] = []; let page = 1; let total: number;
  do { const result = await listCategories({ page, page_size: 100 }); items.push(...result.items); total = result.total; if (!result.items.length) break; page++; } while (items.length < total);
  return items;
}
export function saveCategory(values: CategoryValues, id?: number) { return apiRequest<Category>(id ? `/api/categories/${id}` : "/api/categories", { method: id ? "PATCH" : "POST", body: JSON.stringify(values) }); }
export function setCategoryActive(id: number, active: boolean) { return apiRequest<Category>(`/api/categories/${id}${active ? "/activate" : ""}`, { method: active ? "PATCH" : "DELETE" }); }
export function listProducts(values: Record<string, string | number | boolean | undefined>) { return apiRequest<Page<Product>>(query("/api/products", values)); }
export function getProduct(id: number) { return apiRequest<Product>(`/api/products/${id}`); }
export function saveProduct(values: Partial<ProductValues>, id?: number) { return apiRequest<Product>(id ? `/api/products/${id}` : "/api/products", { method: id ? "PATCH" : "POST", body: JSON.stringify(values) }); }
export function setProductActive(id: number, active: boolean) { return apiRequest<Product>(`/api/products/${id}${active ? "/activate" : ""}`, { method: active ? "PATCH" : "DELETE" }); }
export function adjustStock(id: number, body: { movement_type: string; quantity: string; reason: string }) { return apiRequest<Movement>(`/api/products/${id}/stock-adjustments`, { method: "POST", body: JSON.stringify(body) }); }
export function listMovements(id: number, page: number) { return apiRequest<Page<Movement>>(query(`/api/products/${id}/stock-movements`, { page, page_size: 20 })); }
