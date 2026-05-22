"""JSON session storage."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

SESSIONS_DIR = Path(__file__).resolve().parent.parent / "sessions"


def _ensure_dir() -> None:
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)


def save_session(
    events: list[dict[str, Any]],
    *,
    started_at: str | None,
    stopped_at: str | None,
    samplerate: int,
    duration_s: float,
) -> Path:
    _ensure_dir()
    ts = datetime.now().strftime("%Y%m%dT%H%M%S")
    path = SESSIONS_DIR / f"session_{ts}.json"
    payload = {
        "started_at": started_at,
        "stopped_at": stopped_at,
        "samplerate": samplerate,
        "duration_s": round(duration_s, 3),
        "events": events,
    }
    path.write_text(json.dumps(payload, indent=2))
    return path


def load_session(path: Path | str) -> dict[str, Any]:
    return json.loads(Path(path).read_text())


def latest_session() -> Path | None:
    _ensure_dir()
    files = sorted(SESSIONS_DIR.glob("session_*.json"))
    return files[-1] if files else None
