-- linkedin-content-agent — schema do banco local
-- Use: python scripts/init_db.py
-- SQLite. Migrar pra Turso/Postgres so se virar deploy.

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- Posts ja publicados pelo dono do perfil (raspados ou importados a mao).
CREATE TABLE IF NOT EXISTS posts (
    post_id          TEXT PRIMARY KEY,           -- urn:li:activity:... ou hash
    url              TEXT,
    posted_at        TEXT NOT NULL,              -- ISO8601 UTC
    text             TEXT NOT NULL,
    media_type       TEXT NOT NULL DEFAULT 'text', -- text|image|carousel|video|article
    theme            TEXT,                       -- tag manual ou inferido
    hook_pattern     TEXT,                       -- ex: pergunta, historia, dado, opiniao
    scraped_at       TEXT NOT NULL,
    notes            TEXT
);

-- Metricas no tempo. Um post pode ter varios snapshots (pra ver crescimento).
CREATE TABLE IF NOT EXISTS post_metrics (
    post_id          TEXT NOT NULL,
    captured_at      TEXT NOT NULL,
    reactions        INTEGER DEFAULT 0,
    comments         INTEGER DEFAULT 0,
    shares           INTEGER DEFAULT 0,
    impressions      INTEGER,                    -- pode ser NULL (nem sempre visivel)
    engagement_rate  REAL,                       -- (react+coment+share)/impressions
    PRIMARY KEY (post_id, captured_at),
    FOREIGN KEY (post_id) REFERENCES posts(post_id) ON DELETE CASCADE
);

-- Comentarios recebidos. Util pra entender o que a audiencia responde.
CREATE TABLE IF NOT EXISTS comments_received (
    comment_id       TEXT PRIMARY KEY,
    post_id          TEXT NOT NULL,
    author           TEXT,
    text             TEXT NOT NULL,
    posted_at        TEXT,
    reactions        INTEGER DEFAULT 0,
    is_reply         INTEGER DEFAULT 0,
    FOREIGN KEY (post_id) REFERENCES posts(post_id) ON DELETE CASCADE
);

-- Drafts gerados pelo agente. Workflow: gerado -> aprovado -> publicado.
CREATE TABLE IF NOT EXISTS drafts (
    draft_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at            TEXT NOT NULL,
    status                TEXT NOT NULL DEFAULT 'generated', -- generated|approved|published|discarded
    theme                 TEXT,
    hook_pattern          TEXT,
    text                  TEXT NOT NULL,
    notes                 TEXT,
    -- quando publicado, linka pro post real
    published_post_id     TEXT,
    -- P6 LEARN-01: snapshot do predicted_engagement no momento do approve.
    predicted_engagement  REAL,
    predicted_at          TEXT,
    -- P6 LEARN-02: URL publica fornecida pelo usuario apos publicar no LinkedIn.
    published_url         TEXT,
    FOREIGN KEY (published_post_id) REFERENCES posts(post_id) ON DELETE SET NULL
);

-- Briefings: cada draft costuma vir de um briefing (input do user).
CREATE TABLE IF NOT EXISTS briefings (
    briefing_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at       TEXT NOT NULL,
    topic            TEXT NOT NULL,
    angle            TEXT,                       -- "experiencia pessoal", "dado contrario", etc
    audience         TEXT,                       -- ex: "data analysts BR juniors"
    notes            TEXT
);

CREATE TABLE IF NOT EXISTS draft_briefings (
    draft_id         INTEGER NOT NULL,
    briefing_id      INTEGER NOT NULL,
    PRIMARY KEY (draft_id, briefing_id),
    FOREIGN KEY (draft_id) REFERENCES drafts(draft_id) ON DELETE CASCADE,
    FOREIGN KEY (briefing_id) REFERENCES briefings(briefing_id) ON DELETE CASCADE
);

-- Tags / temas mapeados manualmente.
CREATE TABLE IF NOT EXISTS themes (
    theme            TEXT PRIMARY KEY,
    description      TEXT,
    target_audience  TEXT
);

CREATE INDEX IF NOT EXISTS idx_posts_posted_at ON posts(posted_at DESC);
CREATE INDEX IF NOT EXISTS idx_metrics_captured ON post_metrics(captured_at DESC);
CREATE INDEX IF NOT EXISTS idx_drafts_status ON drafts(status);

-- D-09: engagement_rate calculado pela VIEW (formula calibravel em P6 editando uma linha,
-- nao re-rodando codigo Python). Pesos arbitrarios em v1 — recalibrar quando houver dados reais.
-- Index abaixo suporta a window function da VIEW como single-index scan.
CREATE INDEX IF NOT EXISTS idx_post_metrics_post_captured
    ON post_metrics(post_id, captured_at DESC);

-- P6 LEARN-02: calibration loop. Cada linha = um draft publicado com metrica real
-- coletada >=7d apos approve. Permite computar MAE entre predicted e actual.
CREATE TABLE IF NOT EXISTS model_calibration (
    calibration_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id              INTEGER NOT NULL,
    predicted_engagement  REAL NOT NULL,
    actual_engagement     REAL NOT NULL,
    delta                 REAL NOT NULL,           -- actual - predicted
    abs_error             REAL NOT NULL,           -- abs(delta) (cached pra MAE)
    captured_at           TEXT NOT NULL,           -- quando perf_analyst gravou
    post_id               TEXT,                    -- snapshot do link no momento
    FOREIGN KEY (draft_id) REFERENCES drafts(draft_id) ON DELETE CASCADE,
    FOREIGN KEY (post_id) REFERENCES posts(post_id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_calibration_captured ON model_calibration(captured_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS idx_calibration_draft ON model_calibration(draft_id);

CREATE VIEW IF NOT EXISTS post_engagement AS
WITH latest AS (
    SELECT
        post_id, reactions, comments, shares, impressions, captured_at,
        ROW_NUMBER() OVER (PARTITION BY post_id ORDER BY captured_at DESC) AS rn
    FROM post_metrics
)
SELECT
    p.post_id, p.posted_at, p.text, p.media_type, p.theme, p.hook_pattern,
    l.reactions, l.comments, l.shares, l.impressions,
    l.captured_at AS metrics_captured_at,
    CAST(l.reactions + 5 * l.comments + 10 * l.shares AS REAL)
        / NULLIF(MAX(COALESCE(l.impressions, 0), 100), 0) AS engagement_rate
FROM posts p
JOIN latest l ON l.post_id = p.post_id AND l.rn = 1;
