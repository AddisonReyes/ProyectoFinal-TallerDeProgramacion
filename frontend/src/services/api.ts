const baseUrl = typeof window === "undefined"
  ? (process.env.API_INTERNAL_URL ?? "http://localhost:8000")
  : (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000");

export async function apiGet<T>(path: string): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, { cache: "no-store", signal: AbortSignal.timeout(5000) });
  if (!response.ok) throw new Error(`API: ${response.status}`);
  return response.json() as Promise<T>;
}
