import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = { title: "Punto de venta", description: "Entorno inicial del punto de venta" };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="es"><body>{children}</body></html>;
}
