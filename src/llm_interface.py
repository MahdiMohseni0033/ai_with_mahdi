from __future__ import annotations

import json
import re
import base64
from pathlib import Path
from typing import Any

import requests

from config import Settings


class OllamaError(RuntimeError):
    pass


class OllamaClient:
    def __init__(
        self,
        settings: Settings,
        *,
        session: requests.Session | Any | None = None,
        timeout: int = 300,
    ):
        self.model = settings.ollama_model
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.session = session or requests.Session()
        self.timeout = timeout

    def generate(self, prompt: str, system_prompt: str | None = None) -> str:
        payload: dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "think": False,
        }
        if system_prompt:
            payload["system"] = system_prompt
        return self._request(payload)

    def generate_json(
        self,
        prompt: str,
        system_prompt: str | None = None,
        image_paths: list[str | Path] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
            "think": False,
        }
        if system_prompt:
            payload["system"] = system_prompt
        if image_paths:
            payload["images"] = [
                base64.b64encode(Path(path).read_bytes()).decode("ascii")
                for path in image_paths
            ]
        text = self._request(payload)
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
        try:
            value = json.loads(text)
        except json.JSONDecodeError as exc:
            raise OllamaError(f"Ollama returned invalid JSON: {exc}") from exc
        if not isinstance(value, dict):
            raise OllamaError("Ollama JSON response must be an object.")
        return value

    def _request(self, payload: dict[str, Any]) -> str:
        try:
            response = self.session.post(
                f"{self.base_url}/api/generate",
                json=payload,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise OllamaError(
                f"Cannot connect to Ollama at {self.base_url}. "
                "Start `ollama serve` and check OLLAMA_BASE_URL."
            ) from exc
        if not response.ok:
            raise OllamaError(
                f"Ollama request failed (HTTP {response.status_code}): "
                f"{response.text[:300]}"
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise OllamaError("Ollama returned a non-JSON response.") from exc
        if data.get("error"):
            raise OllamaError(f"Ollama error: {data['error']}")
        result = str(data.get("response", "")).strip()
        if not result:
            raise OllamaError("Ollama returned an empty response.")
        return result
