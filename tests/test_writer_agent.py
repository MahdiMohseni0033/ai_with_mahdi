from config import Settings
from agents.writer_agent import WriterAgent
from src.models import Candidate
from src.post_formatter import clean_generated_text, post_from_payload
from src.utils import compact_text
from src.storage.db import initialize_database
from src.storage.repositories import Repository


class FakeLLM:
    def __init__(self):
        self.calls = 0

    def generate_json(self, prompt, system_prompt=None, image_paths=None):
        self.calls += 1
        if self.calls == 1:
            return {
                "title": "مدل تازه",
                "hook": "یک مدل تازه برای اجرای محلی معرفی شده است",
                "body": (
                    "مدل Example Model برای تولید متن طراحی شده و طبق توضیحات "
                    "کارت مدل می‌تواند در سناریوهای عمومی پردازش زبان استفاده شود. "
                    "اطلاعات منتشرشده بر اجرای ساده و دسترسی از Hugging Face تمرکز دارد."
                ),
                "why_it_matters": (
                    "این انتشار می‌تواند برای افرادی که مدل‌های قابل آزمایش و اجرای "
                    "محلی را دنبال می‌کنند مفید باشد، هرچند کیفیت آن باید در هر "
                    "کاربرد به‌صورت مستقل ارزیابی شود."
                ),
                "use_cases": [
                    "آزمایش تولید متن",
                    "ساخت نمونه اولیه",
                    "بررسی اجرای محلی",
                ],
                "hashtags": ["هوش_مصنوعی", "AI", "HuggingFace"],
                "quality_notes": [],
            }
        return {"approved": True, "issues": []}


class FakeSafetyRewriteLLM:
    def __init__(self):
        self.calls = 0

    def generate_json(self, prompt, system_prompt=None, image_paths=None):
        self.calls += 1
        if self.calls == 1:
            return {
                "title": "مدل تازه",
                "hook": "یک مدل تازه با قابلیت ویدئو معرفی شد",
                "body": "این مدل به‌طور قطعی ویدئو را پردازش می‌کند.",
                "why_it_matters": "برای کاربران محلی مهم است.",
                "use_cases": ["پردازش ویدئو"],
                "hashtags": ["AI", "HuggingFace", "LocalAI"],
                "quality_notes": ["self review should be ignored"],
            }
        if self.calls == 2:
            return {"approved": False, "issues": ["Unsupported video claim"]}
        if self.calls == 3:
            return {
                "title": "مدل تازه",
                "hook": "یک مدل تازه برای اجرای محلی معرفی شد",
                "body": "این مدل طبق توضیحات کارت مدل برای تولید متن معرفی شده است.",
                "why_it_matters": "برای آزمایش مدل‌های محلی می‌تواند مفید باشد.",
                "use_cases": ["تولید متن", "ساخت نمونه اولیه"],
                "hashtags": ["AI", "HuggingFace", "LocalAI"],
                "quality_notes": [],
            }
        return {"approved": True, "issues": []}


class FakeRewriteFailureLLM:
    def __init__(self):
        self.calls = 0

    def generate_json(self, prompt, system_prompt=None, image_paths=None):
        self.calls += 1
        if self.calls == 1:
            return {
                "title": "مدل تازه",
                "hook": "یک مدل تازه با ادعای ویدئو",
                "body": "این مدل ویدئو را پردازش می‌کند.",
                "why_it_matters": "برای کاربران مهم است.",
                "use_cases": ["پردازش ویدئو"],
                "hashtags": ["AI", "HuggingFace", "LocalAI"],
            }
        if self.calls == 2:
            return {"approved": False, "issues": ["Unsupported video claim"]}
        if self.calls == 3:
            return {"title": "bad shape"}
        return {"approved": True, "issues": []}


