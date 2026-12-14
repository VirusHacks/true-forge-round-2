"use client";

// The app frame: a sidebar that separates the two jobs (a year-end review of a whole ZIP, and each client all year),
// the signed-in firm at the bottom, and the page on the right.
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { initials } from "@/components/ui";

const I = {
  home: "M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z",
  review: "M4 4h10l6 6v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1zm9 0v6h6M8 14l2.5 2.5L16 11",
  reports: "M4 20V10m6 10V4m6 16v-7m4 7H2",
  clients: "M16 19v-1a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v1M9 10a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zm13 9v-1a4 4 0 0 0-3-3.8M16 3.2a3.5 3.5 0 0 1 0 6.6",
  how: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zm0-5v.01M12 13a2 2 0 1 0-2-2",
};

function Icon({ d }: { d: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={d} />
    </svg>
  );
}

const NAV: { group: string; items: [string, string, string, (p: string) => boolean][] }[] = [
  { group: "", items: [["/", "Home", I.home, (p) => p === "/"]] },
  { group: "Year-end review", items: [
    ["/review", "New review", I.review, (p) => p.startsWith("/review")],
    ["/reports", "Results", I.reports, (p) => p.startsWith("/report")],
  ] },
  { group: "All year", items: [["/clients", "Clients", I.clients, (p) => p.startsWith("/clients")]] },
  { group: "", items: [["/how", "How it works", I.how, (p) => p.startsWith("/how")]] },
];

const BARE = ["/login", "/signup"];

export default function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname() ?? "/";
  const { user, enabled, logout } = useAuth();
  if (BARE.some((b) => path.startsWith(b))) return <>{children}</>;
  return (
    <div className="shell">
      <aside className="side" aria-label="Main">
        <Link href="/" className="brand">
          <span className="brand-mark">CD</span>
          <span><b>MSME Close Desk</b><small>s.37(2)(g) · MSMED s.15/16</small></span>
        </Link>
        {NAV.map((g, gi) => (
          <nav key={gi} aria-label={g.group || undefined}>
            {g.group && <div className="side-group">{g.group}</div>}
            {g.items.map(([href, label, icon, match]) => (
              <Link key={href} href={href} className="side-link" aria-current={match(path) ? "page" : undefined}>
                <Icon d={icon} />{label}
              </Link>
            ))}
          </nav>
        ))}
        <div className="side-foot">
          {user ? (
            <div className="who">
              <span className="avatar">{initials(user.firm || user.name || user.email)}</span>
              <span style={{ minWidth: 0 }}>
                <b>{user.firm || user.name}</b>
                <small>{user.email}</small><br />
                <button onClick={logout}>Sign out</button>
              </span>
            </div>
          ) : (
            <small>{enabled ? <Link href="/login" style={{ color: "#c9d3e0" }}>Sign in</Link> : "Local mode · no sign-in"}</small>
          )}
        </div>
      </aside>
      <div className="main">{children}</div>
    </div>
  );
}
