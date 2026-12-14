"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect } from "react";
import { day } from "@/lib/api";
import { useReport } from "@/lib/report";

const TABS: [string, string][] = [
  ["/clients", "Clients"],
  ["/", "Overview"],
  ["/review", "Run a review"],
  ["/suppliers", "Suppliers"],
  ["/todo", "To do"],
  ["/audit", "Audit pack"],
  ["/how", "How it works"],
];

export default function TopNav() {
  const path = usePathname();
  const { runs, report, pick, refresh } = useReport();
  useEffect(() => { if (path !== "/review" && path !== "/how" && !path.startsWith("/clients")) refresh(); }, [path, refresh]);
  const reviewPage = path === "/review" || path === "/how" || path.startsWith("/clients");
  return (
    <header className="topnav">
      <Link href="/" className="wordmark">
        MSME Close Desk
        <small>{path.startsWith("/clients") ? "MSME payments, all year" : report?.config.company?.name ?? "Year-end supplier review"}</small>
      </Link>
      <nav aria-label="Sections">
        {TABS.map(([href, label]) => (
          <Link key={href} href={href} className="tab"
            aria-current={path === href || (href !== "/" && path.startsWith(`${href}/`)) ? "page" : undefined}>{label}</Link>
        ))}
      </nav>
      {!reviewPage && runs.length > 0 && (
        <label className="picker">
          <span>Review</span>
          <select value={report?.id ?? ""} onChange={(e) => pick(e.target.value)}>
            {report && !runs.some((r) => r.id === report.id) && (
              <option value={report.id}>{report.case_id} · {day(report.updated_at)} {report.updated_at?.slice(11, 16)}</option>
            )}
            {runs.map((r) => (
              <option key={r.id} value={r.id}>
                {r.case_id ?? r.case} · {day(r.updated_at)} {r.updated_at?.slice(11, 16)}
                {r.stage === "released" ? " · approved" : " · awaiting approval"}
              </option>
            ))}
          </select>
        </label>
      )}
    </header>
  );
}
