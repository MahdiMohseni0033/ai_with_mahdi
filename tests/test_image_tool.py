from src.models import Candidate
from src.tools.image_tool import ImageTool, extract_image_urls


class FakeImageResponse:
    ok = True
    headers = {"content-type": "image/png"}
    content = b"image-bytes"


class FakeImageSession:
    def get(self, url, timeout):
        return FakeImageResponse()


class ApprovingVisionLLM:
    def generate_json(self, prompt, system_prompt=None, image_paths=None):
        return {"approved": True, "relevance_score": 0.91, "reason": "specific"}


class RejectingVisionLLM:
    def generate_json(self, prompt, system_prompt=None, image_paths=None):
        return {"approved": False, "relevance_score": 0.2, "reason": "generic"}


def test_extract_image_urls_resolves_relative_model_images():
    urls = extract_image_urls(
        "![diagram](assets/arch.png) ![logo](logo.svg)",
        "https://huggingface.co/org/model",
    )

    assert urls == ["https://huggingface.co/org/model/resolve/main/assets/arch.png"]


def test_select_relevant_image_keeps_approved_image(tmp_path):
    candidate = Candidate(
        model_id="org/model",
        source_url="https://huggingface.co/org/model",
        title="Model",
        normalized_topic="org/model",
        image_urls=["https://example.com/arch.png"],
    )

    path = ImageTool(session=FakeImageSession()).select_relevant_image(
        candidate, ApprovingVisionLLM(), tmp_path
    )

    assert path is not None
    assert path.exists()


def test_select_relevant_image_rejects_irrelevant_image(tmp_path):
    candidate = Candidate(
        model_id="org/model",
        source_url="https://huggingface.co/org/model",
        title="Model",
        normalized_topic="org/model",
        image_urls=["https://example.com/generic.png"],
    )

    path = ImageTool(session=FakeImageSession()).select_relevant_image(
        candidate, RejectingVisionLLM(), tmp_path
    )

    assert path is None
    assert list(tmp_path.iterdir()) == []
