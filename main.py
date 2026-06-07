from __future__ import annotations

import argparse
import sys
from typing import Any

from agents.approval_agent import ApprovalAgent
from agents.publisher_agent import PublisherAgent
from agents.ranker_agent import RankerAgent
from agents.research_agent import ResearchAgent
from agents.writer_agent import WriterAgent
from config import Settings, load_settings
from src.llm_interface import OllamaClient
from src.post_formatter import plain_preview
from src.storage.db import initialize_database
from src.storage.repositories import Repository
from src.tools.telegram_tool import TelegramError, TelegramTool


def run_pipeline(
    settings: Settings,
    *,
    dry_run: bool = False,
    auto_publish: bool = False,
    test_channel: bool = False,
    research_agent: Any | None = None,
    ranker_agent: Any | None = None,
    writer_agent: Any | None = None,
    approval_agent: Any | None = None,
    publisher_agent: Any | None = None,
) -> dict[str, Any]:
    initialize_database(settings.database_path)
    repository = Repository(settings.database_path)
    llm = OllamaClient(settings)
    research_agent = research_agent or ResearchAgent(
        settings, repository=repository
    )
    ranker_agent = ranker_agent or RankerAgent(
        settings, repository=repository, llm=llm
    )
    writer_agent = writer_agent or WriterAgent(
        settings, repository=repository, llm=llm
    )
    publisher_agent = publisher_agent or PublisherAgent(
        settings, repository=repository
    )

    print("Researching Hugging Face candidates...")
    candidates = research_agent.research()
    if not candidates:
        raise RuntimeError("No Hugging Face candidates were found.")
    counts = getattr(research_agent, "last_source_counts", {})
    image_count = sum(1 for candidate in candidates if candidate.image_urls)
    if counts:
        source_text = ", ".join(
            f"{count} {source_type}" for source_type, count in sorted(counts.items())
        )
        print(
            f"Found {len(candidates)} candidates ({source_text}); "
            f"{image_count} have image candidates. Ranking..."
        )
    else:
        print(f"Found {len(candidates)} candidates. Ranking...")
    ranked = ranker_agent.rank(candidates)
    selected = next(
        (item.candidate for item in ranked if not item.duplicate_reason), None
    )
    if selected is None:
        raise RuntimeError("All candidates were rejected as recent duplicates.")
    print(
        f"Selected {selected.model_id} "
        f"(score {next(item.final_score for item in ranked if item.candidate is selected):.2f})."
    )
    post, draft = writer_agent.write_draft(selected)
    if draft.image_path:
        print(f"Approved image: {draft.image_path}")
    else:
        print("No approved relevant image for this draft; using text-only post.")

    if dry_run:
        print("\n" + "=" * 72)
        print(plain_preview(post.telegram_html))
        print("=" * 72)
        if draft.image_path:
            print(f"Image: {draft.image_path}")
        if post.quality_notes:
            print("Quality notes:")
            for note in post.quality_notes:
                print(f"- {note}")
        print(f"Dry run: draft saved to {draft.file_path}; nothing was published.")
        repository.update_draft(draft.id, status="dry_run")
        draft.status = "dry_run"
        return {"status": "dry_run", "candidate": selected, "draft": draft}

    if auto_publish:
        blocking_notes = [
            note for note in post.quality_notes if note.startswith("Safety review:")
        ]
        if blocking_notes:
            raise RuntimeError(
                "Safety review found issues; draft was saved but auto-publish "
                f"was blocked. Draft: {draft.file_path}"
            )
        result = publisher_agent.publish(
            selected,
            draft,
            test_channel=test_channel,
            allow_unapproved=True,
        )
        method = "sendPhoto" if draft.image_path else "sendMessage"
        print(f"Published Telegram message {result.message_id} via {method}.")
        return {
            "status": "published",
            "candidate": selected,
            "draft": draft,
            "publish_result": result,
        }

    approval_agent = approval_agent or ApprovalAgent(repository)
    decision = approval_agent.request_approval(draft, selected.model_id)
    if decision != "approve":
        print(f"Draft was not published ({decision}).")
        return {"status": decision, "candidate": selected, "draft": draft}
    result = publisher_agent.publish(selected, draft, test_channel=test_channel)
    print(f"Published Telegram message {result.message_id}.")
    return {
        "status": "published",
        "candidate": selected,
        "draft": draft,
        "publish_result": result,
    }


def _print_rows(rows: list[dict], columns: list[str]) -> None:
    if not rows:
        print("No records found.")
        return
    widths = {
        column: min(
            60,
            max(len(column), *(len(str(row.get(column, ""))) for row in rows)),
        )
        for column in columns
    }
    print("  ".join(column.ljust(widths[column]) for column in columns))
    print("  ".join("-" * widths[column] for column in columns))
    for row in rows:
        print(
            "  ".join(
                str(row.get(column, ""))[: widths[column]].ljust(widths[column])
                for column in columns
            )
        )


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Research AI models and prepare AI with Mahdi Telegram posts."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="Run the full pipeline")
    mode = run_parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--auto-publish", action="store_true")
    run_parser.add_argument(
        "--test-channel",
        action="store_true",
        help="Publish to TELEGRAM_TEST_CHANNEL_ID after approval",
    )
    run_parser.add_argument(
        "--n-posts",
        type=positive_int,
        default=1,
        help="Run the complete pipeline this many times (default: 1)",
    )
    subparsers.add_parser("candidates", help="Show recent candidates")
    subparsers.add_parser("history", help="Show published post history")
    subparsers.add_parser(
        "publish-test", help="Send a simple message to the configured test channel"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load_settings()
    initialize_database(settings.database_path)
    repository = Repository(settings.database_path)
    try:
        if args.command == "run":
            for index in range(args.n_posts):
                if args.n_posts > 1:
                    print(f"\n--- Post {index + 1} of {args.n_posts} ---")
                run_pipeline(
                    settings,
                    dry_run=args.dry_run,
                    auto_publish=args.auto_publish,
                    test_channel=args.test_channel,
                )
        elif args.command == "candidates":
            _print_rows(
                repository.list_candidates(),
                ["model_id", "pipeline_tag", "final_score", "status", "updated_at"],
            )
        elif args.command == "history":
            _print_rows(
                repository.list_history(),
                ["model_id", "telegram_message_id", "published_at", "source_url"],
            )
        elif args.command == "publish-test":
            channel_id = settings.telegram_test_channel_id
            result = TelegramTool(settings.telegram_bot_token).send_message(
                channel_id,
                "<b>AI with Mahdi</b>\n\nTelegram bot test succeeded.",
            )
            print(f"Test message sent. Telegram message ID: {result.message_id}")
    except (RuntimeError, ValueError, TelegramError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
