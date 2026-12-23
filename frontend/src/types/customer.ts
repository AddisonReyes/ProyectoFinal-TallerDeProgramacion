export interface Customer {
  id: number;
  name: string;
  document_number: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  is_active: boolean;
  is_final_consumer: boolean;
  created_at: string;
  updated_at: string;
}
export type CustomerFormValues = { name: string; document_number: string; phone: string; email: string; address: string };
export interface CustomerPage { items: Customer[]; total: number; page: number; page_size: number }
