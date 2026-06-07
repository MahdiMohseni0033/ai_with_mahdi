import main as main_module

from agents.publisher_agent import PublisherAgent
from config import Settings, load_settings
from main import run_pipeline
from src.models import Candidate, GeneratedPost, PublishResult, RankedCandidate
from src.storage.repositories import Repository


def make_settings(tmp_path):
    return Settings(
        ollama_model="test-model",
        ollama_base_url="http://localhost:11434",
        telegram_bot_token="",
        telegram_channel_id="",
        telegram_test_channel_id="",
        database_path=tmp_path / "pipeline.db",
        default_post_language="fa",
        drafts_dir=tmp_path / "drafts",
        image_dir=tmp_path / "drafts" / "images",
    )


class FakeResearch:
    def __init__(self, settings, candidate):
        self.repository = Repository(settings.database_path)
        self.candidate = candidate
        self.last_source_counts = {}

    def research(self):
        self.repository.save_candidates([self.candidate])
        self.last_source_counts = {self.candidate.source_type: 1}
        return [self.candidate]


class FakeRanker:
    def __init__(self, candidate):
        self.candidate = candidate

    def rank(self, candidates):
        return [
            RankedCandidate(
                candidate=self.candidate,
                deterministic_score=80,
                final_score=80,
            )
        ]


class FakeWriter:
    def __init__(self, settings, candidate):
        self.settings = settings
        self.candidate = candidate
        self.repository = Repository(settings.database_path)

    def write_draft(self, candidate):
        html = (
            "<b>پیش‌نمایش</b>\n\nمتن آزمایشی\n\n"
            '<a href="https://huggingface.co/example/model">مدل</a>'
        )
        self.settings.drafts_dir.mkdir(parents=True, exist_ok=True)
        path = self.settings.drafts_dir / "draft.html"
        path.write_text(html, encoding="utf-8")
        post = GeneratedPost(
            title="draft",
            hook="پیش‌نمایش",
            body="متن آزمایشی",
            why_it_matters="مهم است",
            use_cases=[],
            links=[candidate.source_url],
            hashtags=[],
            telegram_html=html,
        )
        draft = self.repository.create_draft(
            self.repository.candidate_id(candidate.model_id),
            post.title,
            html,
            path,
            [],
        )
        return post, draft


class FailingPublisher:
    def publish(self, *args, **kwargs):
        raise AssertionError("Dry run must not publish")


class FakeTelegram:
    def __init__(self):
        self.photo_calls = []
        self.message_calls = []

    def send_photo(self, channel_id, image_path, caption):
        self.photo_calls.append((channel_id, image_path, caption))
        return PublishResult(
            ok=True,
            message_id=99,
            channel_id=channel_id,
            response={"ok": True, "result": {"message_id": 99}},
        )

    def send_message(self, channel_id, text):
        self.message_calls.append((channel_id, text))
        return PublishResult(
            ok=True,
            message_id=100,
            channel_id=channel_id,
            response={"ok": True, "result": {"message_id": 100}},
        )


def test_dry_run_never_calls_publisher(tmp_path):
    settings = make_settings(tmp_path)
    candidate = Candidate(
        model_id="example/model",
        source_url="https://huggingface.co/example/model",
        title="model",
        normalized_topic="example/model",
    )

    result = run_pipeline(
        settings,
        dry_run=True,
        research_agent=FakeResearch(settings, candidate),
        ranker_agent=FakeRanker(candidate),
        writer_agent=FakeWriter(settings, candidate),
        publisher_agent=FailingPublisher(),
    )

    assert result["status"] == "dry_run"
    rows = Repository(settings.database_path).list_candidates()
    assert rows[0]["model_id"] == "example/model"


def test_config_loading_from_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("OLLAMA_MODEL", "custom-model")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama:11434/")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "custom.db"))
    monkeypatch.setenv("TELEGRAM_TEST_CHANNEL_ID", "@tests")

    settings = load_settings(tmp_path / "missing.env")

    assert settings.ollama_model == "custom-model"
    assert settings.ollama_base_url == "http://ollama:11434"
    assert settings.database_path == tmp_path / "custom.db"
    assert settings.telegram_channel(test=True) == "@tests"


def test_cli_runs_pipeline_once_per_requested_post(monkeypatch, tmp_path):
    settings = make_settings(tmp_path)
    calls = []

    monkeypatch.setattr(main_module, "load_settings", lambda: settings)
    monkeypatch.setattr(
        main_module,
        "run_pipeline",
        lambda *args, **kwargs: calls.append(kwargs),
    )

    exit_code = main_module.main(
        [
            "run",
            "--auto-publish",
            "--test-channel",
            "--n-posts",
            "5",
        ]
    )

    assert exit_code == 0
    assert len(calls) == 5
    assert all(call["auto_publish"] is True for call in calls)
    assert all(call["test_channel"] is True for call in calls)


def test_publisher_uses_send_photo_for_image_draft(tmp_path):
    settings = make_settings(tmp_path)
    settings = Settings(
        **{**settings.__dict__, "telegram_test_channel_id": "@tests"}
    )
    repository = Repository(settings.database_path)
    from src.storage.db import initialize_database

    initialize_database(settings.database_path)
    candidate = Candidate(
        model_id="example/model",
        source_url="https://huggingface.co/example/model",
        title="model",
        normalized_topic="example/model",
    )
    repository.save_candidates([candidate])
    image = tmp_path / "image.jpg"
    image.write_bytes(b"image")
    draft = repository.create_draft(
        repository.candidate_id(candidate.model_id),
        "title",
        "<b>short post</b>",
        tmp_path / "draft.html",
        [],
        image,
    )

    telegram = FakeTelegram()
    PublisherAgent(settings, repository=repository, telegram=telegram).publish(
        candidate, draft, test_channel=True, allow_unapproved=True
    )

    assert len(telegram.photo_calls) == 1
    history = repository.list_history()
    assert history[0]["publish_method"] == "sendPhoto"
    assert history[0]["telegram_message_id"] == 99


def test_repository_delete_publication_removes_history(tmp_path):
    settings = make_settings(tmp_path)
    from src.storage.db import initialize_database

    initialize_database(settings.database_path)
    repository = Repository(settings.database_path)
    candidate = Candidate(
        model_id="example/model",
        source_url="https://huggingface.co/example/model",
        title="model",
        normalized_topic="example/model",
    )
    repository.save_candidates([candidate])
    draft = repository.create_draft(
        repository.candidate_id(candidate.model_id),
        "title",
        "<b>post</b>",
        tmp_path / "draft.html",
        [],
    )
    repository.record_publication(
        draft_id=draft.id,
        candidate_id=draft.candidate_id,
        candidate=candidate,
        channel_id="@tests",
        message_id=1,
        response={"ok": True},
        content_html=draft.telegram_html,
    )
    post_id = repository.list_history()[0]["id"]

    repository.delete_publication(post_id)

    assert repository.list_history() == []
