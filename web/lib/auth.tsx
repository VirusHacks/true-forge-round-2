"use client";

// Who is signed in. The harness keeps users and sessions in its database when DATABASE_URL is set; without it the app
// runs as a local desk with no sign-in.
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Loading, Note } from "@/components/ui";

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
  const data = await res.json().catch(() => null);
  if (!res.ok || data === null) throw new Error(data?.error ?? `The desk's server answered ${res.status}`);
  return data;
}

const clean = (path: string) => path.replace(/\/+$/, "") || "/";
/** Pages that need no account: the story, the guide and the sample hold no client data. */
const OPEN = ["/", "/login", "/signup", "/how", "/sample-audit"];
export const isOpen = (path: string) => OPEN.includes(clean(path));
/** Pages drawn without the app's frame. */
export const isBare = (path: string) => ["/", "/login", "/signup"].includes(clean(path));

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [enabled, setEnabled] = useState(false);
  const [ready, setReady] = useState(false);
  const [down, setDown] = useState<string | null>(null);
  const path = usePathname() ?? "/";
  const router = useRouter();
  const open = isOpen(path);

  const check = useCallback(() => {
    setDown(null);
    call("/api/auth/me")
      .then((d) => { setEnabled(!!d.enabled); setUser(d.user ?? null); setReady(true); })
      .catch((e) => setDown((e as Error).message));
  }, []);
  useEffect(check, [check]);

  const gated = ready && enabled && !user && !open;
  useEffect(() => {
    if (gated) router.replace(`/login?next=${encodeURIComponent(path + window.location.search)}`);
  }, [gated, path, router]);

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

  return (
    <AuthCtx.Provider value={{ user, enabled, ready, login, signup, logout }}>
      {open || (ready && !gated) ? children : down ? (
        <main id="main" style={{ minHeight: "100dvh", display: "grid", placeContent: "center", padding: 24, maxWidth: 620, margin: "0 auto" }}>
          <Note tone="bad" title="The desk cannot reach its server" action={<button type="button" className="btn sm" onClick={check}>Try again</button>}>
            <p>{down}. If you run Close Desk yourself, start the harness with <span className="code">make mcp</span>, then try again. Nothing has been lost.</p>
          </Note>
        </main>
      ) : <Loading mid label="Opening the desk" />}
    </AuthCtx.Provider>
  );
}

export const useAuth = () => useContext(AuthCtx);
