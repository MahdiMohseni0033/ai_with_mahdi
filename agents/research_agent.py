from __future__ import annotations

import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import Settings, load_settings
from src.models import Candidate
from src.storage.db import initialize_database
from src.storage.repositories import Repository
from src.tools.huggingface_tool import HuggingFacePapersTool, HuggingFaceTool


class ResearchAgent:
    def __init__(
        self,
        settings: Settings,
        *,
        tool: HuggingFaceTool | None = None,
        papers_tool: HuggingFacePapersTool | None = None,
        repository: Repository | None = None,
    ):
        self.settings = settings
        self.tool = tool or HuggingFaceTool()
        self.papers_tool = papers_tool or HuggingFacePapersTool()
        self.repository = repository or Repository(settings.database_path)
        self.last_source_counts: dict[str, int] = {}

    def research(self) -> list[Candidate]:
        candidates = self.tool.fetch_candidates(self.settings.candidate_limit)
        paper_limit = max(4, min(10, self.settings.candidate_limit // 3))
        candidates.extend(self.papers_tool.fetch_candidates(paper_limit))
        counts: dict[str, int] = {}
        for candidate in candidates:
            counts[candidate.source_type] = counts.get(candidate.source_type, 0) + 1
        self.last_source_counts = counts
        self.repository.save_candidates(candidates)
        return candidates


def main() -> None:
    settings = load_settings()
    initialize_database(settings.database_path)
    candidates = ResearchAgent(settings).research()
    for candidate in candidates:
        print(
            f"{candidate.model_id} | {candidate.pipeline_tag or 'unknown'} | "
            f"downloads={candidate.downloads} likes={candidate.likes}"
        )
    print(f"\nSaved {len(candidates)} candidates.")


if __name__ == "__main__":
    main()
