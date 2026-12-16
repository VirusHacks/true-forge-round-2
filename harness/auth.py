"""Sign-in for the web app, and which firm may see what.

On when DATABASE_URL is set: a Postgres URL (such as Neon's), or a SQLite file as sqlite:///path/to/closedesk.db
(relative to the repository root) or sqlite:////absolute/path.db. Users, sessions and ownership live there; documents,
cases and reviews stay on disk as before. Without DATABASE_URL the app runs in local mode with no sign-in, as it
always has.

Who sees what:
- Prepared cases (samples, judge edits, base, hard, held-out, rehearsals) are shared demo material: everyone sees them.
- An uploaded case, and a client with its year-end snapshots, belong to the account that created them.
- Data created before sign-in existed has no owner and stays visible to everyone.
- A review belongs to whoever may see its case.

Only /api/* is gated. The MCP endpoint that TrueForge calls, the health check and the inbound-email webhook (which
has its own secret) are not.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
import uuid
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Any

COOKIE = "cd_session"
SESSION_DAYS = 30
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
OPEN_PATHS = ("/api/auth/", "/api/health", "/api/intake/email/")

SCHEMA = """
create table if not exists cd_users (
  id uuid primary key, email text unique not null, name text not null, firm text not null,
  pw text not null, created_at timestamptz not null default now());
create table if not exists cd_sessions (
  token_hash text primary key, user_id uuid not null references cd_users(id) on delete cascade,
  created_at timestamptz not null default now(), expires_at timestamptz not null);
create table if not exists cd_owners (
  kind text not null, ref text not null, user_id uuid not null references cd_users(id) on delete cascade,
  created_at timestamptz not null default now(), primary key (kind, ref));
"""


def enabled() -> bool:
    return bool(os.environ.get("DATABASE_URL"))


# ---------------- passwords ----------------

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return "scrypt$16384$8$1$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(dk).decode()


def check_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, dk = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
                             dklen=len(base64.b64decode(dk)))
        return hmac.compare_digest(got, base64.b64decode(dk))
    except (ValueError, TypeError):
        return False


# ---------------- the database ----------------

def is_sqlite(url: str | None = None) -> bool:
    return (url if url is not None else os.environ.get("DATABASE_URL", "")).startswith("sqlite:")


def sqlite_path(url: str) -> Path:
    """sqlite:///relative.db is relative to the repository root; sqlite:////abs.db is absolute."""
    rest = url.split(":", 1)[1]
    rest = rest[2:] if rest.startswith("//") else rest
    if rest.startswith("//"):
        return Path(rest[1:])
    rest = rest.lstrip("/")
    return Path(rest) if Path(rest).is_absolute() else Path(__file__).resolve().parents[1] / rest


_IN_LIST = re.compile(r"\s*=\s*any\(%s\)", re.IGNORECASE)
_PG_ONLY = [
    (re.compile(r"now\(\)\s*\+\s*%s\s*\*\s*interval\s*'1 day'", re.IGNORECASE), "now_plus_days(%s)"),
    (re.compile(r"default\s+now\(\)", re.IGNORECASE), "default CURRENT_TIMESTAMP"),
    (re.compile(r"::(?:text|jsonb|timestamptz|uuid)\b", re.IGNORECASE), ""),
]


def to_sqlite(sql: str, args: tuple | list = ()) -> tuple[str, list]:
    """Rewrite the Postgres this module and harness.workspace.ops use: %s -> ?, = any(list) -> in (?, ...),
    casts dropped, interval arithmetic and default now() replaced (now() itself is a registered function)."""
    sql = _IN_LIST.sub(" in %L", sql)
    for pat, rep in _PG_ONLY:
        sql = pat.sub(rep, sql)
    out: list = []
    it = iter(args)

    def place(m: re.Match) -> str:
        v = next(it)
        if m.group(0) == "%L":
            vals = list(v)
            out.extend(vals)
            return "(" + ", ".join("?" * len(vals)) + ")" if vals else "(NULL)"
        out.append(v)
        return "?"

    return re.sub(r"%L|%s", place, sql), out


