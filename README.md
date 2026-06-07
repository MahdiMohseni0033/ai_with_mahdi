# AI with Mahdi

A small Python CLI that researches current Hugging Face models and Hugging Face
Papers, ranks and deduplicates them, asks Ollama to write a Persian Telegram
post, saves the post as a draft, and publishes only after approval unless
`--auto-publish` is used.

The project is a modular monolith. It uses SQLite, the Hugging Face Hub, Ollama,
and Telegram's Bot API directly. It does not require Docker or administrator
access.

When a relevant image is available in the Hugging Face model card or paper page,
the app downloads it and asks Ollama vision to approve relevance. Images are
fail-closed: if the image is generic, irrelevant, unsafe to download, or the
vision check is uncertain, the post remains text-only.

## Requirements

- Python 3.10 or newer
- Access to Hugging Face
- A running Ollama server with the configured model
- A Telegram bot token only when publishing

The cluster's `/usr/bin/python3` may be Python 3.6. Check `python --version`
before creating the environment. One way to activate the cluster Anaconda base
environment is:

```bash
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate base
python --version
```

## HPC Access

The requested allocation example is:

```bash
srun --jobid=8973643 --overlap --pty /bin/bash
```

Replace the job ID with the active allocation. The session used while creating
this project was accessed with:

```bash
srun --jobid=8975508 --overlap --pty /bin/bash
```

The cluster GPU type is handled by Ollama/the scheduler. This project does not
make GPU-specific assumptions, but it is intended to run on the available H100
node environment described for this work.

## Python Setup

From the project directory:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Ollama Setup

Run these in separate HPC terminals attached to the same node:

```bash
# terminal 1
ollama serve
```

```bash
# terminal 2
ollama run qwen3.6:latest
```

Confirm the local API is visible:

```bash
curl http://localhost:11434/api/tags
```

All Ollama requests go through `src/llm_interface.py`.

## Environment Setup

```bash
cp .env.example .env
```

Default local settings:

```env
OLLAMA_MODEL=qwen3.6:latest
OLLAMA_BASE_URL=http://localhost:11434

TELEGRAM_BOT_TOKEN=
TELEGRAM_CHANNEL_ID=
TELEGRAM_TEST_CHANNEL_ID=

DATABASE_PATH=data/ai_with_mahdi.db
DEFAULT_POST_LANGUAGE=fa
```

`.env` is ignored by Git. Never put a bot token in source code or a prompt.

## Telegram Bot Setup

No Telegram phone number, login code, password, or account session is needed by
this application.

1. Open Telegram manually.
2. Search for `@BotFather`.
3. Run `/newbot` and follow BotFather's instructions.
4. Copy the bot token into `TELEGRAM_BOT_TOKEN` in `.env`.
5. Create a private or public test channel.
6. Add the bot as an administrator of the test channel.
7. Give the bot permission to post messages.
8. Put the test channel username such as `@my_test_channel`, or its numeric
   channel ID, in `TELEGRAM_TEST_CHANNEL_ID`.
9. Repeat the channel/admin setup for the real channel and set
   `TELEGRAM_CHANNEL_ID`.

Use a separate test channel before publishing to the real channel.

## Run

Research, rank, write, save, and preview without Telegram:

```bash
python main.py run --dry-run
```

Approval-first mode:

```bash
python main.py run
```

The prompt supports:

```text
[A] approve and publish
[E] edit draft manually
[R] reject
[S] skip
[Q] quit
```

Approval-first mode using the test channel:

```bash
python main.py run --test-channel
```

Explicit automatic publishing:

```bash
python main.py run --auto-publish
python main.py run --auto-publish --test-channel
```

Generate and publish multiple posts as separate complete runs:

```bash
python main.py run --auto-publish --test-channel --n-posts 5
```

Each iteration creates fresh agents and repeats research, ranking, writing,
review, and publishing. Published SQLite history is still used for
deduplication so consecutive iterations select different recent topics.

Send a simple Bot API test message:

```bash
python main.py publish-test
```

Inspect SQLite-backed state:

```bash
python main.py candidates
python main.py history
```

## Dashboard

The dashboard is optional, so Streamlit is kept out of the core requirements:

```bash
pip install -r requirements-dashboard.txt
streamlit run dashboard.py
```

It shows published history, candidates, and local drafts. In the history tab you
can remove a local history record, or explicitly delete the Telegram message and
then remove the local history record.

Agents can also be run independently:

```bash
python agents/research_agent.py
python agents/ranker_agent.py
python agents/writer_agent.py
python agents/approval_agent.py
python agents/publisher_agent.py --test
```

## Tests

Tests mock Hugging Face objects, Ollama responses, and Telegram requests:

```bash
pytest -q
```

No real Telegram token is required for the test suite.

## Data

- SQLite database: `data/ai_with_mahdi.db`
- Generated HTML drafts: `drafts/`
- Approved downloaded images: `drafts/images/`
- Prompt files: `prompts/`

The LLM receives only a compact recent publication history, not the complete
database.

## Troubleshooting

**`python` is too old:** activate a cluster Python 3.10+ environment before
running `python -m venv .venv`.

**Ollama connection error:** confirm `ollama serve` runs on the same node and
that `OLLAMA_BASE_URL=http://localhost:11434`.

**Ollama model error:** run `ollama list`, then set `OLLAMA_MODEL` to an
installed model name.

**Telegram `chat not found`:** verify the channel ID, add the bot as channel
admin, and grant posting permission.

**Telegram `401 Unauthorized`:** replace the token in `.env` with the current
BotFather token.

**Hugging Face errors:** confirm outbound network access from the compute node
and retry. Model-card failures are tolerated, but complete Hub discovery
failure stops the run.

Real Telegram text publishing was verified against the configured test channel
on June 7, 2026. Production-channel publishing still requires
`TELEGRAM_CHANNEL_ID` to be configured and should be tested deliberately.
