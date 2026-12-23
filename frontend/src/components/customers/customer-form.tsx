"use client";
import type { FormEvent } from "react";
import { Button, ErrorState, Input, Textarea } from "@/components/ui";
import type { CustomerFormValues } from "@/types/customer";

export type CustomerFieldErrors = Partial<Record<keyof CustomerFormValues, string>>;
export const emptyCustomer: CustomerFormValues = { name: "", document_number: "", phone: "", email: "", address: "" };

export function validateCustomer(values: CustomerFormValues): CustomerFieldErrors {
  const errors: CustomerFieldErrors = {};
  if (!values.name.trim()) errors.name = "El nombre es obligatorio";
  const document = values.document_number.replace(/[\s-]/g, "");
  if (document && !/^(?:[0-9]{9}|[0-9]{11})$/.test(document)) errors.document_number = "La cédula debe tener 11 dígitos o el RNC 9 dígitos";
  if (values.email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(values.email.trim())) errors.email = "Introduzca un correo electrónico válido";
  return errors;
}

export function CustomerForm({ values, onChange, onSubmit, onCancel, errors, error, busy, finalConsumer }: {
  values: CustomerFormValues; onChange: (value: CustomerFormValues) => void; onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onCancel: () => void; errors: CustomerFieldErrors; error: string; busy: boolean; finalConsumer: boolean;
}) {
  return <form noValidate onSubmit={onSubmit} className="space-y-4">
    <Input label="Nombre o razón social" required maxLength={200} disabled={finalConsumer} error={errors.name} value={values.name} onChange={e => onChange({ ...values, name: e.target.value })} />
    <Input label="Cédula/RNC" maxLength={30} error={errors.document_number} value={values.document_number} onChange={e => onChange({ ...values, document_number: e.target.value })} />
    <Input label="Teléfono" maxLength={30} error={errors.phone} value={values.phone} onChange={e => onChange({ ...values, phone: e.target.value })} />
    <Input label="Correo electrónico" type="email" maxLength={255} error={errors.email} value={values.email} onChange={e => onChange({ ...values, email: e.target.value })} />
    <Textarea label="Dirección" rows={3} maxLength={1000} error={errors.address} value={values.address} onChange={e => onChange({ ...values, address: e.target.value })} />
    {error && <ErrorState message={error} />}
    <div className="flex justify-end gap-2 pt-2"><Button variant="secondary" disabled={busy} onClick={onCancel}>Cancelar</Button><Button type="submit" loading={busy}>Guardar</Button></div>
  </form>;
}
