"use client";
import { createContext, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { currentUser } from "@/services/auth";
import type { User } from "@/types/user";

type SessionState = { user: User | null; loading: boolean; error: boolean };
const SessionContext = createContext<SessionState>({ user: null, loading: true, error: false });
export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<SessionState>({ user: null, loading: true, error: false });
  useEffect(() => {
    let active = true;
    currentUser().then(user => { if (active) setState({ user, loading: false, error: false }); })
      .catch(() => { if (active) setState({ user: null, loading: false, error: true }); });
    return () => { active = false; };
  }, []);
  return <SessionContext.Provider value={state}>{children}</SessionContext.Provider>;
}
export function useSession() { return useContext(SessionContext); }
