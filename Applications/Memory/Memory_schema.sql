-- Schema only from reviewed unified migration; no owner records or configuration.
CREATE TABLE record_revision(
 record_revision_id INTEGER PRIMARY KEY,
 record_id INTEGER NOT NULL REFERENCES record(record_id),
 revision INTEGER NOT NULL CHECK(revision>0),
 title TEXT,
 body TEXT,
 attributes TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(attributes) AND json_type(attributes)='object'),
 changed_utc TEXT,
 actor TEXT,
 reason TEXT,
 origin_table TEXT,
 origin_id TEXT,
 UNIQUE(record_id,revision),
 UNIQUE(origin_table,origin_id)
);

CREATE TABLE record_relation(
 record_relation_id INTEGER PRIMARY KEY,
 source_record_id INTEGER NOT NULL,
 source_revision INTEGER NOT NULL,
 target_record_id INTEGER,
 target_revision INTEGER,
 relationship TEXT NOT NULL,
 first_turn_record_id INTEGER REFERENCES record(record_id),
 last_turn_record_id INTEGER REFERENCES record(record_id),
 position INTEGER,
 reference TEXT,
 attributes TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(attributes) AND json_type(attributes)='object'),
 origin_table TEXT,
 origin_id TEXT,
 UNIQUE(origin_table,origin_id),
 FOREIGN KEY(source_record_id,source_revision) REFERENCES record_revision(record_id,revision),
 FOREIGN KEY(target_record_id,target_revision) REFERENCES record_revision(record_id,revision),
 FOREIGN KEY(target_record_id) REFERENCES record(record_id),
 CHECK(target_record_id IS NOT NULL OR reference IS NOT NULL),
 CHECK(target_record_id IS NOT NULL OR target_revision IS NULL)
);

CREATE TABLE import_provenance(
 import_provenance_id INTEGER PRIMARY KEY,
 source_record_id INTEGER NOT NULL,
 source_revision INTEGER NOT NULL,
 target_record_id INTEGER,
 target_revision INTEGER,
 relationship TEXT NOT NULL CHECK(relationship IN ('observed_in_capture','captured_in_project','original_capture_bytes','unresolved_import_source','legacy_entry_identity','imported_from_document')),
 first_turn_record_id INTEGER REFERENCES record(record_id),
 last_turn_record_id INTEGER REFERENCES record(record_id),
 position INTEGER,
 reference TEXT,
 attributes TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(attributes) AND json_type(attributes)='object'),
 origin_table TEXT,
 origin_id TEXT,
 UNIQUE(origin_table,origin_id),
 FOREIGN KEY(source_record_id,source_revision) REFERENCES record_revision(record_id,revision),
 FOREIGN KEY(target_record_id,target_revision) REFERENCES record_revision(record_id,revision),
 FOREIGN KEY(target_record_id) REFERENCES record(record_id),
 CHECK(target_record_id IS NOT NULL OR reference IS NOT NULL),
 CHECK(target_record_id IS NOT NULL OR target_revision IS NULL)
);

CREATE INDEX import_provenance_from ON import_provenance(source_record_id,source_revision,relationship);
CREATE INDEX import_provenance_to ON import_provenance(target_record_id,target_revision,relationship);
CREATE TRIGGER record_relation_no_import_insert BEFORE INSERT ON record_relation
 WHEN NEW.relationship IN ('observed_in_capture','captured_in_project','original_capture_bytes','unresolved_import_source','legacy_entry_identity','imported_from_document')
 BEGIN SELECT RAISE(ABORT,'Import provenance belongs in import_provenance.'); END;
CREATE TRIGGER record_relation_no_import_update BEFORE UPDATE OF relationship ON record_relation
 WHEN NEW.relationship IN ('observed_in_capture','captured_in_project','original_capture_bytes','unresolved_import_source','legacy_entry_identity','imported_from_document')
 BEGIN SELECT RAISE(ABORT,'Import provenance belongs in import_provenance.'); END;


CREATE TABLE record_asset(
 record_asset_id INTEGER PRIMARY KEY,
 record_id INTEGER NOT NULL,
 revision INTEGER NOT NULL,
 role TEXT NOT NULL,
 data BLOB NOT NULL,
 sha256 TEXT NOT NULL,
 media_type TEXT,
 encoding TEXT,
 attributes TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(attributes) AND json_type(attributes)='object'),
 origin_table TEXT,
 origin_id TEXT,
 UNIQUE(origin_table,origin_id),
 FOREIGN KEY(record_id,revision) REFERENCES record_revision(record_id,revision)
);

