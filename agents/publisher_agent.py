from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import Settings, load_settings
from src.models import Candidate, Draft, PublishResult
from src.post_formatter import plain_preview
from src.storage.db import initialize_database
from src.storage.repositories import Repository
from src.tools.telegram_tool import TelegramTool


class PublisherAgent:
    def __init__(
        self,
        settings: Settings,
        *,
        repository: Repository | None = None,
        telegram: TelegramTool | None = None,
    ):
        self.settings = settings
        self.repository = repository or Repository(settings.database_path)
        self.telegram = telegram or TelegramTool(settings.telegram_bot_token)

    def publish(
        self,
        candidate: Candidate,
        draft: Draft,
        *,
        test_channel: bool = False,
        allow_unapproved: bool = False,
    ) -> PublishResult:
        if draft.status != "approved" and not allow_unapproved:
            raise ValueError(
                "Draft is not approved. Use the approval flow or the explicit "
                "--auto-publish CLI flag."
            )
        channel_id = self.settings.telegram_channel(test_channel)
        if not channel_id:
            variable = (
                "TELEGRAM_TEST_CHANNEL_ID"
                if test_channel
                else "TELEGRAM_CHANNEL_ID"
            )
            raise ValueError(f"{variable} is not configured.")
        publish_method = "sendMessage"
        if draft.image_path:
            if len(plain_preview(draft.telegram_html)) > 1024:
                raise ValueError(
                    "Draft has an image but the Telegram caption is over "
                    "1024 characters. Shorten the draft before publishing."
                )
            result = self.telegram.send_photo(
                channel_id,
                draft.image_path,
                draft.telegram_html,
            )
            publish_method = "sendPhoto"
        else:
            result = self.telegram.send_message(channel_id, draft.telegram_html)
        self.repository.record_publication(
            draft_id=draft.id,
            candidate_id=draft.candidate_id,
            candidate=candidate,
            channel_id=channel_id,
            message_id=result.message_id,
            response=result.response,
            content_html=draft.telegram_html,
            image_path=draft.image_path,
            publish_method=publish_method,
        )
        return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", help="Use test channel")
    args = parser.parse_args()
    settings = load_settings()
    initialize_database(settings.database_path)
    repository = Repository(settings.database_path)
    row = repository.latest_approved_draft()
    if row is None:
        raise SystemExit("No approved draft found.")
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
    candidate = repository.candidate_by_id(draft.candidate_id)
    result = PublisherAgent(settings, repository=repository).publish(
        candidate, draft, test_channel=args.test
    )
    print(f"Published Telegram message {result.message_id}.")


if __name__ == "__main__":
    main()
