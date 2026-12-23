import { HealthStatus } from "@/components/health-status";

export default function Home() {
  return <main className="mx-auto max-w-2xl px-6 py-20"><h1 className="text-3xl font-bold">Punto de venta</h1><p className="mt-3 text-slate-600">Estado del entorno de desarrollo</p><HealthStatus /></main>;
}
