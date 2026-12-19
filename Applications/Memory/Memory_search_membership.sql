-- One row per indexed turn in a conversation window. The mapping is shared
-- by incremental window maintenance and reads of original evidence.
CREATE VIEW IF NOT EXISTS search_window_membership AS
SELECT w.window_id, w.unit_id, w.conversation_id, w.window_no,
       t.ordinal, t.turn_record_id, t.turn_revision, t.position
FROM search_window AS w
JOIN search_window_turn AS t ON t.window_id=w.window_id;

-- Resolve the original immutable revision without exposing derived IDs as
-- Memory record IDs. Preserve the existing evidence view's column contract.
DROP VIEW IF EXISTS search_window_evidence;
CREATE VIEW search_window_evidence AS
SELECT m.window_id,m.unit_id,m.conversation_id,m.window_no,m.ordinal,
       m.turn_record_id AS record_id,v.record_revision_id,m.turn_revision AS revision,
       m.position,v.speaker,v.created_utc,v.changed_utc,v.identity_attributes,v.body
FROM search_window_membership AS m
JOIN record_base AS v ON v.record_id=m.turn_record_id AND v.revision=m.turn_revision;
