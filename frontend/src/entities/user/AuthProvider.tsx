"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import type { AuthUser, Session } from "./model";
import { requestSession } from "./session";

interface Auth {
  status: "loading" | "ready" | "unavailable";
  user: AuthUser | null;
  refresh: () => Promise<void>;
  signIn: (username: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<Auth | null>(null);

export function useAuth(): Auth {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth requires AuthProvider");
  return auth;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [status, setStatus] = useState<Auth["status"]>("loading");
  const revision = useRef(0);

  function accept(session: Session, version: number) {
    if (version !== revision.current) return;
    setUser(session.user);
    setStatus("ready");
  }

  const refresh = useCallback(async () => {
    const version = ++revision.current;
    setStatus("loading");
    try {
      accept(await requestSession("me"), version);
    } catch {
      if (version === revision.current) setStatus("unavailable");
    }
  }, []);

  useEffect(() => {
    void refresh();
    return () => { revision.current++; };
  }, [refresh]);

  async function changeSession(action: "login" | "logout", credentials?: {username: string; password: string}) {
    const version = ++revision.current;
    // Another tab may have rotated the CSRF cookie since the last page load.
    const { csrfToken } = await requestSession("me");
    const session = await requestSession(action, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
      body: credentials && JSON.stringify(credentials),
    });
    accept(session, version);
  }

  return (
    <AuthContext.Provider value={{
      status, user, refresh,
      signIn: (username, password) => changeSession("login", { username, password }),
      signOut: () => changeSession("logout"),
    }}>
      {children}
    </AuthContext.Provider>
  );
}