CREATE TABLE database_identity(
 database_identity_id INTEGER PRIMARY KEY CHECK(database_identity_id=1),
 reference_scope TEXT NOT NULL CHECK(length(trim(reference_scope))>0)
);

CREATE INDEX relation_from ON record_relation(source_record_id,source_revision,relationship);

CREATE INDEX relation_to ON record_relation(target_record_id,target_revision,relationship);



CREATE VIRTUAL TABLE record_fts USING fts5(title,body,tokenize='unicode61 remove_diacritics 0');

CREATE TABLE record_type (
 type TEXT PRIMARY KEY NOT NULL CHECK(length(trim(type))>0 AND type=trim(type)),
 title TEXT NOT NULL CHECK(length(trim(title))>0),
 description TEXT NOT NULL CHECK(length(trim(description))>0),
 instructions TEXT NOT NULL CHECK(length(trim(instructions))>0),
 revision_policy TEXT NOT NULL CHECK(revision_policy IN ('versioned','immutable')),
 created_utc TEXT NOT NULL,
 creation_policy TEXT NOT NULL CHECK(creation_policy IN ('assistant','source_only'))
);

CREATE TABLE record(
 record_id INTEGER PRIMARY KEY,
 type TEXT NOT NULL REFERENCES record_type(type) CHECK(length(trim(type))>0),
 key TEXT,
 project_id INTEGER REFERENCES record(record_id) ON DELETE RESTRICT,
 parent_record_id INTEGER REFERENCES record(record_id),
 position INTEGER,
 created_utc TEXT,
 current_revision INTEGER NOT NULL CHECK(current_revision>0),
 attributes TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(attributes) AND json_type(attributes)='object'),
 origin_table TEXT,
 origin_id TEXT,
 UNIQUE(origin_table,origin_id),
 FOREIGN KEY(record_id,current_revision) REFERENCES record_revision(record_id,revision) DEFERRABLE INITIALLY DEFERRED
);

CREATE INDEX record_type_project ON record(type,project_id,key);
CREATE INDEX record_project ON record(project_id,record_id);

CREATE INDEX record_parent_position ON record(parent_record_id,position);



CREATE TABLE memory_object(
 memory_object_id INTEGER PRIMARY KEY AUTOINCREMENT,
 kind TEXT NOT NULL CHECK(kind IN ('record','asset','revision'))
);
CREATE TRIGGER memory_object_record_insert AFTER INSERT ON record
 BEGIN
  INSERT INTO memory_object(memory_object_id,kind) VALUES(NEW.record_id,'record') ON CONFLICT(memory_object_id) DO NOTHING;
  SELECT CASE WHEN (SELECT kind FROM memory_object WHERE memory_object_id=NEW.record_id)<>'record' THEN RAISE(ABORT,'Global ID belongs to another object type') END;
 END;
CREATE TRIGGER memory_object_record_delete AFTER DELETE ON record
 BEGIN DELETE FROM memory_object WHERE memory_object_id=OLD.record_id AND kind='record'; END;
CREATE TRIGGER memory_object_record_update BEFORE UPDATE OF record_id ON record WHEN NEW.record_id<>OLD.record_id
 BEGIN SELECT RAISE(ABORT,'Global object IDs are immutable'); END;
CREATE TRIGGER memory_object_asset_insert AFTER INSERT ON record_asset
 BEGIN
  INSERT INTO memory_object(memory_object_id,kind) VALUES(NEW.record_asset_id,'asset') ON CONFLICT(memory_object_id) DO NOTHING;
  SELECT CASE WHEN (SELECT kind FROM memory_object WHERE memory_object_id=NEW.record_asset_id)<>'asset' THEN RAISE(ABORT,'Global ID belongs to another object type') END;
 END;
CREATE TRIGGER memory_object_asset_delete AFTER DELETE ON record_asset
 BEGIN DELETE FROM memory_object WHERE memory_object_id=OLD.record_asset_id AND kind='asset'; END;
