WITH RECURSIVE ordered AS MATERIALIZED (
    SELECT r.parent_record_id AS conversation_id,r.record_id AS turn_record_id,
           r.revision AS turn_revision,r.record_revision_id AS turn_revision_id,
           r.position,row_number() OVER(
             PARTITION BY r.parent_record_id ORDER BY r.position,r.record_id
           ) AS turn_no,
           length(coalesce(r.body,'')) AS body_chars,
           coalesce(date(r.created_utc),date(r.changed_utc)) AS source_date
    FROM current_base r WHERE r.type='turn' {selection}
), partitioned AS (
    SELECT *,{first_window} AS window_no,1 AS ordinal,body_chars AS window_chars
    FROM ordered WHERE turn_no=1
    UNION ALL
    SELECT t.*,
           w.window_no+(w.window_chars+length(p.separator)+t.body_chars>c.target_chars),
           CASE WHEN w.window_chars+length(p.separator)+t.body_chars>c.target_chars THEN 1 ELSE w.ordinal+1 END,
           CASE WHEN w.window_chars+length(p.separator)+t.body_chars>c.target_chars THEN t.body_chars
                ELSE w.window_chars+length(p.separator)+t.body_chars END
    FROM partitioned w JOIN ordered t
      ON t.conversation_id=w.conversation_id AND t.turn_no=w.turn_no+1
    CROSS JOIN search_window_config c CROSS JOIN search_window_text_policy p
)
SELECT conversation_id,window_no,ordinal,turn_record_id,turn_revision,
       turn_revision_id,position,turn_no,body_chars,window_chars,source_date
FROM partitioned
WHERE EXISTS(SELECT 1 FROM search_window_config)
