from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents.research_agent import ResearchAgent
from config import Settings, load_settings
from src.llm_interface import OllamaClient, OllamaError
from src.models import Candidate, RankedCandidate
from src.storage.db import initialize_database
from src.storage.repositories import Repository
from src.tools.text_similarity_tool import most_similar
from src.utils import canonicalize_url, load_prompt, parse_datetime


GENERAL_AUDIENCE_PIPELINES = {
    "text-generation",
    "image-text-to-text",
    "text-to-image",
    "automatic-speech-recognition",
    "text-to-speech",
    "image-classification",
    "object-detection",
    "feature-extraction",
    "sentence-similarity",
    "paper",
}


class RankerAgent:
    def __init__(
        self,
        settings: Settings,
        *,
        repository: Repository | None = None,
        llm: OllamaClient | None = None,
    ):
        self.settings = settings
        self.repository = repository or Repository(settings.database_path)
        self.llm = llm

    def _duplicate_reason(
        self, candidate: Candidate, history: list[dict]
    ) -> str:
        candidate_url = canonicalize_url(candidate.source_url)
        for previous in history:
            if candidate.model_id.casefold() == previous["model_id"].casefold():
                return "Exact model ID was published recently."
            if candidate_url == canonicalize_url(previous["source_url"]):
                return "Canonical model URL was published recently."
            if candidate.normalized_topic == previous["normalized_topic"]:
                return "Normalized topic was published recently."

        similarity, closest = most_similar(
            candidate.normalized_topic,
            [item["normalized_topic"] for item in history],
        )
        if similarity >= self.settings.similarity_threshold:
            return (
                f"Topic similarity {similarity:.2f} exceeds threshold "
                f"({closest})."
            )
        return ""

    def _deterministic_score(self, candidate: Candidate) -> tuple[float, str]:
        modified = parse_datetime(candidate.modified_at or candidate.created_at)
        if modified:
            age_days = max(
                0.0,
                (datetime.now(timezone.utc) - modified).total_seconds() / 86400,
            )
            recency = max(0.0, 28.0 - age_days * 0.8)
        else:
            recency = 4.0
        downloads = min(22.0, math.log10(candidate.downloads + 1) * 3.7)
        likes = min(14.0, math.log10(candidate.likes + 1) * 4.5)
        trending = min(10.0, math.log1p(max(candidate.trending_score, 0)) * 3)
        card = candidate.card_quality * 16
        usefulness = 10.0 if candidate.pipeline_tag in GENERAL_AUDIENCE_PIPELINES else 6.0
        source_bonus = 8.0 if candidate.source_type == "paper" else 0.0
        total = recency + downloads + likes + trending + card + usefulness + 10
        total += source_bonus
        reason = (
            f"recency={recency:.1f}, downloads={downloads:.1f}, "
            f"likes={likes:.1f}, trending={trending:.1f}, "
            f"card={card:.1f}, audience={usefulness:.1f}, "
            f"source={source_bonus:.1f}"
        )
        return round(total, 2), reason

    def _qualitative_adjustments(
        self, ranked: list[RankedCandidate]
    ) -> dict[str, tuple[float, str]]:
        if self.llm is None:
            return {}
        payload = [
            {
                "model_id": item.candidate.model_id,
                "pipeline_tag": item.candidate.pipeline_tag,
                "score": item.deterministic_score,
                "card_excerpt": item.candidate.card_text[:1200],
            }
            for item in ranked
            if not item.duplicate_reason
        ][:8]
        if not payload:
            return {}
        prompt = (
            "Rank these candidates. Return JSON with key `rankings`, containing "
            "objects with model_id, adjustment (-8 to 8), and reason.\n\n"
            + json.dumps(payload, ensure_ascii=False)
        )
        try:
            response = self.llm.generate_json(
                prompt, system_prompt=load_prompt("ranker_agent.md")
            )
        except OllamaError:
            return {}
        adjustments: dict[str, tuple[float, str]] = {}
        for item in response.get("rankings", []):
            model_id = str(item.get("model_id", ""))
            try:
                adjustment = max(-8.0, min(8.0, float(item.get("adjustment", 0))))
            except (TypeError, ValueError):
                adjustment = 0.0
            adjustments[model_id] = (adjustment, str(item.get("reason", "")))
        return adjustments

    def rank(self, candidates: list[Candidate]) -> list[RankedCandidate]:
        history = self.repository.recent_published(
            days=self.settings.recent_post_days
        )
        ranked: list[RankedCandidate] = []
        for candidate in candidates:
            score, reason = self._deterministic_score(candidate)
            duplicate_reason = self._duplicate_reason(candidate, history)
            ranked.append(
                RankedCandidate(
                    candidate=candidate,
                    deterministic_score=score,
                    final_score=0.0 if duplicate_reason else score,
                    rank_reason=reason,
                    duplicate_reason=duplicate_reason,
                )
            )

        adjustments = self._qualitative_adjustments(ranked)
        for item in ranked:
            adjustment, reason = adjustments.get(
                item.candidate.model_id, (0.0, "")
            )
            item.qualitative_score = adjustment
            if not item.duplicate_reason:
                item.final_score = round(
                    item.deterministic_score + adjustment, 2
                )
            if reason:
                item.rank_reason = f"{item.rank_reason}; LLM: {reason}"

        ranked.sort(key=lambda item: item.final_score, reverse=True)
        self.repository.save_rankings(ranked)
        return ranked


def main() -> None:
    settings = load_settings()
    initialize_database(settings.database_path)
    repository = Repository(settings.database_path)
    candidates = ResearchAgent(settings, repository=repository).research()
    ranked = RankerAgent(
        settings,
        repository=repository,
        llm=OllamaClient(settings),
    ).rank(candidates)
    for item in ranked[:10]:
        suffix = f" REJECTED: {item.duplicate_reason}" if item.duplicate_reason else ""
        print(f"{item.final_score:6.2f} {item.candidate.model_id}{suffix}")


if __name__ == "__main__":
    main()
