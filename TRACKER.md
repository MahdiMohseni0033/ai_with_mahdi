# TRACKER.md

## Current architecture
- Modular monolith with dataclass models and direct SQLite repositories.
- Runtime configuration comes from `.env`; secrets are not stored in code.
- External calls are isolated in Hugging Face, Ollama, and Telegram tool modules.
- CLI orchestrates independently runnable research, ranking, writing, approval, and publishing agents.

## Completed
- Added configuration, shared models/utilities, SQLite schema, and repositories.
- Added model-card discovery/parsing, URL extraction, text similarity, post formatting, Ollama client, and Telegram `sendMessage`.
- Added deterministic ranking/dedup, optional LLM adjustment, Persian drafting/safety review, approval choices, publishing, and CLI commands.
- Added agent prompts, dependency/environment files, Git ignores, future-agent guidance, and practical HPC/Telegram documentation.
- Added mocked tests for configuration, Hugging Face parsing, HTML escaping, Telegram requests, similarity/dedup, writer persistence, and dry-run behavior.
- Verified Hugging Face discovery, Qwen JSON generation, and live dry-run with temporary data.
- Verified real Telegram Bot API posting to the configured test channel.
- Added `--n-posts` for simple repeated, independent pipeline runs.
- Updated Persian posts with friendlier hooks and restrained emoji formatting.
- Strengthened writer prompt against mechanical AI prose.
- Added regression coverage for multi-post iteration and emoji section formatting.
- Added optional image-backed drafts and Telegram `sendPhoto` publishing.
- Added Hugging Face Papers candidates from the daily papers page and paper markdown.
- Added optional Streamlit dashboard for history, candidates, drafts, and deletion actions.
- Added source-count/image-count CLI output and model social-thumbnail image candidates.

## Decisions
- Target Python 3.10+ because current Hugging Face clients do not support cluster Python 3.6.
- Use standard `sqlite3`; candidate rejection is represented by candidate status and reason.
- Build Telegram HTML locally from escaped LLM fields instead of accepting arbitrary generated HTML.
- Dry runs save a draft and mark it `dry_run` without asking for approval or contacting Telegram.
- Candidate discovery interleaves trending and recently updated Hub results.
- Publisher rejects unapproved drafts; only the explicit CLI auto-publish path bypasses approval.
- Writer retries once when the generated Telegram draft is overlong.
- Writer retries once when the safety reviewer flags unsupported claims; auto-publish is blocked if safety issues remain.
- If the safety rewrite returns malformed JSON, the writer saves a conservative metadata-only fallback draft.
- Writer prompt now treats family-level model-card claims cautiously for specific selected variants.
- If a safety rewrite is still flagged, the writer falls back before saving the draft.
- The code does not make GPU-specific assumptions; Ollama handles the available HPC GPU environment.
- Multi-post mode is a plain CLI loop around the existing pipeline; SQLite history remains the deduplication source.
- Images are fail-closed: if download or LLM vision relevance check fails, publish text only.
- Posts now target 700-1000 characters to fit Telegram photo captions.
- Hugging Face Papers use the same candidate/ranking/writing pipeline as models.
- Streamlit is optional via `requirements-dashboard.txt` to keep the core CLI dependencies small.
- A tiny text cleanup removes obvious awkward mixed-script artifacts after LLM generation.
- Conservative fallback copy is source-aware for papers versus models.
- Hugging Face Hub progress bars are disabled for cleaner multi-post CLI output.
- Approved image drafts get a deterministic caption-safe compression before image fallback.
- Text shortening now prefers word boundaries to avoid ugly mid-word truncation.

## Errors / fixes
- Cluster login `python3` is 3.6; a newer Python module/environment is required for the venv.
- Verified that activating the available Conda base provides Python 3.12.
- Live Hugging Face smoke test passed; removed deprecated `list_models(direction=...)`.
- Qwen thinking mode produced an empty final response for JSON generation; Ollama requests now set `think: false`.
- Live dry-run worked but produced an overlong post; added a concise rewrite retry and dry-run quality-note display.
- Live dry-run safety review caught hallucinated claims; added a safety rewrite path and removed LLM self-review notes from previews.
- Safety rewrite can fail with malformed JSON; added deterministic fallback generation from Hugging Face metadata only.
- Safety rewrite can remain unsafe even when valid; fallback now also runs when the second safety review still finds issues.
- Telegram test message and full auto-publish succeeded; published message IDs were persisted.
- Live paper dry-run exposed awkward `پapers` wording; added post-generation cleanup for known artifacts.
- Live dry-run exposed overlong photo captions; added deterministic caption-safe compression.
- Caption-safe dry-run exposed `پAPER` and mid-word truncation; added cleanup and word-boundary truncation.

## Next steps
- Configure `TELEGRAM_CHANNEL_ID` only when production-channel publishing is intended.
- Rotate the bot token if it has been exposed outside the local `.env`, then update `.env`.