CREATE TRIGGER memory_object_asset_update BEFORE UPDATE OF record_asset_id ON record_asset WHEN NEW.record_asset_id<>OLD.record_asset_id
 BEGIN SELECT RAISE(ABORT,'Global object IDs are immutable'); END;
CREATE TRIGGER memory_object_revision_insert AFTER INSERT ON record_revision
 BEGIN
  INSERT INTO memory_object(memory_object_id,kind) VALUES(NEW.record_revision_id,'revision') ON CONFLICT(memory_object_id) DO NOTHING;
  SELECT CASE WHEN (SELECT kind FROM memory_object WHERE memory_object_id=NEW.record_revision_id)<>'revision' THEN RAISE(ABORT,'Global ID belongs to another object type') END;
 END;
CREATE TRIGGER memory_object_revision_delete AFTER DELETE ON record_revision
 BEGIN DELETE FROM memory_object WHERE memory_object_id=OLD.record_revision_id AND kind='revision'; END;
CREATE TRIGGER memory_object_revision_update BEFORE UPDATE OF record_revision_id ON record_revision WHEN NEW.record_revision_id<>OLD.record_revision_id
 BEGIN SELECT RAISE(ABORT,'Global object IDs are immutable'); END;

CREATE TRIGGER project_destination_insert BEFORE INSERT ON record BEGIN
 SELECT CASE WHEN NEW.project_id IS NOT NULL AND NOT EXISTS(
 SELECT 1 FROM record WHERE record_id=NEW.project_id AND type='project')
 THEN RAISE(ABORT,'Destination is not a project.') END;
 SELECT CASE WHEN NEW.project_id IS NOT NULL AND EXISTS(
 WITH RECURSIVE ancestors(record_id) AS (
   SELECT NEW.project_id UNION SELECT r.project_id FROM record r JOIN ancestors a ON r.record_id=a.record_id WHERE r.project_id IS NOT NULL
 ) SELECT 1 FROM ancestors WHERE record_id=NEW.record_id)
 THEN RAISE(ABORT,'Cannot place a project inside itself or one of its descendants.') END;
END;
CREATE TRIGGER project_destination_update BEFORE UPDATE OF project_id ON record BEGIN
 SELECT CASE WHEN NEW.project_id IS NOT NULL AND NOT EXISTS(
 SELECT 1 FROM record WHERE record_id=NEW.project_id AND type='project')
 THEN RAISE(ABORT,'Destination is not a project.') END;
 SELECT CASE WHEN NEW.project_id IS NOT NULL AND EXISTS(
 WITH RECURSIVE ancestors(record_id) AS (
   SELECT NEW.project_id UNION SELECT r.project_id FROM record r JOIN ancestors a ON r.record_id=a.record_id WHERE r.project_id IS NOT NULL
 ) SELECT 1 FROM ancestors WHERE record_id=NEW.record_id)
 THEN RAISE(ABORT,'Cannot place a project inside itself or one of its descendants.') END;
 SELECT CASE WHEN OLD.type='project' AND coalesce(json_extract(OLD.attributes,'$.hidden'),0)=1 AND NEW.project_id IS NOT OLD.project_id
 THEN RAISE(ABORT,'The default Conversations folder cannot be moved.') END;
END;
CREATE TRIGGER project_kind_guard BEFORE UPDATE OF type ON record
 WHEN NEW.type<>OLD.type AND (NEW.type='project' OR OLD.type='project')
 BEGIN SELECT RAISE(ABORT,'A folder cannot change its internal object kind.'); END;
CREATE TRIGGER project_name_move BEFORE UPDATE OF project_id,current_revision ON record
 WHEN NEW.type='project' BEGIN
 SELECT CASE WHEN (SELECT title FROM record_revision WHERE record_id=NEW.record_id AND revision=NEW.current_revision) IS NULL OR length(trim((SELECT title FROM record_revision WHERE record_id=NEW.record_id AND revision=NEW.current_revision)))=0 OR (SELECT title FROM record_revision WHERE record_id=NEW.record_id AND revision=NEW.current_revision)<>trim((SELECT title FROM record_revision WHERE record_id=NEW.record_id AND revision=NEW.current_revision)) OR instr((SELECT title FROM record_revision WHERE record_id=NEW.record_id AND revision=NEW.current_revision),' / ')>0
 THEN RAISE(ABORT,'Use a nonempty, trimmed folder name without a path separator.') END;
 SELECT CASE WHEN EXISTS(
 SELECT 1 FROM record f JOIN record_revision v ON v.record_id=f.record_id AND v.revision=f.current_revision
 WHERE f.type='project' AND f.project_id IS NEW.project_id AND f.record_id<>NEW.record_id AND v.title=(SELECT title FROM record_revision WHERE record_id=NEW.record_id AND revision=NEW.current_revision))
 THEN RAISE(ABORT,'A folder already has that name in this destination.') END;
