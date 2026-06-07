from __future__ import annotations

from pathlib import Path

import streamlit as st

from config import load_settings
from src.post_formatter import plain_preview
from src.storage.db import initialize_database
from src.storage.repositories import Repository
from src.tools.telegram_tool import TelegramError, TelegramTool


def main() -> None:
    settings = load_settings()
    initialize_database(settings.database_path)
    repository = Repository(settings.database_path)

    st.set_page_config(page_title="AI with Mahdi Dashboard", layout="wide")
    st.title("AI with Mahdi Dashboard")

    history_tab, candidates_tab, drafts_tab = st.tabs(
        ["Published History", "Candidates", "Drafts"]
    )
    with history_tab:
        show_history(repository, settings)
    with candidates_tab:
        st.dataframe(repository.list_candidates(limit=100), use_container_width=True)
    with drafts_tab:
        show_drafts(settings.drafts_dir)


def show_history(repository: Repository, settings) -> None:
    history = repository.list_history(limit=100)
    st.dataframe(history, use_container_width=True)
    if not history:
        return

    post_id = st.selectbox("Select published post", [row["id"] for row in history])
    post = repository.published_post(int(post_id))
    if not post:
        return

    st.subheader(post["model_id"])
    st.write(f"Channel: `{post['telegram_channel_id']}`")
    st.write(f"Telegram message ID: `{post['telegram_message_id']}`")
    st.write(f"Method: `{post.get('publish_method', 'sendMessage')}`")
    if post.get("image_path"):
        st.write(f"Image: `{post['image_path']}`")
    st.text_area("Plain preview", plain_preview(post["content_html"]), height=260)

    col_telegram, col_local = st.columns(2)
    with col_telegram:
        if st.button("Delete from Telegram and history", type="primary"):
            try:
                TelegramTool(settings.telegram_bot_token).delete_message(
                    post["telegram_channel_id"],
                    int(post["telegram_message_id"]),
                )
                repository.delete_publication(int(post_id))
                st.success("Deleted Telegram message and local history record.")
                st.rerun()
            except (TelegramError, ValueError) as exc:
                st.error(str(exc))
    with col_local:
        if st.button("Remove from local history only"):
            repository.delete_publication(int(post_id))
            st.success("Removed local history record.")
            st.rerun()


def show_drafts(drafts_dir: Path) -> None:
    rows = [
        {"file": path.name, "path": str(path), "size": path.stat().st_size}
        for path in sorted(drafts_dir.glob("*.html"), reverse=True)[:100]
    ]
    st.dataframe(rows, use_container_width=True)
    if not rows:
        return
    selected_path = st.selectbox("Open draft", [row["path"] for row in rows])
    text = Path(selected_path).read_text(encoding="utf-8")
    st.text_area("Draft plain preview", plain_preview(text), height=260)


if __name__ == "__main__":
    main()
