SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_id TEXT NOT NULL UNIQUE,
    source_url TEXT NOT NULL,
    canonical_url TEXT NOT NULL,
    title TEXT NOT NULL,
    normalized_topic TEXT NOT NULL,
    source_type TEXT NOT NULL DEFAULT 'model',
    author TEXT NOT NULL DEFAULT '',
    pipeline_tag TEXT NOT NULL DEFAULT '',
    tags_json TEXT NOT NULL DEFAULT '[]',
    downloads INTEGER NOT NULL DEFAULT 0,
    likes INTEGER NOT NULL DEFAULT 0,
    trending_score REAL NOT NULL DEFAULT 0,
    created_at TEXT,
    modified_at TEXT,
    card_text TEXT NOT NULL DEFAULT '',
    card_quality REAL NOT NULL DEFAULT 0,
    external_links_json TEXT NOT NULL DEFAULT '[]',
    image_urls_json TEXT NOT NULL DEFAULT '[]',
    deterministic_score REAL NOT NULL DEFAULT 0,
    qualitative_score REAL NOT NULL DEFAULT 0,
    final_score REAL NOT NULL DEFAULT 0,
    rank_reason TEXT NOT NULL DEFAULT '',
    rejection_reason TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'discovered',
    discovered_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_candidates_final_score
ON candidates(final_score DESC);

CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    telegram_html TEXT NOT NULL,
    file_path TEXT NOT NULL,
    image_path TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    quality_notes_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(candidate_id) REFERENCES candidates(id)
);

CREATE TABLE IF NOT EXISTS published_posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id INTEGER,
    candidate_id INTEGER,
    model_id TEXT NOT NULL,
    source_url TEXT NOT NULL,
    normalized_topic TEXT NOT NULL,
    telegram_channel_id TEXT NOT NULL,
    telegram_message_id INTEGER,
    telegram_response_json TEXT NOT NULL DEFAULT '{}',
    content_html TEXT NOT NULL,
    image_path TEXT,
    publish_method TEXT NOT NULL DEFAULT 'sendMessage',
    published_at TEXT NOT NULL,
    FOREIGN KEY(draft_id) REFERENCES drafts(id),
    FOREIGN KEY(candidate_id) REFERENCES candidates(id)
);

CREATE INDEX IF NOT EXISTS idx_published_posts_published_at
ON published_posts(published_at DESC);
"""
