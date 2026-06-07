from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests

from src.llm_interface import OllamaClient, OllamaError
from src.models import Candidate
from src.utils import compact_text


MARKDOWN_IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_IMAGE_RE = re.compile(r"<img[^>]+src=[\"']([^\"']+)[\"']", re.IGNORECASE)
SAFE_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
SKIP_MARKERS = ("avatar", "logo", "badge", "emoji", "icon", ".svg")


def extract_image_urls(text: str, base_url: str, limit: int = 8) -> list[str]:
    urls: list[str] = []
    for raw in MARKDOWN_IMAGE_RE.findall(text or "") + HTML_IMAGE_RE.findall(text or ""):
        url = raw.strip()
        if any(marker in url.casefold() for marker in SKIP_MARKERS):
            continue
        if not url.startswith(("http://", "https://")):
            if url.startswith("/"):
                url = urljoin("https://huggingface.co", url)
            else:
                url = f"{base_url.rstrip('/')}/resolve/main/{url.lstrip('./')}"
        if url not in urls:
            urls.append(url)
        if len(urls) >= limit:
            break
    return urls


class ImageTool:
    def __init__(
        self,
        *,
        session: requests.Session | None = None,
        timeout: int = 30,
        max_bytes: int = 5_000_000,
    ):
        self.session = session or requests.Session()
        self.timeout = timeout
        self.max_bytes = max_bytes

    def download_image(self, url: str, output_dir: Path, stem: str) -> Path | None:
        if any(marker in url.casefold() for marker in SKIP_MARKERS):
            return None
        output_dir.mkdir(parents=True, exist_ok=True)
        try:
            response = self.session.get(url, timeout=self.timeout)
        except requests.RequestException:
            return None
        if not response.ok:
            return None
        content_type = response.headers.get("content-type", "").split(";")[0].strip()
        extension = SAFE_IMAGE_TYPES.get(content_type)
        if extension is None:
            extension = _extension_from_url(url)
        if extension not in SAFE_IMAGE_TYPES.values():
            return None
        content = response.content
        if not content or len(content) > self.max_bytes:
            return None
        safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "-", stem).strip("-")[:80] or "image"
        path = output_dir / f"{safe_stem}{extension}"
        path.write_bytes(content)
        return path

    def select_relevant_image(
        self,
        candidate: Candidate,
        llm: OllamaClient,
        output_dir: Path,
    ) -> Path | None:
        for index, url in enumerate(candidate.image_urls[:5], start=1):
            path = self.download_image(
                url,
                output_dir,
                f"{candidate.model_id}-{index}",
            )
            if path is None:
                continue
            if self._is_relevant(candidate, llm, path):
                return path
            path.unlink(missing_ok=True)
        return None

    def _is_relevant(self, candidate: Candidate, llm: OllamaClient, path: Path) -> bool:
        prompt = (
            "You are checking whether an image is relevant for a Telegram post "
            "about an AI model or AI paper. Approve only if the image clearly "
            "represents the exact model, paper, architecture, result figure, "
            "or official thumbnail. Reject logos, avatars, generic gradients, "
            "decorative screenshots, unrelated UI, and vague images.\n\n"
            "Return JSON with keys: approved (boolean), relevance_score "
            "(0 to 1), and reason.\n\n"
            f"Candidate title: {candidate.title}\n"
            f"Source type: {candidate.source_type}\n"
            f"Source URL: {candidate.source_url}\n"
            f"Facts excerpt: {compact_text(candidate.card_text, 1000)}"
        )
        try:
            result = llm.generate_json(prompt, image_paths=[path])
        except (OllamaError, OSError):
            return False
        try:
            score = float(result.get("relevance_score", 0))
        except (TypeError, ValueError):
            score = 0.0
        return bool(result.get("approved")) and score >= 0.7


def _extension_from_url(url: str) -> str:
    suffix = Path(urlsplit(url).path).suffix.casefold()
    return ".jpg" if suffix == ".jpeg" else suffix
