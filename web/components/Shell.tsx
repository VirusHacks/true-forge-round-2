"use client";

// The app frame: a strip of the ledger's own cloth with the main places, the alerts and the account, and the page under
// it. A review that is running, or waiting for an approval, stays visible from every page.
import * as Popover from "@radix-ui/react-popover";
import { Bell, BookOpen, Building2, Check, Clock, FileCheck2, Info, LayoutDashboard, LogOut, Rows3, Sparkle } from "lucide-react";
import { motion } from "motion/react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Dialog } from "@/components/Dialog";
import { BrandMark } from "@/components/icons";
import { Empty, Failed, initials, Loading } from "@/components/ui";
import { api, inr } from "@/lib/api";
import { isBare, useAuth } from "@/lib/auth";
import { clients, type NotificationItem, type NotificationsFeed } from "@/lib/clients";

const NAV = [
  { href: "/desk", label: "Overview", Icon: LayoutDashboard, match: (p: string) => p.startsWith("/desk") },
  { href: "/review", label: "Review", Icon: FileCheck2, match: (p: string) => p.startsWith("/review") },
  { href: "/reports", label: "Results", Icon: Rows3, match: (p: string) => p.startsWith("/report") },
  { href: "/clients", label: "Clients", Icon: Building2, match: (p: string) => p.startsWith("/clients") },
  { href: "/how", label: "How it works", Icon: BookOpen, match: (p: string) => p.startsWith("/how") || p.startsWith("/sample-audit") },
];

const KIND: Record<NotificationItem["kind"], { label: string; tag: string }> = {
  overdue: { label: "Overdue", tag: "bad" },
  due_soon_3: { label: "Due within 3 days", tag: "part" },
  due_soon_10: { label: "Coming up", tag: "" },
  missing_doc: { label: "Document missing", tag: "" },
  review_email: { label: "Email to read", tag: "" },
  stale_books: { label: "Monthly files due", tag: "" },
  msme1_window: { label: "Form MSME-1", tag: "part" },
};

const STORAGE = { neon: "Kept in the firm's database", sqlite: "Kept in this server's SQLite file", local: "Kept in this server's workspace folder" } as const;

/** What the desk is doing right now, for the pages that are not the review itself. */
function useLiveReview(on: boolean) {
  const [live, setLive] = useState<{ stage: string } | null>(null);
  useEffect(() => {
    if (!on) { setLive(null); return; }
    let alive = true, timer: ReturnType<typeof setTimeout>;
    const look = async () => {
      let busy = false;
      if (document.visibilityState === "visible") {
        const a = await api.active().catch(() => null);
        if (!alive) return;
        busy = !!a?.case && ["started", "computed", "verified"].includes(a.stage);
        setLive(busy ? { stage: a!.stage } : null);
      }
      timer = setTimeout(look, busy ? 4000 : 15000);
    };
    look();
    return () => { alive = false; clearTimeout(timer); };
  }, [on]);
  return live;
}

export default function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname() ?? "/";
  const bare = isBare(path);
  const { user, enabled, logout } = useAuth();
  const signedIn = !enabled || !!user;
  const [feed, setFeed] = useState<NotificationsFeed | null>(null);
  const [feedError, setFeedError] = useState<string | null>(null);
  const [bell, setBell] = useState(false);
  const live = useLiveReview(!bare && signedIn && !path.startsWith("/review"));

  const loadFeed = useCallback(() => {
    if (bare || !signedIn) return;
    clients.notifications().then((f) => { setFeed(f); setFeedError(null); }).catch((e) => setFeedError((e as Error).message));
  }, [bare, signedIn]);

  useEffect(() => {
    loadFeed();
    const id = setInterval(() => document.visibilityState === "visible" && loadFeed(), 30_000);
    window.addEventListener("cd:notifications-refresh", loadFeed);
    return () => { clearInterval(id); window.removeEventListener("cd:notifications-refresh", loadFeed); };
  }, [loadFeed]);

  if (bare) return <>{children}</>;
  const unread = feed?.unread ?? 0;

  return (
    <>
      <a href="#main" className="skip">Skip to the page</a>
      <header className="band on-cloth">
        <div className="band-in">
          <Link href="/desk" className="band-brand" aria-label="MSME Close Desk, overview">
            <BrandMark size={30} /><span className="band-name">Close Desk</span>
          </Link>
          <nav className="band-nav" aria-label="Main" data-tour="main-nav">
            {NAV.map(({ href, label, match }) => (
              <Link key={href} href={href} aria-current={match(path) ? "page" : undefined}>
                {label}
                {match(path) && <motion.span layoutId="band-thread" className="band-thread" transition={{ type: "spring", stiffness: 420, damping: 38 }} />}
              </Link>
            ))}
          </nav>
          <div className="band-end">
            {live && (
              <Link href="/review" className={`band-live ${live.stage === "verified" ? "ask" : ""}`}>
                <i className="band-dot" aria-hidden="true" />
                {live.stage === "verified" ? <>Approval <span className="long">waiting</span></> : <>Review <span className="long">running</span></>}
              </Link>
            )}
            {signedIn && (
              <button type="button" className="band-btn" data-tour="notif-bell" onClick={() => { setBell(true); loadFeed(); }}
                aria-label={feedError ? "Alerts, could not be checked" : `Alerts, ${unread} unread`}>
                <Bell size={18} aria-hidden="true" />
                {unread > 0 && <span className="band-count" aria-hidden="true">{unread}</span>}
              </button>
            )}
            <Account user={user} enabled={enabled} logout={logout} />
          </div>
        </div>
      </header>

      <div className="shell-body">{children}</div>

      <footer className="foot">
        <span>Payments and filings here are simulated. Nothing leaves this desk.</span>
        <Link href="/">About Close Desk</Link>
        <Link href="/how">How it works</Link>
      </footer>

      <nav className="tabbar" aria-label="Main">
        {NAV.map(({ href, label, Icon, match }) => (
          <Link key={href} href={href} aria-current={match(path) ? "page" : undefined}>
            <Icon size={20} aria-hidden="true" />{label === "How it works" ? "Guide" : label}
          </Link>
        ))}
      </nav>

      <Alerts open={bell} onClose={() => setBell(false)} feed={feed} error={feedError} reload={loadFeed} />
    </>
  );
}

