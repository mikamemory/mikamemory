-- Persistent derived search structure. Install additively; materialization and
-- write maintenance are separate lifecycle steps. Original records remain the
-- only authoritative evidence. Local search IDs are not Memory global IDs.

-- Persist the size actually used by the index, not the desired setting.
-- Materialization must compare it with search_window_chars before publishing
-- a new partition; a size change requires repartitioning derived windows.
-- Update this row and the derived index together in one transaction.
CREATE TABLE IF NOT EXISTS search_window_config(
    config_id INTEGER PRIMARY KEY CHECK(config_id=1),
    target_chars INTEGER NOT NULL CHECK(target_chars>0)
);

-- A single FTS identity for each distinct nonempty window body, or for each
-- ordinary searchable record. title is the derived FTS title projection;
-- individual conversation titles remain available through occurrences.
CREATE TABLE IF NOT EXISTS search_unit(
    unit_id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL CHECK(kind IN ('window','record')),
    record_id INTEGER,
    revision INTEGER,
    title TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL,
    body_digest BLOB,
    FOREIGN KEY(record_id,revision) REFERENCES record_revision(record_id,revision),
    CHECK((kind='window' AND record_id IS NULL AND revision IS NULL
           AND body_digest IS NOT NULL AND length(body_digest)=32)
       OR (kind='record' AND record_id IS NOT NULL AND revision IS NOT NULL
           AND body_digest IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS search_unit_window_digest
    ON search_unit(body_digest) WHERE kind='window' AND body<>'';
CREATE UNIQUE INDEX IF NOT EXISTS search_unit_record
    ON search_unit(record_id) WHERE kind='record';

-- Multiple occurrences may reference one canonical search unit.
-- Preserve conversation identity, exact title revision, and date boundaries.
CREATE TABLE IF NOT EXISTS search_window(
    window_id INTEGER PRIMARY KEY,
    conversation_id INTEGER NOT NULL,
    conversation_revision INTEGER NOT NULL,
    window_no INTEGER NOT NULL CHECK(window_no>0),
    unit_id INTEGER NOT NULL REFERENCES search_unit(unit_id),
    first_date TEXT,
    last_date TEXT,
    UNIQUE(conversation_id,window_no),
    FOREIGN KEY(conversation_id,conversation_revision)
        REFERENCES record_revision(record_id,revision),
    CHECK(first_date IS NULL OR last_date IS NULL OR first_date<=last_date)
);
CREATE INDEX IF NOT EXISTS search_window_unit ON search_window(unit_id);
CREATE INDEX IF NOT EXISTS search_window_date ON search_window(last_date,window_id);

-- Store the immutable source revision pair, not a copied turn body. Membership
-- order is explicit and independent of later changes to original position.
CREATE TABLE IF NOT EXISTS search_window_turn(
    window_id INTEGER NOT NULL REFERENCES search_window(window_id) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL CHECK(ordinal>0),
    turn_record_id INTEGER NOT NULL UNIQUE,
    turn_revision INTEGER NOT NULL,
    position INTEGER,
    PRIMARY KEY(window_id,ordinal),
    FOREIGN KEY(turn_record_id,turn_revision) REFERENCES record_revision(record_id,revision)
);

-- Tag semantics depend on turn boundaries and speaker roles, not just joined
-- text. Keep generation state per occurrence; count the selected representative
-- once in the overview. Ordinary records keep using context_tags.
CREATE TABLE IF NOT EXISTS search_window_tags(
    window_id INTEGER PRIMARY KEY REFERENCES search_window(window_id) ON DELETE CASCADE,
    context_tag TEXT NOT NULL DEFAULT '',
    source_generation INTEGER NOT NULL DEFAULT 1,
    tag_generation INTEGER NOT NULL DEFAULT 0,
    updated_utc TEXT,
    algorithm_version TEXT NOT NULL DEFAULT '',
    CHECK(source_generation>=1 AND tag_generation>=0 AND tag_generation<=source_generation)
);

-- One canonical body; additional FTS postings only for distinct title aliases.
-- BEGIN SEARCH FTS SCHEMA
CREATE TABLE IF NOT EXISTS search_title_variant(
    variant_id INTEGER PRIMARY KEY,
    unit_id INTEGER NOT NULL REFERENCES search_unit(unit_id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    UNIQUE(unit_id,title)
);
CREATE VIEW IF NOT EXISTS search_fts_content AS
 SELECT unit_id AS entry_id,unit_id,title,body FROM search_unit
 UNION ALL
 SELECT -v.variant_id,v.unit_id,v.title,u.body
 FROM search_title_variant v JOIN search_unit u USING(unit_id);
CREATE VIRTUAL TABLE IF NOT EXISTS search_unit_fts USING fts5(
    title,body,content='search_fts_content',content_rowid='entry_id',
    tokenize='unicode61 remove_diacritics 0'
);

-- BEGIN SEARCH STEM SCHEMA
CREATE VIRTUAL TABLE IF NOT EXISTS search_unit_stem_fts USING fts5(
    title,body,content='search_fts_content',content_rowid='entry_id',
    tokenize='porter unicode61 remove_diacritics 0'
);
-- END SEARCH STEM SCHEMA

-- END SEARCH FTS SCHEMA

-- One SQL-owned separator definition for both partition length and assembly.
CREATE VIEW IF NOT EXISTS search_window_text_policy AS
SELECT char(10)||char(10) AS separator;

-- Pure read-only partition of the current original turns. The configured
-- target is stored with the derived index; no application-specific UDF.
-- Oversized turns remain whole. Two-character separator is part of the size.
DROP VIEW IF EXISTS search_window_source;
DROP VIEW IF EXISTS search_window_assignment;

-- Backfill/rebuild input. Join pinned revisions rather than current text
-- after assignment. Ordered subquery fixes the concatenation order.
CREATE VIEW search_window_source AS
SELECT conversation_id,window_no,count(*) AS turn_count,
       min(source_date) AS first_date,max(source_date) AS last_date,
       group_concat(body,(SELECT separator FROM search_window_text_policy)) AS body
FROM (
    SELECT a.*,coalesce(v.body,'') AS body
    FROM search_window_assignment a
    JOIN record_revision v ON v.record_revision_id=a.turn_revision_id
    ORDER BY a.conversation_id,a.window_no,a.ordinal
)
GROUP BY conversation_id,window_no;

-- Occurrence metadata is not copied into a second archive. The title is the
-- pinned conversation revision; current project assignment uses existing views.
CREATE VIEW IF NOT EXISTS search_window_info AS
SELECT w.window_id,w.unit_id,w.conversation_id,w.window_no,
       v.record_revision_id AS conversation_revision_id,v.title,r.project_id,p.name AS project,
       w.first_date,w.last_date,
       (SELECT count(*) FROM search_window_turn t WHERE t.window_id=w.window_id) AS turn_count,
       (SELECT position FROM search_window_turn t WHERE t.window_id=w.window_id ORDER BY ordinal LIMIT 1) AS first_sequence,
       (SELECT position FROM search_window_turn t WHERE t.window_id=w.window_id ORDER BY ordinal DESC LIMIT 1) AS last_sequence,
       (SELECT turn_record_id FROM search_window_turn t WHERE t.window_id=w.window_id ORDER BY ordinal LIMIT 1) AS first_turn_id,
       (SELECT turn_record_id FROM search_window_turn t WHERE t.window_id=w.window_id ORDER BY ordinal DESC LIMIT 1) AS last_turn_id,
       tags.context_tag,tags.source_generation,tags.tag_generation,tags.algorithm_version
FROM search_window w
JOIN record_revision v ON v.record_id=w.conversation_id AND v.revision=w.conversation_revision
JOIN record r ON r.record_id=w.conversation_id
LEFT JOIN project p ON p.project_id=r.project_id
LEFT JOIN search_window_tags tags ON tags.window_id=w.window_id;
