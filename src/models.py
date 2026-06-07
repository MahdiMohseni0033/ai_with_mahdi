from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class Candidate:
    model_id: str
    source_url: str
    title: str
    normalized_topic: str
    source_type: str = "model"
    author: str = ""
    pipeline_tag: str = ""
    tags: list[str] = field(default_factory=list)
    downloads: int = 0
    likes: int = 0
    trending_score: float = 0.0
    created_at: str | None = None
    modified_at: str | None = None
    card_text: str = ""
    card_quality: float = 0.0
    external_links: list[str] = field(default_factory=list)
    image_urls: list[str] = field(default_factory=list)

    def prompt_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "source_type": self.source_type,
            "title": self.title,
            "url": self.source_url,
            "pipeline_tag": self.pipeline_tag,
            "downloads": self.downloads,
            "likes": self.likes,
            "trending_score": self.trending_score,
            "modified_at": self.modified_at,
            "tags": self.tags[:12],
            "external_links": self.external_links[:5],
            "image_urls": self.image_urls[:5],
            "model_card_excerpt": self.card_text[:5000],
        }


@dataclass
class RankedCandidate:
    candidate: Candidate
    deterministic_score: float
    qualitative_score: float = 0.0
    final_score: float = 0.0
    rank_reason: str = ""
    duplicate_reason: str = ""


@dataclass
class GeneratedPost:
    title: str
    hook: str
    body: str
    why_it_matters: str
    use_cases: list[str]
    links: list[str]
    hashtags: list[str]
    telegram_html: str
    quality_notes: list[str] = field(default_factory=list)


@dataclass
class Draft:
    id: int
    candidate_id: int
    title: str
    telegram_html: str
    file_path: Path
    image_path: Path | None
    status: str
    quality_notes: list[str]
    created_at: str


@dataclass
class PublishResult:
    ok: bool
    message_id: int | None
    channel_id: str
    response: dict[str, Any]
