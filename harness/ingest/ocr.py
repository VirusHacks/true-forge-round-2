"""TrueForge-native Vision OCR for scanned PDFs and photographed documents.

Every OCR model call goes through TrueForge's Sessions API (using TrueForge's native inline
``FileContentPart`` support for ``application/pdf`` and ``image/*``), keeping 100% of model
calls inside TrueForge with full session IDs, turn metrics, and cost tracking.

Design invariants:
- Fail-closed: if OCR is disabled, TrueForge is unreachable, or the document is blank/illegible,
  returns None so the harness safely holds the affected supplier (never guesses).
- SHA-256 content cache (``runs/ocr_cache/``): repeated runs and offline ``make score`` replays
  return the exact verified transcript in <1 ms at $0 cost.
- Visual-content check: only PDFs that contain embedded raster images (real scans) trigger OCR;
  corrupt or blank vector PDFs fail closed immediately with zero network calls.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
OCR_AGENT = "msme-ocr"
MAX_OCR_BYTES = 25 * 1024 * 1024
MAX_IMAGE_EDGE = 2048
MAX_PART_BYTES = 2 * 1024 * 1024
IMAGE_MIMES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

OCR_PROMPT = (
    "Transcribe every word, number, table row, header, signature line, stamp, and footer from this "
    "financial document verbatim. Preserve line breaks and exact spellings, dates, GSTINs, Udyam "
    "numbers, NIC codes, PO numbers, and amounts. Do not summarize, interpret, or add commentary. "
    "If the document has multiple pages, separate each page with a line containing exactly: --- PAGE N --- "
    "(starting at --- PAGE 1 ---). If the page is blank or completely illegible, reply with only: [[ILLEGIBLE]]"
)

_PAGE_SPLIT = re.compile(r"(?m)^\s*---\s*PAGE\s+\d+\s*---\s*$")


def cache_dir() -> Path:
    return Path(os.environ.get("HARNESS_OCR_CACHE_DIR", ROOT / "runs" / "ocr_cache"))


def ocr_mode() -> str:
    """'auto' (cache + live TrueForge when reachable), 'cache_only', or 'off'."""
    return os.environ.get("HARNESS_OCR", "auto").strip().lower()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def has_embedded_images(path: Path) -> bool:
    """True when a PDF contains at least one embedded raster image (a real scan, not a blank vector page)."""
    try:
        reader = PdfReader(path)
        return any(len(page.images) > 0 for page in reader.pages)
    except Exception:  # noqa: BLE001
        return False


def has_embedded_images_bytes(data: bytes) -> bool:
    import io
    try:
        reader = PdfReader(io.BytesIO(data))
        return any(len(page.images) > 0 for page in reader.pages)
    except Exception:  # noqa: BLE001
        return False


def _read_cache(digest: str) -> dict | None:
    p = cache_dir() / f"{digest}.json"
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        pages = data.get("pages") if isinstance(data, dict) else None
        if isinstance(pages, list) and any(str(x).strip() for x in pages):
            return {**data, "cached": True}
    except (OSError, ValueError):
        return None
    return None


def _write_cache(digest: str, record: dict) -> None:
    try:
        d = cache_dir()
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / f".{digest}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
        tmp.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, d / f"{digest}.json")
    except OSError:
        pass


def _normalize_image_bytes(raw: bytes, mime: str) -> tuple[bytes, str]:
    """Bound oversized phone/scanner images to <= MAX_IMAGE_EDGE px so TrueForge turns never hit payload limits."""
    if mime not in IMAGE_MIMES.values() or len(raw) <= MAX_PART_BYTES:
        return raw, mime
    import io
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(raw))
        if max(im.size) > MAX_IMAGE_EDGE:
            im.thumbnail((MAX_IMAGE_EDGE, MAX_IMAGE_EDGE))
        buf = io.BytesIO()
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGB")
        im.save(buf, format="JPEG", quality=88, optimize=True)
        return buf.getvalue(), "image/jpeg"
    except Exception:  # noqa: BLE001 - fall back to original bytes if Pillow cannot decode
        return raw, mime


def _split_pages(text: str, expected_pages: int = 1) -> list[str]:
    clean = text.strip()
    if not clean or "[[ILLEGIBLE]]" in clean.upper():
        return []
    parts = [p.strip() for p in _PAGE_SPLIT.split(clean) if p.strip()]
    if not parts:
        parts = [clean]
    # Pad only if caller knows page count? Keep actual transcribed pages (1-indexed citations stay valid).
    return parts


def _parse_sse_turn(raw: bytes) -> dict:
    """Parse TrueForge SSE turn stream (text/event-stream) into the final turn state payload."""
    turn_id = ""
    final_state: dict = {}
    for block in raw.decode("utf-8", errors="replace").split("\n\n"):
        data_lines = [ln[5:].strip() for ln in block.splitlines() if ln.startswith("data:")]
        if not data_lines:
            continue
        try:
            evt = json.loads("\n".join(data_lines))
        except ValueError:
            continue
        if not isinstance(evt, dict):
            continue
        if evt.get("turn_id"):
            turn_id = str(evt["turn_id"])
        if evt.get("type") in ("turn.done", "turn.update", "turn.error") and isinstance(evt.get("state"), dict):
            final_state = evt["state"]
    return {"data": {"id": turn_id, "state": final_state}}


def _tf_request(base_url: str, method: str, path: str, body: dict | None = None, timeout: float = 120) -> dict:
    req = urllib.request.Request(
        base_url.rstrip("/") + path,
        method=method,
        headers={"Content-Type": "application/json"},
        data=json.dumps(body).encode("utf-8") if body is not None else None,
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read() or b"{}"
        ctype = (r.headers.get("Content-Type") or "").lower()
        if "text/event-stream" in ctype or raw.lstrip().startswith((b"event:", b"data:")):
            return _parse_sse_turn(raw)
        return json.loads(raw)


def _extract_pdf_image_parts(data: bytes, filename: str) -> list[dict]:
    """Extract embedded raster images from a scanned PDF as inline image_url-compatible TrueForge file parts.

    Sending images directly works across every vision model (Claude Haiku/Sonnet, Gemini, GPT)
    whereas some gateways restrict raw application/pdf file parts. Falls back to raw PDF if extraction fails.
    """
    import io
    parts: list[dict] = []
    try:
        reader = PdfReader(io.BytesIO(data))
        for page_idx, page in enumerate(reader.pages, 1):
            for img_idx, img in enumerate(page.images, 1):
                raw = img.data
                name = getattr(img, "name", "") or f"page_{page_idx}_{img_idx}.png"
                ext = Path(name).suffix.lower()
                mime = IMAGE_MIMES.get(ext)
                if not mime:
                    # Normalize unknown/raw PDF image encodings (e.g. JP2/CCITT/raw) to PNG via Pillow
                    try:
                        from PIL import Image
                        im = Image.open(io.BytesIO(raw))
                        buf = io.BytesIO()
                        im.save(buf, format="PNG")
                        raw = buf.getvalue()
                        mime = "image/png"
                        name = f"page_{page_idx}_{img_idx}.png"
                    except Exception:  # noqa: BLE001
                        continue
                raw, mime = _normalize_image_bytes(raw, mime)
                b64 = base64.b64encode(raw).decode("ascii")
                parts.append({"type": "file", "name": f"p{page_idx}_{Path(name).name}",
                              "data": f"data:{mime};base64,{b64}"})
    except Exception:  # noqa: BLE001
        parts = []
    if not parts:
        b64 = base64.b64encode(data).decode("ascii")
        parts = [{"type": "file", "name": filename, "data": f"data:application/pdf;base64,{b64}"}]
    return parts[:12]  # cap pages per scan to bound cost and latency


def _run_ocr_session(
    base: str, session_payload: dict, turn_body: dict, label_agent: str, fallback_model: str,
) -> dict | None:
    """Create one TrueForge session + turn for OCR and return structured transcript, or None on error."""
    started = time.time()
    try:
        session = _tf_request(base, "POST", "/api/v1/sessions", session_payload, timeout=15)
    except Exception:  # noqa: BLE001
        return None
    sid = (session.get("data") or session).get("id")
    if not sid:
        return None
    try:
        turn = _tf_request(base, "POST", f"/api/v1/sessions/{sid}/turns", turn_body, timeout=120)
    except Exception:  # noqa: BLE001
        return None
    tdata = turn.get("data") or turn
    tid = tdata.get("id")
    state = tdata.get("state") or {}
    while state.get("status") == "running" and time.time() - started < 120:
        time.sleep(1.0)
        try:
            polled = _tf_request(base, "GET", f"/api/v1/sessions/{sid}/turns/{tid}", timeout=15)
            state = (polled.get("data") or polled).get("state") or {}
        except Exception:  # noqa: BLE001
            break
    if state.get("status") != "done":
        return None
    output = state.get("output") or {}
    text = output.get("content") if isinstance(output, dict) else ""
    pages = _split_pages(str(text or ""))
    if not pages:
        return {"illegible": True}
    metrics = state.get("metrics") or {}
    actual_model = (output.get("model") or {}).get("name") if isinstance(output, dict) else None
    return {
        "pages": pages,
        "engine": "trueforge-vision-ocr",
        "session_id": sid,
        "agent": label_agent,
        "model": actual_model or fallback_model,
        "cost_usd": round(float(metrics.get("total_cost_in_usd") or 0.0), 6),
        "seconds": round(time.time() - started, 2),
        "at": datetime.now().isoformat(timespec="seconds"),
        "cached": False,
    }


def _transcribe_via_trueforge(filename: str, data: bytes, mime: str) -> dict | None:
    """Run one OCR turn through TrueForge's Sessions API with provider failover (msme-ocr -> inline fallback)."""
    base = os.environ.get("TRUEFORGE_BASE_URL", "http://localhost:8790").rstrip("/")
    # Quick reachability check (accepts JSON or plain text) so offline runs without TrueForge never hang.
    try:
        req = urllib.request.Request(base + "/healthz", method="GET")
        with urllib.request.urlopen(req, timeout=1.5) as r:
            if r.status >= 500:
                return None
    except Exception:  # noqa: BLE001
        return None

    agent_name = os.environ.get("HARNESS_OCR_AGENT", OCR_AGENT)
    fallback_model = os.environ.get("HARNESS_OCR_MODEL", "truefoundry/claude-haiku-5-5")

    if mime == "application/pdf":
        file_parts = _extract_pdf_image_parts(data, filename)
    else:
        norm_bytes, norm_mime = _normalize_image_bytes(data, mime)
        b64 = base64.b64encode(norm_bytes).decode("ascii")
        file_parts = [{"type": "file", "name": filename, "data": f"data:{norm_mime};base64,{b64}"}]

    turn_body = {
        "input": [{
            "type": "user.message",
            "content": [{"type": "text", "text": OCR_PROMPT}, *file_parts],
        }]
    }
    # 1. Primary: registered msme-ocr agent (e.g. native google-gemini/gemini-3-5-flash).
    primary_payload: dict = {"agent": {"name": agent_name}, "metadata": {"purpose": "vision_ocr", "file": filename}}
    res = _run_ocr_session(base, primary_payload, turn_body, agent_name, fallback_model)
    if res is not None:
        return None if res.get("illegible") else res

    # 2. Failover inside TrueForge: if primary agent is missing or errored (e.g. key/quota), try inline fallback model.
    inline_spec = {
        "model": {"type": "fixed", "name": fallback_model, "params": {"temperature": 0.0}},
        "instructions": "You are a precise financial document OCR transcriber. Output only verbatim text.",
        "config": {"sandbox": {"enabled": False}, "dynamic_sub_agents": {"enabled": False},
                   "ask_user_questions": {"enabled": False}, "generative_ui": {"enabled": False},
                   "iteration_limit": 2},
    }
    fallback_payload = {
        "agent": {"spec": inline_spec},
        "metadata": {"purpose": "vision_ocr_fallback", "file": filename},
    }
    res = _run_ocr_session(base, fallback_payload, turn_body, f"{agent_name}-fallback", fallback_model)
    if res is None or res.get("illegible"):
        return None
    return res


