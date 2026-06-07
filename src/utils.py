from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_prompt(name: str) -> str:
    path = PROJECT_ROOT / "prompts" / name
    return path.read_text(encoding="utf-8").strip()


def normalize_topic(text: str) -> str:
    normalized = text.casefold().replace("_", " ").replace("-", " ")
    normalized = re.sub(r"[^\w\s/]", " ", normalized, flags=re.UNICODE)
    return " ".join(normalized.split())


def canonicalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, "", ""))


def parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def compact_text(text: str, limit: int) -> str:
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean
    truncated = clean[: limit - 1].rstrip()
    last_space = truncated.rfind(" ")
    if last_space > int(limit * 0.6):
        truncated = truncated[:last_space]
    return truncated.rstrip("،,.؛:") + "…"
