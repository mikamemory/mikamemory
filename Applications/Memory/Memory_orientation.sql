-- One catalogue of startup documents. Editable bodies reuse the existing
-- Memory record/revision storage. The view is the unified current document.
CREATE TABLE IF NOT EXISTS orientation(
 key TEXT PRIMARY KEY NOT NULL CHECK(length(trim(key))>0),
 title TEXT NOT NULL,
 description TEXT NOT NULL,
 maintained_by TEXT NOT NULL CHECK(maintained_by IN ('shared','user','llm','system')),
 position INTEGER NOT NULL,
 project TEXT NOT NULL,
 record_key TEXT NOT NULL UNIQUE,
 original_body TEXT,
 generated_body TEXT,
 legacy_fallback INTEGER NOT NULL DEFAULT 0 CHECK(legacy_fallback IN (0,1))
);
CREATE VIEW IF NOT EXISTS orientation_current AS
WITH candidates AS (
 SELECT o.key,r.record_id,r.revision,
   CASE WHEN r.project=o.project THEN 0 ELSE 1 END AS preference
 FROM orientation o JOIN current_record r ON r.type='document' AND r.key=o.record_key
 WHERE r.project=o.project OR o.legacy_fallback=1
), ranked AS (
 SELECT *,min(preference) OVER(PARTITION BY key) AS best FROM candidates
), matched AS (
 SELECT key,count(*) AS matches,min(record_id) AS record_id
 FROM ranked WHERE preference=best GROUP BY key
)
SELECT o.*,CASE WHEN coalesce(m.matches,0)>1 THEN 'ambiguous'
 WHEN r.record_id IS NOT NULL OR o.generated_body IS NOT NULL OR o.original_body IS NOT NULL THEN 'ok'
 ELSE 'missing' END AS status,
 r.record_id,r.revision,rr.record_revision_id,
 CASE WHEN coalesce(m.matches,0)>1 THEN NULL
 WHEN r.record_id IS NOT NULL THEN coalesce(r.body,'') ELSE coalesce(o.generated_body,o.original_body) END AS body
FROM orientation o LEFT JOIN matched m ON m.key=o.key
LEFT JOIN current_record r ON m.matches=1 AND r.record_id=m.record_id
LEFT JOIN record_revision rr ON rr.record_id=r.record_id AND rr.revision=r.revision;
