const baseUrl = typeof window === "undefined" ? (process.env.API_INTERNAL_URL ?? "http://localhost:8000") : (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000");
let csrfToken: string | null = null;
export function setCsrfToken(value: string | null) { csrfToken = value; }
export class ApiError extends Error { constructor(public status: number, message: string) { super(message); } }
export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  const method = (options.method ?? "GET").toUpperCase();
  if (options.body) headers.set("Content-Type", "application/json");
  if (csrfToken && !["GET", "HEAD", "OPTIONS"].includes(method)) headers.set("X-CSRF-Token", csrfToken);
  const response = await fetch(`${baseUrl}${path}`, { ...options, headers, credentials: "include", cache: "no-store", signal: AbortSignal.timeout(10000) });
  if (!response.ok) {
    if (response.status === 401 && path !== "/api/auth/login" && typeof window !== "undefined") { setCsrfToken(null); window.location.assign("/login"); }
    const body = await response.json().catch(() => ({}));
    throw new ApiError(response.status, typeof body.detail === "string" ? body.detail : "No se pudo completar la solicitud");
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
export function apiGet<T>(path: string): Promise<T> { return apiRequest<T>(path); }