END;
CREATE TRIGGER project_name_revision_insert BEFORE INSERT ON record_revision
 WHEN EXISTS(SELECT 1 FROM record WHERE record_id=NEW.record_id AND type='project' AND current_revision=NEW.revision)
 BEGIN
 SELECT CASE WHEN NEW.title IS NULL OR length(trim(NEW.title))=0 OR NEW.title<>trim(NEW.title) OR instr(NEW.title,' / ')>0
 THEN RAISE(ABORT,'Use a nonempty, trimmed folder name without a path separator.') END;
 SELECT CASE WHEN EXISTS(
 SELECT 1 FROM record f JOIN record_revision v ON v.record_id=f.record_id AND v.revision=f.current_revision
 WHERE f.type='project' AND f.project_id IS (SELECT project_id FROM record WHERE record_id=NEW.record_id) AND f.record_id<>NEW.record_id AND v.title=NEW.title)
 THEN RAISE(ABORT,'A folder already has that name in this destination.') END;
END;
CREATE TRIGGER project_name_revision_update BEFORE UPDATE OF title ON record_revision
 WHEN EXISTS(SELECT 1 FROM record WHERE record_id=NEW.record_id AND type='project' AND current_revision=NEW.revision)
 BEGIN
 SELECT CASE WHEN NEW.title IS NULL OR length(trim(NEW.title))=0 OR NEW.title<>trim(NEW.title) OR instr(NEW.title,' / ')>0
 THEN RAISE(ABORT,'Use a nonempty, trimmed folder name without a path separator.') END;
 SELECT CASE WHEN EXISTS(
 SELECT 1 FROM record f JOIN record_revision v ON v.record_id=f.record_id AND v.revision=f.current_revision
 WHERE f.type='project' AND f.project_id IS (SELECT project_id FROM record WHERE record_id=NEW.record_id) AND f.record_id<>NEW.record_id AND v.title=NEW.title)
 THEN RAISE(ABORT,'A folder already has that name in this destination.') END;
END;
CREATE TRIGGER project_name_record_insert BEFORE INSERT ON record
 WHEN NEW.type='project' AND EXISTS(SELECT 1 FROM record_revision WHERE record_id=NEW.record_id AND revision=NEW.current_revision)
 BEGIN
 SELECT CASE WHEN (SELECT title FROM record_revision WHERE record_id=NEW.record_id AND revision=NEW.current_revision) IS NULL OR length(trim((SELECT title FROM record_revision WHERE record_id=NEW.record_id AND revision=NEW.current_revision)))=0 OR (SELECT title FROM record_revision WHERE record_id=NEW.record_id AND revision=NEW.current_revision)<>trim((SELECT title FROM record_revision WHERE record_id=NEW.record_id AND revision=NEW.current_revision)) OR instr((SELECT title FROM record_revision WHERE record_id=NEW.record_id AND revision=NEW.current_revision),' / ')>0
 THEN RAISE(ABORT,'Use a nonempty, trimmed folder name without a path separator.') END;
 SELECT CASE WHEN EXISTS(
 SELECT 1 FROM record f JOIN record_revision v ON v.record_id=f.record_id AND v.revision=f.current_revision
 WHERE f.type='project' AND f.project_id IS NEW.project_id AND f.record_id<>NEW.record_id AND v.title=(SELECT title FROM record_revision WHERE record_id=NEW.record_id AND revision=NEW.current_revision))
 THEN RAISE(ABORT,'A folder already has that name in this destination.') END;
END;


