import { apiRequest, setCsrfToken } from "@/services/api";
import type { User } from "@/types/user";
type Session = { user: User; csrf_token: string };
function acceptSession(session: Session): User { setCsrfToken(session.csrf_token); return session.user; }
export async function login(username: string, password: string) { return acceptSession(await apiRequest<Session>("/api/auth/login", { method: "POST", body: JSON.stringify({ username, password }) })); }
export async function currentUser() { return acceptSession(await apiRequest<Session>("/api/auth/me")); }
export async function logout() { await apiRequest<void>("/api/auth/logout", { method: "POST" }); setCsrfToken(null); }
