"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Minus, Plus, Trash2 } from "lucide-react";
import { Button, EmptyState, ErrorState, Input, LoadingState, Modal, PageHeader, Pagination, SearchInput, Select } from "@/components/ui";
import { useSession } from "@/hooks/session-context";
import { ApiError } from "@/services/api";
import { allCategories, listProducts } from "@/services/catalog";
import { listCustomers } from "@/services/customers";
import { emitSale, previewSale, printReceipt, saveReceipt } from "@/services/invoices";
import { formatMoney } from "@/types/catalog";
import type { Category, Page, Product } from "@/types/catalog";
import type { Customer } from "@/types/customer";
import type { Invoice, PaymentMethod, Preview, SaleItem, SaleRequest } from "@/types/invoice";

type CartItem = { product_id: number; code: string; name: string; quantity: string; discount: string };
type Pending = { key: string; body: SaleRequest; cart: CartItem[]; customer: Customer };
type Recovery = { ready: boolean; pending: Pending | null; error: string };

function toCents(value: string): number | null {
  if (!/^\d+(?:\.\d{1,2})?$/.test(value)) return null;
  const [whole, fraction = ""] = value.split(".");
  const amount = BigInt(whole) * BigInt(100) + BigInt((fraction + "00").slice(0, 2));
  return amount <= BigInt("99999999999999") ? Number(amount) : null;
}
function toMilli(value: string): bigint | null {
  if (!/^\d{1,11}(?:\.\d{1,3})?$/.test(value)) return null;
  const [whole, fraction = ""] = value.split(".");
  return BigInt(whole) * BigInt(1000) + BigInt((fraction + "000").slice(0, 3));
}
function fromMilli(value: bigint): string {
  const whole = value / BigInt(1000); const fraction = String(value % BigInt(1000)).padStart(3, "0").replace(/0+$/, "");
  return fraction ? `${whole}.${fraction}` : String(whole);
}
function parseCart(cart: CartItem[]): { error: string; items: SaleItem[] } {
  const items: SaleItem[] = [];
  for (const line of cart) {
    const quantity = toMilli(line.quantity); const discount = toCents(line.discount || "0");
    if (quantity === null || quantity <= BigInt(0)) return { error: `Revise la cantidad de ${line.name}`, items: [] };
    if (discount === null) return { error: `Revise el descuento de ${line.name}`, items: [] };
    items.push({ product_id: line.product_id, quantity: line.quantity, discount });
  }
  return { error: "", items };
}

