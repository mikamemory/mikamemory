-- Read-only computation for selected pending records. Replace the ID placeholder with comma-separated positive integer IDs.
-- 4096-character blocks bound tokenizer memory; partial edge words are discarded.
WITH RECURSIVE
selected AS MATERIALIZED (
 SELECT r.record_id,r.type,r.title,r.body,r.created_utc,r.changed_utc,r.identity_attributes,t.source_generation
 FROM current_record r JOIN context_tags t ON t.record_id=r.record_id
 WHERE r.record_id IN (/*RECORD_IDS*/) AND (t.source_generation<>t.tag_generation OR t.algorithm_version<>?)
),
units AS MATERIALIZED (
 SELECT s.record_id cid,s.record_id rid,'' role,coalesce(s.body,'') body,length(coalesce(s.body,'')) n,0 is_turn
 FROM selected s WHERE s.type<>'conversation'
 UNION ALL
 SELECT s.record_id,t.record_id,lower(coalesce(json_extract(t.identity_attributes,'$.Role'),'')),coalesce(t.body,''),length(coalesce(t.body,'')),1
 FROM selected s JOIN current_record t ON t.parent_record_id=s.record_id AND t.type='turn' WHERE s.type='conversation'
),
/*SHARED_TAG_ALGORITHM*/
turn_dates AS (
 SELECT s.record_id cid,max(julianday(coalesce(t.created_utc,t.changed_utc))) jd
 FROM selected s JOIN current_record t ON t.parent_record_id=s.record_id AND t.type='turn' WHERE s.type='conversation' GROUP BY s.record_id
),
dated AS (
 SELECT s.*,td.jd turn_jd,
 CASE
 WHEN s.type='conversation' AND td.jd IS NOT NULL THEN td.jd
 WHEN s.type='document' AND julianday(json_extract(s.identity_attributes,'$.EndUTC')) IS NOT NULL THEN julianday(json_extract(s.identity_attributes,'$.EndUTC'))
 WHEN s.type='document' AND julianday(json_extract(s.identity_attributes,'$.StartUTC')) IS NOT NULL THEN julianday(json_extract(s.identity_attributes,'$.StartUTC'))
 WHEN s.type='conversation' AND julianday(s.created_utc) IS NOT NULL THEN julianday(s.created_utc)
 WHEN julianday(s.changed_utc) IS NOT NULL THEN julianday(s.changed_utc)
 WHEN julianday(s.created_utc) IS NOT NULL THEN julianday(s.created_utc)
 ELSE julianday(json_extract(s.identity_attributes,'$.ImportedAt')) END source_jd,
 CASE
 WHEN s.type='conversation' AND td.jd IS NOT NULL THEN 'latest_turn'
 WHEN s.type='document' AND julianday(json_extract(s.identity_attributes,'$.EndUTC')) IS NOT NULL THEN 'episode_end'
 WHEN s.type='document' AND julianday(json_extract(s.identity_attributes,'$.StartUTC')) IS NOT NULL THEN 'episode_start'
 WHEN s.type='conversation' AND julianday(s.created_utc) IS NOT NULL THEN 'conversation_created'
 WHEN julianday(s.changed_utc) IS NOT NULL THEN 'record_changed'
 WHEN julianday(s.created_utc) IS NOT NULL THEN 'record_created'
 WHEN julianday(json_extract(s.identity_attributes,'$.ImportedAt')) IS NOT NULL THEN 'imported'
 ELSE 'unknown' END date_basis
 FROM selected s LEFT JOIN turn_dates td ON td.cid=s.record_id
)
SELECT d.record_id,d.source_generation,coalesce(f.tag,''),strftime('%Y-%m-%dT%H:%M:%fZ',d.source_jd),d.date_basis
FROM dated d LEFT JOIN final_tags f ON f.cid=d.record_id ORDER BY d.record_id;
