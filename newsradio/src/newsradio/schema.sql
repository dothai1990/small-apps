-- feed_key định danh MỘT feed (một toà soạn có thể có nhiều feed).
-- domain là danh tính TOÀ SOẠN và cố ý KHÔNG unique — score.py đếm
-- COUNT(DISTINCT domain) để đo "bao nhiêu toà soạn cùng đăng", nên hai feed
-- của cùng một báo phải chia sẻ cùng một domain, nếu không điểm nóng bị thổi.
CREATE TABLE IF NOT EXISTS source (
  id            INTEGER PRIMARY KEY,
  feed_key      TEXT NOT NULL UNIQUE,
  domain        TEXT NOT NULL,
  name          TEXT NOT NULL,
  feed_url      TEXT NOT NULL,
  section       TEXT,
  lang          TEXT NOT NULL,
  default_tz    TEXT NOT NULL DEFAULT '+07:00',
  rank          REAL NOT NULL DEFAULT 1.0,
  etag          TEXT,
  last_modified TEXT,
  last_ok_at    TEXT,
  last_error    TEXT,
  enabled       INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS ix_source_domain ON source(domain);

CREATE TABLE IF NOT EXISTS story (
  id               INTEGER PRIMARY KEY,
  centroid         TEXT NOT NULL,
  rep_article_id   INTEGER,
  title            TEXT NOT NULL,
  section          TEXT,
  first_seen_at    TEXT NOT NULL,
  last_seen_at     TEXT NOT NULL,
  n_articles       INTEGER NOT NULL DEFAULT 1,
  n_domains        INTEGER NOT NULL DEFAULT 1,
  hotness          REAL NOT NULL DEFAULT 0,
  hotness_peak     REAL NOT NULL DEFAULT 0,
  aired_at         TEXT,
  aired_count      INTEGER NOT NULL DEFAULT 0,
  aired_n_articles INTEGER
);
CREATE INDEX IF NOT EXISTS ix_story_hot  ON story(hotness DESC);
CREATE INDEX IF NOT EXISTS ix_story_last ON story(last_seen_at);

CREATE TABLE IF NOT EXISTS article (
  id             INTEGER PRIMARY KEY,
  url_hash       TEXT NOT NULL UNIQUE,
  url            TEXT NOT NULL,
  source_id      INTEGER NOT NULL REFERENCES source(id),
  title          TEXT NOT NULL,
  summary        TEXT,
  section        TEXT,
  lang           TEXT NOT NULL,
  published_at   TEXT NOT NULL,
  time_estimated INTEGER NOT NULL DEFAULT 0,
  fetched_at     TEXT NOT NULL,
  story_id       INTEGER REFERENCES story(id),
  slimmed        INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_article_pub     ON article(published_at);
CREATE INDEX IF NOT EXISTS ix_article_story   ON article(story_id);
CREATE INDEX IF NOT EXISTS ix_article_src_pub ON article(source_id, published_at);

CREATE TABLE IF NOT EXISTS bulletin (
  id           INTEGER PRIMARY KEY,
  kind         TEXT NOT NULL,
  created_at   TEXT NOT NULL,
  window_from  TEXT,
  window_to    TEXT,
  script_path  TEXT NOT NULL,
  audio_path   TEXT,
  duration_sec REAL,
  n_stories    INTEGER,
  llm_ratio    REAL,
  played_at    TEXT
);

CREATE TABLE IF NOT EXISTS bulletin_story (
  bulletin_id INTEGER NOT NULL REFERENCES bulletin(id),
  story_id    INTEGER NOT NULL REFERENCES story(id),
  slot        TEXT NOT NULL,
  rank        INTEGER NOT NULL,
  PRIMARY KEY (bulletin_id, story_id)
);

CREATE TABLE IF NOT EXISTS state (
  k          TEXT PRIMARY KEY,
  v          TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS health (
  id     INTEGER PRIMARY KEY,
  at     TEXT NOT NULL,
  metric TEXT NOT NULL,
  value  REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_health ON health(metric, at);

CREATE TABLE IF NOT EXISTS feedback (
  id          INTEGER PRIMARY KEY,
  at          TEXT NOT NULL,
  story_id    INTEGER REFERENCES story(id),
  bulletin_id INTEGER REFERENCES bulletin(id),
  note        TEXT
);

CREATE TABLE IF NOT EXISTS llm_call (
  id         INTEGER PRIMARY KEY,
  at         TEXT NOT NULL,
  purpose    TEXT NOT NULL,
  ok         INTEGER NOT NULL,
  tokens_in  INTEGER,
  tokens_out INTEGER,
  error      TEXT
);

CREATE TABLE IF NOT EXISTS token_df (
  day   TEXT NOT NULL,
  token TEXT NOT NULL,
  df    INTEGER NOT NULL,
  PRIMARY KEY (day, token)
);
CREATE INDEX IF NOT EXISTS ix_token_df_token ON token_df(token);
