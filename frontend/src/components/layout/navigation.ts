import { BarChart3, Boxes, FileText, Grid2X2, Home, Package, ShoppingCart, Users, UserRoundCog } from "lucide-react";
import type { Role } from "@/types/user";

export const navigation = [
  { label: "Inicio", href: "/dashboard", icon: Home },
  { label: "Punto de venta", href: "/pos", icon: ShoppingCart },
  { label: "Clientes", href: "/customers", icon: Users },
  { label: "Productos", href: "/products", icon: Package },
  { label: "Categorías", href: "/categories", icon: Boxes, admin: true },
  { label: "Facturas", href: "/invoices", icon: FileText },
  { label: "Reportes", href: "/reports", icon: BarChart3, admin: true },
  { label: "Usuarios", href: "/users", icon: UserRoundCog, admin: true },
] as const;

export function linksForRole(role: Role) { return navigation.filter(item => !("admin" in item) || role === "admin"); }
export { Grid2X2 };
