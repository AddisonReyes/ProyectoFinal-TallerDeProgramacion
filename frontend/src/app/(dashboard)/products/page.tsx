"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Plus } from "lucide-react";
import { Button, ConfirmationDialog, DataTable, EmptyState, ErrorState, Input, LoadingState, Modal, PageHeader, Pagination, SearchInput, Select, StatusBadge, Textarea, Toast } from "@/components/ui";
import type { Column } from "@/components/ui";
import { useSession } from "@/hooks/session-context";
import { ApiError } from "@/services/api";
import { adjustStock, allCategories, getProduct, listMovements, listProducts, saveProduct, setProductActive } from "@/services/catalog";
import type { ProductValues } from "@/services/catalog";
import { availabilityLabel, formatDate, formatMoney, movementLabel } from "@/types/catalog";
import type { Availability, Category, Movement, Page, Product } from "@/types/catalog";

type Form = { code: string; name: string; description: string; category_id: string; purchase_price: string; sale_price: string; initial_stock: string; minimum_stock: string; tax_rate: string };
const blank: Form = { code: "", name: "", description: "", category_id: "", purchase_price: "0.00", sale_price: "", initial_stock: "0", minimum_stock: "0", tax_rate: "0" };
function cents(value: string): number | null {
  if (!/^\d+(?:\.\d{1,2})?$/.test(value)) return null;
  const [whole, fraction = ""] = value.split(".");
  const result = BigInt(whole) * BigInt(100) + BigInt((fraction + "00").slice(0, 2));
  return result <= BigInt("99999999999999") ? Number(result) : null;
}
function pesos(value: number) { return `${Math.floor(value / 100)}.${String(value % 100).padStart(2, "0")}`; }
function validQuantity(value: string) { return /^\d{1,11}(?:\.\d{1,3})?$/.test(value); }
function validRate(value: string) { return /^\d{1,3}(?:\.\d{1,2})?$/.test(value) && Number(value) <= 100; }
function Badge({ value }: { value: Availability }) { const color = value === "out_of_stock" ? "bg-red-50 text-red-700" : value === "low_stock" ? "bg-amber-50 text-amber-800" : "bg-emerald-50 text-emerald-700"; return <span className={`inline-flex rounded px-2 py-1 text-xs font-medium ${color}`}>{availabilityLabel[value]}</span>; }

