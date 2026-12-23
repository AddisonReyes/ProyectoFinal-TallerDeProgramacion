"use client";
import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { login } from "@/services/auth";
import { ApiError } from "@/services/api";
export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState(""); const [password, setPassword] = useState(""); const [show, setShow] = useState(false);
  const [loading, setLoading] = useState(false); const [error, setError] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault(); setLoading(true); setError("");
    try { await login(username, password); router.replace("/dashboard"); }
    catch (e) { setError(e instanceof ApiError ? e.message : "No se pudo conectar con el servidor"); }
    finally { setLoading(false); }
  }
  return <main className="mx-auto flex min-h-screen max-w-sm flex-col justify-center px-6"><h1 className="text-3xl font-semibold">Punto de venta</h1><h2 className="mt-8 text-xl font-medium">Iniciar sesión</h2><form onSubmit={submit} className="mt-6 space-y-5"><label className="block text-sm font-medium">Usuario<input className="field mt-2" autoComplete="username" value={username} onChange={e => setUsername(e.target.value)} required /></label><label className="block text-sm font-medium">Contraseña<input className="field mt-2" type={show ? "text" : "password"} autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required /></label><button type="button" className="text-sm underline" onClick={() => setShow(!show)}>{show ? "Ocultar contraseña" : "Mostrar contraseña"}</button>{error && <p role="alert" className="text-sm text-red-700">{error}</p>}<button disabled={loading} className="button w-full">{loading ? "Iniciando sesión…" : "Iniciar sesión"}</button></form></main>;
}
