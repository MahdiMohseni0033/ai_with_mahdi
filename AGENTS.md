# AGENTS.md

- Keep this project a simple Python modular monolith.
- Do not add unnecessary frameworks, Docker, services, queues, or admin-only
  requirements.
- Use a normal Python `venv`.
- Access Ollama only through `src/llm_interface.py`.
- Keep reusable prompts in `prompts/`.
- Keep every file in `agents/` independently runnable.
- Never commit `.env`, bot tokens, channel secrets, databases, or generated
  drafts.
- Prefer standard-library code and existing project patterns.
- Add or update focused tests for meaningful behavior changes.
- Update `TRACKER.md` after every meaningful code change; keep it short and
  record decisions, errors/fixes, and next steps.
