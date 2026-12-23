"use client";

import { useCallback, useEffect, useState } from "react";
import { apiGet } from "@/services/api";
import type { Health } from "@/types/health";

export function HealthStatus() {
  const [status, setStatus] = useState("Comprobando conexión…");
  const check = useCallback(async () => {
    setStatus("Comprobando conexión…");
    try {
      const result = await apiGet<Health>("/api/health");
      setStatus(result.status === "ok" && result.database === "ok" ? "Backend y base de datos conectados" : "Respuesta inesperada del backend");
    } catch {
      setStatus("No se pudo conectar con el backend o la base de datos");
    }
  }, []);
  useEffect(() => { void check(); }, [check]);
  return <section className="mt-6 rounded-lg border border-slate-200 bg-white p-6 shadow-sm"><p aria-live="polite">{status}</p><button className="mt-4 rounded bg-slate-900 px-4 py-2 text-white hover:bg-slate-700" onClick={check}>Comprobar de nuevo</button></section>;
}