-- Parsed references are derived from the exact submitted revision, not inherited.
CREATE TABLE record_reference(
 source_record_revision_id INTEGER NOT NULL REFERENCES record_revision(record_revision_id) ON DELETE CASCADE,
 target_id INTEGER NOT NULL REFERENCES memory_object(memory_object_id) ON DELETE CASCADE,
 context TEXT NOT NULL,
 PRIMARY KEY(source_record_revision_id,target_id)
);
CREATE INDEX record_reference_target ON record_reference(target_id,source_record_revision_id);
-- Existing structured evidence remains authoritative; do not throw away notes or turn ranges.
-- An extracted reference to the same exact target supplements rather than duplicates it.

-- Read model: project -> record_catalog -> record_version -> current_record -> record_tree
-- Asset metadata and exact object identities -> reference_index and import_provenance_view.








-- Object resolution uses one compact projection and never includes record bodies or asset bytes.


-- Normalize the stored legacy and automatic links once. Preserve all original
-- evidence fields and exact revision pins, including unresolved external citations.


-- Foundational information does not depend on project paths.
CREATE VIEW record_base AS
 SELECT r.record_id,r.type,r.key,r.project_id,r.parent_record_id,r.position,r.created_utc,
        v.revision,v.record_revision_id,v.title,v.body,v.changed_utc,v.actor,v.reason,
        r.attributes AS identity_attributes,v.attributes,r.origin_table,r.origin_id,
        r.current_revision,
        coalesce(r.parent_record_id,r.project_id) AS parent_id,
        coalesce(json_extract(r.attributes,'$.Role'),json_extract(v.attributes,'$.speaker'),json_extract(r.attributes,'$.role'),json_extract(v.attributes,'$.role')) AS speaker
 FROM record r JOIN record_revision v ON v.record_id=r.record_id;

CREATE VIEW current_base AS SELECT * FROM record_base WHERE revision=current_revision;

CREATE VIEW project AS
 WITH RECURSIVE nodes AS MATERIALIZED (
   SELECT record_id AS project_id,project_id AS parent_project_id,title AS folder_name,
          coalesce(json_extract(identity_attributes,'$.hidden'),0) AS hidden,created_utc,
          record_revision_id,revision FROM current_base WHERE type='project'
 ), paths(project_id,parent_project_id,folder_name,name,hidden,created_utc,record_revision_id,revision) AS (
   SELECT project_id,parent_project_id,folder_name,folder_name,hidden,created_utc,record_revision_id,revision
   FROM nodes WHERE parent_project_id IS NULL
   UNION ALL
   SELECT n.project_id,n.parent_project_id,n.folder_name,p.name||' / '||n.folder_name,n.hidden,n.created_utc,n.record_revision_id,n.revision
   FROM nodes n JOIN paths p ON p.project_id=n.parent_project_id
 )
 SELECT * FROM paths;

-- Compatibility projection for existing internal identity consumers.
CREATE VIEW record_catalog AS
 SELECT r.*,p.name AS project FROM record r LEFT JOIN project p ON p.project_id=r.project_id;

CREATE VIEW record_version AS
 SELECT b.*,p.name AS project FROM record_base b LEFT JOIN project p ON p.project_id=b.project_id;

CREATE VIEW current_record AS SELECT * FROM record_version WHERE revision=current_revision;

-- Deliberate public provider: all fields here may be exposed to authorized
-- record readers. Do not put private attributes, keys, raw blobs or body here.
CREATE VIEW record_info AS
 SELECT record_id,record_revision_id,revision,type,title,project_id,project,parent_record_id,
        parent_id,position,created_utc,changed_utc,speaker,coalesce(length(body),0) AS body_chars,
        revision=current_revision AS is_current
 FROM record_version;

CREATE VIEW current_info AS SELECT * FROM record_info WHERE is_current;

CREATE VIEW record_tree AS
 SELECT v.record_id AS id,v.record_revision_id,v.parent_id,v.project_id,v.project,
        v.type,v.position,v.revision,v.title,v.speaker,v.created_utc,v.changed_utc,
        coalesce(nullif(v.title,''),CASE WHEN v.type='turn' THEN
          coalesce(v.speaker,'Message')||' '||coalesce(cast(v.position AS TEXT),'#'||v.record_id)
          END,nullif(v.key,''),v.type||' #'||v.record_id) AS display_title,
        CASE WHEN v.type='project' THEN coalesce(json_extract(v.identity_attributes,'$.hidden'),0) ELSE 0 END AS hidden,
        EXISTS(SELECT 1 FROM record c WHERE c.parent_record_id=v.record_id
             OR (c.parent_record_id IS NULL AND c.project_id=v.record_id)) AS has_children
 FROM current_record v;