def _sqlite_now() -> str:
    from harness.workspace.store import stamp
    return stamp()


def _sqlite_now_plus_days(days: float) -> str:
    from datetime import timedelta

    from harness.workspace.store import now
    return (now() + timedelta(days=float(days))).isoformat(timespec="seconds")


class Store:
    """One connection (Postgres reconnected when Neon drops it, or a local SQLite file); short in-memory caches so
    polling stays cheap."""

    def __init__(self, url: str) -> None:
        self.url = url
        self.sqlite = is_sqlite(url)
        self.lock = threading.Lock()
        self.conn = None
        self.sessions: dict[str, tuple[float, dict | None]] = {}
        self.owners: tuple[float, dict[tuple[str, str], str]] | None = None
        self.ready = False

    def _connect(self):  # noqa: ANN202
        if self.sqlite:
            import sqlite3
            path = sqlite_path(self.url)
            path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=10)
            conn.row_factory = lambda cur, row: {d[0]: v for d, v in zip(cur.description, row, strict=True)}
            conn.create_function("now", 0, _sqlite_now)
            conn.create_function("now_plus_days", 1, _sqlite_now_plus_days)
            conn.execute("pragma foreign_keys = on")
            conn.execute("pragma journal_mode = wal")
            return conn
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(self.url, autocommit=True, row_factory=dict_row, connect_timeout=10)

    def _run(self, sql: str, args: tuple):  # noqa: ANN202
        if not self.sqlite:
            return self.conn.execute(sql, args)
        sql, params = to_sqlite(sql, args)
        if not params and sql.count(";") > 1:          # a schema: several statements at once
            self.conn.executescript(sql)
            return None
        return self.conn.execute(sql, params)

    def q(self, sql: str, args: tuple = (), one: bool = False) -> Any:
        if self.sqlite:
            with self.lock:
                if self.conn is None:
                    self.conn = self._connect()
                if not self.ready:
                    self._run(SCHEMA, ())
                    self.ready = True
                cur = self._run(sql, args)
                if cur is None or cur.description is None:
                    return None
                return cur.fetchone() if one else cur.fetchall()
        import psycopg
        with self.lock:
            for attempt in (1, 2):
                try:
                    if self.conn is None or self.conn.closed:
                        self.conn = self._connect()
                    if not self.ready:
                        self.conn.execute(SCHEMA)
                        self.ready = True
                    cur = self.conn.execute(sql, args)
                    if cur.description is None:
                        return None
                    return cur.fetchone() if one else cur.fetchall()
                except psycopg.OperationalError:
                    self.conn = None
                    if attempt == 2:
                        raise
        return None

    # users and sessions
    def create_user(self, email: str, password: str, name: str, firm: str) -> dict:
        uid = str(uuid.uuid4())
        self.q("insert into cd_users (id, email, name, firm, pw) values (%s, %s, %s, %s, %s)",
               (uid, email, name, firm, hash_password(password)))
        return {"id": uid, "email": email, "name": name, "firm": firm}

    def user_by_email(self, email: str) -> dict | None:
        return self.q("select id::text, email, name, firm, pw from cd_users where email = %s", (email,), one=True)

    def new_session(self, user_id: str) -> str:
        token = secrets.token_urlsafe(32)
        self.q("insert into cd_sessions (token_hash, user_id, expires_at) "
               "values (%s, %s, now() + %s * interval '1 day')", (_sha(token), user_id, SESSION_DAYS))
        return token

    def user_for(self, token: str) -> dict | None:
        key = _sha(token)
        hit = self.sessions.get(key)
        if hit and hit[0] > time.time():
            return hit[1]
        row = self.q("select u.id::text, u.email, u.name, u.firm from cd_sessions s "
                     "join cd_users u on u.id = s.user_id where s.token_hash = %s and s.expires_at > now()",
                     (key,), one=True)
        self.sessions[key] = (time.time() + 60, dict(row) if row else None)
        return dict(row) if row else None

    def end_session(self, token: str) -> None:
        self.sessions.pop(_sha(token), None)
        self.q("delete from cd_sessions where token_hash = %s", (_sha(token),))

    # ownership
    def owner_map(self) -> dict[tuple[str, str], str]:
        if self.owners and self.owners[0] > time.time():
            return self.owners[1]
        rows = self.q("select kind, ref, user_id::text from cd_owners") or []
        m = {(r["kind"], r["ref"]): r["user_id"] for r in rows}
        self.owners = (time.time() + 20, m)
        return m

    def claim(self, kind: str, ref: str, user_id: str) -> None:
        self.q("insert into cd_owners (kind, ref, user_id) values (%s, %s, %s) on conflict do nothing",
               (kind, ref, user_id))
        self.owners = None