function Account({ user, enabled, logout }: Pick<ReturnType<typeof useAuth>, "user" | "enabled" | "logout">) {
  if (enabled && !user) return <Link href="/login" className="band-btn">Sign in</Link>;
  return (
    <Popover.Root>
      <Popover.Trigger asChild>
        <button type="button" className="band-btn" aria-label={user ? `Account: ${user.firm || user.name}` : "This desk"}>
          <span className="band-who" aria-hidden="true">{user ? initials(user.firm || user.name || user.email) : "CD"}</span>
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content className="pop" align="end" sideOffset={8} collisionPadding={10}>
          <div className="menu-who">
            <b>{user ? user.firm || user.name : "Local desk"}</b>
            <span>{user ? user.email : "Running on this computer, with no sign-in"}</span>
          </div>
          <Popover.Close asChild><Link href="/" className="menu-item"><Info size={16} aria-hidden="true" />About Close Desk</Link></Popover.Close>
          <Popover.Close asChild><Link href="/sample-audit" className="menu-item"><Sparkle size={16} aria-hidden="true" />Sample audit</Link></Popover.Close>
          {user && <button type="button" className="menu-item" onClick={logout}><LogOut size={16} aria-hidden="true" />Sign out</button>}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

function Alerts({ open, onClose, feed, error, reload }: {
  open: boolean; onClose: () => void; feed: NotificationsFeed | null; error: string | null; reload: () => void;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState<string | null>(null);
  const items = feed?.items ?? [];

  async function act(n: NotificationItem, action: "ack" | "snooze") {
    setBusy(n.id);
    try {
      await clients.actNotification(n.client_id, n.id, action, 2);
      toast.success(action === "snooze" ? "Snoozed for 2 days" : "Marked as read");
      reload();
    } catch (e) {
      toast.error(`That alert could not be updated. ${(e as Error).message}`);
    } finally {
      setBusy(null);
    }
  }

  return (
    <Dialog open={open} onClose={onClose} width={460} flush title="Alerts"
      sub={feed ? `${feed.unread ? `${feed.unread} unread. ` : ""}${STORAGE[feed.storage] ?? ""}.` : undefined}>
      {error && <div style={{ padding: 18 }}><Failed what="Alerts" error={error} retry={reload} /></div>}
      {!feed && !error && <div style={{ padding: "0 22px" }}><Loading label="Checking every client" /></div>}
      {feed && items.length === 0 && (
        <div style={{ padding: "0 22px" }}>
          <Empty title="Nothing needs you">No overdue bills, close deadlines or missing certificates across your clients.</Empty>
        </div>
      )}
      <ul>
        {items.map((n) => {
          const k = KIND[n.kind] ?? { label: n.kind, tag: "" };
          return (
            <li key={n.id} className={`al-item ${n.status !== "unread" ? "seen" : ""}`}>
              <div className="al-top">
                <span className="row" style={{ gap: 8 }}><span className={`tag ${k.tag}`}>{k.label}</span>{n.client_name}</span>
                {n.amount > 0 && <span className="money">{inr(n.amount)}</span>}
              </div>
              <h3>{n.title}</h3>
              <p>{n.body}</p>
              <div className="al-act">
                <button type="button" className="btn sm" onClick={() => { onClose(); router.push(`/clients/view?id=${encodeURIComponent(n.client_id)}`); }}>Open client</button>
                {n.status === "unread" ? (
                  <>
                    <button type="button" className="btn sm quiet" disabled={busy === n.id} onClick={() => act(n, "snooze")}><Clock size={14} aria-hidden="true" />Snooze 2 days</button>
                    <button type="button" className="btn sm quiet" disabled={busy === n.id} onClick={() => act(n, "ack")}><Check size={14} aria-hidden="true" />Mark as read</button>
                  </>
                ) : <span className="dim" style={{ alignSelf: "center", fontSize: "var(--t-xs)" }}>{n.status === "snoozed" ? "Snoozed" : "Read"}</span>}
              </div>
            </li>
          );
        })}
      </ul>
    </Dialog>
  );
}
