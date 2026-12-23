"use client";

import { useEffect, useId, useRef } from "react";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";
import { AlertCircle, CheckCircle2, ChevronLeft, ChevronRight, LoaderCircle, Search, X } from "lucide-react";

const fieldStyle = "w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none placeholder:text-slate-400 focus:border-blue-700 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100 disabled:text-slate-500";
type FieldProps = { label?: string; error?: string };
function Field({ label, error, id, children }: FieldProps & { id: string; children: ReactNode }) {
  return <div className="min-w-0">{label && <label htmlFor={id} className="mb-1.5 block text-sm font-medium text-slate-700">{label}</label>}{children}{error && <p role="alert" id={`${id}-error`} className="mt-1 text-xs text-red-700">{error}</p>}</div>;
}
export function Button({ variant = "primary", loading = false, className = "", children, disabled, type = "button", ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" | "danger"; loading?: boolean }) {
  const styles = { primary: "bg-[#183a66] text-white hover:bg-[#102d51]", secondary: "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50", ghost: "text-slate-600 hover:bg-slate-100", danger: "bg-red-700 text-white hover:bg-red-800" };
  return <button type={type} disabled={disabled || loading} className={`inline-flex min-h-9 items-center justify-center gap-2 rounded px-3.5 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700 disabled:cursor-not-allowed disabled:opacity-50 ${styles[variant]} ${className}`} {...props}>{loading && <LoaderCircle aria-hidden className="h-4 w-4 animate-spin" />}{children}</button>;
}
export function Input({ label, error, id, className = "", ...props }: InputHTMLAttributes<HTMLInputElement> & FieldProps) {
  const generated = useId(); const inputId = id ?? generated;
  return <Field label={label} error={error} id={inputId}><input id={inputId} aria-invalid={!!error || undefined} aria-describedby={error ? `${inputId}-error` : undefined} className={`${fieldStyle} ${className}`} {...props} /></Field>;
}
export function Select({ label, error, id, className = "", children, ...props }: SelectHTMLAttributes<HTMLSelectElement> & FieldProps) {
  const generated = useId(); const inputId = id ?? generated;
  return <Field label={label} error={error} id={inputId}><select id={inputId} aria-invalid={!!error || undefined} aria-describedby={error ? `${inputId}-error` : undefined} className={`${fieldStyle} ${className}`} {...props}>{children}</select></Field>;
}
export function Textarea({ label, error, id, className = "", ...props }: TextareaHTMLAttributes<HTMLTextAreaElement> & FieldProps) {
  const generated = useId(); const inputId = id ?? generated;
  return <Field label={label} error={error} id={inputId}><textarea id={inputId} aria-invalid={!!error || undefined} aria-describedby={error ? `${inputId}-error` : undefined} className={`${fieldStyle} ${className}`} {...props} /></Field>;
}
export function Checkbox({ label, className = "", ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return <label className={`inline-flex items-center gap-2 text-sm text-slate-700 ${className}`}><input type="checkbox" className="h-4 w-4 accent-blue-800" {...props} />{label}</label>;
}
export function SearchInput({ label = "Buscar", ...props }: InputHTMLAttributes<HTMLInputElement> & { label?: string }) {
  const id = useId(); return <div><label htmlFor={id} className="mb-1.5 block text-sm font-medium text-slate-700">{label}</label><div className="relative"><Search aria-hidden className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" /><input id={id} type="search" className={`${fieldStyle} pl-9`} {...props} /></div></div>;
}
export function Modal({ open, title, onClose, children }: { open: boolean; title: string; onClose: () => void; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null); const titleId = useId();
  useEffect(() => { const element = dialog.current; if (!element) return; if (open && !element.open) element.showModal(); else if (!open && element.open) element.close(); }, [open]);
  return <dialog ref={dialog} aria-labelledby={titleId} onCancel={event => { event.preventDefault(); onClose(); }} className="m-auto w-[calc(100%-2rem)] max-w-lg rounded-md border border-slate-200 bg-white p-0 text-slate-900 shadow-xl backdrop:bg-slate-950/40"><div className="flex items-center justify-between border-b border-slate-200 px-5 py-4"><h2 id={titleId} className="text-base font-semibold">{title}</h2><Button variant="ghost" onClick={onClose} aria-label="Cerrar"><X className="h-4 w-4" /></Button></div><div className="p-5">{children}</div></dialog>;
}
export function ConfirmationDialog({ open, title, description, onClose, onConfirm, loading = false, confirmLabel = "Confirmar", danger = false }: { open: boolean; title: string; description: string; onClose: () => void; onConfirm: () => void; loading?: boolean; confirmLabel?: string; danger?: boolean }) {
  return <Modal open={open} title={title} onClose={onClose}><p className="text-sm leading-6 text-slate-600">{description}</p><div className="mt-6 flex justify-end gap-2"><Button variant="secondary" onClick={onClose} disabled={loading}>Cancelar</Button><Button variant={danger ? "danger" : "primary"} onClick={onConfirm} loading={loading}>{confirmLabel}</Button></div></Modal>;
}
export type Column<T> = { key: string; header: string; render: (row: T) => ReactNode; className?: string };
export function DataTable<T>({ columns, rows, rowKey, empty }: { columns: Column<T>[]; rows: T[]; rowKey: (row: T) => string | number; empty?: ReactNode }) {
  return <div className="overflow-x-auto rounded border border-slate-200 bg-white"><table className="w-full min-w-[720px] text-left text-sm"><thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500"><tr>{columns.map(column => <th scope="col" className={`whitespace-nowrap px-4 py-3 ${column.className ?? ""}`} key={column.key}>{column.header}</th>)}</tr></thead><tbody className="divide-y divide-slate-100">{rows.map(row => <tr key={rowKey(row)} className="text-slate-700 hover:bg-slate-50/70">{columns.map(column => <td key={column.key} className={`px-4 py-3 ${column.className ?? ""}`}>{column.render(row)}</td>)}</tr>)}</tbody></table>{rows.length === 0 && (empty ?? <EmptyState title="No hay resultados" />)}</div>;
}
export function Pagination({ page, pageSize, total, onPageChange }: { page: number; pageSize: number; total: number; onPageChange: (page: number) => void }) {
  return <div className="flex flex-wrap items-center justify-between gap-3 py-4 text-sm text-slate-500"><span>{total} {total === 1 ? "resultado" : "resultados"} · Página {page}</span><div className="flex gap-2"><Button variant="secondary" disabled={page <= 1} onClick={() => onPageChange(page - 1)}><ChevronLeft className="h-4 w-4" />Anterior</Button><Button variant="secondary" disabled={page * pageSize >= total} onClick={() => onPageChange(page + 1)}>Siguiente<ChevronRight className="h-4 w-4" /></Button></div></div>;
}
export function StatusBadge({ active }: { active: boolean }) { return <span className={`inline-flex rounded px-2 py-1 text-xs font-medium ${active ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600"}`}>{active ? "Activo" : "Inactivo"}</span>; }
export function PageHeader({ title, description, action }: { title: string; description?: string; action?: ReactNode }) { return <div className="mb-6 flex flex-wrap items-start justify-between gap-4"><div><h1 className="text-xl font-semibold tracking-tight text-slate-900">{title}</h1>{description && <p className="mt-1 text-sm text-slate-500">{description}</p>}</div>{action}</div>; }
export function EmptyState({ title, description }: { title: string; description?: string }) { return <div className="px-6 py-12 text-center"><p className="text-sm font-medium text-slate-700">{title}</p>{description && <p className="mt-1 text-sm text-slate-500">{description}</p>}</div>; }
export function LoadingState({ message = "Cargando…" }: { message?: string }) { return <div role="status" className="flex items-center justify-center gap-2 px-6 py-12 text-sm text-slate-500"><LoaderCircle aria-hidden className="h-4 w-4 animate-spin" />{message}</div>; }
export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) { return <div role="alert" className="rounded border border-red-200 bg-red-50 p-4 text-sm text-red-800"><p>{message}</p>{onRetry && <button onClick={onRetry} className="mt-2 font-medium underline">Reintentar</button>}</div>; }
export function Toast({ message, type = "success", onClose }: { message: string; type?: "success" | "error"; onClose: () => void }) { const Icon = type === "success" ? CheckCircle2 : AlertCircle; return <div role={type === "error" ? "alert" : "status"} className="fixed bottom-4 right-4 z-50 flex max-w-sm items-center gap-3 rounded border border-slate-200 bg-white px-4 py-3 text-sm text-slate-700 shadow-lg"><Icon className={`h-4 w-4 shrink-0 ${type === "success" ? "text-emerald-700" : "text-red-700"}`} />{message}<button onClick={onClose} aria-label="Cerrar aviso" className="ml-auto text-slate-500"><X className="h-4 w-4" /></button></div>; }