export default function PosPage() {
  const { user } = useSession();
  const [products, setProducts] = useState<Page<Product> | null>(null); const [categories, setCategories] = useState<Category[]>([]);
  const [search, setSearch] = useState(""); const [category, setCategory] = useState(""); const [page, setPage] = useState(1); const [productError, setProductError] = useState("");
  const [customers, setCustomers] = useState<Customer[]>([]); const [customerSearch, setCustomerSearch] = useState(""); const [customer, setCustomer] = useState<Customer | null>(null); const [customerError, setCustomerError] = useState("");
  const [cart, setCart] = useState<CartItem[]>([]); const [quoteResult, setQuoteResult] = useState<{ key: string; data?: Preview; error?: string } | null>(null); const [quoteVersion, setQuoteVersion] = useState(0);
  const [payOpen, setPayOpen] = useState(false); const [payment, setPayment] = useState<PaymentMethod>("cash"); const [received, setReceived] = useState(""); const [paymentError, setPaymentError] = useState("");
  const [busy, setBusy] = useState(false); const [receipt, setReceipt] = useState<Invoice | null>(null); const [notice, setNotice] = useState("");
  const [recovery, setRecovery] = useState<Recovery>({ ready: false, pending: null, error: "" });
  const request = useRef(0); const operation = useRef(false); const pendingKey = user ? `pos.pending.${user.id}` : "";

  const loadProducts = useCallback(() => {
    const seq = ++request.current;
    return listProducts({ search, category_id: category, is_active: true, page, page_size: 12 }).then(result => { if (seq === request.current) { setProducts(result); setProductError(""); } }).catch((error: unknown) => { if (seq === request.current) setProductError(error instanceof ApiError ? error.message : "No se pudieron cargar los productos"); });
  }, [search, category, page]);
  useEffect(() => { const current = request; void loadProducts(); return () => { current.current++; }; }, [loadProducts]);
  useEffect(() => { let active = true; allCategories().then(result => { if (active) setCategories(result.filter(item => item.is_active)); }).catch(() => { if (active) setProductError("No se pudieron cargar las categorías"); }); return () => { active = false; }; }, []);
  useEffect(() => {
    let active = true;
    listCustomers({ search: "", isActive: "true", isFinalConsumer: true, page: 1, sort: "name", order: "asc" }).then(result => {
      if (active) { const final = result.items.find(item => item.is_final_consumer); if (final) setCustomer(current => current ?? final); else setCustomerError("No se encontró el cliente Consumidor final"); }
    }).catch(() => { if (active) setCustomerError("No se pudo cargar el cliente predeterminado"); });
    return () => { active = false; };
  }, []);
  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => { listCustomers({ search: customerSearch, isActive: "true", page: 1, sort: "name", order: "asc" }).then(result => { if (active) { setCustomers(result.items); setCustomerError(""); } }).catch(() => { if (active) setCustomerError("No se pudieron buscar los clientes"); }); }, 250);
    return () => { active = false; clearTimeout(timer); };
  }, [customerSearch]);
  useEffect(() => {
    if (!pendingKey) return;
    let active = true;
    Promise.resolve().then(() => {
      if (!active) return;
      try {
        const saved = sessionStorage.getItem(pendingKey);
        const lastReceipt = sessionStorage.getItem(`${pendingKey}.receipt`);
        if (lastReceipt) setReceipt(JSON.parse(lastReceipt) as Invoice);
        if (!saved) { setRecovery({ ready: true, pending: null, error: "" }); return; }
        const parsed = JSON.parse(saved) as Pending;
        if (!parsed.key || !parsed.body || !Array.isArray(parsed.cart) || !parsed.customer) throw new Error("invalid");
        setRecovery({ ready: true, pending: parsed, error: "" });
      } catch { setRecovery({ ready: true, pending: null, error: "No se pudo leer la venta pendiente de esta sesión. Consulte con un administrador antes de continuar." }); }
    });
    return () => { active = false; };
  }, [pendingKey]);

  const parsed = useMemo(() => parseCart(cart), [cart]);
  const quoteKey = customer && parsed.items.length && !parsed.error ? JSON.stringify({ customer: customer.id, items: parsed.items, version: quoteVersion }) : "";
  useEffect(() => {
    if (!quoteKey || !customer || recovery.pending) return;
    let active = true;
    const timer = setTimeout(() => { previewSale(customer.id, parsed.items).then(data => { if (active) setQuoteResult({ key: quoteKey, data }); }).catch((error: unknown) => { if (active) setQuoteResult({ key: quoteKey, error: error instanceof ApiError ? error.message : "No se pudo calcular la venta" }); }); }, 250);
    return () => { active = false; clearTimeout(timer); };
  }, [quoteKey, customer, parsed.items, recovery.pending]);
  const currentQuote = quoteResult?.key === quoteKey ? quoteResult.data : undefined;
  const previewError = quoteResult?.key === quoteKey ? quoteResult.error : "";
  const locked = busy || !!recovery.pending || !recovery.ready || !!recovery.error;

  function add(product: Product) {
    setNotice(""); setReceipt(null);
    try { sessionStorage.removeItem(`${pendingKey}.receipt`); } catch { /* El comprobante previo permanece disponible. */ }
    setCart(current => {
      const found = current.find(item => item.product_id === product.id);
      if (!found) return [...current, { product_id: product.id, code: product.code, name: product.name, quantity: "1", discount: "0" }];
      return current.map(item => item.product_id === product.id ? { ...item, quantity: fromMilli((toMilli(item.quantity) ?? BigInt(0)) + BigInt(1000)) } : item);
    });
  }
  function changeItem(id: number, changes: Partial<CartItem>) { setCart(current => current.map(item => item.product_id === id ? { ...item, ...changes } : item)); }
  function clearPending() {
    try { sessionStorage.removeItem(pendingKey); } catch { /* A retry remains safe if storage cannot be cleared. */ }
    setRecovery({ ready: true, pending: null, error: "" });
  }
  async function submitPending(pending: Pending) {
    if (operation.current) return; operation.current = true; setBusy(true); setPaymentError(""); setNotice("");
    try {
      const result = await emitSale(pending.body, pending.key);
      try { sessionStorage.setItem(`${pendingKey}.receipt`, JSON.stringify(result)); }
      catch { setReceipt(result); setRecovery({ ready: true, pending, error: "" }); setPayOpen(false); setNotice("La factura fue emitida, pero no se pudo guardar su comprobante en esta pestaña. Reintente para recuperarlo."); return; }
      clearPending(); setCart([]); setReceipt(result); setPayOpen(false); setReceived(""); await loadProducts();
    } catch (error) {
      const message = error instanceof ApiError ? error.message : "No se pudo confirmar la venta. Reintente con la misma clave.";
      const definitelyNotIssued = error instanceof ApiError && (error.status === 400 || (error.status === 409 && (error.message.includes("vista previa") || error.message.includes("precio o impuesto"))));
      if (definitelyNotIssued) { clearPending(); setCart(pending.cart); setCustomer(pending.customer); setPayOpen(false); setQuoteVersion(value => value + 1); setNotice(message); await loadProducts(); }
      else { setRecovery({ ready: true, pending, error: "" }); setPayOpen(false); setNotice(`${message} La operación queda pendiente; reintente antes de iniciar otra venta.`); }
    } finally { operation.current = false; setBusy(false); }
  }
  function confirmSale() {
    if (!customer || !currentQuote || locked || operation.current) return;
    const amount = payment === "cash" ? toCents(received) : null;
    if (payment === "cash" && (amount === null || amount < currentQuote.total)) { setPaymentError("El monto recibido debe cubrir el total de la factura"); return; }
    if (!globalThis.crypto?.randomUUID) { setPaymentError("Se requiere una conexión segura para registrar la venta"); return; }
    const pending: Pending = { key: crypto.randomUUID(), body: { customer_id: customer.id, items: parsed.items, quote: currentQuote.quote, payment_method: payment, payment_received: amount }, cart, customer };
    try { sessionStorage.setItem(pendingKey, JSON.stringify(pending)); }
    catch { setPaymentError("No se puede guardar la operación pendiente en esta pestaña; no se emitió la factura."); return; }
    setRecovery({ ready: true, pending, error: "" });
    void submitPending(pending);
  }
  async function download(invoice: Invoice) {
    try { await saveReceipt(invoice.id, invoice.invoice_number); }
    catch (error) { setNotice(error instanceof ApiError ? error.message : "No se pudo descargar el comprobante"); }
  }
  async function print(invoice: Invoice) {
    try { await printReceipt(invoice.id); }
    catch (error) { setNotice(error instanceof ApiError ? error.message : "No se pudo imprimir el comprobante"); }
  }
  const amountReceived = toCents(received);
  const selectedCustomers = customer && !customers.some(item => item.id === customer.id) ? [customer, ...customers] : customers;

  return <><PageHeader title="Punto de venta" />
    {recovery.error && <div className="mb-4"><ErrorState message={recovery.error} /></div>}
    {recovery.pending && <div role="alert" className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900"><span>Hay una venta pendiente de confirmar. Reintente para recuperar el resultado sin duplicarla.</span><Button loading={busy} onClick={() => { if (recovery.pending) void submitPending(recovery.pending); }}>Reintentar venta pendiente</Button></div>}
    {notice && <div className="mb-4"><ErrorState message={notice} /></div>}
    {receipt && <div role="status" className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900"><span>Venta emitida: <strong>{receipt.invoice_number}</strong> · {formatMoney(receipt.total)}</span><div className="flex gap-2"><Button variant="secondary" onClick={() => void download(receipt)}>Descargar comprobante PDF</Button><Button variant="secondary" onClick={() => void print(receipt)}>Imprimir comprobante</Button><Button variant="ghost" onClick={() => { try { sessionStorage.removeItem(`${pendingKey}.receipt`); } catch { /* El comprobante seguirá disponible en esta pestaña. */ } setReceipt(null); }}>Nueva venta</Button></div></div>}
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(440px,0.9fr)]"><section aria-labelledby="products-title" className="min-w-0 rounded border border-slate-200 bg-white"><div className="border-b border-slate-200 p-4"><h2 id="products-title" className="text-sm font-semibold">Productos</h2><div className="mt-4 grid gap-3 sm:grid-cols-2"><SearchInput label="Buscar producto" placeholder="Código o nombre" value={search} onChange={e => { setSearch(e.target.value); setPage(1); }} /><Select label="Categoría" value={category} onChange={e => { setCategory(e.target.value); setPage(1); }}><option value="">Todas las categorías</option>{categories.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</Select></div></div>
      {productError ? <div className="p-4"><ErrorState message={productError} onRetry={() => void loadProducts()} /></div> : !products ? <LoadingState /> : products.items.length === 0 ? <EmptyState title="No se encontraron productos" /> : <><div className="divide-y divide-slate-100">{products.items.map(product => <div key={product.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"><div className="min-w-0"><p className="text-sm font-medium text-slate-900">{product.name}</p><p className="mt-1 text-xs text-slate-500">{product.code} · Existencias: {product.stock}{product.availability === "out_of_stock" && <span className="ml-2 text-red-700">Agotado</span>}</p></div><div className="flex items-center gap-3"><span className="text-sm font-semibold">{formatMoney(product.sale_price)}</span><Button variant="secondary" disabled={locked || product.availability === "out_of_stock"} onClick={() => add(product)} aria-label={`Agregar ${product.name}`}><Plus className="h-4 w-4" />Agregar</Button></div></div>)}</div><div className="px-4"><Pagination page={page} pageSize={products.page_size} total={products.total} onPageChange={setPage} /></div></>}
    </section><section id="venta" aria-labelledby="sale-title" className="min-w-0 scroll-mt-20 rounded border border-slate-200 bg-white xl:sticky xl:top-20"><div className="border-b border-slate-200 p-4"><h2 id="sale-title" className="text-sm font-semibold">Venta</h2><div className="mt-4 grid gap-3 sm:grid-cols-2"><SearchInput label="Buscar cliente" placeholder="Nombre o documento" value={customerSearch} disabled={locked} onChange={e => setCustomerSearch(e.target.value)} /><Select label="Cliente" value={customer?.id ?? ""} disabled={locked} onChange={e => setCustomer(selectedCustomers.find(item => item.id === Number(e.target.value)) ?? null)}><option value="">Seleccione un cliente</option>{selectedCustomers.map(item => <option key={item.id} value={item.id}>{item.name}{item.document_number ? ` · ${item.document_number}` : ""}</option>)}</Select></div>{customerError && <p role="alert" className="mt-2 text-xs text-red-700">{customerError}</p>}</div>
      {!cart.length ? <EmptyState title="El carrito está vacío" description="Agregue productos para iniciar la venta." /> : <div className="relative max-h-[44vh] overflow-auto"><table className="w-full min-w-[510px] text-left text-sm"><thead className="bg-slate-50 text-xs text-slate-500"><tr><th className="px-3 py-2">Producto</th><th className="px-3 py-2">Cantidad</th><th className="px-3 py-2">Descuento RD$</th><th className="px-3 py-2 text-right">Total</th><th><span className="sr-only">Quitar</span></th></tr></thead><tbody className="divide-y divide-slate-100">{cart.map(item => { const line = currentQuote?.lines.find(value => value.product_id === item.product_id); return <tr key={item.product_id}><td className="px-3 py-3"><span className="block font-medium">{item.name}</span><span className="text-xs text-slate-500">{item.code}{line ? ` · ${formatMoney(line.unit_price)}` : ""}</span></td><td className="px-3 py-3"><div className="flex items-center gap-1"><button type="button" aria-label={`Disminuir ${item.name}`} disabled={locked} onClick={() => { const q = toMilli(item.quantity); if (q && q > BigInt(1000)) changeItem(item.product_id, { quantity: fromMilli(q - BigInt(1000)) }); }} className="rounded border border-slate-200 p-1 disabled:opacity-50"><Minus className="h-3 w-3" /></button><input aria-label={`Cantidad de ${item.name}`} inputMode="decimal" className="w-16 rounded border border-slate-300 px-2 py-1 text-sm" disabled={locked} value={item.quantity} onChange={e => changeItem(item.product_id, { quantity: e.target.value })} /><button type="button" aria-label={`Aumentar ${item.name}`} disabled={locked} onClick={() => changeItem(item.product_id, { quantity: fromMilli((toMilli(item.quantity) ?? BigInt(0)) + BigInt(1000)) })} className="rounded border border-slate-200 p-1 disabled:opacity-50"><Plus className="h-3 w-3" /></button></div></td><td className="px-3 py-3"><input aria-label={`Descuento de ${item.name}`} inputMode="decimal" className="w-20 rounded border border-slate-300 px-2 py-1 text-sm" disabled={locked} value={item.discount} onChange={e => changeItem(item.product_id, { discount: e.target.value })} /></td><td className="px-3 py-3 text-right">{line ? formatMoney(line.total) : "—"}</td><td className="pr-3"><button type="button" aria-label={`Eliminar ${item.name}`} disabled={locked} onClick={() => setCart(current => current.filter(value => value.product_id !== item.product_id))} className="p-1 text-slate-500 hover:text-red-700 disabled:opacity-50"><Trash2 className="h-4 w-4" /></button></td></tr>; })}</tbody></table></div>}
      <div className="space-y-3 border-t border-slate-200 p-4 text-sm">{(parsed.error || previewError) && <ErrorState message={parsed.error || previewError || ""} />}{!!quoteKey && !currentQuote && !previewError && <p role="status" className="text-slate-500">Calculando importes…</p>}{[["Subtotal", currentQuote?.subtotal], ["Descuentos", currentQuote?.discount], ["Impuestos", currentQuote?.tax_amount], ["Total a pagar", currentQuote?.total]].map(([label, value]) => <div key={String(label)} className={`flex justify-between ${label === "Total a pagar" ? "border-t border-slate-200 pt-3 text-base font-semibold" : "text-slate-600"}`}><span>{label}</span><span>{typeof value === "number" ? formatMoney(value) : "—"}</span></div>)}<Button className="w-full" disabled={locked || !currentQuote} onClick={() => { setPayment("cash"); setReceived(""); setPaymentError(""); setPayOpen(true); }}>Procesar venta</Button></div>
    </section></div>
    {cart.length > 0 && <div className="h-20 xl:hidden" aria-hidden="true" />}
    {cart.length > 0 && <div className="fixed bottom-0 left-0 right-0 z-20 flex items-center justify-between gap-3 border-t border-slate-200 bg-white px-4 py-3 text-sm shadow-sm xl:hidden"><span>{cart.length} {cart.length === 1 ? "producto" : "productos"} · <strong>{currentQuote ? formatMoney(currentQuote.total) : "Total pendiente"}</strong></span><a href="#venta" className="rounded bg-[#183a66] px-4 py-2 font-medium text-white">Ver venta</a></div>}
    <Modal open={payOpen} title="Confirmar venta" onClose={() => { if (!busy) setPayOpen(false); }}><div className="space-y-4"><div className="flex justify-between text-sm"><span className="text-slate-500">Cliente</span><span>{customer?.name}</span></div><div className="flex justify-between text-base font-semibold"><span>Total</span><span>{currentQuote ? formatMoney(currentQuote.total) : "—"}</span></div><Select label="Método de pago" value={payment} disabled={busy} onChange={e => { setPayment(e.target.value as PaymentMethod); setPaymentError(""); }}><option value="cash">Efectivo</option><option value="card">Tarjeta</option><option value="transfer">Transferencia bancaria</option></Select>{payment === "cash" && <><Input label="Monto recibido (RD$)" inputMode="decimal" value={received} disabled={busy} onChange={e => { setReceived(e.target.value); setPaymentError(""); }} /><div className="flex justify-between text-sm"><span>Devuelta</span><span>{amountReceived !== null && currentQuote && amountReceived >= currentQuote.total ? formatMoney(amountReceived - currentQuote.total) : "—"}</span></div></>}{paymentError && <ErrorState message={paymentError} />}<div className="flex justify-end gap-2"><Button variant="secondary" disabled={busy} onClick={() => setPayOpen(false)}>Cancelar</Button><Button loading={busy} onClick={confirmSale}>Confirmar venta</Button></div></div></Modal>
  </>;
}
