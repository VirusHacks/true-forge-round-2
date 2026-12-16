// The few marks lucide does not have: the brand, the status seals and the three actors.

/** A cloth-bound account book tied with thread. */
export function BrandMark({ size = 30 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <path d="M5 8.5A2.5 2.5 0 0 1 7.5 6h17A2.5 2.5 0 0 1 27 8.5V26H5z" fill="#fff4dd" />
      <path d="M5 11.5h22" stroke="#9e1a16" strokeWidth="1.5" strokeDasharray="3 2" />
      <path d="M11 16.5h10M11 20h6.5" stroke="#9e1a16" strokeWidth="1.8" strokeLinecap="round" />
      <path d="M20.5 26c0-3.8 6.5-2.6 6.5-6.8" stroke="#f2a51e" strokeWidth="2.2" strokeLinecap="round" />
      <circle cx="20.5" cy="25.6" r="1.9" fill="#f2a51e" />
    </svg>
  );
}

const seal = { strokeWidth: 2, strokeLinecap: "round", strokeLinejoin: "round", fill: "none" } as const;

/** One seal per outcome. Shape and glyph differ, so the meaning never rests on colour alone. */
export function StatusIcon({ status, size = 18 }: { status: string; size?: number }) {
  const p = { width: size, height: size, viewBox: "0 0 18 18", "aria-hidden": true } as const;
  switch (status) {
    case "ALLOWED":
      return <svg {...p}><circle cx="9" cy="9" r="8.5" fill="var(--ok)" /><path d="m5.3 9.3 2.6 2.6 4.9-5.5" stroke="#fff" {...seal} /></svg>;
    case "DISALLOWED":
      return <svg {...p}><circle cx="9" cy="9" r="8.5" fill="var(--bad-mark)" /><path d="m6 6 6 6M12 6l-6 6" stroke="#fff" {...seal} /></svg>;
    case "PARTLY_DISALLOWED":
      return <svg {...p}><circle cx="9" cy="9" r="7.6" fill="#fff" stroke="var(--part)" strokeWidth="1.8" /><path d="M9 1.4a7.6 7.6 0 0 1 0 15.2z" fill="var(--part)" /></svg>;
    case "HELD":
      return <svg {...p}><circle cx="9" cy="9" r="7.6" fill="#fff" stroke="var(--hold)" strokeWidth="1.6" strokeDasharray="2.7 2.070" /><path d="M7.1 6.4v5.2M10.9 6.4v5.2" stroke="var(--hold)" {...seal} /></svg>;
    case "CAPITAL":
      return <svg {...p}><rect x="1" y="1" width="16" height="16" rx="3" fill="var(--cap-mark)" /><path d="M5 12.5v-4M9 12.5v-7M13 12.5v-5" stroke="#fff" {...seal} /></svg>;
    default:
      return <svg {...p}><circle cx="9" cy="9" r="7.6" fill="#fff" stroke="var(--out-mark)" strokeWidth="1.8" /><path d="M6 9h6" stroke="var(--out)" {...seal} /></svg>;
  }
}

export type Actor = "ai" | "code" | "person";

/** Who does this step: AI reads, code calculates, a person approves. */
export function ActorIcon({ actor, size = 18 }: { actor: Actor; size?: number }) {
  const p = { width: size, height: size, viewBox: "0 0 18 18", "aria-hidden": true } as const;
  if (actor === "ai")
    return <svg {...p}><circle cx="9" cy="9" r="8" fill="var(--thread)" /><path d="M5.2 7h7.6M5.2 10h5" stroke="#4a3000" {...seal} strokeWidth={1.8} /></svg>;
  if (actor === "code")
    return <svg {...p}><rect x="1" y="1" width="16" height="16" rx="2.5" fill="var(--ink)" /><path d="M5.2 6.6h7.6M5.2 11.4h7.6" stroke="#fff" {...seal} strokeWidth={1.8} /></svg>;
  return <svg {...p}><circle cx="9" cy="9" r="7.8" fill="none" stroke="var(--person)" strokeWidth="1.7" /><circle cx="9" cy="9" r="5.2" fill="var(--person)" /><path d="m6.8 9.2 1.6 1.6 2.9-3.3" stroke="#fff" {...seal} strokeWidth={1.6} /></svg>;
}
