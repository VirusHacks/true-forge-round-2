"use client";

// Which review the client pages show: the one picked in the top bar (kept across pages), else the newest verified one.
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { reports, type Report, type RunSummary } from "@/lib/api";

type Ctx = {
  runs: RunSummary[];
  report: Report | null;
  error: string | null;
  loading: boolean;
  pick: (id: string) => void;
  refresh: () => void;
};

const ReportCtx = createContext<Ctx>({ runs: [], report: null, error: null, loading: true, pick: () => {}, refresh: () => {} });

export function ReportProvider({ children }: { children: React.ReactNode }) {
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback((id?: string) => {
    setLoading(true);
    reports.report(id)
      .then((r) => { setReport(r); setError(null); })
      .catch((e) => { setReport(null); setError((e as Error).message); })
      .finally(() => setLoading(false));
  }, []);

  const refresh = useCallback(() => {
    reports.runs().then(setRuns).catch(() => setRuns([]));
    load(window.localStorage.getItem("msme-review") ?? undefined);
  }, [load]);

  useEffect(() => {
    const fromUrl = new URLSearchParams(window.location.search).get("run");
    if (fromUrl) window.localStorage.setItem("msme-review", fromUrl);
    const saved = fromUrl ?? window.localStorage.getItem("msme-review") ?? undefined;
    reports.runs().then(setRuns).catch(() => setRuns([]));
    load(saved);
  }, [load]);

  const pick = (id: string) => {
    window.localStorage.setItem("msme-review", id);
    load(id);
  };

  return <ReportCtx.Provider value={{ runs, report, error, loading, pick, refresh }}>{children}</ReportCtx.Provider>;
}

export const useReport = () => useContext(ReportCtx);
