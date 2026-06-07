from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import load_settings
from src.models import Draft
from src.post_formatter import plain_preview
from src.storage.db import initialize_database
from src.storage.repositories import Repository


class ApprovalAgent:
    def __init__(
        self,
        repository: Repository,
        *,
        input_fn: Callable[[str], str] = input,
    ):
        self.repository = repository
        self.input_fn = input_fn

    def show_preview(self, draft: Draft) -> None:
        print("\n" + "=" * 72)
        print(plain_preview(draft.telegram_html))
        print("=" * 72)
        print(f"Draft: {draft.file_path}")
        if draft.image_path:
            print(f"Image: {draft.image_path}")
        if draft.quality_notes:
            print("\nQuality notes:")
            for note in draft.quality_notes:
                print(f"- {note}")

    def request_approval(self, draft: Draft, model_id: str) -> str:
        while True:
            self.show_preview(draft)
            choice = self.input_fn(
                "\n[A] approve and publish  [E] edit draft manually  "
                "[R] reject  [S] skip  [Q] quit\n> "
            ).strip().casefold()
            if choice == "a":
                self.repository.update_draft(draft.id, status="approved")
                draft.status = "approved"
                return "approve"
            if choice == "e":
                self.input_fn(
                    f"Edit {draft.file_path}, save it, then press Enter to reload: "
                )
                draft.telegram_html = draft.file_path.read_text(
                    encoding="utf-8"
                ).strip()
                self.repository.update_draft(
                    draft.id, telegram_html=draft.telegram_html
                )
                continue
            if choice == "r":
                self.repository.update_draft(draft.id, status="rejected")
                self.repository.mark_candidate_status(
                    model_id, "rejected", "Rejected during human approval."
                )
                draft.status = "rejected"
                return "reject"
            if choice == "s":
                self.repository.update_draft(draft.id, status="skipped")
                draft.status = "skipped"
                return "skip"
            if choice == "q":
                return "quit"
            print("Unknown choice. Enter A, E, R, S, or Q.")


def main() -> None:
    settings = load_settings()
    initialize_database(settings.database_path)
    repository = Repository(settings.database_path)
    row = repository.latest_pending_draft()
    if row is None:
        raise SystemExit("No pending draft found.")
    draft = Draft(
        id=row["id"],
        candidate_id=row["candidate_id"],
        title=row["title"],
        telegram_html=row["telegram_html"],
        file_path=Path(row["file_path"]),
        image_path=row["image_path"],
        status=row["status"],
        quality_notes=row["quality_notes"],
        created_at=row["created_at"],
    )
    decision = ApprovalAgent(repository).request_approval(draft, row["model_id"])
    print(f"Decision: {decision}")


if __name__ == "__main__":
    main()