_store: Store | None = None


def store() -> Store:
    global _store
    if _store is None:
        _store = Store(os.environ["DATABASE_URL"])
    return _store


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ---------------- who may see what ----------------

def user_of(request) -> dict | None:  # noqa: ANN001 - starlette Request
    return (request.scope.get("state") or {}).get("user")


def _allowed(user: dict | None, kind: str, ref: str) -> bool:
    if not enabled():
        return True
    owner = store().owner_map().get((kind, ref))
    return owner is None or (user is not None and owner == user["id"])


def can_see_client(user: dict | None, cid: str) -> bool:
    return _allowed(user, "client", cid)


def can_see_case(user: dict | None, rel: str | None) -> bool:
    if not enabled() or not rel:
        return True
    parts = rel.strip("/").split("/")
    if parts[0] == "uploads" and len(parts) > 1:
        return _allowed(user, "case", f"uploads/{parts[1]}")
    if parts[0] == "workspaces" and len(parts) > 1:
        return can_see_client(user, parts[1])
    return True


def can_see_run(user: dict | None, run_dir: Path) -> bool:
    if not enabled():
        return True
    try:
        case = (json.loads((run_dir / "checkpoint.json").read_text()) or {}).get("case")
    except (OSError, ValueError):
        return True
    return can_see_case(user, case)


def claim(request, kind: str, ref: str) -> None:  # noqa: ANN001
    user = user_of(request)
    if enabled() and user:
        store().claim(kind, ref, user["id"])


# ---------------- the gate and the routes ----------------

def _cookie(scope: dict) -> str | None:
    for k, v in scope.get("headers") or []:
        if k == b"cookie":
            c = SimpleCookie()
            c.load(v.decode("latin-1"))
            if COOKIE in c:
                return c[COOKIE].value
    return None


CLIENT_PATH = re.compile(r"^/api/clients/([^/]+)")
RUN_PATHS = ("/api/report", "/api/export", "/api/trace", "/api/doc")


def gate(app, runs_root: Path):  # noqa: ANN001, ANN201 - ASGI app in, ASGI app out
    """Every /api/* call needs a signed-in user (when sign-in is on); a client or review of another firm is 404."""

    async def send_json(send, status: int, body: dict) -> None:  # noqa: ANN001
        data = json.dumps(body).encode()
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(data)).encode())]})
        await send({"type": "http.response.body", "body": data})

    async def wrapped(scope, receive, send):  # noqa: ANN001, ANN202
        path = scope.get("path", "")
        if scope["type"] != "http" or not enabled() or not path.startswith("/api/") or path.startswith(OPEN_PATHS):
            return await app(scope, receive, send)
        token = _cookie(scope)
        import asyncio
        try:
            user = await asyncio.to_thread(store().user_for, token) if token else None
        except Exception as e:  # noqa: BLE001 - the database being down must say so, not crash the request
            return await send_json(send, 503, {"error": f"Sign-in database unavailable ({e.__class__.__name__})"})
        if user is None:
            return await send_json(send, 401, {"error": "Sign in first", "auth": True})
        scope.setdefault("state", {})["user"] = user
        if (m := CLIENT_PATH.match(path)) and not await asyncio.to_thread(can_see_client, user, m.group(1)):
            return await send_json(send, 404, {"error": f"No client {m.group(1)!r}"})
        if path in RUN_PATHS:
            from urllib.parse import parse_qs
            rid = (parse_qs(scope.get("query_string", b"").decode()).get("run") or [""])[0]
            if rid and re.match(r"^[\w.-]+$", rid) and not await asyncio.to_thread(can_see_run, user, runs_root / rid):
                return await send_json(send, 404, {"error": f"no review {rid!r}"})
        return await app(scope, receive, send)

    return wrapped


