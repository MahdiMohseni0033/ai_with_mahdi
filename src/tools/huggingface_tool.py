from __future__ import annotations

import html
import os
import re
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Iterable

import requests

os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")

from huggingface_hub import HfApi, hf_hub_download
from huggingface_hub.errors import HfHubHTTPError

from src.models import Candidate
from src.tools.image_tool import extract_image_urls
from src.tools.web_link_tool import extract_external_links
from src.utils import normalize_topic


def _as_iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _card_data_dict(value: Any) -> dict:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    if hasattr(value, "to_dict"):
        return value.to_dict()
    return {}


def score_card_quality(card_text: str, card_data: dict) -> float:
    score = 0.0
    text = card_text.casefold()
    if len(card_text) >= 800:
        score += 0.25
    if len(card_text) >= 2500:
        score += 0.15
    if card_data.get("license"):
        score += 0.15
    if card_data.get("language"):
        score += 0.1
    if card_data.get("datasets") or card_data.get("dataset"):
        score += 0.1
    if "model description" in text or "model details" in text:
        score += 0.1
    if "limitations" in text or "bias" in text:
        score += 0.1
    if "usage" in text or "how to use" in text:
        score += 0.05
    return min(score, 1.0)


def candidate_from_model_info(info: Any, card_text: str = "") -> Candidate:
    model_id = (
        getattr(info, "id", None)
        or getattr(info, "modelId", None)
        or getattr(info, "model_id", None)
    )
    if not model_id:
        raise ValueError("Hugging Face model metadata has no model ID")
    card_data = _card_data_dict(getattr(info, "card_data", None))
    tags = list(getattr(info, "tags", None) or [])
    title = str(model_id).split("/")[-1]
    image_urls = extract_image_urls(card_text, f"https://huggingface.co/{model_id}")
    social_thumbnail = (
        "https://cdn-thumbnails.huggingface.co/social-thumbnails/models/"
        f"{model_id}.png"
    )
    if social_thumbnail not in image_urls:
        image_urls.append(social_thumbnail)
    return Candidate(
        model_id=str(model_id),
        source_url=f"https://huggingface.co/{model_id}",
        title=title,
        normalized_topic=normalize_topic(str(model_id)),
        source_type="model",
        author=str(getattr(info, "author", None) or str(model_id).split("/")[0]),
        pipeline_tag=str(getattr(info, "pipeline_tag", None) or ""),
        tags=[str(tag) for tag in tags],
        downloads=int(getattr(info, "downloads", None) or 0),
        likes=int(getattr(info, "likes", None) or 0),
        trending_score=float(getattr(info, "trending_score", None) or 0.0),
        created_at=_as_iso(getattr(info, "created_at", None)),
        modified_at=_as_iso(
            getattr(info, "last_modified", None)
            or getattr(info, "lastModified", None)
        ),
        card_text=card_text,
        card_quality=score_card_quality(card_text, card_data),
        external_links=extract_external_links(card_text),
        image_urls=image_urls,
    )


class HuggingFaceTool:
    def __init__(self, api: HfApi | None = None):
        self.api = api or HfApi()

    def _list(self, *, sort: str, limit: int) -> Iterable[Any]:
        return self.api.list_models(
            sort=sort,
            limit=limit,
            full=True,
            cardData=True,
        )

    def _read_model_card(self, model_id: str) -> str:
        try:
            path = hf_hub_download(
                repo_id=model_id,
                filename="README.md",
                repo_type="model",
            )
            return Path(path).read_text(encoding="utf-8", errors="replace")[:12000]
        except (HfHubHTTPError, OSError):
            return ""

    def fetch_candidates(self, limit: int = 24) -> list[Candidate]:
        per_source = max(limit, 12)
        merged: dict[str, Any] = {}
        source_ids: dict[str, list[str]] = {}
        errors: list[Exception] = []
        for sort in ("trendingScore", "lastModified"):
            try:
                source_ids[sort] = []
                for info in self._list(sort=sort, limit=per_source):
                    model_id = getattr(info, "id", None) or getattr(
                        info, "modelId", None
                    )
                    if model_id:
                        model_id = str(model_id)
                        merged[model_id] = info
                        source_ids[sort].append(model_id)
            except (HfHubHTTPError, ValueError) as exc:
                errors.append(exc)

        if not merged and errors:
            raise RuntimeError(
                f"Could not fetch Hugging Face models: {errors[-1]}"
            ) from errors[-1]

        selected_ids: list[str] = []
        for index in range(per_source):
            for sort in ("trendingScore", "lastModified"):
                ids = source_ids.get(sort, [])
                if index < len(ids) and ids[index] not in selected_ids:
                    selected_ids.append(ids[index])
                if len(selected_ids) >= limit:
                    break
            if len(selected_ids) >= limit:
                break

        candidates: list[Candidate] = []
        for model_id in selected_ids:
            info = merged[model_id]
            card_text = self._read_model_card(model_id)
            candidates.append(candidate_from_model_info(info, card_text))
        return candidates


