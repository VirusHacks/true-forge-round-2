"use client";

// Sign in and create an account: one form, two modes.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuth } from "@/lib/auth";

export default function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const { login, signup, user, enabled, ready } = useAuth();
  const router = useRouter();
  const [f, setF] = useState({ email: "", password: "", name: "", firm: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const next = () => {
    const n = new URLSearchParams(window.location.search).get("next");
    return n && n.startsWith("/") && !n.startsWith("//") ? n : "/";
  };

  useEffect(() => { if (ready && (user || !enabled)) router.replace(next()); }, [ready, user, enabled, router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "login") await login(f.email, f.password);
      else await signup(f);
      router.replace(next());
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <main className="auth">
      <section className="auth-side">
        <div className="brand" style={{ padding: 0 }}>
          <span className="brand-mark">CD</span>
          <span><b>MSME Close Desk</b><small>for chartered accountants</small></span>
        </div>
        <div>
          <h2>Year-end MSME review in minutes, with every rupee traced to its page.</h2>
          <ul>
            <li>s.37(2)(g) disallowance and the tax-audit schedule</li>
            <li>MSMED s.16 interest and the MSME-1 return</li>
            <li>Each client checked all year, with alerts before a due date passes</li>
          </ul>
        </div>
        <small style={{ color: "#6f8199" }}>Built on TrueForge · every action approved by a person</small>
      </section>
      <section className="auth-main">
        <form className="auth-card" onSubmit={submit}>
          <div>
            <h1>{mode === "login" ? "Sign in" : "Create your firm's account"}</h1>
            <p className="muted" style={{ marginTop: 4 }}>
              {mode === "login" ? <>New here? <Link href="/signup">Create an account</Link></> : <>Already have one? <Link href="/login">Sign in</Link></>}
            </p>
          </div>
          {mode === "signup" && (
            <>
              <label className="field">Your name<input className="input" required autoFocus value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Priya Sharma" /></label>
              <label className="field">Firm<input className="input" required value={f.firm} onChange={(e) => setF({ ...f, firm: e.target.value })} placeholder="Sharma & Associates, Chartered Accountants" /></label>
            </>
          )}
          <label className="field">Email<input className="input" type="email" required autoFocus={mode === "login"} autoComplete="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></label>
          <label className="field">Password {mode === "signup" && <small>at least 8 characters</small>}
            <input className="input" type="password" required minLength={mode === "signup" ? 8 : undefined} autoComplete={mode === "login" ? "current-password" : "new-password"}
              value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></label>
          {error && <div className="alert bad" role="alert"><span>⚠</span>{error}</div>}
          <button className="btn primary lg" disabled={busy}>{busy ? <><span className="spinner" style={{ borderTopColor: "#fff" }} /> {mode === "login" ? "Signing in…" : "Creating…"}</> : mode === "login" ? "Sign in" : "Create account"}</button>
          {mode === "signup" && <small className="muted">Your clients, uploads and reviews are visible only to your account. Prepared demo cases are shared.</small>}
        </form>
      </section>
    </main>
  );
}
