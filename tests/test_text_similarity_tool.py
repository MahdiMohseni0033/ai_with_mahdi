from dataclasses import replace

from agents.ranker_agent import RankerAgent
from config import Settings
from src.models import Candidate
from src.storage.db import initialize_database
from src.storage.repositories import Repository
from src.tools.text_similarity_tool import text_similarity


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


def test_text_similarity_handles_normalized_topics():
    assert text_similarity("Qwen-3 Vision Model", "qwen 3 vision model") == 1.0
    assert text_similarity("speech recognition", "image generation") < 0.5


def test_ranker_rejects_recent_exact_model(tmp_path):
    settings = make_settings(tmp_path)
    initialize_database(settings.database_path)
    repository = Repository(settings.database_path)
    candidate = Candidate(
        model_id="org/model",
        source_url="https://huggingface.co/org/model",
        title="model",
        normalized_topic="org/model",
        modified_at="2026-06-01T00:00:00+00:00",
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
        channel_id="@channel",
        message_id=1,
        response={"ok": True},
        content_html=draft.telegram_html,
    )

    fresh_copy = replace(candidate, downloads=100)
    ranked = RankerAgent(settings, repository=repository).rank([fresh_copy])

    assert ranked[0].final_score == 0
    assert "Exact model ID" in ranked[0].duplicate_reason
