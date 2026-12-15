"""Sign-in: password hashing, the /api gate, and which firm sees which case, client and review."""

import asyncio
import json

import pytest

from harness import auth

ALICE = {"id": "a-1", "email": "a@firm.example", "name": "A", "firm": "Firm A"}
BOB = {"id": "b-1", "email": "b@firm.example", "name": "B", "firm": "Firm B"}


class FakeStore:
    def __init__(self):
        self.owners = {("client", "zenith"): ALICE["id"], ("case", "uploads/20261215-1"): BOB["id"]}

    def owner_map(self):
        return self.owners

    def user_for(self, token):
        return {"tok-a": ALICE, "tok-b": BOB}.get(token)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://example")
    fake = FakeStore()
    monkeypatch.setattr(auth, "_store", fake)
    return fake


def test_password_round_trip():
    h = auth.hash_password("correct horse")
    assert h.startswith("scrypt$") and "correct" not in h
    assert auth.check_password("correct horse", h)
    assert not auth.check_password("wrong horse", h)
    assert not auth.check_password("x", "not-a-hash")


def test_everything_visible_when_sign_in_is_off(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert auth.can_see_client(None, "zenith")
    assert auth.can_see_case(None, "uploads/20261215-1/case")


def test_each_firm_sees_its_own_and_the_shared_demo_cases(on):
    assert auth.can_see_client(ALICE, "zenith") and not auth.can_see_client(BOB, "zenith")
    assert auth.can_see_case(ALICE, "workspaces/zenith/reviews/1/case")
    assert not auth.can_see_case(BOB, "workspaces/zenith/reviews/1/case")
    assert auth.can_see_case(BOB, "uploads/20261215-1/case") and not auth.can_see_case(ALICE, "uploads/20261215-1/case")
    assert auth.can_see_case(BOB, "samples/G2/case") and auth.can_see_case(ALICE, "hard/case")
    assert auth.can_see_client(BOB, "made-before-sign-in")          # no owner recorded: still shared


def test_a_review_follows_its_case(on, tmp_path):
    run = tmp_path / "ZEN-1"
    run.mkdir()
    (run / "checkpoint.json").write_text(json.dumps({"case": "workspaces/zenith/reviews/1/case"}))
    assert auth.can_see_run(ALICE, run) and not auth.can_see_run(BOB, run)


def _call(app, path, cookie=None, query=b""):
    sent = []

    async def send(msg):
        sent.append(msg)

    async def receive():
        return {"type": "http.request", "body": b""}

    headers = [(b"cookie", f"{auth.COOKIE}={cookie}".encode())] if cookie else []
    asyncio.run(app({"type": "http", "path": path, "headers": headers, "query_string": query}, receive, send))
    return sent


def test_the_gate(on, tmp_path):
    seen = []

    async def inner(scope, receive, send):
        seen.append(scope.get("state", {}).get("user"))
        await send({"type": "http.response.start", "status": 200, "headers": []})

    app = auth.gate(inner, tmp_path)
    assert _call(app, "/api/runs")[0]["status"] == 401                     # not signed in
    assert _call(app, "/api/runs", "tok-a")[0]["status"] == 200 and seen[-1] == ALICE
    assert _call(app, "/api/clients/zenith", "tok-b")[0]["status"] == 404   # another firm's client
    assert _call(app, "/api/clients/zenith/check", "tok-a")[0]["status"] == 200
    for open_path in ("/api/auth/me", "/api/health", "/api/intake/email/secret", "/mcp"):
        assert _call(app, open_path)[0]["status"] == 200                    # never gated
