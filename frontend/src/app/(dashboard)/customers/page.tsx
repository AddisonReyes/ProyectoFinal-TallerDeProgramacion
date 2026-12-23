"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Plus } from "lucide-react";
import { CustomerForm, emptyCustomer, validateCustomer } from "@/components/customers/customer-form";
import type { CustomerFieldErrors } from "@/components/customers/customer-form";
import { Button, ConfirmationDialog, DataTable, EmptyState, ErrorState, LoadingState, Modal, PageHeader, Pagination, SearchInput, Select, StatusBadge, Toast } from "@/components/ui";
import type { Column } from "@/components/ui";
import { ApiError } from "@/services/api";
import { activateCustomer, createCustomer, deactivateCustomer, getCustomer, listCustomers, updateCustomer } from "@/services/customers";
import type { Customer, CustomerFormValues, CustomerPage } from "@/types/customer";

function formValues(customer: Customer): CustomerFormValues {
  return { name: customer.name, document_number: customer.document_number ?? "", phone: customer.phone ?? "", email: customer.email ?? "", address: customer.address ?? "" };
}
function date(value: string) { return new Date(value + (value.endsWith("Z") ? "" : "Z")).toLocaleString("es-DO"); }

export default function CustomersPage() {
  const [data, setData] = useState<CustomerPage | null>(null); const [search, setSearch] = useState("");
  const [active, setActive] = useState(""); const [page, setPage] = useState(1); const [sort, setSort] = useState("name"); const [order, setOrder] = useState("asc");
  const [loadError, setLoadError] = useState(""); const [formError, setFormError] = useState(""); const [fieldErrors, setFieldErrors] = useState<CustomerFieldErrors>({});
  const [formOpen, setFormOpen] = useState(false); const [values, setValues] = useState<CustomerFormValues>(emptyCustomer); const [editing, setEditing] = useState<Customer | null>(null);
  const [details, setDetails] = useState<Customer | null>(null); const [confirm, setConfirm] = useState<Customer | null>(null);
  const [busy, setBusy] = useState(false); const [toast, setToast] = useState<{ message: string; type: "success" | "error" } | null>(null);
  const latestRequest = useRef(0); const operation = useRef(false);
  const load = useCallback(() => {
    const sequence = ++latestRequest.current;
    return listCustomers({ search, isActive: active, page, sort, order }).then(result => {
      if (sequence === latestRequest.current) { setData(result); setLoadError(""); }
    }).catch((error: unknown) => {
      if (sequence === latestRequest.current) setLoadError(error instanceof ApiError ? error.message : "No se pudo cargar la lista de clientes");
    });
  }, [search, active, page, sort, order]);
  useEffect(() => { const request = latestRequest; void load(); return () => { request.current++; }; }, [load]);

  function showError(error: unknown, fallback: string) { setToast({ message: error instanceof ApiError ? error.message : fallback, type: "error" }); }
  function create() { setEditing(null); setValues(emptyCustomer); setFieldErrors({}); setFormError(""); setFormOpen(true); }
  async function openCustomer(customer: Customer, action: "detail" | "edit") {
    if (operation.current) return;
    operation.current = true; setBusy(true);
    try {
      const fresh = await getCustomer(customer.id);
      if (action === "detail") setDetails(fresh);
      else { setEditing(fresh); setValues(formValues(fresh)); setFieldErrors({}); setFormError(""); setFormOpen(true); }
    } catch (error) { showError(error, "No se pudo consultar el cliente"); await load(); }
    finally { operation.current = false; setBusy(false); }
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const errors = validateCustomer(values); setFieldErrors(errors); setFormError("");
    if (Object.keys(errors).length || operation.current) return;
    operation.current = true; setBusy(true);
    try {
      if (editing) await updateCustomer(editing.id, values); else await createCustomer(values);
      setFormOpen(false); setToast({ message: editing ? "Cliente actualizado" : "Cliente registrado", type: "success" });
      await load();
    } catch (error) {
      if (error instanceof ApiError) {
        const nextErrors: CustomerFieldErrors = {};
        for (const issue of error.validationIssues) {
          const field = issue.loc[issue.loc.length - 1];
          if (typeof field === "string" && field in emptyCustomer) nextErrors[field as keyof CustomerFormValues] = field === "email" ? "Introduzca un correo electrónico válido" : issue.msg.replace(/^Value error, /, "");
        }
        if (error.status === 409) nextErrors.document_number = error.message;
        if (error.status === 400 && error.message.includes("nombre")) nextErrors.name = error.message;
        setFieldErrors(nextErrors);
        if (!Object.keys(nextErrors).length) setFormError(error.message);
      } else setFormError("No se pudo guardar el cliente");
    } finally { operation.current = false; setBusy(false); }
  }
  async function changeState(customer: Customer) {
    if (operation.current) return;
    operation.current = true; setBusy(true);
    try {
      if (customer.is_active) await deactivateCustomer(customer.id); else await activateCustomer(customer.id);
      setConfirm(null); setToast({ message: customer.is_active ? "Cliente desactivado" : "Cliente reactivado", type: "success" });
      await load();
    } catch (error) { setConfirm(null); showError(error, "No se pudo actualizar el estado"); await load(); }
    finally { operation.current = false; setBusy(false); }
  }
  const columns: Column<Customer>[] = [
    { key: "id", header: "ID", render: customer => customer.id },
    { key: "name", header: "Nombre o razón social", render: customer => <span className="font-medium text-slate-900">{customer.name}</span> },
    { key: "document", header: "Cédula/RNC", render: customer => customer.document_number || "—" },
    { key: "phone", header: "Teléfono", render: customer => customer.phone || "—" },
    { key: "email", header: "Correo electrónico", render: customer => customer.email || "—" },
    { key: "state", header: "Estado", render: customer => <StatusBadge active={customer.is_active} /> },
    { key: "actions", header: "Acciones", render: customer => <div className="flex gap-1 whitespace-nowrap"><Button variant="ghost" disabled={busy} onClick={() => void openCustomer(customer, "detail")}>Detalles</Button><Button variant="ghost" disabled={busy} onClick={() => void openCustomer(customer, "edit")}>Editar</Button><Button variant="ghost" disabled={busy || customer.is_final_consumer} title={customer.is_final_consumer ? "Consumidor final no se puede desactivar" : undefined} onClick={() => customer.is_active ? setConfirm(customer) : void changeState(customer)}>{customer.is_active ? "Desactivar" : "Reactivar"}</Button></div> },
  ];
  return <><PageHeader title="Clientes" description="Administre la información de sus clientes." action={<Button onClick={create} disabled={busy}><Plus className="h-4 w-4" />Nuevo cliente</Button>} />
    <div className="mb-5 grid gap-3 rounded border border-slate-200 bg-white p-4 sm:grid-cols-2 xl:grid-cols-4"><SearchInput label="Buscar" placeholder="Nombre, documento, teléfono o correo" value={search} onChange={e => { setSearch(e.target.value); setPage(1); }} /><Select label="Estado" value={active} onChange={e => { setActive(e.target.value); setPage(1); }}><option value="">Todos los estados</option><option value="true">Activo</option><option value="false">Inactivo</option></Select><Select label="Ordenar por" value={sort} onChange={e => { setSort(e.target.value); setPage(1); }}><option value="name">Nombre</option><option value="created_at">Fecha de creación</option></Select><Select label="Orden" value={order} onChange={e => { setOrder(e.target.value); setPage(1); }}><option value="asc">Ascendente</option><option value="desc">Descendente</option></Select></div>
    {loadError ? <ErrorState message={loadError} onRetry={() => void load()} /> : !data ? <LoadingState /> : <><DataTable columns={columns} rows={data.items} rowKey={customer => customer.id} empty={<EmptyState title="No se encontraron clientes" description="Pruebe con otros términos o filtros." />} /><Pagination page={page} pageSize={data.page_size} total={data.total} onPageChange={setPage} /></>}
    <Modal open={formOpen} title={editing ? "Editar cliente" : "Nuevo cliente"} onClose={() => { if (!busy) setFormOpen(false); }}><CustomerForm values={values} onChange={setValues} onSubmit={save} onCancel={() => setFormOpen(false)} errors={fieldErrors} error={formError} busy={busy} finalConsumer={!!editing?.is_final_consumer} /></Modal>
    <Modal open={!!details} title="Detalles del cliente" onClose={() => setDetails(null)}>{details && <dl className="grid grid-cols-1 gap-4 text-sm sm:grid-cols-2">{[["ID", String(details.id)], ["Nombre o razón social", details.name], ["Cédula/RNC", details.document_number || "—"], ["Teléfono", details.phone || "—"], ["Correo electrónico", details.email || "—"], ["Dirección", details.address || "—"], ["Fecha de creación", date(details.created_at)], ["Última actualización", date(details.updated_at)]].map(([label, value]) => <div className="min-w-0" key={label}><dt className="text-slate-500">{label}</dt><dd className="mt-1 break-words text-slate-900">{value}</dd></div>)}<div><dt className="mb-1 text-slate-500">Estado</dt><dd><StatusBadge active={details.is_active} /></dd></div></dl>}</Modal>
    <ConfirmationDialog open={!!confirm} title="Desactivar cliente" description={`¿Desea desactivar a ${confirm?.name ?? "este cliente"}? Sus facturas históricas se conservarán.`} confirmLabel="Desactivar" danger loading={busy} onClose={() => { if (!busy) setConfirm(null); }} onConfirm={() => { if (confirm) void changeState(confirm); }} />
    {toast && <Toast message={toast.message} type={toast.type} onClose={() => setToast(null)} />}
  </>;
}