def register(server) -> None:  # noqa: ANN001 - MCPServer
    import asyncio

    from starlette.requests import Request
    from starlette.responses import JSONResponse

    def with_cookie(resp: JSONResponse, request: Request, token: str | None) -> JSONResponse:
        secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        if token is None:
            resp.delete_cookie(COOKIE, path="/")
        else:
            resp.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="lax",
                            secure=secure, path="/")
        return resp

    def public(u: dict) -> dict:
        return {k: u[k] for k in ("id", "email", "name", "firm")}

    @server.custom_route("/api/auth/me", methods=["GET"])
    async def me(request: Request):
        if not enabled():
            return JSONResponse({"enabled": False, "user": None})
        token = _cookie(request.scope)
        try:
            user = await asyncio.to_thread(store().user_for, token) if token else None
        except Exception as e:  # noqa: BLE001
            return JSONResponse({"enabled": True, "user": None,
                                 "error": f"database unavailable ({e.__class__.__name__})"}, status_code=503)
        return JSONResponse({"enabled": True, "user": public(user) if user else None})

    @server.custom_route("/api/auth/signup", methods=["POST"])
    async def signup(request: Request):
        if not enabled():
            return JSONResponse({"error": "Sign-in is off on this server (no DATABASE_URL)"}, status_code=400)
        body = await request.json()
        email = str(body.get("email", "")).strip().lower()
        password = str(body.get("password", ""))
        name = str(body.get("name", "")).strip()[:80]
        firm = str(body.get("firm", "")).strip()[:120]
        if not EMAIL.match(email):
            return JSONResponse({"error": "Enter a valid email address"}, status_code=400)
        if len(password) < 8:
            return JSONResponse({"error": "Use a password of at least 8 characters"}, status_code=400)
        if not name or not firm:
            return JSONResponse({"error": "Your name and your firm's name are both needed"}, status_code=400)
        s = store()
        if await asyncio.to_thread(s.user_by_email, email):
            return JSONResponse({"error": "An account with this email already exists: sign in instead"},
                                status_code=409)
        user = await asyncio.to_thread(s.create_user, email, password, name, firm)
        token = await asyncio.to_thread(s.new_session, user["id"])
        return with_cookie(JSONResponse({"user": public(user)}), request, token)

    @server.custom_route("/api/auth/login", methods=["POST"])
    async def login(request: Request):
        if not enabled():
            return JSONResponse({"error": "Sign-in is off on this server (no DATABASE_URL)"}, status_code=400)
        body = await request.json()
        email = str(body.get("email", "")).strip().lower()
        s = store()
        row = await asyncio.to_thread(s.user_by_email, email)
        if not row or not await asyncio.to_thread(check_password, str(body.get("password", "")), row["pw"]):
            return JSONResponse({"error": "Email or password is wrong"}, status_code=401)
        token = await asyncio.to_thread(s.new_session, row["id"])
        return with_cookie(JSONResponse({"user": public(row)}), request, token)

    @server.custom_route("/api/auth/logout", methods=["POST"])
    async def logout(request: Request):
        token = _cookie(request.scope)
        if enabled() and token:
            await asyncio.to_thread(store().end_session, token)
        return with_cookie(JSONResponse({"ok": True}), request, None)
