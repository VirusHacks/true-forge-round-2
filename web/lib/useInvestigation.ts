"use client";

// Follows one review while it runs. One poll carries everything; on a failed poll the last picture stays and the next
// try waits longer. Nothing is paced or delayed: what is on screen is what TrueForge and the harness have reported.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, type Activity, type FeedEvent, type Investigation, type RunState } from "@/lib/api";
import { buildView, mergeFeed, type View } from "@/lib/investigation";

const WAITS = [3000, 6000, 12000, 15000];

export type Live = {
  view: View; activity: Activity | null; events: FeedEvent[]; brief: Investigation | null; run: RunState | null;
  /** Events numbered above this arrived while you were watching, so they may move. */
  seen: number; offline: string | null; skew: number; ready: boolean; refresh: () => void;
};

export function useInvestigation({ runId = null, on = true, starting = false }: { runId?: string | null; on?: boolean; starting?: boolean }): Live {
  const [activity, setActivity] = useState<Activity | null>(null);
  const [feed, setFeed] = useState<{ epoch: string | null; events: FeedEvent[] }>({ epoch: null, events: [] });
  const [brief, setBrief] = useState<Investigation | null>(null);
  const [run, setRun] = useState<RunState | null>(null);
  const [offline, setOffline] = useState<string | null>(null);
  const [skew, setSkew] = useState(0);
  const [ready, setReady] = useState(false);
  const [seen, setSeen] = useState(Infinity);
  const feedRef = useRef(feed);
  const kick = useRef<() => void>(() => {});
  const refresh = useCallback(() => kick.current(), []);

  useEffect(() => {
    if (!on) return;
    const stop = new AbortController();
    let timer: ReturnType<typeof setTimeout>, fails = 0, first = true, busy = false, again = false;
    const look = async () => {
      if (busy) { again = true; return; }
      busy = true; clearTimeout(timer);
      let wait = 1000;
      try {
        const held = feedRef.current;
        const a = await api.activity({ run: runId, since: held.events.length, epoch: held.epoch }, stop.signal);
        const merged = mergeFeed(held, a.feed);
        if (merged !== held) { feedRef.current = merged; setFeed(merged); }
        if (first) { first = false; setSeen(merged.events.length); }
        setActivity(a); setSkew(a.now * 1000 - Date.now()); setOffline(null); setReady(true); fails = 0;
        const last = merged.events.filter((e) => e.kind === "turn").at(-1);
        const over = (!!a.released && !!a.filed) || (!!last && ["done", "cancelled", "error"].includes((last as { status: string }).status));
        if (a.run && !a.active) wait = 0;                          // a past review does not change
        else if (a.stage === "new" && !a.starting) wait = 2500;
        else if (over) wait = 8000;
        else if (document.visibilityState !== "visible") wait = 4000;
      } catch (e) {
        if (stop.signal.aborted) return;
        setReady(true);
        setOffline((e as Error).message);
        wait = e instanceof ApiError && e.status === 404 ? 0 : WAITS[Math.min(fails++, WAITS.length - 1)];
      } finally {
        busy = false;
      }
      if (stop.signal.aborted) return;
      if (again) { again = false; look(); } else if (wait) timer = setTimeout(look, wait);
    };
    feedRef.current = { epoch: null, events: [] };
    setFeed(feedRef.current); setActivity(null); setBrief(null); setRun(null); setReady(false); setSeen(Infinity); setOffline(null);
    kick.current = look;
    look();
    const wake = () => { if (document.visibilityState === "visible") look(); };
    document.addEventListener("visibilitychange", wake);
    return () => { stop.abort(); clearTimeout(timer); document.removeEventListener("visibilitychange", wake); };
  }, [on, runId]);

  // Why each supplier is flagged, its files, and its facts once recorded: asked for again only when something changed.
  const briefKey = activity?.run ? `${activity.run}|${activity.recorded.length}|${activity.stage}` : "";
  useEffect(() => {
    if (!briefKey) { setBrief(null); return; }
    const stop = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const ask = (n = 0) => api.investigation(runId, stop.signal).then(setBrief).catch(() => { if (!stop.signal.aborted && n < 4) timer = setTimeout(() => ask(n + 1), WAITS[Math.min(n, 3)]); });
    ask();
    return () => { stop.abort(); clearTimeout(timer); };
  }, [briefKey, runId]);

  // The verified result, once there is one. A new set of facts after a check has a new seal, so it is read again.
  const resultKey = activity && activity.active && ["verified", "released"].includes(activity.stage) ? `${activity.hash}|${!!activity.released}|${!!activity.filed}` : "";
  useEffect(() => {
    if (!resultKey) { setRun(null); return; }
    const stop = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const ask = (n = 0) => api.run(stop.signal).then(setRun).catch(() => { if (!stop.signal.aborted && n < 4) timer = setTimeout(() => ask(n + 1), WAITS[Math.min(n, 3)]); });
    ask();
    return () => { stop.abort(); clearTimeout(timer); };
  }, [resultKey]);

  const view = useMemo(() => buildView(activity, feed.events, brief, starting), [activity, feed, brief, starting]);
  return { view, activity, events: feed.events, brief, run, seen, offline, skew, ready, refresh };
}
