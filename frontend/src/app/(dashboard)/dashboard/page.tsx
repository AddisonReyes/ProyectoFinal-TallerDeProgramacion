"use client";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { linksForRole } from "@/components/layout/navigation";
import { PageHeader } from "@/components/ui";
import { useSession } from "@/hooks/session-context";

export default function Dashboard() {
  const { user } = useSession();
  const links = user ? linksForRole(user.role).filter(item => item.href !== "/dashboard") : [];
  return <><PageHeader title="Inicio" description={`Bienvenido, ${user?.full_name ?? ""}.`} /><section aria-labelledby="modules-title" className="rounded border border-slate-200 bg-white"><div className="border-b border-slate-200 px-5 py-4"><h2 id="modules-title" className="text-sm font-semibold text-slate-800">Accesos directos</h2><p className="mt-1 text-sm text-slate-500">Seleccione una sección para continuar.</p></div><div className="grid sm:grid-cols-2 xl:grid-cols-3">{links.map(item => { const Icon = item.icon; return <Link key={item.href} href={item.href} className="group flex min-w-0 items-center gap-3 border-b border-slate-100 px-5 py-4 text-sm text-slate-700 hover:bg-slate-50"><span className="flex h-9 w-9 shrink-0 items-center justify-center rounded bg-blue-50 text-[#183a66]"><Icon className="h-[18px] w-[18px]" /></span><span className="font-medium">{item.label}</span><ArrowRight className="ml-auto h-4 w-4 text-slate-400 group-hover:text-blue-800" /></Link>; })}</div></section></>;
}
