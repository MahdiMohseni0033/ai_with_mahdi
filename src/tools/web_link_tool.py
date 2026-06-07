from __future__ import annotations

import re
from urllib.parse import urlsplit


URL_PATTERN = re.compile(r"https?://[^\s<>()\]\"']+")
INTERESTING_HOSTS = (
    "arxiv.org",
    "github.com",
    "gitlab.com",
    "paperswithcode.com",
    "blog.",
)


def extract_external_links(text: str, limit: int = 10) -> list[str]:
    links: list[str] = []
    for raw_url in URL_PATTERN.findall(text or ""):
        url = raw_url.rstrip(".,;:!?)")
        host = urlsplit(url).netloc.casefold()
        if "huggingface.co" in host:
            continue
        if not any(marker in host for marker in INTERESTING_HOSTS):
            continue
        if url not in links:
            links.append(url)
        if len(links) >= limit:
            break
    return links
