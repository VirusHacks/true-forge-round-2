"use client";

// Sign in and create an account: one form, two modes. The closed account book on one side, ruled paper with the form on the other.
import { CircleAlert, Eye, EyeOff } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { BrandMark } from "@/components/icons";
import { useAuth } from "@/lib/auth";

type Mode = "login" | "signup";
type Field = "name" | "firm" | "email" | "password";
const KEEP = "cd:auth-email";                         // the email follows you between sign-in and sign-up, in this tab only

/** Only a path on this site: never "//elsewhere" or a full address. */
function next() {
  const n = new URLSearchParams(window.location.search).get("next");
  return n && n.startsWith("/") && !n.startsWith("//") && !n.startsWith("/\\") ? n : "/desk";
}

function check(mode: Mode, f: Record<Field, string>): Partial<Record<Field, string>> {
  const e: Partial<Record<Field, string>> = {};
  if (mode === "signup" && !f.name.trim()) e.name = "Enter your name.";
  if (mode === "signup" && !f.firm.trim()) e.firm = "Enter your firm's name.";
  if (!f.email.trim()) e.email = "Enter your email address.";
  else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(f.email.trim())) e.email = "Enter an email address like name@firm.in.";
  if (!f.password) e.password = mode === "login" ? "Enter your password." : "Choose a password of at least 8 characters.";
  else if (mode === "signup" && f.password.length < 8) e.password = `Use at least 8 characters. This one has ${f.password.length}.`;
  return e;
}

/** The server's own words, put beside the field they are about. */
function place(message: string): Field | null {
  if (/valid email|already exists/i.test(message)) return "email";
  if (/password of at least/i.test(message)) return "password";
  if (/name/i.test(message) && /firm/i.test(message)) return "name";
  return null;
}