class FakeRewriteStillUnsafeLLM:
    def __init__(self):
        self.calls = 0

    def generate_json(self, prompt, system_prompt=None, image_paths=None):
        self.calls += 1
        if self.calls == 1:
            return {
                "title": "مدل تازه",
                "hook": "یک مدل تازه با ادعای ویدئو",
                "body": "این مدل ویدئو را پردازش می‌کند.",
                "why_it_matters": "برای کاربران مهم است.",
                "use_cases": ["پردازش ویدئو"],
                "hashtags": ["AI", "HuggingFace", "LocalAI"],
            }
        if self.calls == 2:
            return {"approved": False, "issues": ["Unsupported video claim"]}
        if self.calls == 3:
            return {
                "title": "مدل تازه",
                "hook": "هنوز ادعای ویدئو دارد",
                "body": "این مدل ویدئو را پردازش می‌کند.",
                "why_it_matters": "برای کاربران مهم است.",
                "use_cases": ["پردازش ویدئو"],
                "hashtags": ["AI", "HuggingFace", "LocalAI"],
            }
        if self.calls == 4:
            return {"approved": False, "issues": ["Still unsupported"]}
        return {"approved": True, "issues": []}


def make_settings(tmp_path):
    return Settings(
        ollama_model="test",
        ollama_base_url="http://localhost:11434",
        telegram_bot_token="",
        telegram_channel_id="",
        telegram_test_channel_id="",
        database_path=tmp_path / "test.db",
        default_post_language="fa",
        drafts_dir=tmp_path / "drafts",
        image_dir=tmp_path / "drafts" / "images",
    )


def test_writer_generates_and_persists_safe_draft(tmp_path):
    settings = make_settings(tmp_path)
    initialize_database(settings.database_path)
    repository = Repository(settings.database_path)
    candidate = Candidate(
        model_id="example/model",
        source_url="https://huggingface.co/example/model",
        title="model",
        normalized_topic="example/model",
        card_text="Model details and usage.",
    )
    repository.save_candidates([candidate])

    post, draft = WriterAgent(
        settings, repository=repository, llm=FakeLLM()
    ).write_draft(candidate)

    assert draft.file_path.exists()
    assert "<b>" in post.telegram_html
    assert "💡 چرا مهم است؟" in post.telegram_html
    assert "🛠 کاربردهای عملی:" in post.telegram_html
    assert "🔗" in post.telegram_html
    assert "https://huggingface.co/example/model" in post.telegram_html
    assert "#HuggingFace" in post.telegram_html
    assert repository.latest_pending_draft()["id"] == draft.id


def test_writer_rewrites_when_safety_reviewer_flags_issue(tmp_path):
    settings = make_settings(tmp_path)
    initialize_database(settings.database_path)
    repository = Repository(settings.database_path)
    candidate = Candidate(
        model_id="example/model",
        source_url="https://huggingface.co/example/model",
        title="model",
        normalized_topic="example/model",
        card_text="Text generation model.",
    )
    repository.save_candidates([candidate])

    post, _draft = WriterAgent(
        settings, repository=repository, llm=FakeSafetyRewriteLLM()
    ).write_draft(candidate)

    assert "ویدئو" not in post.telegram_html
    assert "Safety review:" not in "\n".join(post.quality_notes)
    assert "self review" not in "\n".join(post.quality_notes)


def test_writer_uses_conservative_fallback_when_rewrite_fails(tmp_path):
    settings = make_settings(tmp_path)
    initialize_database(settings.database_path)
    repository = Repository(settings.database_path)
    candidate = Candidate(
        model_id="example/model",
        source_url="https://huggingface.co/example/model",
        title="model",
        normalized_topic="example/model",
        pipeline_tag="text-generation",
        downloads=120,
        likes=9,
        card_text="Text generation model.",
    )
    repository.save_candidates([candidate])

    post, _draft = WriterAgent(
        settings, repository=repository, llm=FakeRewriteFailureLLM()
    ).write_draft(candidate)

    assert "ویدئو" not in post.telegram_html
    assert "example/model" in post.telegram_html
    assert any("conservative fallback" in note for note in post.quality_notes)


