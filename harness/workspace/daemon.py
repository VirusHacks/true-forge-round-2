"""The year-round loop: read the intake mailbox, sync Tally, check each client, send what is due.

  python -m harness.workspace.daemon            # runs until stopped (make watch)
  python -m harness.workspace.daemon --once     # one round, e.g. from cron

Each round, for every client: take in new email; sync Tally when it is enabled and due; re-check when anything came in
or the last check is from an earlier day or older than an hour; then send the alert and weekly emails that are due.
"""

from __future__ import annotations

import argparse
import threading
import time
from datetime import datetime

from harness.workspace import check, connectors, mailbox, notify
from harness.workspace.store import Workspace, all_workspaces, now


def _due(last: str | None, hours: float) -> bool:
    if not last:
        return True
    return (now() - datetime.fromisoformat(last)).total_seconds() >= hours * 3600


def round_for(ws: Workspace, mail_results: list[dict]) -> dict:
    out: dict = {"client": ws.id}
    s = ws.settings
    if s["tally"].get("enabled") and _due(s["tally"].get("last_attempt"), s["tally"]["every_hours"]):
        rec = connectors.tally_sync(ws)
        out["tally"] = rec["status"]
    status = ws.status()
    last_ingest = (ws.ingests(1) or [{}])[0].get("at")
    stale = (status is None or status["checked_at"][:10] != now().date().isoformat()
             or _due(status["checked_at"], 1) or (last_ingest and last_ingest > status["checked_at"]))
    if stale or any(r.get("client") == ws.id for r in mail_results):
        status = check.run_check(ws)
        out["checked"] = True
    out["sent"] = notify.run_notifications(ws, status)
    return out


def one_round() -> list[dict]:
    mail: list[dict] = []
    results: list[dict] = []
    try:
        mail = mailbox.poll()
    except Exception as e:  # noqa: BLE001 - the mailbox being down must not stop the checks
        results.append({"mail_error": f"{e.__class__.__name__}: {e}"})
    if mail:
        results.append({"mail": mail})
    for ws in all_workspaces():
        try:
            results.append(round_for(ws, mail))
        except Exception as e:  # noqa: BLE001 - one client's problem must not stop the others
            results.append({"client": ws.id, "error": f"{e.__class__.__name__}: {e}"})
    return results


def start_in_background(every: int, stop: threading.Event | None = None, delay: float = 15) -> threading.Thread:
    """Run rounds forever in a daemon thread of the calling process (the harness server, on AWS). Errors are printed
    and the loop carries on; a round never overlaps the next."""
    stop = stop or threading.Event()

    def loop() -> None:
        stop.wait(delay)                    # let the server finish starting
        while not stop.is_set():
            try:
                for r in one_round():
                    if r.get("error") or r.get("mail_error") or r.get("checked") or r.get("tally"):
                        print(now().strftime("%H:%M:%S"), "workspace round:", r, flush=True)
            except Exception as e:  # noqa: BLE001 - the loop must survive anything a round throws
                print("workspace round failed:", e.__class__.__name__, e, flush=True)
            stop.wait(every)
    t = threading.Thread(target=loop, name="workspace-loop", daemon=True)
    t.start()
    return t


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--every", type=int, default=120, help="seconds between rounds")
    args = ap.parse_args()
    print(f"watching {len(all_workspaces())} client(s); mailbox {'on' if mailbox.configured() else 'off (no IMAP_*)'}")
    while True:
        for r in one_round():
            if r.get("error") or r.get("mail_error") or r.get("checked") or r.get("tally") or r.get("mail") or any(
                    "name" in s for s in r.get("sent", [])):
                print(now().strftime("%H:%M:%S"), r, flush=True)
        if args.once:
            return
        time.sleep(args.every)


if __name__ == "__main__":
    main()
