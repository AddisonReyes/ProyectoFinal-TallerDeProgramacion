export type Role = "admin" | "cashier";
export interface User { id: number; username: string; full_name: string; role: Role; is_active: boolean; created_at: string }
export interface UserPage { items: User[]; total: number; page: number; page_size: number }
