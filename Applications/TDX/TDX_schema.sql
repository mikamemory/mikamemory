CREATE TABLE tree_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO tree_meta VALUES ('schema','2');
INSERT INTO tree_meta VALUES ('current_task_id','');
CREATE TABLE tree_task (
    task_id INTEGER PRIMARY KEY,
    scope TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1,
    created_utc TEXT NOT NULL
);
CREATE TABLE tree_item (
    item_id INTEGER PRIMARY KEY,
    task_id INTEGER NOT NULL REFERENCES tree_task(task_id),
    parent_id INTEGER REFERENCES tree_item(item_id),
    position INTEGER NOT NULL,
    objective TEXT NOT NULL,
    acceptance TEXT NOT NULL,
    completed INTEGER NOT NULL DEFAULT 0 CHECK(completed IN (0,1)),
    retired_reason TEXT NOT NULL DEFAULT '',
    findings TEXT NOT NULL DEFAULT '',
    evidence TEXT NOT NULL DEFAULT '',
    source_ref TEXT NOT NULL DEFAULT '',
    provenance TEXT NOT NULL DEFAULT '',
    UNIQUE(parent_id,position)
);
CREATE UNIQUE INDEX tree_one_root ON tree_item(task_id) WHERE parent_id IS NULL;
CREATE INDEX tree_items_by_task ON tree_item(task_id,parent_id,position);
CREATE TABLE tree_event (
    event_id INTEGER PRIMARY KEY,
    task_id INTEGER NOT NULL REFERENCES tree_task(task_id),
    item_id INTEGER NOT NULL REFERENCES tree_item(item_id),
    revision INTEGER NOT NULL,
    action TEXT NOT NULL,
    details TEXT NOT NULL,
    created_utc TEXT NOT NULL
);
CREATE INDEX tree_events_by_task ON tree_event(task_id,event_id);

CREATE TABLE tree_question(
 question_id INTEGER PRIMARY KEY,
 task_id INTEGER NOT NULL REFERENCES tree_task(task_id),
 question TEXT NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN ('fact','decision')),
 status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','investigate','investigate_and_add_suggested','awaiting_decision','resolved','superseded')),
 options TEXT NOT NULL DEFAULT '[]',
 recommendation TEXT,
 rationale TEXT NOT NULL,
 can_investigate INTEGER NOT NULL CHECK(can_investigate IN (0,1)),
 answer TEXT NOT NULL DEFAULT '',
 finding TEXT NOT NULL DEFAULT '',
 finding_source_ref TEXT NOT NULL DEFAULT '',
 finding_provenance TEXT NOT NULL DEFAULT '',
 source_ref TEXT NOT NULL DEFAULT '',
 provenance TEXT NOT NULL DEFAULT '',
 disposition_reason TEXT NOT NULL DEFAULT '',
 UNIQUE(task_id,question)
);
CREATE TABLE tree_question_item(
 question_id INTEGER NOT NULL REFERENCES tree_question(question_id),
 item_id INTEGER NOT NULL REFERENCES tree_item(item_id),
 PRIMARY KEY(question_id,item_id)
);
CREATE INDEX tree_questions_by_task ON tree_question(task_id);
