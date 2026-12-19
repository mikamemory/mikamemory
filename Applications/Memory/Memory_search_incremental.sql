-- Incremental maintenance installed after the first complete structural build.
CREATE TABLE IF NOT EXISTS search_dirty(
 source_id INTEGER NOT NULL,
 kind TEXT NOT NULL,
 full_refresh INTEGER NOT NULL,
 PRIMARY KEY(source_id,kind)
);
CREATE TABLE IF NOT EXISTS search_dirty_unit(unit_id INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS search_dirty_turn(turn_record_id INTEGER PRIMARY KEY);

-- External-content FTS follows the canonical search unit in the same transaction.
-- BEGIN SEARCH INDEX TRIGGERS
CREATE TRIGGER IF NOT EXISTS search_unit_insert AFTER INSERT ON search_unit BEGIN
 INSERT INTO search_unit_fts(rowid,title,body) VALUES(NEW.unit_id,NEW.title,NEW.body);
END;
CREATE TRIGGER IF NOT EXISTS search_unit_delete AFTER DELETE ON search_unit BEGIN
 INSERT INTO search_unit_fts(search_unit_fts,rowid,title,body) VALUES('delete',OLD.unit_id,OLD.title,OLD.body);
END;
CREATE TRIGGER IF NOT EXISTS search_unit_update AFTER UPDATE OF title,body ON search_unit
 WHEN OLD.title IS NOT NEW.title OR OLD.body IS NOT NEW.body BEGIN
 INSERT INTO search_unit_fts(search_unit_fts,rowid,title,body) VALUES('delete',OLD.unit_id,OLD.title,OLD.body);
 INSERT INTO search_unit_fts(rowid,title,body) VALUES(NEW.unit_id,NEW.title,NEW.body);
END;

CREATE TRIGGER IF NOT EXISTS search_variant_insert AFTER INSERT ON search_title_variant BEGIN
 INSERT INTO search_unit_fts(rowid,title,body)
 SELECT -NEW.variant_id,NEW.title,body FROM search_unit WHERE unit_id=NEW.unit_id;
END;
CREATE TRIGGER IF NOT EXISTS search_variant_delete BEFORE DELETE ON search_title_variant BEGIN
 INSERT INTO search_unit_fts(search_unit_fts,rowid,title,body)
 SELECT 'delete',-OLD.variant_id,OLD.title,body FROM search_unit WHERE unit_id=OLD.unit_id;
END;
-- END SEARCH INDEX TRIGGERS
CREATE TRIGGER IF NOT EXISTS search_unit_retire_variants BEFORE DELETE ON search_unit BEGIN
 DELETE FROM search_title_variant WHERE unit_id=OLD.unit_id;
END;

-- Retiring or changing an occurrence requires recomputing only that unit's
-- title aliases and retiring it if no occurrence remains.
CREATE TRIGGER IF NOT EXISTS search_window_delete AFTER DELETE ON search_window BEGIN
 INSERT OR IGNORE INTO search_dirty_unit VALUES(OLD.unit_id);
END;
CREATE TRIGGER IF NOT EXISTS search_window_insert AFTER INSERT ON search_window BEGIN
 INSERT OR IGNORE INTO search_dirty_unit VALUES(NEW.unit_id);
END;
CREATE TRIGGER IF NOT EXISTS search_window_update AFTER UPDATE OF unit_id,conversation_revision ON search_window BEGIN
 INSERT OR IGNORE INTO search_dirty_unit VALUES(OLD.unit_id);
 INSERT OR IGNORE INTO search_dirty_unit VALUES(NEW.unit_id);
END;

CREATE TRIGGER IF NOT EXISTS search_source_insert AFTER INSERT ON record BEGIN
 INSERT INTO search_dirty
 SELECT CASE WHEN NEW.type='turn' THEN NEW.parent_record_id ELSE NEW.record_id END,
        CASE WHEN NEW.type IN ('turn','conversation') THEN 'conversation' ELSE 'record' END,
        CASE WHEN NEW.type='turn' THEN 0 ELSE 1 END
 WHERE NEW.type<>'project' AND (NEW.type<>'turn' OR NEW.parent_record_id IS NOT NULL)
 ON CONFLICT(source_id,kind) DO UPDATE SET full_refresh=max(full_refresh,excluded.full_refresh);
END;
CREATE TRIGGER IF NOT EXISTS search_source_update AFTER UPDATE OF type,parent_record_id,position,created_utc,current_revision,attributes ON record BEGIN
 INSERT OR IGNORE INTO search_dirty_turn SELECT NEW.record_id WHERE NEW.type='turn' OR OLD.type='turn';
 INSERT INTO search_dirty
 SELECT CASE WHEN OLD.type='turn' THEN OLD.parent_record_id ELSE OLD.record_id END,
        CASE WHEN OLD.type IN ('turn','conversation') THEN 'conversation' ELSE 'record' END,1
 WHERE OLD.type<>'project' AND (OLD.type<>'turn' OR OLD.parent_record_id IS NOT NULL)
 ON CONFLICT(source_id,kind) DO UPDATE SET full_refresh=1;
 INSERT INTO search_dirty
 SELECT CASE WHEN NEW.type='turn' THEN NEW.parent_record_id ELSE NEW.record_id END,
        CASE WHEN NEW.type IN ('turn','conversation') THEN 'conversation' ELSE 'record' END,1
 WHERE NEW.type<>'project' AND (NEW.type<>'turn' OR NEW.parent_record_id IS NOT NULL)
 ON CONFLICT(source_id,kind) DO UPDATE SET full_refresh=1;
END;
CREATE TRIGGER IF NOT EXISTS search_source_delete AFTER DELETE ON record BEGIN
 INSERT INTO search_dirty
 SELECT CASE WHEN OLD.type='turn' THEN OLD.parent_record_id ELSE OLD.record_id END,
        CASE WHEN OLD.type IN ('turn','conversation') THEN 'conversation' ELSE 'record' END,1
 WHERE OLD.type<>'project' AND (OLD.type<>'turn' OR OLD.parent_record_id IS NOT NULL)
 ON CONFLICT(source_id,kind) DO UPDATE SET full_refresh=1;
END;
-- The normal insert path inserts record then its current revision. Preserve
-- append-only status for a genuinely new turn, but detect edits of current text.
CREATE TRIGGER IF NOT EXISTS search_revision_insert AFTER INSERT ON record_revision BEGIN
 INSERT INTO search_dirty
 SELECT CASE WHEN r.type='turn' THEN r.parent_record_id ELSE r.record_id END,
        CASE WHEN r.type IN ('turn','conversation') THEN 'conversation' ELSE 'record' END,
        CASE WHEN r.type='turn' AND NOT EXISTS(SELECT 1 FROM search_window_turn WHERE turn_record_id=r.record_id) THEN 0 ELSE 1 END
 FROM record r WHERE r.record_id=NEW.record_id AND r.current_revision=NEW.revision AND r.type<>'project'
 AND (r.type<>'turn' OR r.parent_record_id IS NOT NULL)
 ON CONFLICT(source_id,kind) DO UPDATE SET full_refresh=max(full_refresh,excluded.full_refresh);
END;
CREATE TRIGGER IF NOT EXISTS search_revision_update AFTER UPDATE OF title,body,changed_utc,attributes ON record_revision BEGIN
 INSERT OR IGNORE INTO search_dirty_turn SELECT record_id FROM record WHERE record_id=NEW.record_id AND type='turn' AND current_revision=NEW.revision;
 INSERT INTO search_dirty
 SELECT CASE WHEN r.type='turn' THEN r.parent_record_id ELSE r.record_id END,
        CASE WHEN r.type IN ('turn','conversation') THEN 'conversation' ELSE 'record' END,1
 FROM record r WHERE r.record_id=NEW.record_id AND r.current_revision=NEW.revision AND r.type<>'project'
 AND (r.type<>'turn' OR r.parent_record_id IS NOT NULL)
 ON CONFLICT(source_id,kind) DO UPDATE SET full_refresh=1;
END;
-- Retire only derived references before the original revision is deleted.
-- No source record is deleted by index maintenance.
CREATE TRIGGER IF NOT EXISTS search_revision_delete BEFORE DELETE ON record_revision BEGIN
 INSERT INTO search_dirty
 SELECT CASE WHEN r.type='turn' THEN r.parent_record_id ELSE r.record_id END,
        CASE WHEN r.type IN ('turn','conversation') THEN 'conversation' ELSE 'record' END,1
 FROM record r WHERE r.record_id=OLD.record_id AND r.current_revision=OLD.revision AND r.type<>'project'
 AND (r.type<>'turn' OR r.parent_record_id IS NOT NULL)
 ON CONFLICT(source_id,kind) DO UPDATE SET full_refresh=1;
 DELETE FROM search_window WHERE conversation_id=OLD.record_id AND conversation_revision=OLD.revision
 OR window_id IN (SELECT window_id FROM search_window_turn WHERE turn_record_id=OLD.record_id AND turn_revision=OLD.revision);
 DELETE FROM search_unit WHERE kind='record' AND record_id=OLD.record_id AND revision=OLD.revision;
END;
