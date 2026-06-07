from datetime import datetime, timezone
from types import SimpleNamespace

from src.tools.huggingface_tool import (
    HuggingFacePapersTool,
    HuggingFaceTool,
    candidate_from_model_info,
    score_card_quality,
)


def test_candidate_parsing_uses_huggingface_metadata_and_card():
    info = SimpleNamespace(
        id="example/Useful-Model",
        author="example",
        pipeline_tag="text-generation",
        tags=["transformers", "safetensors"],
        downloads=12345,
        likes=321,
        trending_score=17.5,
        created_at=datetime(2026, 5, 1, tzinfo=timezone.utc),
        last_modified=datetime(2026, 6, 1, tzinfo=timezone.utc),
        card_data={"license": "apache-2.0", "language": ["en"]},
    )
    card = (
        "# Model details\n\nHow to use this model.\n\nLimitations and bias.\n"
        "Paper: https://arxiv.org/abs/2601.00001\n"
        + ("Useful documentation. " * 150)
    )

    candidate = candidate_from_model_info(info, card)

    assert candidate.model_id == "example/Useful-Model"
    assert candidate.source_url == "https://huggingface.co/example/Useful-Model"
    assert candidate.pipeline_tag == "text-generation"
    assert candidate.downloads == 12345
    assert candidate.modified_at.startswith("2026-06-01")
    assert candidate.card_quality >= 0.7
    assert candidate.external_links == ["https://arxiv.org/abs/2601.00001"]
    assert (
        "https://cdn-thumbnails.huggingface.co/social-thumbnails/models/"
        "example/Useful-Model.png"
    ) in candidate.image_urls


def test_empty_model_card_has_zero_quality():
    assert score_card_quality("", {}) == 0.0


def test_fetch_candidates_interleaves_trending_and_recent(monkeypatch):
    trending = [
        SimpleNamespace(id="org/trending-1"),
        SimpleNamespace(id="org/trending-2"),
    ]
    recent = [
        SimpleNamespace(id="org/recent-1"),
        SimpleNamespace(id="org/recent-2"),
    ]

    class FakeApi:
        def list_models(self, sort, **kwargs):
            return trending if sort == "trendingScore" else recent

    tool = HuggingFaceTool(api=FakeApi())
    monkeypatch.setattr(tool, "_read_model_card", lambda model_id: "")

    candidates = tool.fetch_candidates(limit=4)

    assert [item.model_id for item in candidates] == [
        "org/trending-1",
        "org/recent-1",
        "org/trending-2",
        "org/recent-2",
    ]


class FakeHttpResponse:
    ok = True
    headers = {}

    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        return None


class FakePaperSession:
    def get(self, url, timeout):
        if url == "https://huggingface.co/papers":
            return FakeHttpResponse(
                '<a href="/papers/2606.06492">paper</a>'
                '<a href="/papers/2606.06492#community">comments</a>'
            )
        if url == "https://huggingface.co/papers/2606.06492.md":
            return FakeHttpResponse(
                "Title: Code2LoRA\n\n"
                "URL Source: https://arxiv.org/html/2606.06492\n\n"
                "Published Time: Fri, 05 Jun 2026 01:14:40 GMT\n\n"
                "###### Abstract\n\n"
                "A hypernetwork generates repository-specific LoRA adapters."
            )
        if url == "https://huggingface.co/papers/2606.06492":
            return FakeHttpResponse(
                '<meta property="og:image" '
                'content="https://cdn.example.com/paper.png">'
            )
        raise AssertionError(url)


def test_huggingface_papers_tool_creates_paper_candidates():
    candidates = HuggingFacePapersTool(session=FakePaperSession()).fetch_candidates()

    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate.model_id == "paper:2606.06492"
    assert candidate.source_type == "paper"
    assert candidate.pipeline_tag == "paper"
    assert candidate.external_links == ["https://arxiv.org/html/2606.06492"]
    assert candidate.image_urls == ["https://cdn.example.com/paper.png"]
    assert "hypernetwork" in candidate.card_text