export default function ProductsPage() {
  const { user } = useSession(); const admin = user?.role === "admin";
  const [data, setData] = useState<Page<Product> | null>(null); const [categories, setCategories] = useState<Category[]>([]);
  const [search, setSearch] = useState(""); const [category, setCategory] = useState(""); const [active, setActive] = useState(""); const [availability, setAvailability] = useState(""); const [sort, setSort] = useState("name"); const [order, setOrder] = useState("asc"); const [page, setPage] = useState(1);
  const [error, setError] = useState(""); const [formError, setFormError] = useState(""); const [fields, setFields] = useState<Partial<Record<keyof Form, string>>>({});
  const [form, setForm] = useState<Form>(blank); const [editing, setEditing] = useState<Product | null>(null); const [open, setOpen] = useState(false); const [details, setDetails] = useState<Product | null>(null);
  const [confirm, setConfirm] = useState<Product | null>(null); const [adjusting, setAdjusting] = useState<Product | null>(null); const [movement, setMovement] = useState({ movement_type: "entry", quantity: "", reason: "" }); const [movementError, setMovementError] = useState("");
  const [historyProduct, setHistoryProduct] = useState<Product | null>(null); const [history, setHistory] = useState<Page<Movement> | null>(null); const [historyPage, setHistoryPage] = useState(1); const [historyError, setHistoryError] = useState("");
  const [busy, setBusy] = useState(false); const [toast, setToast] = useState<{ message: string; type: "success" | "error" } | null>(null);
  const request = useRef(0); const operation = useRef(false); const historyRequest = useRef(0);
  const load = useCallback(() => {
    const seq = ++request.current;
    return listProducts({ search, category_id: category, is_active: active, availability, sort, order, page, page_size: 20 }).then(result => { if (seq === request.current) { setData(result); setError(""); } }).catch((e: unknown) => { if (seq === request.current) setError(e instanceof ApiError ? e.message : "No se pudieron cargar los productos"); });
  }, [search, category, active, availability, sort, order, page]);
  const loadCategories = useCallback(() => allCategories().then(setCategories).catch((e: unknown) => setToast({ message: e instanceof ApiError ? e.message : "No se pudieron cargar las categorías", type: "error" })), []);
  useEffect(() => { const current = request; void load(); return () => { current.current++; }; }, [load]);
  useEffect(() => { void loadCategories(); }, [loadCategories]);
  const loadHistory = useCallback((id: number, targetPage: number) => {
    const seq = ++historyRequest.current;
    return listMovements(id, targetPage).then(result => { if (seq === historyRequest.current) { setHistory(result); setHistoryError(""); } }).catch((e: unknown) => { if (seq === historyRequest.current) setHistoryError(e instanceof ApiError ? e.message : "No se pudo cargar el historial"); });
  }, []);
  useEffect(() => { const current = historyRequest; if (historyProduct) void loadHistory(historyProduct.id, historyPage); return () => { current.current++; }; }, [historyProduct, historyPage, loadHistory]);
  function create() { setEditing(null); setForm(blank); setFields({}); setFormError(""); setOpen(true); void loadCategories(); }
  async function inspect(item: Product, action: "detail" | "edit") {
    if (operation.current) return; operation.current = true; setBusy(true);
    try { const fresh = await getProduct(item.id); if (action === "detail") setDetails(fresh); else { setEditing(fresh); setForm({ code: fresh.code, name: fresh.name, description: fresh.description ?? "", category_id: String(fresh.category_id), purchase_price: pesos(fresh.purchase_price ?? 0), sale_price: pesos(fresh.sale_price), initial_stock: "0", minimum_stock: fresh.minimum_stock, tax_rate: fresh.tax_rate }); setFields({}); setFormError(""); setOpen(true); void loadCategories(); } }
    catch (e) { setToast({ message: e instanceof ApiError ? e.message : "No se pudo consultar el producto", type: "error" }); await load(); }
    finally { operation.current = false; setBusy(false); }
  }
  async function save(event: FormEvent) {
    event.preventDefault(); const errors: Partial<Record<keyof Form, string>> = {};
    if (!form.code.trim()) errors.code = "El código es obligatorio"; if (!form.name.trim()) errors.name = "El nombre es obligatorio"; if (!form.category_id) errors.category_id = "Seleccione una categoría";
    const purchase = cents(form.purchase_price); const sale = cents(form.sale_price);
    if (purchase === null) errors.purchase_price = "Introduzca un importe válido con hasta 2 decimales"; if (sale === null) errors.sale_price = "Introduzca un importe válido con hasta 2 decimales";
    if (!validQuantity(form.minimum_stock)) errors.minimum_stock = "Introduzca una cantidad no negativa con hasta 3 decimales";
    if (!editing && !validQuantity(form.initial_stock)) errors.initial_stock = "Introduzca una cantidad no negativa con hasta 3 decimales";
    if (!validRate(form.tax_rate)) errors.tax_rate = "Introduzca una tasa entre 0 y 100 con hasta 2 decimales";
    setFields(errors); setFormError(""); if (Object.keys(errors).length || purchase === null || sale === null || operation.current) return;
    operation.current = true; setBusy(true);
    const payload: Partial<ProductValues> = { category_id: Number(form.category_id), code: form.code, name: form.name, description: form.description, purchase_price: purchase, sale_price: sale, minimum_stock: form.minimum_stock, tax_rate: form.tax_rate };
    if (!editing) payload.initial_stock = form.initial_stock;
    else if (editing.category_id === payload.category_id) delete payload.category_id;
    try { await saveProduct(payload, editing?.id); setOpen(false); setToast({ message: editing ? "Producto actualizado" : "Producto registrado", type: "success" }); await load(); }
    catch (e) { if (e instanceof ApiError && e.status === 409) setFields({ code: e.message }); else setFormError(e instanceof ApiError ? e.message : "No se pudo guardar el producto"); }
    finally { operation.current = false; setBusy(false); }
  }
  async function toggle(item: Product) {
    if (operation.current) return; operation.current = true; setBusy(true);
    try { await setProductActive(item.id, !item.is_active); setConfirm(null); setToast({ message: item.is_active ? "Producto desactivado" : "Producto reactivado", type: "success" }); await load(); }
    catch (e) { setConfirm(null); setToast({ message: e instanceof ApiError ? e.message : "No se pudo actualizar el producto", type: "error" }); await load(); }
    finally { operation.current = false; setBusy(false); }
  }
  async function saveMovement(event: FormEvent) {
    event.preventDefault(); setMovementError("");
    if (!validQuantity(movement.quantity) || (movement.movement_type !== "correction" && Number(movement.quantity) <= 0)) { setMovementError("Introduzca una cantidad válida con hasta 3 decimales"); return; }
    if (!movement.reason.trim()) { setMovementError("El motivo es obligatorio"); return; }
    if (!adjusting || operation.current) return; operation.current = true; setBusy(true);
    try { await adjustStock(adjusting.id, movement); setAdjusting(null); setToast({ message: "Inventario ajustado", type: "success" }); await load(); }
    catch (e) { setMovementError(e instanceof ApiError ? e.message : "No se pudo ajustar el inventario"); }
    finally { operation.current = false; setBusy(false); }
  }
  const columns: Column<Product>[] = [
    { key: "code", header: "Código", render: item => item.code }, { key: "name", header: "Nombre", render: item => <span className="font-medium text-slate-900">{item.name}</span> },
    { key: "category", header: "Categoría", render: item => item.category_name },
    ...(admin ? [{ key: "purchase", header: "Precio de compra", className: "text-right", render: (item: Product) => item.purchase_price === undefined ? "—" : formatMoney(item.purchase_price) }] : []),
    { key: "sale", header: "Precio de venta", className: "text-right", render: item => formatMoney(item.sale_price) }, { key: "stock", header: "Stock", className: "text-right", render: item => item.stock },
    { key: "availability", header: "Disponibilidad", render: item => <Badge value={item.availability} /> }, { key: "active", header: "Estado", render: item => <StatusBadge active={item.is_active} /> },
    { key: "actions", header: "Acciones", render: item => <div className="flex whitespace-nowrap"><Button variant="ghost" disabled={busy} onClick={() => void inspect(item, "detail")}>Detalles</Button>{admin && <><Button variant="ghost" disabled={busy} onClick={() => void inspect(item, "edit")}>Editar</Button><Button variant="ghost" disabled={busy} onClick={() => { setAdjusting(item); setMovement({ movement_type: "entry", quantity: "", reason: "" }); setMovementError(""); }}>Ajustar</Button><Button variant="ghost" disabled={busy} onClick={() => { setHistory(null); setHistoryPage(1); setHistoryError(""); setHistoryProduct(item); }}>Historial</Button><Button variant="ghost" disabled={busy} onClick={() => item.is_active ? setConfirm(item) : void toggle(item)}>{item.is_active ? "Desactivar" : "Reactivar"}</Button></>}</div> },
  ];
  const movementColumns: Column<Movement>[] = [
    { key: "date", header: "Fecha", render: m => formatDate(m.created_at) }, { key: "type", header: "Tipo", render: m => movementLabel[m.movement_type] }, { key: "amount", header: "Cantidad", className: "text-right", render: m => m.quantity },
    { key: "before", header: "Anterior", className: "text-right", render: m => m.previous_stock }, { key: "after", header: "Resultante", className: "text-right", render: m => m.resulting_stock }, { key: "reason", header: "Motivo", render: m => m.reason }, { key: "user", header: "Usuario ID", render: m => m.user_id },
  ];
  return <><PageHeader title="Productos" description="Consulte el catálogo y la disponibilidad." action={admin ? <Button onClick={create}><Plus className="h-4 w-4" />Nuevo producto</Button> : undefined} />
    <div className="mb-5 grid gap-3 rounded border border-slate-200 bg-white p-4 sm:grid-cols-2 xl:grid-cols-3"><SearchInput label="Buscar" placeholder="Código o nombre" value={search} onChange={e => { setSearch(e.target.value); setPage(1); }} /><Select label="Categoría" value={category} onChange={e => { setCategory(e.target.value); setPage(1); }}><option value="">Todas las categorías</option>{categories.map(c => <option key={c.id} value={c.id}>{c.name}{!c.is_active ? " (inactiva)" : ""}</option>)}</Select><Select label="Estado" value={active} onChange={e => { setActive(e.target.value); setPage(1); }}><option value="">Todos los estados</option><option value="true">Activo</option><option value="false">Inactivo</option></Select><Select label="Disponibilidad" value={availability} onChange={e => { setAvailability(e.target.value); setPage(1); }}><option value="">Todas</option><option value="out_of_stock">Agotado</option><option value="low_stock">Stock bajo</option><option value="available">Disponible</option></Select><Select label="Ordenar por" value={sort} onChange={e => { setSort(e.target.value); setPage(1); }}><option value="name">Nombre</option><option value="price">Precio de venta</option><option value="stock">Stock</option></Select><Select label="Orden" value={order} onChange={e => { setOrder(e.target.value); setPage(1); }}><option value="asc">Ascendente</option><option value="desc">Descendente</option></Select></div>
    {error ? <ErrorState message={error} onRetry={() => void load()} /> : !data ? <LoadingState /> : <><DataTable columns={columns} rows={data.items} rowKey={item => item.id} empty={<EmptyState title="No se encontraron productos" />} /><Pagination page={page} pageSize={data.page_size} total={data.total} onPageChange={setPage} /></>}
    <Modal open={open} title={editing ? "Editar producto" : "Nuevo producto"} onClose={() => { if (!busy) setOpen(false); }}><form noValidate onSubmit={save} className="max-h-[70vh] space-y-4 overflow-y-auto pr-1"><Input label="Código" required maxLength={100} value={form.code} error={fields.code} onChange={e => setForm({ ...form, code: e.target.value })} /><Input label="Nombre" required maxLength={200} value={form.name} error={fields.name} onChange={e => setForm({ ...form, name: e.target.value })} /><Select label="Categoría" required value={form.category_id} error={fields.category_id} onChange={e => setForm({ ...form, category_id: e.target.value })}><option value="">Seleccione una categoría</option>{categories.filter(c => c.is_active || c.id === editing?.category_id).map(c => <option key={c.id} value={c.id} disabled={!c.is_active}>{c.name}{!c.is_active ? " (inactiva)" : ""}</option>)}</Select><Textarea label="Descripción" rows={2} maxLength={1000} value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} /><div className="grid gap-4 sm:grid-cols-2"><Input label="Precio de compra (RD$)" inputMode="decimal" value={form.purchase_price} error={fields.purchase_price} onChange={e => setForm({ ...form, purchase_price: e.target.value })} /><Input label="Precio de venta (RD$)" inputMode="decimal" required value={form.sale_price} error={fields.sale_price} onChange={e => setForm({ ...form, sale_price: e.target.value })} />{!editing && <Input label="Inventario inicial" inputMode="decimal" value={form.initial_stock} error={fields.initial_stock} onChange={e => setForm({ ...form, initial_stock: e.target.value })} />}<Input label="Stock mínimo" inputMode="decimal" value={form.minimum_stock} error={fields.minimum_stock} onChange={e => setForm({ ...form, minimum_stock: e.target.value })} /><Input label="Impuesto (%)" inputMode="decimal" value={form.tax_rate} error={fields.tax_rate} onChange={e => setForm({ ...form, tax_rate: e.target.value })} /></div>{formError && <ErrorState message={formError} />}<div className="flex justify-end gap-2"><Button variant="secondary" disabled={busy} onClick={() => setOpen(false)}>Cancelar</Button><Button type="submit" loading={busy}>Guardar</Button></div></form></Modal>
    <Modal open={!!details} title="Detalles del producto" onClose={() => setDetails(null)}>{details && <dl className="grid gap-4 text-sm sm:grid-cols-2">{[["Código", details.code], ["Nombre", details.name], ["Categoría", details.category_name], ["Descripción", details.description || "—"], ...(admin && details.purchase_price !== undefined ? [["Precio de compra", formatMoney(details.purchase_price)]] : []), ["Precio de venta", formatMoney(details.sale_price)], ["Stock", details.stock], ["Stock mínimo", details.minimum_stock], ["Impuesto", `${details.tax_rate}%`], ["Creado", formatDate(details.created_at)], ["Actualizado", formatDate(details.updated_at)]].map(([label, value]) => <div className="min-w-0" key={label}><dt className="text-slate-500">{label}</dt><dd className="mt-1 break-words">{value}</dd></div>)}<div><dt className="mb-1 text-slate-500">Disponibilidad</dt><dd><Badge value={details.availability} /></dd></div><div><dt className="mb-1 text-slate-500">Estado</dt><dd><StatusBadge active={details.is_active} /></dd></div></dl>}</Modal>
    <Modal open={!!adjusting} title="Ajustar inventario" onClose={() => { if (!busy) setAdjusting(null); }}><form noValidate onSubmit={saveMovement} className="space-y-4"><p className="text-sm text-slate-600">{adjusting?.name} · Stock actual: {adjusting?.stock}</p><Select label="Tipo de ajuste" value={movement.movement_type} onChange={e => setMovement({ ...movement, movement_type: e.target.value })}><option value="entry">Entrada de mercancía</option><option value="exit">Salida de mercancía</option><option value="correction">Corrección de inventario</option></Select><Input label={movement.movement_type === "correction" ? "Stock contado" : "Cantidad"} inputMode="decimal" value={movement.quantity} onChange={e => setMovement({ ...movement, quantity: e.target.value })} /><Textarea label="Motivo" rows={3} maxLength={1000} value={movement.reason} onChange={e => setMovement({ ...movement, reason: e.target.value })} />{movement.movement_type === "correction" && <p className="text-xs text-slate-500">La corrección reemplaza el stock actual por el valor contado.</p>}{movementError && <ErrorState message={movementError} />}<div className="flex justify-end gap-2"><Button variant="secondary" disabled={busy} onClick={() => setAdjusting(null)}>Cancelar</Button><Button type="submit" loading={busy}>Registrar ajuste</Button></div></form></Modal>
    <Modal open={!!historyProduct} title="Historial de inventario" onClose={() => setHistoryProduct(null)}><p className="mb-4 text-sm text-slate-600">{historyProduct?.code} · {historyProduct?.name}</p>{historyError ? <ErrorState message={historyError} onRetry={() => { if (historyProduct) void loadHistory(historyProduct.id, historyPage); }} /> : !history ? <LoadingState /> : <><DataTable columns={movementColumns} rows={history.items} rowKey={item => item.id} empty={<EmptyState title="No hay movimientos registrados" />} /><Pagination page={historyPage} pageSize={history.page_size} total={history.total} onPageChange={setHistoryPage} /></>}</Modal>
    <ConfirmationDialog open={!!confirm} title="Desactivar producto" description={`¿Desea desactivar ${confirm?.name ?? "este producto"}? Las facturas históricas se conservarán.`} confirmLabel="Desactivar" danger loading={busy} onClose={() => { if (!busy) setConfirm(null); }} onConfirm={() => { if (confirm) void toggle(confirm); }} />
    {toast && <Toast message={toast.message} type={toast.type} onClose={() => setToast(null)} />}
  </>;
}
