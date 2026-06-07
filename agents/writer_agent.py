from __future__ import annotations

import re
import sys
from datetime import datetime, timezone
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents.ranker_agent import RankerAgent
from agents.research_agent import ResearchAgent
from config import Settings, load_settings
from src.llm_interface import OllamaClient, OllamaError
from src.models import Candidate, Draft, GeneratedPost
from src.post_formatter import format_telegram_html, plain_preview, post_from_payload
from src.storage.db import initialize_database
from src.storage.repositories import Repository
from src.tools.image_tool import ImageTool
from src.utils import compact_text, json_dumps, load_prompt


class WriterAgent:
    def __init__(
        self,
        settings: Settings,
        *,
        repository: Repository | None = None,
        llm: OllamaClient | None = None,
        image_tool: ImageTool | None = None,
    ):
        self.settings = settings
        self.repository = repository or Repository(settings.database_path)
        self.llm = llm or OllamaClient(settings)
        self.image_tool = image_tool or ImageTool()

    def _generate(self, candidate: Candidate, history: list[dict]) -> GeneratedPost:
        base_prompt = (
            "Create one post using only the supplied facts. Return one JSON object "
            "with title, hook, body, why_it_matters, use_cases (array), hashtags "
            "(array), and quality_notes (array). Do not return HTML. Keep the "
            "final Telegram post concise: one hook, two short explanation "
            "paragraphs at most, and 3-4 practical use cases. If the model card "
            "describes a family of models, only attribute a capability to this "
            "exact candidate when the excerpt explicitly supports it. Use "
            "friendly Persian, a curiosity-driven hook, and 3-6 tasteful "
            "emojis without becoming clickbait. Avoid mechanical AI prose: "
            "short warm sentences, no filler, no corporate press-release tone.\n\n"
            f"Candidate:\n{json_dumps(candidate.prompt_dict())}\n\n"
            f"Recent post summaries to avoid repeating:\n{json_dumps(history)}"
        )
        prompt = base_prompt
        post: GeneratedPost | None = None
        for attempt in range(2):
            payload = self.llm.generate_json(
                prompt, system_prompt=load_prompt("writer_agent_fa.md")
            )
            post = post_from_payload(
                payload, candidate.source_url, source_type=candidate.source_type
            )
            length = len(plain_preview(post.telegram_html))
            if length <= 1050:
                return post
            prompt = (
                base_prompt
                + "\n\nThe previous draft was too long "
                f"({length} characters). Rewrite it under 1000 characters. "
                "Remove extra background details and keep only the strongest "
                "facts supported by the candidate metadata."
            )
        if post is None:
            raise RuntimeError("Writer did not generate a post.")
        return post

    def _review(self, candidate: Candidate, post: GeneratedPost) -> list[str]:
        prompt = (
            "Review this proposed post against the supplied candidate facts. "
            "Return JSON with `approved` (boolean) and `issues` (array of short "
            "strings). Treat unsupported claims as issues.\n\n"
            f"Facts:\n{json_dumps(candidate.prompt_dict())}\n\n"
            f"Post:\n{post.telegram_html}"
        )
        try:
            result = self.llm.generate_json(
                prompt, system_prompt=load_prompt("safety_reviewer.md")
            )
        except OllamaError as exc:
            return [f"Safety review unavailable: {exc}"]
        issues = [
            compact_text(str(item), 320)
            for item in result.get("issues", [])
            if str(item).strip()
        ]
        if not result.get("approved", False) and not issues:
            issues.append("Safety reviewer did not approve the draft.")
        return issues

    def _rewrite_for_safety(
        self, candidate: Candidate, post: GeneratedPost, issues: list[str]
    ) -> GeneratedPost:
        prompt = (
            "Rewrite the post as JSON fields only. Fix every safety issue. "
            "Do not mention unsupported modalities, architecture, benchmarks, "
            "authors, licenses, or capabilities. Keep the final Telegram post "
            "under 1000 Persian characters. Return exactly this JSON shape: "
            '{"title":"","hook":"","body":"","why_it_matters":"","use_cases":[],"hashtags":[],"quality_notes":[]}.\n\n'
            f"Facts:\n{json_dumps(candidate.prompt_dict())}\n\n"
            f"Safety issues:\n{json_dumps(issues)}\n\n"
            f"Previous post:\n{post.telegram_html}"
        )
        payload = self.llm.generate_json(
            prompt, system_prompt=load_prompt("writer_agent_fa.md")
        )
        return post_from_payload(
            payload, candidate.source_url, source_type=candidate.source_type
        )

    def _rewrite_for_length(
        self, candidate: Candidate, post: GeneratedPost
    ) -> GeneratedPost:
        prompt = (
            "Rewrite the post as JSON fields only. Keep all claims factual, "
            "but make it under 950 Persian characters so it can fit as a "
            "Telegram photo caption. Use a friendly, non-mechanical tone. "
            "Return exactly this JSON shape: "
            '{"title":"","hook":"","body":"","why_it_matters":"","use_cases":[],"hashtags":[],"quality_notes":[]}.\n\n'
            f"Facts:\n{json_dumps(candidate.prompt_dict())}\n\n"
            f"Previous post:\n{post.telegram_html}"
        )
        payload = self.llm.generate_json(
            prompt, system_prompt=load_prompt("writer_agent_fa.md")
        )
        return post_from_payload(
            payload, candidate.source_url, source_type=candidate.source_type
        )

    def _fallback_post(self, candidate: Candidate) -> GeneratedPost:
        if candidate.source_type == "paper":
            payload = {
                "title": f"نگاهی به {candidate.title}",
                "hook": f"👀 یک Paper تازه برای دنبال‌کردن: {candidate.title}",
                "body": (
                    "این پژوهش در Hugging Face Papers معرفی شده و خلاصه رسمی آن "
                    "در صفحه منبع در دسترس است. چون جزئیات روش و نتایج به متن "
                    "مقاله وابسته است، بهتر است ادعاهای فنی را از همان صفحه و "
                    "لینک arXiv بررسی کنیم."
                ),
                "why_it_matters": (
                    "برای دنبال‌کردن ایده‌های تازه AI، Papers روزانه Hugging Face "
                    "یک مسیر سریع و قابل اتکاست: عنوان، Abstract، بحث‌ها و لینک "
                    "منبع در یک جا جمع شده‌اند."
                ),
                "use_cases": [
                    "🔍 خواندن سریع Abstract",
                    "🧪 بررسی ایده برای پروژه‌های پژوهشی",
                    "📌 ذخیره مقاله‌های مهم برای مطالعه عمیق‌تر",
                ],
                "hashtags": ["AI", "Research", "HuggingFace", "Paper"],
                "quality_notes": [],
            }
            return post_from_payload(
                payload, candidate.source_url, source_type=candidate.source_type
            )

        pipeline = candidate.pipeline_tag or "نامشخص"
        popularity = []
        if candidate.downloads:
            popularity.append(f"{candidate.downloads:,} downloads")
        if candidate.likes:
            popularity.append(f"{candidate.likes:,} likes")
        popularity_text = (
            " و ".join(popularity)
            if popularity
            else "اطلاعات محبوبیت کامل در دسترس نیست"
        )
        payload = {
            "title": f"نگاهی به {candidate.model_id}",
            "hook": f"👀 یک مدل تازه برای بررسی: {candidate.model_id}",
            "body": (
                f"اگر مدل‌های تازه را دنبال می‌کنید، این یکی می‌تواند جالب باشد. "
                f"مدل با برچسب اصلی {pipeline} منتشر شده و صفحه رسمی آن "
                f"در Hugging Face در دسترس است. متادیتای فعلی مدل {popularity_text} "
                "را نشان می‌دهد. چون جزئیات قابلیت‌ها به کارت مدل وابسته است، "
                "بهتر است ادعاهای فنی و کیفیت خروجی را از همان صفحه رسمی و با "
                "آزمایش مستقل بررسی کنیم."
            ),
            "why_it_matters": (
                "برای پیدا کردن ابزارهای تازه، چنین صفحه‌هایی نقطه شروع خوبی "
                "هستند: می‌توان فایل‌ها، کارت مدل، مجوز، نمونه استفاده و لینک‌های "
                "مرتبط را مستقیم از منبع اصلی بررسی کرد."
            ),
            "use_cases": [
                "🔍 بررسی سریع کارت مدل و فایل‌ها",
                "🧪 ارزیابی مستقل روی داده‌های خودتان",
                "⚖️ مقایسه با مدل‌های مشابه در همان دسته",
            ],
            "hashtags": ["AI", "HuggingFace", "OpenModels", "AIWithMahdi"],
            "quality_notes": [],
        }
        return post_from_payload(
            payload, candidate.source_url, source_type=candidate.source_type
        )

    def _caption_safe_post(
        self, candidate: Candidate, post: GeneratedPost
    ) -> GeneratedPost:
        body = compact_text(post.body, 360)
        why_it_matters = compact_text(post.why_it_matters, 180)
        use_cases = [compact_text(item, 75) for item in post.use_cases[:2]]
        hashtags = post.hashtags[:4]
        telegram_html = format_telegram_html(
            hook=compact_text(post.hook, 130),
            body=body,
            why_it_matters=why_it_matters,
            use_cases=use_cases,
            model_url=candidate.source_url,
            hashtags=hashtags,
            source_type=candidate.source_type,
        )
        return GeneratedPost(
            title=post.title,
            hook=post.hook,
            body=body,
            why_it_matters=why_it_matters,
            use_cases=use_cases,
            links=post.links,
            hashtags=hashtags,
            telegram_html=telegram_html,
            quality_notes=list(post.quality_notes),
        )

    def _local_checks(self, post: GeneratedPost) -> list[str]:
        notes: list[str] = []
        length = len(plain_preview(post.telegram_html))
        if length < 600:
            notes.append(f"Post is shorter than the target range ({length} chars).")
        if length > 1000:
            notes.append(f"Post is longer than the target range ({length} chars).")
        if not 3 <= len(post.hashtags) <= 6:
            notes.append("Post should contain 3-6 hashtags.")
        return notes

    def _draft_path(self, candidate: Candidate) -> Path:
        self.settings.drafts_dir.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", candidate.model_id).strip("-")
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        return self.settings.drafts_dir / f"{timestamp}_{slug}.html"

    def write_draft(self, candidate: Candidate) -> tuple[GeneratedPost, Draft]:
        post = self._generate(candidate, self.repository.compact_history())
        post.quality_notes = []
        local_notes = self._local_checks(post)
        safety_issues = self._review(candidate, post)
        if safety_issues:
            try:
                post = self._rewrite_for_safety(candidate, post, safety_issues)
                post.quality_notes = []
                local_notes = self._local_checks(post)
                safety_issues = self._review(candidate, post)
                if safety_issues:
                    post = self._fallback_post(candidate)
                    post.quality_notes = []
                    local_notes = self._local_checks(post)
                    safety_issues = self._review(candidate, post)
                    local_notes.append(
                        "Used conservative fallback because the safety rewrite "
                        "still had issues."
                    )
            except (OllamaError, ValueError) as exc:
                post = self._fallback_post(candidate)
                post.quality_notes = []
                local_notes = self._local_checks(post)
                safety_issues = self._review(candidate, post)
                local_notes.append(
                    f"Used conservative fallback after safety rewrite failed: {exc}"
                )
        post.quality_notes.extend(local_notes)
        post.quality_notes.extend(
            f"Safety review: {issue}" for issue in safety_issues
        )
        if len(plain_preview(post.telegram_html)) > 1000:
            try:
                shortened = self._rewrite_for_length(candidate, post)
                shortened_issues = self._review(candidate, shortened)
                if (
                    not shortened_issues
                    and len(plain_preview(shortened.telegram_html)) <= 1000
                ):
                    post = shortened
                    post.quality_notes = self._local_checks(post)
                    post.quality_notes.append("Shortened to fit Telegram photo caption.")
            except (OllamaError, ValueError):
                pass
        image_path = self.image_tool.select_relevant_image(
            candidate,
            self.llm,
            self.settings.image_dir,
        )
        if image_path and len(plain_preview(post.telegram_html)) > 1024:
            post = self._caption_safe_post(candidate, post)
            post.quality_notes = [
                note for note in post.quality_notes if not note.startswith("Post is longer")
            ]
            post.quality_notes.append("Condensed post to fit Telegram photo caption.")
        if image_path and len(plain_preview(post.telegram_html)) > 1024:
            image_path.unlink(missing_ok=True)
            image_path = None
            post.quality_notes.append("Skipped image because caption is still too long.")
        if image_path:
            post.quality_notes.append(f"Attached relevant image: {image_path.name}")
        path = self._draft_path(candidate)
        path.write_text(post.telegram_html + "\n", encoding="utf-8")
        draft = self.repository.create_draft(
            self.repository.candidate_id(candidate.model_id),
            post.title,
            post.telegram_html,
            path,
            post.quality_notes,
            image_path,
        )
        return post, draft


def main() -> None:
    settings = load_settings()
    initialize_database(settings.database_path)
    repository = Repository(settings.database_path)
    candidates = ResearchAgent(settings, repository=repository).research()
    ranked = RankerAgent(settings, repository=repository).rank(candidates)
    selected = next(
        (item.candidate for item in ranked if not item.duplicate_reason), None
    )
    if selected is None:
        raise SystemExit("No non-duplicate candidate is available.")
    post, draft = WriterAgent(settings, repository=repository).write_draft(selected)
    print(plain_preview(post.telegram_html))
    print(f"\nDraft saved to {draft.file_path}")
    if post.quality_notes:
        print("Quality notes:")
        for note in post.quality_notes:
            print(f"- {note}")


if __name__ == "__main__":
    main()
