"use client";
import { PrivatePage } from "@/components/private-page";
import { PageHeader } from "@/components/ui";
export function PendingModule({ title, admin = false }: { title: string; admin?: boolean }) {
  return <PrivatePage admin={admin}>{() => <><PageHeader title={title} /><div className="rounded border border-slate-200 bg-white px-5 py-6 text-sm text-slate-500">Este módulo está pendiente de implementación.</div></>}</PrivatePage>;
}
