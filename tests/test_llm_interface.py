from config import Settings
from src.llm_interface import OllamaClient


class FakeResponse:
    ok = True
    status_code = 200
    text = ""

    def json(self):
        return {"response": '{"status":"ok"}'}


class FakeSession:
    def __init__(self):
        self.payload = None

    def post(self, url, json, timeout):
        self.payload = json
        return FakeResponse()


def test_structured_generation_disables_thinking(tmp_path):
    settings = Settings(
        ollama_model="qwen3.6:latest",
        ollama_base_url="http://localhost:11434",
        telegram_bot_token="",
        telegram_channel_id="",
        telegram_test_channel_id="",
        database_path=tmp_path / "test.db",
        default_post_language="fa",
        drafts_dir=tmp_path / "drafts",
        image_dir=tmp_path / "drafts" / "images",
    )
    session = FakeSession()

    result = OllamaClient(settings, session=session).generate_json("test")

    assert result == {"status": "ok"}
    assert session.payload["format"] == "json"
    assert session.payload["think"] is False


def test_structured_generation_can_attach_images(tmp_path):
    settings = Settings(
        ollama_model="qwen3.6:latest",
        ollama_base_url="http://localhost:11434",
        telegram_bot_token="",
        telegram_channel_id="",
        telegram_test_channel_id="",
        database_path=tmp_path / "test.db",
        default_post_language="fa",
        drafts_dir=tmp_path / "drafts",
        image_dir=tmp_path / "drafts" / "images",
    )
    image = tmp_path / "image.png"
    image.write_bytes(b"abc")
    session = FakeSession()

    OllamaClient(settings, session=session).generate_json("test", image_paths=[image])

    assert session.payload["images"] == ["YWJj"]
