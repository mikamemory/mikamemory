WITH exact AS MATERIALIZED (
 SELECT rowid AS entry_id FROM search_unit_fts WHERE search_unit_fts MATCH :query
 ), stem AS MATERIALIZED (
 SELECT rowid AS entry_id,rank FROM search_unit_stem_fts WHERE search_unit_stem_fts MATCH :query
 ) SELECT s.entry_id,s.rank,(e.entry_id IS NOT NULL) AS exact_match
 FROM stem s LEFT JOIN exact e USING(entry_id)
