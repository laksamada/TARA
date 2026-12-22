PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS spaces (
    space TEXT PRIMARY KEY NOT NULL CHECK (length(space) > 0)
);

CREATE TABLE IF NOT EXISTS pages (
    space TEXT NOT NULL REFERENCES spaces ON DELETE CASCADE,
    ref TEXT NOT NULL,
    position INTEGER NOT NULL,
    kind TEXT NOT NULL,
    site TEXT NOT NULL,
    title TEXT NOT NULL,
    subtitle TEXT NOT NULL,
    period TEXT NOT NULL,
    details TEXT NOT NULL,
    fault TEXT NOT NULL,
    writable INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (space, ref)
);

CREATE TABLE IF NOT EXISTS readers (
    space TEXT NOT NULL,
    actor TEXT NOT NULL,
    ref TEXT NOT NULL,
    PRIMARY KEY (space, actor, ref),
    FOREIGN KEY (space, ref) REFERENCES pages ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS job_runs (
    space TEXT NOT NULL,
    ref TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    status TEXT NOT NULL,
    error TEXT NOT NULL,
    dependency_ok INTEGER NOT NULL,
    retry_safe INTEGER NOT NULL,
    started_at REAL NOT NULL,
    PRIMARY KEY (space, ref, attempt),
    FOREIGN KEY (space, ref) REFERENCES pages ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS campaign_days (
    space TEXT NOT NULL,
    ref TEXT NOT NULL,
    position INTEGER NOT NULL,
    day TEXT NOT NULL,
    visits INTEGER NOT NULL,
    orders INTEGER NOT NULL,
    PRIMARY KEY (space, ref, position),
    FOREIGN KEY (space, ref) REFERENCES pages ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS exports (
    space TEXT NOT NULL,
    ref TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    period TEXT NOT NULL,
    body TEXT NOT NULL,
    available_at REAL NOT NULL,
    PRIMARY KEY (space, ref, attempt),
    FOREIGN KEY (space, ref, attempt) REFERENCES job_runs ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS source_records (
    space TEXT NOT NULL,
    ref TEXT NOT NULL,
    field TEXT NOT NULL,
    version INTEGER NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (space, ref),
    FOREIGN KEY (space, ref) REFERENCES pages ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS replicas (
    space TEXT NOT NULL,
    ref TEXT NOT NULL,
    version INTEGER NOT NULL,
    value TEXT NOT NULL,
    view_override TEXT,
    local_edits INTEGER NOT NULL DEFAULT 0,
    busy INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (space, ref),
    FOREIGN KEY (space, ref) REFERENCES pages ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS leave_requests (
    space TEXT NOT NULL,
    request_id TEXT NOT NULL,
    ref TEXT NOT NULL,
    submitted_at REAL NOT NULL,
    PRIMARY KEY (space, request_id),
    FOREIGN KEY (space, ref) REFERENCES pages ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS operations (
    space TEXT NOT NULL,
    key TEXT NOT NULL,
    operation_id TEXT UNIQUE NOT NULL,
    ref TEXT NOT NULL,
    procedure TEXT NOT NULL CHECK (procedure IN ('RETRY_JOB', 'RESYNC_RECORD')),
    version TEXT NOT NULL,
    status TEXT NOT NULL,
    before_state TEXT NOT NULL,
    completed_at REAL NOT NULL,
    PRIMARY KEY (space, key),
    UNIQUE (space, ref, procedure, version),
    FOREIGN KEY (space, ref) REFERENCES pages ON DELETE CASCADE
);
