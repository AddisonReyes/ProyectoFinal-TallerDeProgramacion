import { apiRequest } from "@/services/api";
import type { Customer, CustomerFormValues, CustomerPage } from "@/types/customer";

export type CustomerQuery = { search: string; isActive: string; page: number; sort: string; order: string; isFinalConsumer?: boolean };
export function listCustomers(query: CustomerQuery) {
  const params = new URLSearchParams({ search: query.search, page: String(query.page), page_size: "20", sort: query.sort, order: query.order });
  if (query.isActive) params.set("is_active", query.isActive);
  if (query.isFinalConsumer !== undefined) params.set("is_final_consumer", String(query.isFinalConsumer));
  return apiRequest<CustomerPage>(`/api/customers?${params}`);
}
export function getCustomer(id: number) { return apiRequest<Customer>(`/api/customers/${id}`); }
export function createCustomer(values: CustomerFormValues) { return apiRequest<Customer>("/api/customers", { method: "POST", body: JSON.stringify(values) }); }
export function updateCustomer(id: number, values: CustomerFormValues) { return apiRequest<Customer>(`/api/customers/${id}`, { method: "PATCH", body: JSON.stringify(values) }); }
export function deactivateCustomer(id: number) { return apiRequest<Customer>(`/api/customers/${id}`, { method: "DELETE" }); }
export function activateCustomer(id: number) { return apiRequest<Customer>(`/api/customers/${id}/activate`, { method: "PATCH" }); }