-- Shared search/discovery context; no body or technical attributes in output.
CREATE VIEW record_search_info AS
 SELECT i.*,coalesce(i.title,CASE WHEN i.type='turn' THEN p.title END) AS context_title,
        coalesce(i.title,p.title) AS inherited_title,
        CASE WHEN i.type='turn' THEN coalesce(date(i.created_utc),date(i.changed_utc))
             ELSE coalesce(date(t.source_utc),date(i.created_utc),date(i.changed_utc)) END AS date,
        'record:'||coalesce(i.parent_record_id,i.record_id) AS source_group
 FROM current_info i LEFT JOIN current_base p ON p.record_id=i.parent_record_id
 LEFT JOIN context_tags t ON t.record_id=i.record_id;

CREATE VIEW project_descendants AS
 WITH RECURSIVE tree(ancestor_id,descendant_id) AS (
    SELECT project_id,project_id FROM project
    UNION ALL SELECT t.ancestor_id,p.project_id FROM tree t JOIN project p ON p.parent_project_id=t.descendant_id
 )
 SELECT * FROM tree;

CREATE VIEW asset_catalog AS
 SELECT a.record_asset_id,a.record_id,a.revision,v.record_revision_id,a.role,a.sha256,
        a.media_type,a.encoding,length(a.data) AS byte_count,a.attributes,a.origin_table,a.origin_id
 FROM record_asset a JOIN record_revision v ON v.record_id=a.record_id AND v.revision=a.revision;

CREATE VIEW asset_info AS
 SELECT record_asset_id,record_id,record_revision_id,revision,role,sha256,media_type,encoding,byte_count
 FROM asset_catalog;

-- Resolve only indexed identities; no project path calculation or blob loading
-- required for basic ID resolution. The common base supplies version semantics.
CREATE VIEW object_catalog AS
 SELECT o.memory_object_id AS id,o.kind,
        coalesce(c.record_id,v.record_id,a.record_id) AS record_id,
        coalesce(v.record_revision_id,c.record_revision_id,a.record_revision_id) AS record_revision_id,
        coalesce(v.revision,c.revision,a.revision) AS revision,
        CASE WHEN o.kind='asset' THEN 'asset' ELSE coalesce(c.type,v.type) END AS type,
        CASE WHEN o.kind='asset' THEN a.role ELSE coalesce(v.title,c.title) END AS title
 FROM memory_object o
 LEFT JOIN current_base c ON o.kind='record' AND c.record_id=o.memory_object_id
 LEFT JOIN record_base v ON o.kind='revision' AND v.record_revision_id=o.memory_object_id
 LEFT JOIN asset_catalog a ON o.kind='asset' AND a.record_asset_id=o.memory_object_id;

CREATE VIEW reference_link AS
 WITH legacy AS (
  SELECT s.record_revision_id AS source_record_revision_id,
         coalesce(t.record_revision_id,a.target_record_id) AS target_id,
         a.record_relation_id,a.position
  FROM record_relation a JOIN record_revision s ON s.record_id=a.source_record_id AND s.revision=a.source_revision
  LEFT JOIN record_revision t ON t.record_id=a.target_record_id AND t.revision=a.target_revision
 )
 SELECT l.source_record_revision_id,l.target_id,r.context,l.record_relation_id,l.position
 FROM legacy l LEFT JOIN record_reference r USING(source_record_revision_id,target_id)
 UNION ALL
 SELECT r.source_record_revision_id,r.target_id,r.context,NULL,NULL FROM record_reference r
 WHERE NOT EXISTS(
  SELECT 1 FROM legacy l WHERE l.source_record_revision_id=r.source_record_revision_id AND l.target_id=r.target_id
 );

CREATE VIEW reference_index AS
 SELECT x.*,s.record_id AS source_record_id,s.revision AS source_revision,
        s.title AS source_title,s.type AS source_type,(s.revision=s.current_revision) AS source_current,
        t.record_id AS target_record_id,t.kind AS target_kind,t.revision AS target_revision,
        t.title AS target_title,t.type AS target_type,
        a.relationship,a.reference,a.attributes,a.first_turn_record_id,a.last_turn_record_id
 FROM reference_link x
 JOIN record_base s ON s.record_revision_id=x.source_record_revision_id
 LEFT JOIN object_catalog t ON t.id=x.target_id
 LEFT JOIN record_relation a USING(record_relation_id);

