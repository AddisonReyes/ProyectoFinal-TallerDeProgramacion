"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ErrorState, LoadingState } from "@/components/ui";
import { ApiError } from "@/services/api";
import { currentUser } from "@/services/auth";

export default function Home() {
  const router = useRouter(); const [error, setError] = useState(false);
  useEffect(() => {
    let active = true;
    currentUser().then(() => { if (active) router.replace("/dashboard"); }).catch((e: unknown) => {
      if (!active) return;
      if (e instanceof ApiError && e.status === 401) router.replace("/login");
      else setError(true);
    });
    return () => { active = false; };
  }, [router]);
  return <main className="mx-auto max-w-2xl p-8">{error ? <ErrorState message="No se pudo verificar la sesión. Compruebe la conexión y vuelva a intentarlo." onRetry={() => window.location.reload()} /> : <LoadingState message="Verificando sesión…" />}</main>;
}