class HuggingFacePapersTool:
    def __init__(
        self,
        *,
        session: requests.Session | None = None,
        timeout: int = 30,
    ):
        self.session = session or requests.Session()
        self.timeout = timeout

    def fetch_candidates(self, limit: int = 8) -> list[Candidate]:
        try:
            response = self.session.get(
                "https://huggingface.co/papers",
                timeout=self.timeout,
            )
            response.raise_for_status()
        except requests.RequestException:
            return []
        paper_ids = _paper_ids_from_daily_html(response.text)
        candidates: list[Candidate] = []
        for paper_id in paper_ids[:limit]:
            candidate = self._paper_candidate(paper_id)
            if candidate:
                candidates.append(candidate)
        return candidates

    def _paper_candidate(self, paper_id: str) -> Candidate | None:
        source_url = f"https://huggingface.co/papers/{paper_id}"
        try:
            markdown = self.session.get(
                f"{source_url}.md",
                timeout=self.timeout,
            )
            markdown.raise_for_status()
        except requests.RequestException:
            return None
        title = _markdown_field(markdown.text, "Title") or f"Paper {paper_id}"
        arxiv_url = _markdown_field(markdown.text, "URL Source") or ""
        published = _markdown_field(markdown.text, "Published Time") or ""
        abstract = _abstract_from_markdown(markdown.text)
        image_url = self._paper_image_url(source_url)
        external_links = [arxiv_url] if arxiv_url else []
        modified_at = _parsed_published_time(published)
        card_text = (
            f"Paper title: {title}\n"
            f"ArXiv/source URL: {arxiv_url}\n"
            f"Published: {published}\n\n"
            f"Abstract:\n{abstract}"
        ).strip()
        return Candidate(
            model_id=f"paper:{paper_id}",
            source_url=source_url,
            title=title,
            normalized_topic=normalize_topic(title),
            source_type="paper",
            author="Hugging Face Papers",
            pipeline_tag="paper",
            tags=["paper", "research", "huggingface-papers"],
            likes=0,
            trending_score=8.0,
            created_at=modified_at,
            modified_at=modified_at,
            card_text=card_text[:12000],
            card_quality=0.85 if abstract else 0.45,
            external_links=external_links,
            image_urls=[image_url] if image_url else [],
        )

    def _paper_image_url(self, source_url: str) -> str:
        try:
            response = self.session.get(source_url, timeout=self.timeout)
            response.raise_for_status()
        except requests.RequestException:
            return ""
        match = re.search(
            r'<meta property="og:image" content="([^"]+)"',
            response.text,
        )
        return html.unescape(match.group(1)) if match else ""


def _paper_ids_from_daily_html(page_html: str) -> list[str]:
    ids: list[str] = []
    for paper_id in re.findall(r'href="/papers/(\d{4}\.\d{4,6})"', page_html):
        if paper_id not in ids:
            ids.append(paper_id)
    return ids


def _markdown_field(markdown: str, field: str) -> str:
    match = re.search(rf"^{re.escape(field)}:\s*(.+)$", markdown, re.MULTILINE)
    return match.group(1).strip() if match else ""


def _abstract_from_markdown(markdown: str) -> str:
    match = re.search(
        r"^#{2,6}\s+Abstract\s*$([\s\S]*?)(?=^#{2,6}\s+|\Z)",
        markdown,
        re.MULTILINE | re.IGNORECASE,
    )
    if not match:
        return ""
    return " ".join(match.group(1).strip().split())


def _parsed_published_time(value: str) -> str | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).isoformat()
    except (TypeError, ValueError):
        return value
