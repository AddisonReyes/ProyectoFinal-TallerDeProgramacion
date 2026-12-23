"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Plus } from "lucide-react";
import { PrivatePage } from "@/components/private-page";
import { Button, ConfirmationDialog, DataTable, EmptyState, ErrorState, Input, LoadingState, Modal, PageHeader, Pagination, SearchInput, Select, StatusBadge, Textarea, Toast } from "@/components/ui";
import type { Column } from "@/components/ui";
import { ApiError } from "@/services/api";
import { listCategories, saveCategory, setCategoryActive } from "@/services/catalog";
import type { CategoryValues } from "@/services/catalog";
import type { Category, Page } from "@/types/catalog";

function CategoriesContent() {
  const [data, setData] = useState<Page<Category> | null>(null); const [search, setSearch] = useState(""); const [active, setActive] = useState(""); const [page, setPage] = useState(1);
  const [loadError, setLoadError] = useState(""); const [formError, setFormError] = useState(""); const [nameError, setNameError] = useState("");
  const [form, setForm] = useState<CategoryValues>({ name: "", description: "" }); const [editing, setEditing] = useState<Category | null>(null); const [open, setOpen] = useState(false);
  const [confirm, setConfirm] = useState<Category | null>(null); const [busy, setBusy] = useState(false); const [toast, setToast] = useState<{ message: string; type: "success" | "error" } | null>(null);
  const request = useRef(0); const operation = useRef(false);
  const load = useCallback(() => {
    const seq = ++request.current;
    return listCategories({ search, is_active: active, page, page_size: 20 }).then(result => { if (seq === request.current) { setData(result); setLoadError(""); } }).catch((error: unknown) => { if (seq === request.current) setLoadError(error instanceof ApiError ? error.message : "No se pudieron cargar las categorías"); });
  }, [search, active, page]);
  useEffect(() => { const current = request; void load(); return () => { current.current++; }; }, [load]);
  function edit(item?: Category) { setEditing(item ?? null); setForm(item ? { name: item.name, description: item.description ?? "" } : { name: "", description: "" }); setFormError(""); setNameError(""); setOpen(true); }
  async function save(event: FormEvent) {
    event.preventDefault(); setNameError(""); setFormError("");
    if (!form.name.trim()) { setNameError("El nombre es obligatorio"); return; }
    if (operation.current) return; operation.current = true; setBusy(true);
    try { await saveCategory(form, editing?.id); setOpen(false); setToast({ message: editing ? "Categoría actualizada" : "Categoría creada", type: "success" }); await load(); }
    catch (error) { if (error instanceof ApiError && error.status === 409) setNameError(error.message); else setFormError(error instanceof ApiError ? error.message : "No se pudo guardar la categoría"); }
    finally { operation.current = false; setBusy(false); }
  }
  async function toggle(item: Category) {
    if (operation.current) return; operation.current = true; setBusy(true);
    try { await setCategoryActive(item.id, !item.is_active); setConfirm(null); setToast({ message: item.is_active ? "Categoría desactivada" : "Categoría reactivada", type: "success" }); await load(); }
    catch (error) { setConfirm(null); setToast({ message: error instanceof ApiError ? error.message : "No se pudo actualizar la categoría", type: "error" }); await load(); }
    finally { operation.current = false; setBusy(false); }
  }
  const columns: Column<Category>[] = [
    { key: "name", header: "Nombre", render: item => <span className="font-medium text-slate-900">{item.name}</span> },
    { key: "description", header: "Descripción", render: item => item.description || "—" },
    { key: "count", header: "Productos", render: item => item.product_count },
    { key: "active", header: "Estado", render: item => <StatusBadge active={item.is_active} /> },
    { key: "actions", header: "Acciones", render: item => <div className="flex whitespace-nowrap"><Button variant="ghost" disabled={busy} onClick={() => edit(item)}>Editar</Button><Button variant="ghost" disabled={busy} onClick={() => item.is_active ? setConfirm(item) : void toggle(item)}>{item.is_active ? "Desactivar" : "Reactivar"}</Button></div> },
  ];
  return <><PageHeader title="Categorías" description="Organice los productos por categoría." action={<Button onClick={() => edit()}><Plus className="h-4 w-4" />Nueva categoría</Button>} />
    <div className="mb-5 grid gap-3 rounded border border-slate-200 bg-white p-4 sm:grid-cols-2"><SearchInput label="Buscar" placeholder="Nombre de categoría" value={search} onChange={e => { setSearch(e.target.value); setPage(1); }} /><Select label="Estado" value={active} onChange={e => { setActive(e.target.value); setPage(1); }}><option value="">Todos los estados</option><option value="true">Activo</option><option value="false">Inactivo</option></Select></div>
    {loadError ? <ErrorState message={loadError} onRetry={() => void load()} /> : !data ? <LoadingState /> : <><DataTable columns={columns} rows={data.items} rowKey={item => item.id} empty={<EmptyState title="No se encontraron categorías" />} /><Pagination page={page} pageSize={data.page_size} total={data.total} onPageChange={setPage} /></>}
    <Modal open={open} title={editing ? "Editar categoría" : "Nueva categoría"} onClose={() => { if (!busy) setOpen(false); }}><form noValidate onSubmit={save} className="space-y-4"><Input label="Nombre" required maxLength={150} error={nameError} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} /><Textarea label="Descripción" rows={3} maxLength={1000} value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} />{formError && <ErrorState message={formError} />}<div className="flex justify-end gap-2"><Button variant="secondary" disabled={busy} onClick={() => setOpen(false)}>Cancelar</Button><Button type="submit" loading={busy}>Guardar</Button></div></form></Modal>
    <ConfirmationDialog open={!!confirm} title="Desactivar categoría" description={`¿Desea desactivar la categoría ${confirm?.name ?? ""}? No debe tener productos activos.`} confirmLabel="Desactivar" danger loading={busy} onClose={() => { if (!busy) setConfirm(null); }} onConfirm={() => { if (confirm) void toggle(confirm); }} />
    {toast && <Toast message={toast.message} type={toast.type} onClose={() => setToast(null)} />}
  </>;
}
export default function CategoriesPage() { return <PrivatePage admin>{() => <CategoriesContent />}</PrivatePage>; }
