"""DATABASE_URL=sqlite:///...: sign-in, sessions, ownership and synced notifications on a local SQLite file."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from domains.msme_43bh.generator import client_demo
from harness import auth
from harness.workspace import check, intake, ops, store
from harness.workspace.store import IST

T = date(2026, 12, 14)


@pytest.fixture
def sqlite_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db = tmp_path / "data" / "closedesk.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db}")
    monkeypatch.setenv("HARNESS_WORKSPACES_DIR", str(tmp_path / "cases" / "workspaces"))
    monkeypatch.setenv("HARNESS_OCR_CACHE_DIR", str(tmp_path / "ocr_cache"))
    monkeypatch.setenv("HARNESS_OCR", "cache_only")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.setattr(auth, "_store", None)
    monkeypatch.setattr(ops, "_pg_ready", False)
    yield db
    if auth._store is not None and auth._store.conn is not None:
        auth._store.conn.close()
    auth._store = None


def test_sqlite_url_forms(tmp_path: Path) -> None:
    assert auth.is_sqlite("sqlite:///data/closedesk.db") and not auth.is_sqlite("postgresql://x")
    assert auth.sqlite_path(f"sqlite:///{tmp_path}/a.db") == tmp_path / "a.db"
    assert auth.sqlite_path(f"sqlite:////{str(tmp_path).lstrip('/')}/a.db") == tmp_path / "a.db"
    rel = auth.sqlite_path("sqlite:///data/closedesk.db")
    assert rel.is_absolute() and rel.parts[-2:] == ("data", "closedesk.db")


def test_postgres_sql_is_rewritten_for_sqlite() -> None:
    sql, args = auth.to_sqlite("select id::text from t where a = %s and b = any(%s) and c > now()", ("x", ["p", "q"]))
    assert sql == "select id from t where a = ? and b in (?, ?) and c > now()" and args == ["x", "p", "q"]
    sql, args = auth.to_sqlite("where not (k = any(%s))", ([],))
    assert sql == "where not (k in (NULL))" and args == []
    sql, _ = auth.to_sqlite("values (%s, now() + %s * interval '1 day')", ("t", 30))
    assert sql == "values (?, now_plus_days(?))"


def test_sign_up_sign_in_session_and_ownership(sqlite_db: Path) -> None:
    s = auth.store()
    user = s.create_user("a@firm.example", "correct horse", "A", "Firm A")
    assert sqlite_db.exists()
    row = s.user_by_email("a@firm.example")
    assert row["id"] == user["id"] and auth.check_password("correct horse", row["pw"])
    token = s.new_session(user["id"])
    assert s.user_for(token)["email"] == "a@firm.example"
    s.claim("client", "zenith", user["id"])
    s.claim("client", "zenith", user["id"])                  # on conflict do nothing
    assert s.owner_map()[("client", "zenith")] == user["id"]
    s.end_session(token)
    assert s.user_for(token) is None
    with pytest.raises(Exception, match="UNIQUE"):
        s.create_user("a@firm.example", "x" * 8, "A2", "Firm A")


def test_sign_up_routes_over_http(sqlite_db: Path, tmp_path: Path) -> None:
    from starlette.applications import Starlette
    from starlette.testclient import TestClient

    app = Starlette()

    class Server:
        def custom_route(self, path, methods):  # noqa: ANN001, ANN202
            return lambda fn: app.add_route(path, fn, methods=methods) or fn

    auth.register(Server())
    c = TestClient(auth.gate(app, tmp_path))
    assert c.get("/api/auth/me").json() == {"enabled": True, "user": None}
    body = {"email": "B@Firm.example", "password": "long enough", "name": "B", "firm": "F"}
    r = c.post("/api/auth/signup", json=body)
    assert r.status_code == 200 and r.json()["user"]["email"] == "b@firm.example"
    assert c.get("/api/auth/me").json()["user"]["firm"] == "F"
    c.post("/api/auth/logout")
    assert c.post("/api/auth/login", json={"email": "b@firm.example", "password": "nope"}).status_code == 401
    assert c.post("/api/auth/login", json={"email": "b@firm.example", "password": "long enough"}).status_code == 200


def test_notifications_sync_ack_snooze_wake_and_resolve(sqlite_db: Path, tmp_path: Path) -> None:
    ws = store.create(client_demo.COMPANY["name"], client_id="zenith-sql", gstin=client_demo.COMPANY["gstin"],
                      intake={"allowed_senders": ["@zenith-auto.example"]})
    out = tmp_path / "demo_files"
    client_demo.make_files(out, T, "closedesk+zenith-sql@example.com")
    for name in ("ledgers.xml", "daybook.xml"):
        intake.ingest_file(ws, name, (out / "tally" / name).read_bytes())
    for f in sorted((out / "email").glob("*.eml")):
        intake.ingest_email(ws, f.read_bytes())
    st = check.run_check(ws, on=T)

    alerts = ops.sync_notifications(ws, st, on=T)
    assert alerts and all(isinstance(a["meta"], dict) for a in alerts)
    feed = ops.list_notifications([ws])
    assert feed["storage"] == "sqlite" and feed["unread"] == len(alerts)
    first = feed["items"][0]

    assert ops.act_notification(ws, first["id"], "ack")["status"] == "acked"
    snoozed = ops.act_notification(ws, first["id"], "snooze", snooze_days=2)
    assert snoozed["status"] == "snoozed" and snoozed["snooze_until"]
    past = (datetime.now(IST) - timedelta(hours=1)).isoformat(timespec="seconds")
    auth.store().q("update cd_notifications set snooze_until = %s where id = %s", (past, first["id"]))
    woke = next(x for x in ops.list_notifications([ws])["items"] if x["id"] == first["id"])
    assert woke["status"] == "unread"

    again = ops.sync_notifications(ws, st, on=T)                 # idempotent upsert
    assert len(again) == len(alerts)
    assert ops.act_notification(ws, first["id"], "resolve")["status"] == "resolved"
    assert first["id"] not in {x["id"] for x in ops.list_notifications([ws])["items"]}
    every = ops.list_notifications([ws], include_resolved=True)
    assert first["id"] in {x["id"] for x in every["items"]}
    assert json.loads(json.dumps(every))                          # the feed serializes as the API returns it
