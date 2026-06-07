from __future__ import annotations

import html
import re
from urllib.parse import urlsplit

from src.models import GeneratedPost
from src.tools.telegram_tool import escape_html


def _safe_url(url: str) -> str:
    clean = url.strip()
    parts = urlsplit(clean)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ValueError(f"Unsafe or invalid link: {url}")
    return html.escape(clean, quote=True)


def _clean_hashtag(value: str) -> str:
    tag = value.strip().lstrip("#")
    tag = re.sub(r"[^\w\u0600-\u06FF]+", "_", tag, flags=re.UNICODE).strip("_")
    return f"#{tag}" if tag else ""


def clean_generated_text(value: str) -> str:
    replacements = {
        "پapers جدیدی": "یک Paper جدید",
        "پapers": "Paper",
        "پAPER جدیدی": "یک Paper جدید",
        "پAPER": "Paper",
        "پPaper": "Paper",
        "اینferredence": "inference",
        "thisferredence": "inference",
        "context لیمیت‌های": "محدودیت‌های context",
    }
    cleaned = value
    for source, target in replacements.items():
        cleaned = cleaned.replace(source, target)
    return cleaned


def format_telegram_html(
    *,
    hook: str,
    body: str,
    why_it_matters: str,
    use_cases: list[str],
    model_url: str,
    hashtags: list[str],
    source_type: str = "model",
) -> str:
    parts = [
        f"<b>{escape_html(clean_generated_text(hook.strip()))}</b>",
        escape_html(clean_generated_text(body.strip())),
        f"<b>💡 چرا مهم است؟</b>\n{escape_html(clean_generated_text(why_it_matters.strip()))}",
    ]
    clean_cases = [case.strip() for case in use_cases if case.strip()]
    if clean_cases:
        rendered_cases = "\n".join(
            f"• {escape_html(clean_generated_text(case))}" for case in clean_cases[:4]
        )
        parts.append(f"<b>🛠 کاربردهای عملی:</b>\n{rendered_cases}")
    link_label = (
        "مشاهده Paper در Hugging Face"
        if source_type == "paper"
        else "مشاهده مدل در Hugging Face"
    )
    parts.append(f'🔗 <a href="{_safe_url(model_url)}">{link_label}</a>')
    clean_tags = [_clean_hashtag(tag) for tag in hashtags]
    clean_tags = [tag for tag in clean_tags if tag][:6]
    if clean_tags:
        parts.append(" ".join(clean_tags))
    return "\n\n".join(parts)


def plain_preview(telegram_html: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", telegram_html, flags=re.IGNORECASE)
    text = re.sub(r"</?(?:b|i|u|s|code|pre)(?:\s[^>]*)?>", "", text)
    text = re.sub(r'<a\s+href="[^"]*">', "", text)
    text = text.replace("</a>", "")
    return html.unescape(text)


def post_from_payload(
    payload: dict, model_url: str, *, source_type: str = "model"
) -> GeneratedPost:
    required = ("title", "hook", "body", "why_it_matters")
    missing = [key for key in required if not str(payload.get(key, "")).strip()]
    if missing:
        raise ValueError(f"Writer response is missing: {', '.join(missing)}")
    use_cases = [
        str(item) for item in payload.get("use_cases", []) if str(item).strip()
    ]
    hashtags = [
        str(item) for item in payload.get("hashtags", []) if str(item).strip()
    ]
    telegram_html = format_telegram_html(
        hook=str(payload["hook"]),
        body=str(payload["body"]),
        why_it_matters=str(payload["why_it_matters"]),
        use_cases=use_cases,
        model_url=model_url,
        hashtags=hashtags,
        source_type=source_type,
    )
    return GeneratedPost(
        title=str(payload["title"]).strip(),
        hook=str(payload["hook"]).strip(),
        body=str(payload["body"]).strip(),
        why_it_matters=str(payload["why_it_matters"]).strip(),
        use_cases=use_cases,
        links=[model_url],
        hashtags=hashtags,
        telegram_html=telegram_html,
        quality_notes=[
            str(item)
            for item in payload.get("quality_notes", [])
            if str(item).strip()
        ],
    )
