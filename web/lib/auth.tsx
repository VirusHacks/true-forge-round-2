"use client";

// Who is signed in. The harness keeps users and sessions in Postgres (Neon) when DATABASE_URL is set; without it the
// app runs in local mode with no sign-in, as before.
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState } from "react";

export type User = { id: string; email: string; name: string; firm: string };
type Ctx = {
  user: User | null; enabled: boolean; ready: boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (b: { email: string; password: string; name: string; firm: string }) => Promise<void>;
  logout: () => Promise<void>;
};

const AuthCtx = createContext<Ctx>({
  user: null, enabled: false, ready: false, login: async () => {}, signup: async () => {}, logout: async () => {},
});

async function call(path: string, body?: unknown) {
  const res = await fetch(path, {
    method: body === undefined ? "GET" : "POST", credentials: "include", cache: "no-store",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error ?? `Request failed (${res.status})`);
  return data;
}

const OPEN = ["/login", "/signup"];

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [enabled, setEnabled] = useState(false);
  const [ready, setReady] = useState(false);
  const path = usePathname() ?? "/";
  const router = useRouter();

  useEffect(() => {
    call("/api/auth/me")
      .then((d) => { setEnabled(!!d.enabled); setUser(d.user ?? null); })
      .catch(() => { setEnabled(false); setUser(null); })
      .finally(() => setReady(true));
  }, []);

  useEffect(() => {
    if (ready && enabled && !user && !OPEN.some((o) => path.startsWith(o))) {
      router.replace(`/login?next=${encodeURIComponent(path)}`);
    }
  }, [ready, enabled, user, path, router]);

  const login = useCallback(async (email: string, password: string) => {
    const d = await call("/api/auth/login", { email, password });
    setUser(d.user);
  }, []);
  const signup = useCallback(async (b: { email: string; password: string; name: string; firm: string }) => {
    const d = await call("/api/auth/signup", b);
    setUser(d.user);
  }, []);
  const logout = useCallback(async () => {
    await call("/api/auth/logout", {}).catch(() => {});
    setUser(null);
    router.replace("/login");
  }, [router]);

  const gated = ready && enabled && !user && !OPEN.some((o) => path.startsWith(o));
  return (
    <AuthCtx.Provider value={{ user, enabled, ready, login, signup, logout }}>
      {!ready || gated ? <div className="loading-block" style={{ minHeight: "100dvh" }}><span className="spinner lg" /></div> : children}
    </AuthCtx.Provider>
  );
}

export const useAuth = () => useContext(AuthCtx);
