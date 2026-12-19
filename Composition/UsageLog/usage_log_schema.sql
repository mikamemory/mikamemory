CREATE TABLE IF NOT EXISTS usage_log (
    id INTEGER PRIMARY KEY,
    started_utc TEXT NOT NULL,
    completed_utc TEXT,
    module TEXT NOT NULL,
    tool TEXT NOT NULL,
    host TEXT NOT NULL,
    process_id INTEGER NOT NULL,
    request_id TEXT,
    session_id TEXT,
    request_json TEXT NOT NULL,
    response_json TEXT,
    duration_ms REAL,
    status TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS usage_log_module_tool ON usage_log(module, tool, id);
CREATE INDEX IF NOT EXISTS usage_log_started ON usage_log(started_utc);