CREATE VIEW import_provenance_view AS
 SELECT a.*,s.record_revision_id AS source_record_revision_id,s.title AS source_title,
        (s.revision=s.current_revision) AS source_current,
        coalesce(t.record_revision_id,a.target_record_id) AS target_id,
        o.title AS target_title,o.type AS target_type
 FROM import_provenance a
 JOIN record_base s ON s.record_id=a.source_record_id AND s.revision=a.source_revision
 LEFT JOIN record_revision t ON t.record_id=a.target_record_id AND t.revision=a.target_revision
 LEFT JOIN object_catalog o ON o.id=coalesce(t.record_revision_id,a.target_record_id);

-- Permanent compatibility providers consumed by PromptLog's existing queries.
CREATE VIEW archive_Conversations AS
 SELECT record_id AS Id,key AS ExternalId,title AS Title,'PromptLog' AS Source,
        project AS Project,created_utc AS ImportedAt
 FROM current_record WHERE type='conversation' AND json_extract(identity_attributes,'$.Source')='PromptLog';

CREATE VIEW archive_Messages AS
 SELECT r.record_id AS Id,r.parent_record_id AS ConversationId,r.key AS ExternalId,r.position AS SequenceNumber,
        json_extract(r.identity_attributes,'$.Role') AS Role,r.body AS Content,r.created_utc AS CreatedAt
 FROM current_record r JOIN archive_Conversations c ON c.Id=r.parent_record_id WHERE r.type='turn';

-- Derived, disposable context index; original source records remain authoritative.
CREATE TABLE IF NOT EXISTS context_tags(
 record_id INTEGER PRIMARY KEY REFERENCES record(record_id) ON DELETE CASCADE,
 context_tag TEXT NOT NULL DEFAULT '',
 source_utc TEXT,
 source_date_basis TEXT,
 source_generation INTEGER NOT NULL DEFAULT 1,
 tag_generation INTEGER NOT NULL DEFAULT 0,
 updated_utc TEXT,
 algorithm_version TEXT NOT NULL DEFAULT '',
 CHECK(source_generation>=1 AND tag_generation>=0 AND tag_generation<=source_generation)
);

CREATE INDEX IF NOT EXISTS context_tags_source_time ON context_tags(source_utc DESC,record_id DESC);

CREATE TRIGGER IF NOT EXISTS context_tags_record_insert AFTER INSERT ON record BEGIN
 INSERT INTO context_tags(record_id) SELECT record_id FROM record WHERE record_id=NEW.record_id AND type IN ('conversation','document') ON CONFLICT(record_id) DO UPDATE SET source_generation=source_generation+1;
 INSERT INTO context_tags(record_id) SELECT record_id FROM record WHERE record_id=CASE WHEN NEW.type='turn' THEN NEW.parent_record_id END AND type IN ('conversation','document') ON CONFLICT(record_id) DO UPDATE SET source_generation=source_generation+1;
END;

CREATE TRIGGER IF NOT EXISTS context_tags_record_update AFTER UPDATE OF type,parent_record_id,position,created_utc,current_revision,attributes ON record BEGIN
 DELETE FROM context_tags WHERE record_id=NEW.record_id AND NEW.type NOT IN ('conversation','document');
 INSERT INTO context_tags(record_id) SELECT record_id FROM record WHERE record_id=NEW.record_id AND type IN ('conversation','document') ON CONFLICT(record_id) DO UPDATE SET source_generation=source_generation+1;
 INSERT INTO context_tags(record_id) SELECT record_id FROM record WHERE record_id=CASE WHEN OLD.type='turn' THEN OLD.parent_record_id END AND type IN ('conversation','document') ON CONFLICT(record_id) DO UPDATE SET source_generation=source_generation+1;
 INSERT INTO context_tags(record_id) SELECT record_id FROM record WHERE record_id=CASE WHEN NEW.type='turn' AND (OLD.type<>'turn' OR NEW.parent_record_id IS NOT OLD.parent_record_id) THEN NEW.parent_record_id END AND type IN ('conversation','document') ON CONFLICT(record_id) DO UPDATE SET source_generation=source_generation+1;
END;

