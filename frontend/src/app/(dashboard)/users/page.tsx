"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Plus } from "lucide-react";
import { PrivatePage } from "@/components/private-page";
import { Button, ConfirmationDialog, DataTable, EmptyState, ErrorState, Input, LoadingState, Modal, PageHeader, Pagination, SearchInput, Select, StatusBadge, Toast } from "@/components/ui";
import type { Column } from "@/components/ui";
import { apiRequest, ApiError } from "@/services/api";
import type { Role, User, UserPage } from "@/types/user";

const blank = { username: "", full_name: "", role: "cashier" as Role, password: "" };
type Confirmation = { kind: "save" } | { kind: "toggle"; user: User };

function UsersContent() {
  const [users, setUsers] = useState<UserPage | null>(null);
  const [search, setSearch] = useState(""); const [role, setRole] = useState(""); const [active, setActive] = useState(""); const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<User | null>(null); const [form, setForm] = useState(blank); const [formOpen, setFormOpen] = useState(false);
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null); const [formError, setFormError] = useState(""); const [loadError, setLoadError] = useState("");
  const [toast, setToast] = useState<{ message: string; type: "success" | "error" } | null>(null); const [busy, setBusy] = useState(false);
  const latestRequest = useRef(0);
  const load = useCallback(() => {
    const sequence = ++latestRequest.current;
    const params = new URLSearchParams({ search, page: String(page), page_size: "20" });
    if (role) params.set("role", role); if (active) params.set("is_active", active);
    return apiRequest<UserPage>(`/api/users?${params}`).then(result => { if (sequence === latestRequest.current) { setUsers(result); setLoadError(""); } })
      .catch((e: unknown) => { if (sequence === latestRequest.current) setLoadError(e instanceof ApiError ? e.message : "No se pudo cargar la lista"); });
  }, [search, role, active, page]);
  useEffect(() => { const request = latestRequest; void load(); return () => { request.current++; }; }, [load]);
  function edit(user: User) { setEditing(user); setForm({ username: user.username, full_name: user.full_name, role: user.role, password: "" }); setFormOpen(true); setFormError(""); }
  function create() { setEditing(null); setForm(blank); setFormOpen(true); setFormError(""); }
  async function save() {
    setBusy(true); setFormError("");
    try {
      const body = { ...form, ...(!form.password && editing ? { password: undefined } : {}) };
      await apiRequest(editing ? `/api/users/${editing.id}` : "/api/users", { method: editing ? "PATCH" : "POST", body: JSON.stringify(body) });
      setToast({ message: editing ? "Usuario actualizado" : "Usuario creado", type: "success" }); setFormOpen(false); setConfirmation(null); await load();
    } catch (e) { setConfirmation(null); setFormError(e instanceof ApiError ? e.message : "No se pudo guardar el usuario"); }
    finally { setBusy(false); }
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    if (editing && (form.role !== editing.role || form.password)) setConfirmation({ kind: "save" });
    else void save();
  }
  async function toggle(user: User) {
    setBusy(true);
    try {
      await apiRequest(`/api/users/${user.id}`, { method: user.is_active ? "DELETE" : "PATCH", ...(user.is_active ? {} : { body: JSON.stringify({ is_active: true }) }) });
      setToast({ message: user.is_active ? "Usuario desactivado" : "Usuario reactivado", type: "success" }); setConfirmation(null); await load();
    } catch (e) { setConfirmation(null); setToast({ message: e instanceof ApiError ? e.message : "No se pudo actualizar el estado", type: "error" }); }
    finally { setBusy(false); }
  }
  const columns: Column<User>[] = [
    { key: "id", header: "ID", render: user => user.id },
    { key: "name", header: "Nombre completo", render: user => <span className="font-medium text-slate-900">{user.full_name}</span> },
    { key: "username", header: "Usuario", render: user => user.username },
    { key: "role", header: "Rol", render: user => user.role === "admin" ? "Administrador" : "Cajero" },
    { key: "state", header: "Estado", render: user => <StatusBadge active={user.is_active} /> },
    { key: "created", header: "Fecha de creación", render: user => new Date(user.created_at + (user.created_at.endsWith("Z") ? "" : "Z")).toLocaleDateString("es-DO") },
    { key: "actions", header: "Acciones", render: user => <div className="flex gap-1 whitespace-nowrap"><Button variant="ghost" disabled={busy} onClick={() => edit(user)}>Editar</Button><Button variant="ghost" disabled={busy} onClick={() => setConfirmation({ kind: "toggle", user })}>{user.is_active ? "Desactivar" : "Reactivar"}</Button></div> },
  ];
  return <><PageHeader title="Usuarios" description="Administre las cuentas y sus permisos." action={<Button onClick={create}><Plus className="h-4 w-4" />Crear usuario</Button>} />
    <div className="mb-5 grid gap-3 rounded border border-slate-200 bg-white p-4 sm:grid-cols-3"><SearchInput label="Buscar" placeholder="Nombre o usuario" value={search} onChange={e => { setSearch(e.target.value); setPage(1); }} /><Select label="Rol" value={role} onChange={e => { setRole(e.target.value); setPage(1); }}><option value="">Todos los roles</option><option value="admin">Administrador</option><option value="cashier">Cajero</option></Select><Select label="Estado" value={active} onChange={e => { setActive(e.target.value); setPage(1); }}><option value="">Todos los estados</option><option value="true">Activo</option><option value="false">Inactivo</option></Select></div>
    {loadError ? <ErrorState message={loadError} onRetry={() => void load()} /> : !users ? <LoadingState /> : <><DataTable columns={columns} rows={users.items} rowKey={user => user.id} empty={<EmptyState title="No se encontraron usuarios" description="Pruebe con otros términos o filtros." />} /><Pagination page={page} pageSize={users.page_size} total={users.total} onPageChange={setPage} /></>}
    <Modal open={formOpen} title={editing ? "Editar usuario" : "Crear usuario"} onClose={() => { if (!busy) setFormOpen(false); }}><form onSubmit={submit} className="space-y-4"><Input label="Nombre completo" maxLength={200} required value={form.full_name} onChange={e => setForm({ ...form, full_name: e.target.value })} /><Input label="Usuario" maxLength={100} required value={form.username} onChange={e => setForm({ ...form, username: e.target.value })} /><Select label="Rol" value={form.role} onChange={e => setForm({ ...form, role: e.target.value as Role })}><option value="cashier">Cajero</option><option value="admin">Administrador</option></Select><Input label={editing ? "Contraseña (opcional)" : "Contraseña"} type="password" minLength={12} maxLength={1024} autoComplete="new-password" required={!editing} value={form.password} onChange={e => setForm({ ...form, password: e.target.value })} /><p className="text-xs text-slate-500">La contraseña debe tener al menos 12 caracteres.</p>{formError && <ErrorState message={formError} />}<div className="flex justify-end gap-2 pt-2"><Button variant="secondary" disabled={busy} onClick={() => setFormOpen(false)}>Cancelar</Button><Button type="submit" loading={busy}>Guardar</Button></div></form></Modal>
    <ConfirmationDialog open={!!confirmation} title={confirmation?.kind === "save" ? "Confirmar cambios" : confirmation?.kind === "toggle" && confirmation.user.is_active ? "Desactivar usuario" : "Reactivar usuario"} description={confirmation?.kind === "save" ? "El cambio de rol o contraseña cerrará las sesiones del usuario." : confirmation?.kind === "toggle" ? `¿Desea ${confirmation.user.is_active ? "desactivar" : "reactivar"} a ${confirmation.user.full_name}?${confirmation.user.is_active ? " Se cerrarán sus sesiones." : ""}` : ""} confirmLabel={confirmation?.kind === "toggle" ? (confirmation.user.is_active ? "Desactivar" : "Reactivar") : "Confirmar"} danger={confirmation?.kind === "toggle" && confirmation.user.is_active} loading={busy} onClose={() => { if (!busy) setConfirmation(null); }} onConfirm={() => { if (confirmation?.kind === "save") void save(); else if (confirmation?.kind === "toggle") void toggle(confirmation.user); }} />
    {toast && <Toast message={toast.message} type={toast.type} onClose={() => setToast(null)} />}
  </>;
}
export default function UsersPage() { return <PrivatePage admin>{() => <UsersContent />}</PrivatePage>; }
