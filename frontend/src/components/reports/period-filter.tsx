"use client";
import { useState } from "react";
import { Input, Select } from "@/components/ui";

export type Period = { from: string; to: string };
function iso(d: Date) { return d.toISOString().slice(0, 10); }
function shift(day: string, days: number) { const date = new Date(day + "T12:00:00Z"); date.setUTCDate(date.getUTCDate() + days); return iso(date); }
function today() { return new Intl.DateTimeFormat("en-CA", { timeZone: "America/Santo_Domingo", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date()); }
export function initialPeriod(): Period { const end = today(); return { from: shift(end, -29), to: end }; }
function preset(value: string): Period {
  const end = today();
  if (value === "today") return { from: end, to: end };
  if (value === "yesterday") { const day = shift(end, -1); return { from: day, to: day }; }
  if (value === "7") return { from: shift(end, -6), to: end };
  if (value === "30") return { from: shift(end, -29), to: end };
  const first = end.slice(0, 7) + "-01";
  if (value === "month") return { from: first, to: end };
  const previousEnd = shift(first, -1);
  return { from: previousEnd.slice(0, 7) + "-01", to: previousEnd };
}
export function PeriodFilter({ value, onChange }: { value: Period; onChange: (period: Period) => void }) {
  const [choice, setChoice] = useState("30");
  return <div className="grid gap-3 rounded border border-slate-200 bg-white p-4 sm:grid-cols-3">
    <Select label="Período" value={choice} onChange={e => { const next = e.target.value; setChoice(next); if (next !== "custom") onChange(preset(next)); }}>
      <option value="today">Hoy</option><option value="yesterday">Ayer</option><option value="7">Últimos 7 días</option><option value="30">Últimos 30 días</option><option value="month">Este mes</option><option value="previous">Mes anterior</option><option value="custom">Rango personalizado</option>
    </Select>
    <Input label="Desde" type="date" value={value.from} onChange={e => { setChoice("custom"); onChange({ ...value, from: e.target.value }); }} />
    <Input label="Hasta" type="date" value={value.to} onChange={e => { setChoice("custom"); onChange({ ...value, to: e.target.value }); }} />
  </div>;
}
