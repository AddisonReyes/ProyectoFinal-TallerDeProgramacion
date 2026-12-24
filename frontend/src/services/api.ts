const baseUrl = typeof window === "undefined" ? (process.env.API_INTERNAL_URL ?? "http://localhost:8000") : (process.env.NEXT_PUBLIC_USE_API_PROXY === "true" ? "" : (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"));
let csrfToken: string | null = null;
export function setCsrfToken(value: string | null) { csrfToken = value; }
export type ValidationIssue = { loc: (string | number)[]; msg: string };
export class ApiError extends Error { constructor(public status: number, message: string, public validationIssues: ValidationIssue[] = []) { super(message); } }
export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  const method = (options.method ?? "GET").toUpperCase();
  if (options.body) headers.set("Content-Type", "application/json");
  if (csrfToken && !["GET", "HEAD", "OPTIONS"].includes(method)) headers.set("X-CSRF-Token", csrfToken);
  const response = await fetch(`${baseUrl}${path}`, { ...options, headers, credentials: "include", cache: "no-store", signal: AbortSignal.timeout(10000) });
  if (!response.ok) {
    // This service is outside React; a full navigation also clears in-memory session state.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    if (response.status === 401 && path !== "/api/auth/login" && typeof window !== "undefined") { setCsrfToken(null); window.location.assign("/login"); }
    const body = await response.json().catch(() => ({}));
    const fallback = response.status === 403 ? "No tiene permiso para realizar esta acción" : response.status === 404 ? "El registro no existe o ya no está disponible" : response.status === 422 ? "Revise los datos introducidos" : "No se pudo completar la solicitud";
    throw new ApiError(response.status, typeof body.detail === "string" ? body.detail : fallback, Array.isArray(body.detail) ? body.detail : []);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
export function apiGet<T>(path: string): Promise<T> { return apiRequest<T>(path); }
export async function apiBlob(path: string): Promise<Blob> {
  const response = await fetch(`${baseUrl}${path}`, { credentials: "include", cache: "no-store", signal: AbortSignal.timeout(30000) });
  if (!response.ok) {
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    if (response.status === 401 && typeof window !== "undefined") { setCsrfToken(null); window.location.assign("/login"); }
    const body = await response.json().catch(() => ({}));
    throw new ApiError(response.status, typeof body.detail === "string" ? body.detail : "No se pudo descargar el comprobante");
  }
  return response.blob();
}
