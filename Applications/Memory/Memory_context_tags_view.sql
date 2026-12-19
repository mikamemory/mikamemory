CREATE VIEW context_tags_view AS
 WITH turn_dates AS MATERIALIZED (
   SELECT t.parent_record_id,
     count(*) AS turn_count,
     count(coalesce(julianday(t.created_utc),julianday(t.changed_utc))) AS dated_turn_count,
     min(coalesce(julianday(t.created_utc),julianday(t.changed_utc))) AS first_jd,
     max(coalesce(julianday(t.created_utc),julianday(t.changed_utc))) AS last_jd,
     sum(CASE WHEN json_extract(t.identity_attributes,'$.date_recovery.method')='linked_capture' THEN 1 ELSE 0 END) AS linked_count,
     sum(CASE WHEN json_extract(t.identity_attributes,'$.date_recovery.method')='matched_capture' THEN 1 ELSE 0 END) AS matched_count,
     sum(CASE WHEN json_extract(t.identity_attributes,'$.date_recovery.source')='chatgpt_export' THEN 1 ELSE 0 END) AS export_count,
     max(CASE WHEN json_extract(t.identity_attributes,'$.date_recovery.source')='chatgpt_export' THEN julianday(t.created_utc) END) AS last_export_jd
   FROM current_record t
   WHERE t.type='turn' GROUP BY t.parent_record_id
 )
 SELECT t.record_id,r.type,r.title,r.project,r.revision,
 CASE WHEN r.type='conversation' AND td.last_jd IS NOT NULL
      THEN strftime('%Y-%m-%dT%H:%M:%fZ',td.last_jd)
      WHEN r.type='conversation' AND julianday(e.updated_utc) IS NOT NULL THEN strftime('%Y-%m-%dT%H:%M:%fZ',e.updated_utc)
      ELSE t.source_utc END AS source_utc,
 CASE WHEN r.type='conversation' AND td.last_jd IS NOT NULL THEN
        CASE WHEN td.last_export_jd=td.last_jd THEN 'latest_export_turn'
             WHEN td.linked_count>0 THEN 'latest_linked_capture'
             WHEN td.matched_count>0 THEN 'latest_matched_capture'
             ELSE 'latest_turn' END
      WHEN r.type='conversation' AND julianday(e.updated_utc) IS NOT NULL THEN 'export_thread_updated'
      ELSE t.source_date_basis END AS source_date_basis,
 t.context_tag,t.updated_utc,t.algorithm_version,
 CASE WHEN t.source_generation<>t.tag_generation OR t.algorithm_version<>'{algorithm_version}' THEN 'pending'
      WHEN t.context_tag='' THEN 'empty' ELSE 'ready' END AS status,
 CASE WHEN r.type='conversation' THEN coalesce(
       strftime('%Y-%m-%dT%H:%M:%fZ',e.created_utc),
       strftime('%Y-%m-%dT%H:%M:%fZ',r.created_utc),
       strftime('%Y-%m-%dT%H:%M:%fZ',td.first_jd))
      ELSE strftime('%Y-%m-%dT%H:%M:%fZ',r.created_utc) END AS created_utc,
 CASE WHEN r.type='conversation' THEN
        CASE WHEN julianday(e.created_utc) IS NOT NULL THEN 'export_conversation_created'
             WHEN julianday(r.created_utc) IS NOT NULL THEN 'conversation_created'
             WHEN td.first_jd IS NOT NULL THEN
               CASE WHEN td.linked_count>0 THEN 'first_linked_capture'
                    WHEN td.matched_count>0 THEN 'first_matched_capture'
                    ELSE 'first_dated_turn' END
             ELSE 'unknown' END
      WHEN julianday(r.created_utc) IS NOT NULL THEN 'record_created' ELSE 'unknown' END AS creation_date_basis,
 CASE WHEN r.type='conversation' THEN strftime('%Y-%m-%dT%H:%M:%fZ',coalesce(
       julianday(json_extract(r.identity_attributes,'$.ImportedAt')),julianday(r.created_utc)))
      ELSE strftime('%Y-%m-%dT%H:%M:%fZ',r.created_utc) END AS record_created_utc,
 td.turn_count,td.dated_turn_count,coalesce(td.linked_count,0)+coalesce(td.matched_count,0)+coalesce(td.export_count,0) AS recovered_turn_count
 FROM context_tags t JOIN current_record r ON r.record_id=t.record_id
 LEFT JOIN turn_dates td ON td.parent_record_id=r.record_id AND r.type='conversation'
 LEFT JOIN context_export_conversation_dates e ON e.record_id=r.record_id AND r.type='conversation'
 WHERE r.type IN ('conversation','document')
