offsets(cid,rid,off) AS (
 SELECT cid,rid,1 FROM units WHERE n>0
 UNION ALL SELECT o.cid,o.rid,o.off+4096 FROM offsets o JOIN units u ON u.cid=o.cid AND u.rid=o.rid WHERE o.off+4096<=u.n
),
blocks AS (
 SELECT o.cid,o.rid,u.role,o.off,u.n,u.is_turn,
 CASE WHEN u.is_turn=1 THEN cast(o.rid AS TEXT) ELSE o.rid||':'||o.off END unit_key,
 substr(u.body,o.off,4096) raw_text
 FROM offsets o JOIN units u ON u.cid=o.cid AND u.rid=o.rid
),
-- Split the existing punctuation substitutions so older SQLite parsers do not overflow.
normalized_punctuation_1 AS MATERIALIZED (
 SELECT cid,rid,role,off,n,unit_key,replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(lower(raw_text),'
',' '),'
',' '),'	',' '),'"',' '),'“',' '),'”',' '),'‘',' '),'’',' '),'''',' '),'`',' '),'[',' '),']',' '),'(',' '),')',' '),'{',' ') AS txt FROM blocks
),
normalized_punctuation_2 AS MATERIALIZED (
 SELECT cid,rid,role,off,n,unit_key,replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(txt,'}',' '),'<',' '),'>',' '),',',' '),'.',' '),':',' '),';',' '),'!',' '),'?',' '),'=',' '),'*',' '),'#',' '),'|',' '),'\',' '),'/',' ') AS txt FROM normalized_punctuation_1
),
normalized AS MATERIALIZED (
 SELECT cid,rid,role,off,n,unit_key,replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(txt,'@',' '),'…',' '),'—',' '),'–',' '),'•',' '),'→',' '),'✓',' '),'✅',' '),'❌',' '),'&',' '),'%',' '),'$',' '),'',' '),'',' '),'',' ') AS txt FROM normalized_punctuation_2
),
trim_start AS (
 SELECT cid,rid,role,off,n,unit_key,
 CASE WHEN off>1 AND substr(txt,1,1)<>' ' THEN CASE WHEN instr(txt,' ')>0 THEN substr(txt,instr(txt,' ')+1) ELSE '' END ELSE txt END txt
 FROM normalized
),
tok(cid,rid,role,off,n,unit_key,pos,term,rest) AS (
 SELECT cid,rid,role,off,n,unit_key,0,'',ltrim(txt)||' ' FROM trim_start
 UNION ALL
 SELECT cid,rid,role,off,n,unit_key,pos+1,
 substr(rest,1,instr(rest,' ')-1),ltrim(substr(rest,instr(rest,' ')+1))
 FROM tok WHERE rest<>''
),
valid AS MATERIALIZED (
 SELECT cid,rid,role,off,unit_key,pos,term FROM tok
 WHERE length(term) BETWEEN 3 AND 36 AND term GLOB '*[a-z]*'
 AND term NOT GLOB '[0-9]*' AND term NOT GLOB '*turn[0-9]*' AND term NOT GLOB '*search[0-9]*'
 AND term NOT GLOB '*utm_*' AND term NOT GLOB '*filecite*'
 AND NOT (length(term)>=12 AND term NOT GLOB '*[^0-9a-f]*')
 AND term NOT IN (/*TAG_STOP_WORDS*/)
 AND NOT (rest='' AND off+4096<=n)
),
cand AS (
 SELECT cid,unit_key,role,term,term w1,'' w2,1 width FROM valid
 UNION ALL
 SELECT a.cid,a.unit_key,a.role,a.term||' '||b.term,a.term,b.term,2
 FROM valid a JOIN valid b ON a.cid=b.cid AND a.rid=b.rid AND a.off=b.off AND b.pos=a.pos+1
 WHERE a.term<>b.term
),
agg AS (
 SELECT cid,term,w1,w2,width,count(*) n,count(DISTINCT unit_key) nt,
 count(DISTINCT CASE WHEN role='user' THEN unit_key END) nu
 FROM cand GROUP BY cid,term,w1,w2,width
),
ranked0 AS (
 SELECT *,row_number() OVER(PARTITION BY cid,width ORDER BY (nt+/*TAG_USER_WEIGHT*/*nu+min(n,nt*3)*0.12) DESC,term) rank
 FROM agg
),
ranked AS MATERIALIZED (
 SELECT cid,term,w1,w2,width,row_number() OVER(PARTITION BY cid ORDER BY rank*2+CASE WHEN width=2 THEN 0 ELSE 1 END,term) seq
 FROM ranked0 WHERE (width=1 AND rank<=100) OR (width=2 AND rank<=85)
),
chosen(cid,seq,tag,used) AS (
 SELECT record_id,0,'','|' FROM selected
 UNION ALL
 SELECT c.cid,r.seq,
 CASE WHEN (instr(c.used,'|'||r.w1||'|')=0 OR (r.width=2 AND instr(c.used,'|'||r.w2||'|')=0)) AND length(c.tag)+length(r.term)+CASE WHEN c.tag='' THEN 0 ELSE 2 END<=190
 THEN c.tag||CASE WHEN c.tag='' THEN '' ELSE '; ' END||r.term ELSE c.tag END,
 CASE WHEN (instr(c.used,'|'||r.w1||'|')=0 OR (r.width=2 AND instr(c.used,'|'||r.w2||'|')=0)) AND length(c.tag)+length(r.term)+CASE WHEN c.tag='' THEN 0 ELSE 2 END<=190
 THEN c.used||r.w1||'|'||CASE WHEN r.width=2 THEN r.w2||'|' ELSE '' END ELSE c.used END
 FROM chosen c JOIN ranked r ON r.cid=c.cid AND r.seq=c.seq+1
),
final_tags AS (
 SELECT c.cid,c.tag FROM chosen c WHERE NOT EXISTS(SELECT 1 FROM ranked r WHERE r.cid=c.cid AND r.seq=c.seq+1)
),