export default function AuthForm({ mode }: { mode: Mode }) {
  const { login, signup, user, enabled, ready } = useAuth();
  const router = useRouter();
  const [f, setF] = useState<Record<Field, string>>({ name: "", firm: "", email: "", password: "" });
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});
  const [failed, setFailed] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [shown, setShown] = useState(false);
  const [carry, setCarry] = useState("");
  const form = useRef<HTMLFormElement>(null);
  const alertRef = useRef<HTMLDivElement>(null);
  const login_ = mode === "login";

  useEffect(() => { if (ready && (user || !enabled)) router.replace(next()); }, [ready, user, enabled, router]);
  useEffect(() => {
    let kept = "";
    try { kept = sessionStorage.getItem(KEEP) ?? ""; } catch { /* storage may be blocked; the field starts empty */ }
    if (kept) setF((x) => (x.email ? x : { ...x, email: kept }));
    setCarry(window.location.search.includes("next=") ? `?next=${encodeURIComponent(new URLSearchParams(window.location.search).get("next") ?? "")}` : "");
  }, []);

  const set = (k: Field, v: string) => {
    setF((x) => ({ ...x, [k]: v }));
    if (errors[k]) setErrors((x) => ({ ...x, [k]: undefined }));
    if (k === "email") { try { sessionStorage.setItem(KEEP, v); } catch { /* not kept, nothing else changes */ } }
  };

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    const found = check(mode, f);
    setErrors(found);
    setFailed(null);
    const first = (Object.keys(found) as Field[])[0];
    if (first) { form.current?.querySelector<HTMLInputElement>(`[name="${first}"]`)?.focus(); return; }
    setBusy(true);
    try {
      if (login_) await login(f.email.trim(), f.password);
      else await signup({ ...f, email: f.email.trim(), name: f.name.trim(), firm: f.firm.trim() });
      try { sessionStorage.removeItem(KEEP); } catch { /* nothing to clear */ }
      router.replace(next());
    } catch (err) {
      const message = (err as Error).message, at = place(message);
      if (at) { setErrors({ [at]: message }); form.current?.querySelector<HTMLInputElement>(`[name="${at}"]`)?.focus(); }
      else { setFailed(message); requestAnimationFrame(() => alertRef.current?.focus()); }
      setBusy(false);
    }
  }

  const input = (k: Field, label: string, props: React.InputHTMLAttributes<HTMLInputElement>, hint?: string) => (
    <div className="au-field">
      <label htmlFor={`au-${k}`}>{label}</label>
      {hint && <small id={`au-${k}-hint`}>{hint}</small>}
      <input id={`au-${k}`} name={k} className="input" value={f[k]} onChange={(e) => set(k, e.target.value)} aria-invalid={!!errors[k] || undefined}
        aria-describedby={[hint && `au-${k}-hint`, errors[k] && `au-${k}-err`].filter(Boolean).join(" ") || undefined} {...props} />
      {errors[k] && <p className="au-err" id={`au-${k}-err`}><CircleAlert size={15} aria-hidden="true" />{errors[k]}</p>}
    </div>
  );

  return (
    <main id="main" className="au">
      <section className="au-cover on-cloth" aria-label="Close Desk">
        <Link href="/" className="au-brand"><BrandMark size={38} /><span>Close Desk</span></Link>
        <p className="au-inside">Inside: your clients, their year‑end reviews, and every approval waiting for you.</p>
      </section>

      <section className="au-main">
        <form ref={form} className="au-form sheet" onSubmit={submit} noValidate aria-busy={busy} aria-labelledby="au-title">
          <h1 id="au-title">{login_ ? "Sign in" : "Create an account"}</h1>
          <p className="au-switch">
            {login_ ? <>New here? <Link href={`/signup${carry}`}>Create an account</Link></> : <>Already have one? <Link href={`/login${carry}`}>Sign in</Link></>}
          </p>
          {!login_ && input("name", "Your name", { autoComplete: "name", autoFocus: true })}
          {!login_ && input("firm", "Firm", { autoComplete: "organization" })}
          {input("email", "Email", { type: "email", autoComplete: "email", inputMode: "email", autoFocus: login_, spellCheck: false })}
          <div className="au-field">
            <label htmlFor="au-password">Password</label>
            {!login_ && <small id="au-password-hint">At least 8 characters.</small>}
            <div className="au-pw">
              <input id="au-password" name="password" className="input" type={shown ? "text" : "password"} value={f.password} onChange={(e) => set("password", e.target.value)}
                autoComplete={login_ ? "current-password" : "new-password"} aria-invalid={!!errors.password || undefined}
                aria-describedby={[!login_ && "au-password-hint", errors.password && "au-password-err"].filter(Boolean).join(" ") || undefined} />
              <button type="button" className="au-eye" aria-pressed={shown} aria-controls="au-password" onClick={() => setShown(!shown)}>
                {shown ? <EyeOff size={17} aria-hidden="true" /> : <Eye size={17} aria-hidden="true" />}{shown ? "Hide" : "Show"}<span className="sr"> password</span>
              </button>
            </div>
            {errors.password && <p className="au-err" id="au-password-err"><CircleAlert size={15} aria-hidden="true" />{errors.password}</p>}
          </div>

          {failed && <div className="au-failed" role="alert" tabIndex={-1} ref={alertRef}><CircleAlert size={18} aria-hidden="true" /><p>{failed}</p></div>}

          <button className="btn primary lg wide" aria-disabled={busy || undefined}>
            {busy ? <><span className="spin" aria-hidden="true" />{login_ ? "Signing in" : "Creating your account"}</> : login_ ? "Sign in" : "Create account"}
          </button>
          {!login_ && <p className="au-note">Your clients, uploads and reviews are visible only to your account. Prepared cases are shared.</p>}
        </form>
        <nav className="au-out" aria-label="Without an account">
          <Link href="/">Read the story</Link>
          <Link href="/sample-audit">See a finished review</Link>
        </nav>
      </section>
    </main>
  );
}
