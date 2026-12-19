WITH hits AS MATERIALIZED ({hits}),
 representations AS MATERIALIZED (
   SELECT h.entry_id,h.rank,h.exact_match,u.unit_id,u.kind,u.record_id,u.revision,
          CASE WHEN h.entry_id<0 THEN a.title ELSE u.title END AS title
   FROM hits h LEFT JOIN search_title_variant a ON a.variant_id=-h.entry_id
   JOIN search_unit u ON u.unit_id=coalesce(a.unit_id,h.entry_id)
 ),
 eligible AS (
   SELECT m.entry_id,m.rank,m.exact_match,m.unit_id,w.window_id,w.conversation_id AS record_id,
          w.last_date AS date,r.project_id
   FROM representations m JOIN search_window w USING(unit_id)
   JOIN record r ON r.record_id=w.conversation_id
   JOIN record_revision v ON v.record_id=w.conversation_id AND v.revision=w.conversation_revision
   WHERE (:query IS NULL OR coalesce(v.title,'')=m.title)
   UNION ALL
   SELECT m.entry_id,m.rank,m.exact_match,m.unit_id,NULL,m.record_id,
          coalesce(date(t.source_utc),date(v.created_utc),date(v.changed_utc)),v.project_id
   FROM representations m JOIN record_base v ON v.record_id=m.record_id AND v.revision=m.revision
   LEFT JOIN context_tags t ON t.record_id=m.record_id WHERE m.kind='record'
 ),
 selected AS (
   SELECT *,row_number() OVER(PARTITION BY unit_id ORDER BY rank,exact_match DESC,date DESC,record_id,window_id,entry_id) AS copy_rank
   FROM eligible
   WHERE (:date_from IS NULL OR date>=:date_from) AND (:date_to IS NULL OR date<=:date_to)
     AND (:project_id IS NULL OR project_id IN (SELECT descendant_id FROM project_descendants WHERE ancestor_id=:project_id))
 )
 SELECT entry_id,rank,exact_match,unit_id,window_id,record_id,date FROM selected WHERE copy_rank=1
 ORDER BY rank,exact_match DESC,date DESC,unit_id DESC LIMIT :limit OFFSET :offset
