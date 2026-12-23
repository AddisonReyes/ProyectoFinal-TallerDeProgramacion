"use client";
import type { ReactNode } from "react";
import { useSession } from "@/hooks/session-context";
import { ErrorState, LoadingState } from "@/components/ui";
import type { User } from "@/types/user";
export function PrivatePage({ admin = false, children }: { admin?: boolean; children: (user: User) => ReactNode }) {
  const { user, loading, error } = useSession();
  if (loading) return <LoadingState message="Verificando sesión…" />;
  if (error || !user) return <main className="mx-auto max-w-5xl p-8"><ErrorState message="No se pudo verificar la sesión." /><a href="/login" className="mt-3 inline-block text-sm underline">Iniciar sesión</a></main>;
  if (admin && user.role !== "admin") return <div><ErrorState message="No tiene permiso para acceder a esta sección." /><a href="/dashboard" className="mt-3 inline-block text-sm underline">Volver al inicio</a></div>;
  return <>{children(user)}</>;
}
