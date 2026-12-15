"use client";

// The app frame: sidebar separating Year-End Review and All-Year Clients, plus a live Notification Bell
// backed by Neon Postgres (or local workspace state) so overdue MSME bills and missing docs are never missed.
import {
  AlertTriangle,
  BarChart3,
  Bell,
  Building2,
  Check,
  Clock,
  FileCheck2,
  HelpCircle,
  Home as HomeIcon,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { initials, short } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { clients, type NotificationItem, type NotificationsFeed } from "@/lib/clients";

const NAV: { group: string; items: { href: string; label: string; Icon: typeof HomeIcon; match: (p: string) => boolean }[] }[] = [
  { group: "", items: [{ href: "/", label: "Home", Icon: HomeIcon, match: (p) => p === "/" }] },
  {
    group: "Year-end review",
    items: [
      { href: "/review", label: "New review", Icon: FileCheck2, match: (p) => p.startsWith("/review") },
      { href: "/reports", label: "Results", Icon: BarChart3, match: (p) => p.startsWith("/report") },
    ],
  },
  {
    group: "All year",
    items: [{ href: "/clients", label: "Clients", Icon: Building2, match: (p) => p.startsWith("/clients") }],
  },
  {
    group: "",
    items: [{ href: "/how", label: "How it works", Icon: HelpCircle, match: (p) => p.startsWith("/how") }],
  },
];

const KIND_BADGE: Record<NotificationItem["kind"], { label: string; cls: string }> = {
  overdue: { label: "Overdue", cls: "b-bad" },
  due_soon_3: { label: "Due ≤ 3d", cls: "b-hold" },
  due_soon_10: { label: "Upcoming", cls: "b-brand" },
  missing_doc: { label: "Missing doc", cls: "b-cap" },
  review_email: { label: "Read email", cls: "b-brand" },
  stale_books: { label: "Monthly sync", cls: "b-out" },
  msme1_window: { label: "Form MSME-1", cls: "b-hold" },
};

const BARE = ["/login", "/signup"];

export default function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname() ?? "/";
  const router = useRouter();
  const { user, enabled, logout } = useAuth();
  const [feed, setFeed] = useState<NotificationsFeed | null>(null);
  const [bellOpen, setBellOpen] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const isBare = BARE.some((b) => path.startsWith(b));

  const loadFeed = useCallback(() => {
    if (isBare || (enabled && !user)) return;
    clients.notifications().then(setFeed).catch(() => {});
  }, [isBare, enabled, user]);

  useEffect(() => {
    loadFeed();
    const id = setInterval(loadFeed, 30_000);
    const onRefresh = () => loadFeed();
    window.addEventListener("cd:notifications-refresh", onRefresh);
    return () => {
      clearInterval(id);
      window.removeEventListener("cd:notifications-refresh", onRefresh);
    };
  }, [loadFeed]);

  useEffect(() => {
    if (!bellOpen) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setBellOpen(false); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [bellOpen]);

  async function act(item: NotificationItem, action: "ack" | "snooze") {
    setBusyId(item.id);
    try {
      await clients.actNotification(item.client_id, item.id, action, 2);
      toast.success(action === "snooze" ? "Snoozed for 2 days" : "Marked as acknowledged");
      loadFeed();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusyId(null);
    }
  }

  if (isBare) return <>{children}</>;

  const unread = feed?.unread ?? 0;
  const critical = feed?.critical ?? 0;
  const items = feed?.items ?? [];

  return (
    <div className="shell">
      <aside className="side" aria-label="Main" data-tour="sidebar-nav">
        <Link href="/" className="brand">
          <span className="brand-mark">CD</span>
          <span><b>MSME Close Desk</b><small>s.37(2)(g) · MSMED s.15/16</small></span>
        </Link>

        <button
          type="button"
          className="side-bell"
          data-tour="notif-bell"
          onClick={() => { setBellOpen(true); loadFeed(); }}
          aria-label={`Alerts (${unread} unread)`}
        >
          <Bell size={17} strokeWidth={2} aria-hidden="true" />
          <span>Alerts</span>
          <span className={`bell-count ${critical > 0 || unread > 0 ? "hot" : ""}`}>{unread}</span>
        </button>

        {NAV.map((g, gi) => (
          <nav key={gi} aria-label={g.group || undefined}>
            {g.group && <div className="side-group">{g.group}</div>}
            {g.items.map(({ href, label, Icon, match }) => (
              <Link key={href} href={href} className="side-link" aria-current={match(path) ? "page" : undefined}>
                <Icon size={18} strokeWidth={1.9} aria-hidden="true" />
                {label}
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

      {bellOpen && (
        <div
          className="overlay"
          style={{ background: "rgba(15, 29, 44, 0.35)", zIndex: 70 }}
          onClick={() => setBellOpen(false)}
        />
      )}
      <aside
        className={`drawer ${bellOpen ? "open" : ""}`}
        style={{ zIndex: 75, width: "min(460px, 96vw)" }}
        aria-label="Automated alerts"
        aria-hidden={!bellOpen}
      >
        <header>
          <div>
            <b>Automated Alerts {unread > 0 ? `(${unread} unread)` : ""}</b>
            <small>
              Auto-escalated from live client checks · {feed?.storage === "neon" ? "Synced to Neon Postgres" : "Local workspace store"}
            </small>
          </div>
          <button type="button" className="btn sm" onClick={() => setBellOpen(false)} aria-label="Close alerts">
            <X size={15} /> Close
          </button>
        </header>
        {items.length === 0 ? (
          <div className="empty-state" style={{ margin: "auto" }}>
            <Check size={28} style={{ color: "var(--ok)", marginBottom: 8 }} />
            <h3>All clear across every client</h3>
            <p>No overdue bills, upcoming deadlines, or missing certificates right now.</p>
          </div>
        ) : (
          <ul className="notif-list">
            {items.map((n) => {
              const b = KIND_BADGE[n.kind] ?? { label: n.kind, cls: "b-out" };
              return (
                <li
                  key={n.id}
                  className={`notif-item sev-${n.severity} ${n.status !== "unread" ? "is-acked" : ""}`}
                >
                  <div className="notif-head">
                    <span className="row" style={{ gap: 6 }}>
                      <span className={`badge ${b.cls}`}>
                        {n.severity === "critical" && <AlertTriangle size={11} aria-hidden="true" />}
                        {b.label}
                      </span>
                      <span>{n.client_name}</span>
                    </span>
                    {n.amount > 0 && <b className="num">{short(n.amount)}</b>}
                  </div>
                  <b>{n.title}</b>
                  <p>{n.body}</p>
                  <div className="notif-actions">
                    <button
                      type="button"
                      className="btn sm primary"
                      onClick={() => {
                        setBellOpen(false);
                        router.push(`/clients/view?id=${encodeURIComponent(n.client_id)}`);
                      }}
                    >
                      Open client →
                    </button>
                    {n.status === "unread" && (
                      <>
                        <button
                          type="button"
                          className="btn sm"
                          disabled={busyId === n.id}
                          onClick={() => act(n, "snooze")}
                        >
                          <Clock size={12} aria-hidden="true" /> Snooze 2d
                        </button>
                        <button
                          type="button"
                          className="btn sm ghost"
                          disabled={busyId === n.id}
                          onClick={() => act(n, "ack")}
                        >
                          <Check size={12} aria-hidden="true" /> Got it
                        </button>
                      </>
                    )}
                    {n.status === "snoozed" && <span className="chip">Snoozed</span>}
                    {n.status === "acked" && <span className="chip">Acknowledged</span>}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </aside>
    </div>
  );
}
