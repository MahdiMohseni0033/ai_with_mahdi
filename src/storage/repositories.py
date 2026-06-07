from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

from src.models import Candidate, Draft, RankedCandidate
from src.storage.db import connect
from src.utils import canonicalize_url, json_dumps, utc_now_iso


class Repository:
    def __init__(self, database_path: Path | str):
        self.database_path = Path(database_path)

    def save_candidates(self, candidates: Iterable[Candidate]) -> dict[str, int]:
        now = utc_now_iso()
        with connect(self.database_path) as connection:
            for candidate in candidates:
                connection.execute(
                    """
                    INSERT INTO candidates (
                        model_id, source_url, canonical_url, title,
                        normalized_topic, source_type, author, pipeline_tag, tags_json,
                        downloads, likes, trending_score, created_at, modified_at,
                        card_text, card_quality, external_links_json,
                        image_urls_json, discovered_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(model_id) DO UPDATE SET
                        source_url = excluded.source_url,
                        canonical_url = excluded.canonical_url,
                        title = excluded.title,
                        normalized_topic = excluded.normalized_topic,
                        source_type = excluded.source_type,
                        author = excluded.author,
                        pipeline_tag = excluded.pipeline_tag,
                        tags_json = excluded.tags_json,
                        downloads = excluded.downloads,
                        likes = excluded.likes,
                        trending_score = excluded.trending_score,
                        created_at = excluded.created_at,
                        modified_at = excluded.modified_at,
                        card_text = excluded.card_text,
                        card_quality = excluded.card_quality,
                        external_links_json = excluded.external_links_json,
                        image_urls_json = excluded.image_urls_json,
                        updated_at = excluded.updated_at
                    """,
                    (
                        candidate.model_id,
                        candidate.source_url,
                        canonicalize_url(candidate.source_url),
                        candidate.title,
                        candidate.normalized_topic,
                        candidate.source_type,
                        candidate.author,
                        candidate.pipeline_tag,
                        json_dumps(candidate.tags),
                        candidate.downloads,
                        candidate.likes,
                        candidate.trending_score,
                        candidate.created_at,
                        candidate.modified_at,
                        candidate.card_text,
                        candidate.card_quality,
                        json_dumps(candidate.external_links),
                        json_dumps(candidate.image_urls),
                        now,
                        now,
                    ),
                )
            rows = connection.execute(
                "SELECT id, model_id FROM candidates"
            ).fetchall()
        return {row["model_id"]: row["id"] for row in rows}

    def save_rankings(self, ranked: Iterable[RankedCandidate]) -> None:
        now = utc_now_iso()
        with connect(self.database_path) as connection:
            for item in ranked:
                status = "rejected" if item.duplicate_reason else "ranked"
                connection.execute(
                    """
                    UPDATE candidates
                    SET deterministic_score = ?, qualitative_score = ?,
                        final_score = ?, rank_reason = ?,
                        rejection_reason = ?, status = ?, updated_at = ?
                    WHERE model_id = ?
                    """,
                    (
                        item.deterministic_score,
                        item.qualitative_score,
                        item.final_score,
                        item.rank_reason,
                        item.duplicate_reason,
                        status,
                        now,
                        item.candidate.model_id,
                    ),
                )

    def candidate_id(self, model_id: str) -> int:
        with connect(self.database_path) as connection:
            row = connection.execute(
                "SELECT id FROM candidates WHERE model_id = ?", (model_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"Candidate is not stored: {model_id}")
        return int(row["id"])

    def candidate_by_id(self, candidate_id: int) -> Candidate:
        with connect(self.database_path) as connection:
            row = connection.execute(
                "SELECT * FROM candidates WHERE id = ?", (candidate_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"Candidate is not stored: {candidate_id}")
        return Candidate(
            model_id=row["model_id"],
            source_url=row["source_url"],
            title=row["title"],
            normalized_topic=row["normalized_topic"],
            source_type=row["source_type"],
            author=row["author"],
            pipeline_tag=row["pipeline_tag"],
            tags=json.loads(row["tags_json"]),
            downloads=row["downloads"],
            likes=row["likes"],
            trending_score=row["trending_score"],
            created_at=row["created_at"],
            modified_at=row["modified_at"],
            card_text=row["card_text"],
            card_quality=row["card_quality"],
            external_links=json.loads(row["external_links_json"]),
            image_urls=json.loads(row["image_urls_json"]),
        )

    def mark_candidate_status(
        self, model_id: str, status: str, reason: str = ""
    ) -> None:
        with connect(self.database_path) as connection:
            connection.execute(
                """
                UPDATE candidates
                SET status = ?, rejection_reason = ?, updated_at = ?
                WHERE model_id = ?
                """,
                (status, reason, utc_now_iso(), model_id),
            )

    def list_candidates(self, limit: int = 20) -> list[dict]:
        with connect(self.database_path) as connection:
            rows = connection.execute(
                """
                SELECT model_id, pipeline_tag, downloads, likes, final_score,
                       status, rejection_reason, source_url, updated_at
                FROM candidates
                ORDER BY updated_at DESC, final_score DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def recent_published(self, days: int = 45, limit: int = 50) -> list[dict]:
        cutoff = (
            datetime.now(timezone.utc) - timedelta(days=days)
        ).replace(microsecond=0).isoformat()
        with connect(self.database_path) as connection:
            rows = connection.execute(
                """
                SELECT model_id, source_url, normalized_topic, published_at
                FROM published_posts
                WHERE published_at >= ?
                ORDER BY published_at DESC
                LIMIT ?
                """,
                (cutoff, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def compact_history(self, limit: int = 12) -> list[dict]:
        with connect(self.database_path) as connection:
            rows = connection.execute(
                """
                SELECT model_id, normalized_topic, source_url, published_at
                FROM published_posts
                ORDER BY published_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def create_draft(
        self,
        candidate_id: int,
        title: str,
        telegram_html: str,
        file_path: Path,
        quality_notes: list[str],
        image_path: Path | None = None,
    ) -> Draft:
        now = utc_now_iso()
        with connect(self.database_path) as connection:
            cursor = connection.execute(
                """
                INSERT INTO drafts (
                    candidate_id, title, telegram_html, file_path, status,
                    image_path, quality_notes_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'pending', ?, ?, ?, ?)
                """,
                (
                    candidate_id,
                    title,
                    telegram_html,
                    str(file_path),
                    str(image_path) if image_path else None,
                    json_dumps(quality_notes),
                    now,
                    now,
                ),
            )
            draft_id = int(cursor.lastrowid)
        return Draft(
            id=draft_id,
            candidate_id=candidate_id,
            title=title,
            telegram_html=telegram_html,
            file_path=file_path,
            image_path=image_path,
            status="pending",
            quality_notes=quality_notes,
            created_at=now,
        )

    def update_draft(
        self, draft_id: int, *, status: str | None = None, telegram_html: str | None = None
    ) -> None:
        assignments = ["updated_at = ?"]
        values: list[object] = [utc_now_iso()]
        if status is not None:
            assignments.append("status = ?")
            values.append(status)
        if telegram_html is not None:
            assignments.append("telegram_html = ?")
            values.append(telegram_html)
        values.append(draft_id)
        with connect(self.database_path) as connection:
            connection.execute(
                f"UPDATE drafts SET {', '.join(assignments)} WHERE id = ?",
                values,
            )

    def record_publication(
        self,
        *,
        draft_id: int,
        candidate_id: int,
        candidate: Candidate,
        channel_id: str,
        message_id: int | None,
        response: dict,
        content_html: str,
        image_path: Path | None = None,
        publish_method: str = "sendMessage",
    ) -> None:
        now = utc_now_iso()
        with connect(self.database_path) as connection:
            connection.execute(
                """
                INSERT INTO published_posts (
                    draft_id, candidate_id, model_id, source_url,
                    normalized_topic, telegram_channel_id, telegram_message_id,
                    telegram_response_json, content_html, image_path,
                    publish_method, published_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    draft_id,
                    candidate_id,
                    candidate.model_id,
                    candidate.source_url,
                    candidate.normalized_topic,
                    channel_id,
                    message_id,
                    json_dumps(response),
                    content_html,
                    str(image_path) if image_path else None,
                    publish_method,
                    now,
                ),
            )
            connection.execute(
                "UPDATE drafts SET status = 'published', updated_at = ? WHERE id = ?",
                (now, draft_id),
            )

    def list_history(self, limit: int = 20) -> list[dict]:
        with connect(self.database_path) as connection:
            rows = connection.execute(
                """
                SELECT id, model_id, telegram_channel_id, telegram_message_id,
                       source_url, publish_method, published_at
                FROM published_posts
                ORDER BY published_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def published_post(self, post_id: int) -> dict | None:
        with connect(self.database_path) as connection:
            row = connection.execute(
                "SELECT * FROM published_posts WHERE id = ?",
                (post_id,),
            ).fetchone()
        return dict(row) if row else None

    def delete_publication(self, post_id: int) -> None:
        with connect(self.database_path) as connection:
            row = connection.execute(
                "SELECT draft_id FROM published_posts WHERE id = ?",
                (post_id,),
            ).fetchone()
            connection.execute("DELETE FROM published_posts WHERE id = ?", (post_id,))
            if row and row["draft_id"]:
                connection.execute(
                    "UPDATE drafts SET status = 'deleted', updated_at = ? WHERE id = ?",
                    (utc_now_iso(), row["draft_id"]),
                )

    def latest_pending_draft(self) -> dict | None:
        return self._latest_draft_with_status("pending")

    def latest_approved_draft(self) -> dict | None:
        return self._latest_draft_with_status("approved")

    def _latest_draft_with_status(self, status: str) -> dict | None:
        with connect(self.database_path) as connection:
            row = connection.execute(
                """
                SELECT d.*, c.model_id, c.source_url, c.normalized_topic
                FROM drafts d
                JOIN candidates c ON c.id = d.candidate_id
                WHERE d.status = ?
                ORDER BY d.created_at DESC
                LIMIT 1
                """,
                (status,),
            ).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["quality_notes"] = json.loads(result.pop("quality_notes_json"))
        result["image_path"] = Path(result["image_path"]) if result["image_path"] else None
        return result