def ocr_bytes(filename: str, data: bytes, mime: str) -> dict | None:
    """Transcribe a scanned PDF or image via cache or TrueForge Vision OCR. Returns None if unavailable/illegible."""
    mode = ocr_mode()
    if mode == "off" or not data or len(data) > MAX_OCR_BYTES:
        return None
    digest = sha256_bytes(data)
    cached = _read_cache(digest)
    if cached is not None:
        return cached
    if mode == "cache_only":
        return None
    if mime == "application/pdf" and not has_embedded_images_bytes(data):
        return None
    result = _transcribe_via_trueforge(filename, data, mime)
    if result is not None:
        _write_cache(digest, result)
    return result


def ocr_file(path: Path) -> dict | None:
    """Transcribe one local scanned PDF or image file via TrueForge Vision OCR (with SHA-256 caching)."""
    ext = path.suffix.lower()
    mime = "application/pdf" if ext == ".pdf" else IMAGE_MIMES.get(ext)
    if not mime or not path.is_file():
        return None
    return ocr_bytes(path.name, path.read_bytes(), mime)


def seed_cache(path: Path, pages: list[str], model: str = "truefoundry/claude-haiku-5-5",
               session_id: str = "cached") -> dict:
    """Pre-populate the SHA-256 OCR cache for a file (used by tests and deterministic replay fixtures)."""
    digest = sha256_bytes(path.read_bytes())
    rec = {
        "pages": pages,
        "engine": "trueforge-vision-ocr",
        "session_id": session_id,
        "agent": OCR_AGENT,
        "model": model,
        "cost_usd": 0.0,
        "seconds": 0.0,
        "at": datetime.now().isoformat(timespec="seconds"),
        "cached": False,
    }
    _write_cache(digest, rec)
    return rec