CREATE TRIGGER IF NOT EXISTS context_tags_record_delete AFTER DELETE ON record BEGIN
 DELETE FROM context_tags WHERE record_id=OLD.record_id;
 INSERT INTO context_tags(record_id) SELECT record_id FROM record WHERE record_id=CASE WHEN OLD.type='turn' THEN OLD.parent_record_id END AND type IN ('conversation','document') ON CONFLICT(record_id) DO UPDATE SET source_generation=source_generation+1;
END;

CREATE TRIGGER IF NOT EXISTS context_tags_revision_insert AFTER INSERT ON record_revision BEGIN
 INSERT INTO context_tags(record_id) SELECT record_id FROM record WHERE record_id=(SELECT record_id FROM record WHERE record_id=NEW.record_id AND current_revision=NEW.revision) AND type IN ('conversation','document') ON CONFLICT(record_id) DO UPDATE SET source_generation=source_generation+1;
 INSERT INTO context_tags(record_id) SELECT record_id FROM record WHERE record_id=(SELECT parent_record_id FROM record WHERE record_id=NEW.record_id AND type='turn' AND current_revision=NEW.revision) AND type IN ('conversation','document') ON CONFLICT(record_id) DO UPDATE SET source_generation=source_generation+1;
END;

CREATE TRIGGER IF NOT EXISTS context_tags_revision_update AFTER UPDATE OF title,body,changed_utc,attributes ON record_revision BEGIN
 INSERT INTO context_tags(record_id) SELECT record_id FROM record WHERE record_id=(SELECT record_id FROM record WHERE record_id=NEW.record_id AND current_revision=NEW.revision) AND type IN ('conversation','document') ON CONFLICT(record_id) DO UPDATE SET source_generation=source_generation+1;
 INSERT INTO context_tags(record_id) SELECT record_id FROM record WHERE record_id=(SELECT parent_record_id FROM record WHERE record_id=NEW.record_id AND type='turn' AND current_revision=NEW.revision) AND type IN ('conversation','document') ON CONFLICT(record_id) DO UPDATE SET source_generation=source_generation+1;
END;

CREATE TRIGGER IF NOT EXISTS context_tags_revision_delete AFTER DELETE ON record_revision BEGIN
 INSERT INTO context_tags(record_id) SELECT record_id FROM record WHERE record_id=(SELECT record_id FROM record WHERE record_id=OLD.record_id AND current_revision=OLD.revision) AND type IN ('conversation','document') ON CONFLICT(record_id) DO UPDATE SET source_generation=source_generation+1;
 INSERT INTO context_tags(record_id) SELECT record_id FROM record WHERE record_id=(SELECT parent_record_id FROM record WHERE record_id=OLD.record_id AND type='turn' AND current_revision=OLD.revision) AND type IN ('conversation','document') ON CONFLICT(record_id) DO UPDATE SET source_generation=source_generation+1;
END;


CREATE TABLE IF NOT EXISTS context_export_conversation_dates(
 record_id INTEGER PRIMARY KEY REFERENCES record(record_id) ON DELETE CASCADE,
 conversation_id TEXT NOT NULL,
 created_utc TEXT,
 updated_utc TEXT,
 source_file TEXT NOT NULL,
 source_sha256 TEXT NOT NULL
);

DROP VIEW IF EXISTS context_tags_view;


CREATE VIEW IF NOT EXISTS context_tag_word_occurrence AS
 WITH RECURSIVE words(record_id,type,project,source_utc,word,rest) AS (
   SELECT record_id,type,project,source_utc,'',trim(replace(lower(context_tag),';',' '))||' '
   FROM context_tags_view WHERE status='ready'
   UNION ALL
   SELECT record_id,type,project,source_utc,substr(rest,1,instr(rest,' ')-1),ltrim(substr(rest,instr(rest,' ')+1))
   FROM words WHERE rest<>''
 )
 SELECT record_id,type,project,source_utc,word FROM words WHERE word<>'';

CREATE VIEW IF NOT EXISTS context_tag_word_frequency AS
 SELECT word,count(*) AS frequency,count(DISTINCT record_id) AS record_count
 FROM context_tag_word_occurrence GROUP BY word;

INSERT OR IGNORE INTO context_tags(record_id) SELECT record_id FROM record WHERE type IN ('conversation','document');