def test_writer_uses_fallback_when_rewrite_still_has_issues(tmp_path):
    settings = make_settings(tmp_path)
    initialize_database(settings.database_path)
    repository = Repository(settings.database_path)
    candidate = Candidate(
        model_id="example/model",
        source_url="https://huggingface.co/example/model",
        title="model",
        normalized_topic="example/model",
        pipeline_tag="text-generation",
        card_text="Text generation model.",
    )
    repository.save_candidates([candidate])

    post, _draft = WriterAgent(
        settings, repository=repository, llm=FakeRewriteStillUnsafeLLM()
    ).write_draft(candidate)

    assert "ویدئو" not in post.telegram_html
    assert any("still had issues" in note for note in post.quality_notes)


def test_paper_posts_use_paper_link_label():
    post = post_from_payload(
        {
            "title": "Paper",
            "hook": "یک Paper جالب",
            "body": "این پژوهش یک ایده تازه را بررسی می‌کند.",
            "why_it_matters": "برای دنبال کردن پژوهش‌های AI مفید است.",
            "use_cases": ["خواندن Abstract"],
            "hashtags": ["AI", "Research", "HuggingFace"],
        },
        "https://huggingface.co/papers/2606.06492",
        source_type="paper",
    )

    assert "مشاهده Paper در Hugging Face" in post.telegram_html


def test_writer_fallback_is_paper_aware(tmp_path):
    settings = make_settings(tmp_path)
    repository = Repository(settings.database_path)
    writer = WriterAgent(settings, repository=repository, llm=FakeLLM())
    candidate = Candidate(
        model_id="paper:2606.06492",
        source_url="https://huggingface.co/papers/2606.06492",
        title="Code2LoRA",
        normalized_topic="code2lora",
        source_type="paper",
        pipeline_tag="paper",
    )

    post = writer._fallback_post(candidate)

    assert "Paper" in post.telegram_html
    assert "مدل با برچسب" not in post.telegram_html
    assert "مشاهده Paper در Hugging Face" in post.telegram_html


def test_caption_safe_post_keeps_caption_under_telegram_photo_limit(tmp_path):
    settings = make_settings(tmp_path)
    writer = WriterAgent(settings, repository=Repository(settings.database_path), llm=FakeLLM())
    candidate = Candidate(
        model_id="paper:2606.04743",
        source_url="https://huggingface.co/papers/2606.04743",
        title="TIDE",
        normalized_topic="tide",
        source_type="paper",
    )
    post = post_from_payload(
        {
            "title": "TIDE",
            "hook": "یک هوک خیلی بلند " * 20,
            "body": "یک متن بلند درباره مقاله " * 80,
            "why_it_matters": "این موضوع مهم است " * 40,
            "use_cases": ["کاربرد اول " * 30, "کاربرد دوم " * 30, "کاربرد سوم"],
            "hashtags": ["AI", "Research", "HuggingFace", "Paper", "Agents"],
        },
        candidate.source_url,
        source_type="paper",
    )

    shortened = writer._caption_safe_post(candidate, post)

    from src.post_formatter import plain_preview

    assert len(plain_preview(shortened.telegram_html)) <= 1024


def test_generated_text_cleanup_removes_awkward_mixed_script_artifacts():
    assert clean_generated_text("پapers جدیدی معرفی شد") == "یک Paper جدید معرفی شد"
    assert clean_generated_text("پAPER جدیدی معرفی شد") == "یک Paper جدید معرفی شد"
    assert clean_generated_text("اینferredence سریع‌تر است") == "inference سریع‌تر است"


def test_compact_text_prefers_word_boundary():
    text = "این یک جمله طولانی برای تست کوتاه سازی متن فارسی است"

    compacted = compact_text(text, 31)

    assert compacted == "این یک جمله طولانی برای تست…"
