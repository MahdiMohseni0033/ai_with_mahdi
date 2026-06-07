from __future__ import annotations

import html
from typing import Any
from pathlib import Path

import requests

from src.models import PublishResult


class TelegramError(RuntimeError):
    pass


def escape_html(value: str) -> str:
    return html.escape(value, quote=False)


class TelegramTool:
    def __init__(
        self,
        bot_token: str,
        *,
        session: requests.Session | Any | None = None,
        timeout: int = 30,
    ):
        self.bot_token = bot_token.strip()
        self.session = session or requests.Session()
        self.timeout = timeout

    def send_message(self, channel_id: str, text: str) -> PublishResult:
        if not self.bot_token:
            raise TelegramError("TELEGRAM_BOT_TOKEN is not configured.")
        if not channel_id:
            raise TelegramError("Telegram channel ID is not configured.")
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        try:
            response = self.session.post(
                url,
                json={
                    "chat_id": channel_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": False,
                },
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise TelegramError(f"Telegram connection failed: {exc}") from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise TelegramError(
                f"Telegram returned invalid JSON (HTTP {response.status_code})."
            ) from exc
        if not response.ok or not payload.get("ok"):
            description = payload.get("description", "unknown Telegram error")
            raise TelegramError(
                f"Telegram sendMessage failed (HTTP {response.status_code}): "
                f"{description}"
            )
        message_id = payload.get("result", {}).get("message_id")
        return PublishResult(
            ok=True,
            message_id=int(message_id) if message_id is not None else None,
            channel_id=channel_id,
            response=payload,
        )

    def send_photo(
        self, channel_id: str, image_path: Path | str, caption: str
    ) -> PublishResult:
        if not self.bot_token:
            raise TelegramError("TELEGRAM_BOT_TOKEN is not configured.")
        if not channel_id:
            raise TelegramError("Telegram channel ID is not configured.")
        url = f"https://api.telegram.org/bot{self.bot_token}/sendPhoto"
        path = Path(image_path)
        try:
            with path.open("rb") as photo:
                response = self.session.post(
                    url,
                    data={
                        "chat_id": channel_id,
                        "caption": caption,
                        "parse_mode": "HTML",
                    },
                    files={"photo": (path.name, photo)},
                    timeout=self.timeout,
                )
        except (OSError, requests.RequestException) as exc:
            raise TelegramError(f"Telegram photo upload failed: {exc}") from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise TelegramError(
                f"Telegram returned invalid JSON (HTTP {response.status_code})."
            ) from exc
        if not response.ok or not payload.get("ok"):
            description = payload.get("description", "unknown Telegram error")
            raise TelegramError(
                f"Telegram sendPhoto failed (HTTP {response.status_code}): "
                f"{description}"
            )
        message_id = payload.get("result", {}).get("message_id")
        return PublishResult(
            ok=True,
            message_id=int(message_id) if message_id is not None else None,
            channel_id=channel_id,
            response=payload,
        )

    def delete_message(self, channel_id: str, message_id: int) -> dict[str, Any]:
        if not self.bot_token:
            raise TelegramError("TELEGRAM_BOT_TOKEN is not configured.")
        if not channel_id:
            raise TelegramError("Telegram channel ID is not configured.")
        url = f"https://api.telegram.org/bot{self.bot_token}/deleteMessage"
        try:
            response = self.session.post(
                url,
                json={"chat_id": channel_id, "message_id": message_id},
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise TelegramError(f"Telegram deleteMessage failed: {exc}") from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise TelegramError(
                f"Telegram returned invalid JSON (HTTP {response.status_code})."
            ) from exc
        if not response.ok or not payload.get("ok"):
            description = payload.get("description", "unknown Telegram error")
            raise TelegramError(
                f"Telegram deleteMessage failed (HTTP {response.status_code}): "
                f"{description}"
            )
        return payload
