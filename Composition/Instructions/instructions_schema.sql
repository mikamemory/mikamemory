CREATE TABLE instruction_text (
    module         TEXT    NOT NULL,
    kind           TEXT    NOT NULL CHECK (kind IN ('instructions', 'tool')),
    name           TEXT    NOT NULL,
    default_value  TEXT,
    override_value TEXT,
    active         INTEGER NOT NULL CHECK (active IN (0, 1)),
    PRIMARY KEY (module, kind, name)
);

CREATE TABLE instruction_migrations (
    name TEXT PRIMARY KEY NOT NULL
);
