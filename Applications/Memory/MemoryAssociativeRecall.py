"""Experimental, read-only associations for a committed public user prompt.

The archive extractor and indexes are unchanged. Prompt cues are generated
in a transient SQLite database with the existing shared tag SQL. Only ready
stored tags are searched; exact full-text lookup rescues a distinctive cue
or a distinctive conjunction when the tags cannot supply a lead, using
the existing word-bending index with exact matches preferred. No age cutoff, persistent cache, additional index, or
cross-agent access. The just-written turn's window cannot echo itself.
Document/project titles are matched independently of the archive stopwords;
a raw lexical cue can reach selective FTS when extraction is empty.
"""
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations
import math
import re
import sqlite3

from Applications.Memory import constants as C
from Toolbox.Search.Search import Search
from Toolbox.Search.StopWords import ENGLISH_LEXICAL_STOP_WORDS

# Context-tag SQL retains identifiers such as SmolLM2. Do not lose their
# numeric suffix when matching (the general lexical tokenizer omits digits).
_TAG_TOKEN = re.compile(r"[^\W\d_][^\W_]*(?:['’][^\W\d_][^\W_]*)?", re.UNICODE)
_LEX = Search(stop_words=ENGLISH_LEXICAL_STOP_WORDS, token=_TAG_TOKEN, stem=Search.english_singular)
_ENTITY = re.compile(r"\b(?:[A-Z]{3,}|[A-Za-z]+[A-Z][A-Za-z0-9]+|[A-Za-z][A-Za-z0-9]*\d[A-Za-z0-9]*)\b")
# Experimental ranking policies, not archive extraction policy.
_RARE_TAG_FRACTION = .03
_RARE_FTS_FRACTION = .015
_FALLBACK_CUES = 6
_TAG_PHRASE_WEIGHT = 1.5
_FTS_RANK_WEIGHT = .15
_FTS_EXACT_BONUS = 1.0
# A compact display label is composed from the first ranked context phrases.
_LABEL_TAG_COUNT = 3
_LABEL_SEPARATOR = " · "
_LABEL_CONTEXT_TAGS = "context_tags"
_LABEL_MATCHED_CUES = "matched_cues"
_LABEL_WINDOW = "conversation_window"
_LABEL_WINDOW_PREFIX = "Conversation window "

@lru_cache(maxsize=1)
def _extract_sql():
    return Search.tag_sql(C.MEMORY_DISCOVERY_EXTRACT.read_text(encoding="utf-8"),
        stop_words_sql=C.MEMORY_TAG_STOP_WORDS_SQL,
        user_weight=C.MEMORY_TAG_USER_WEIGHT).replace(C.MEMORY_TAG_IDS_PLACEHOLDER, "1")

def prompt_tags(prompt):
    db=sqlite3.connect(":memory:")
    try:
        # Exactly the existing extractor's input contract, with a single user turn.
        db.executescript("""
        CREATE TABLE current_record(record_id INTEGER PRIMARY KEY,type TEXT,title TEXT,
          body TEXT,created_utc TEXT,changed_utc TEXT,identity_attributes TEXT,parent_record_id INTEGER);
        CREATE TABLE context_tags(record_id INTEGER PRIMARY KEY,source_generation INTEGER,
          tag_generation INTEGER,algorithm_version TEXT);
        INSERT INTO current_record VALUES(1,'conversation',NULL,'',NULL,NULL,'{}',NULL);
        INSERT INTO context_tags VALUES(1,1,0,'');
        """)
        db.execute("INSERT INTO current_record VALUES(2,'turn',NULL,?,NULL,NULL,?,1)",
                   (prompt,'{"Role":"user"}'))
        return db.execute(_extract_sql(),(C.MEMORY_DISCOVERY_VERSION,)).fetchone()[2]
    finally:
        db.close()

def _words(text,stem=False):
    return tuple(w for w in _LEX.words(_LEX.plain(text or ""),stem=stem)
                 if len(w)>=3 and w not in _LEX.stop)

def _tags(text,stem=False):
    return {p for tag in (text or "").split(";") if (p:=_words(tag,stem))}

# Use occurrence IDs rather than assuming FTS entry IDs are canonical unit IDs.
# Tag generation is checked; pending tags are available only as FTS evidence.
_SOURCES = """
SELECT w.unit_id,w.window_id,w.conversation_id AS record_id,
       r.title,w.last_date AS date,p.project_id,p.name AS project,
       c.key AS conversation_key,json_extract(c.attributes,'$.ExternalId') AS conversation_external_id,
       CASE WHEN t.source_generation=t.tag_generation AND t.algorithm_version=?
            THEN t.context_tag ELSE '' END AS tag
FROM search_window w JOIN record_revision r
  ON r.record_id=w.conversation_id AND r.revision=w.conversation_revision
LEFT JOIN record c ON c.record_id=w.conversation_id
LEFT JOIN project p ON p.project_id=c.project_id AND p.hidden=0
LEFT JOIN search_window_tags t ON t.window_id=w.window_id
WHERE NOT EXISTS(SELECT 1 FROM search_window_turn m
                 WHERE m.window_id=w.window_id AND m.turn_record_id=?)
UNION ALL
SELECT u.unit_id,NULL,u.record_id,r.display_title,
       coalesce(t.source_utc,r.changed_utc,r.created_utc),p.project_id,p.name,
       NULL,NULL,
       CASE WHEN t.source_generation=t.tag_generation AND t.algorithm_version=?
            THEN t.context_tag ELSE '' END
FROM search_unit u JOIN record_tree r ON r.id=u.record_id
LEFT JOIN project p ON p.project_id=r.project_id AND p.hidden=0
LEFT JOIN context_tags t ON t.record_id=u.record_id
WHERE u.kind='record' AND r.type='document' AND r.hidden=0 AND u.record_id<>?
"""
_VARIANTS = "SELECT variant_id,unit_id FROM search_title_variant"

def _rank(db,raw,cues,current,*,raw_fallback=False,trace=None):
    qtags=_tags(cues,True); q={w for p in qtags for w in p}
    if not q:return []
    qphrases={p for p in qtags if len(p)>1}
    named={Search.english_singular(w.casefold()) for w in _ENTITY.findall(raw)}
    sources=[dict(r) for r in db.execute(_SOURCES,(C.MEMORY_DISCOVERY_VERSION,current,
                                                C.MEMORY_DISCOVERY_VERSION,current))]
    byunit=defaultdict(list)
    # Cheap, conservative prefilter before applying the existing tokenizer.
    # A singular ending in y may be represented as -ies in a stored tag.
    fragments=tuple(w[:-1] if w.endswith("y") else w for w in q)
    for u in sources:
        raw_tag=(u["tag"] or "").casefold()
        u["phrases"]=_tags(u["tag"],True) if any(w in raw_tag for w in fragments) else set()
        u["words"]={w for p in u["phrases"] for w in p}
        byunit[u["unit_id"]].append(u)
    n=len(byunit)
    if not n:return []
    df=Counter(w for rows in byunit.values() for w in
               ({w for row in rows for w in row["words"]}&q))
    rare={w for w in q if 0<df[w]<=max(2,math.ceil(n*_RARE_TAG_FRACTION))}
    idf=lambda w:math.log((n+1)/(df[w]+1))
    candidates={}
    for u in (() if raw_fallback else sources):
        hit=q&u["words"]; phrases=qphrases&u["phrases"]
        # A rare named cue is meaningful even when the archive retained it
        # inside a phrase (rather than as an isolated one-word tag).
        anchored=hit&rare&(named|(q if len(q)==1 else set()))
        if not (phrases or len(hit)>=2 and hit&rare or anchored):continue
        score=sum(idf(w) for w in hit)+_TAG_PHRASE_WEIGHT*sum(sum(idf(w) for w in p) for p in phrases)
        key=u["unit_id"]
        item=dict(source=u,score=score,matched=sorted(hit),method="tags",tag_matched=sorted(hit))
        if key not in candidates or score>candidates[key]["score"]:candidates[key]=item

    if trace is not None:trace["tag_candidates"]=len(candidates)

    # Narrow full-text rescue for missing proper names, acronyms or a lone cue.
    # No generic full-text OR search, and no new index or archive writes.
    literal=list(dict.fromkeys(w for tag in cues.split(";") for w in _words(tag)))
    absent={w for w in literal if raw_fallback or not df[Search.english_singular(w)]}
    fallback=[]
    for w in _ENTITY.findall(raw):
        w=w.casefold()
        if w in absent and w not in fallback:fallback.append(w)
    if len(set(literal))==1 and absent:
        w=next(iter(absent))
        if w not in fallback:fallback.append(w)
    aliases=None
    use_stem=None
    max_hits=max(3,math.ceil(n*_RARE_FTS_FRACTION))
    def fts_hits(expression):
        nonlocal aliases,use_stem
        if aliases is None:aliases=dict(db.execute(_VARIANTS))
        if use_stem is None:
            use_stem=bool(db.execute(C.MEMORY_SEARCH_SQL_STEM_PRESENT).fetchone())
        # Reuse the exact/stem hit projection used by ordinary Memory search.
        sql=C.MEMORY_PERSISTENT_SEARCH_STEM_HITS if use_stem else C.MEMORY_PERSISTENT_SEARCH_HITS
        hits={}
        for entry,rank,exact in db.execute(sql,{"query":expression}):
            uid=aliases.get(-entry) if entry<0 else entry
            if uid not in byunit:continue
            hit=(rank,bool(exact),entry,expression,use_stem)
            old=hits.get(uid)
            if old is None or (not hit[1],hit[0])<(not old[1],old[0]):hits[uid]=hit
        if trace is not None:trace["full_text_queries"].append(dict(query=expression,matches=len(hits),admitted=0))
        return hits

    def selective(hits):
        # A broad expansion must not suppress a small number of exact matches.
        if len(hits)>max_hits:
            exact={uid:hit for uid,hit in hits.items() if hit[1]}
            if 0<len(exact)<=max_hits:return exact
        return hits

    def add_fts(hits,matched):
        if trace is not None and hits:
            expression=next(iter(hits.values()))[3]
            for attempt in reversed(trace["full_text_queries"]):
                if attempt["query"]==expression:
                    attempt["admitted"]=len(hits);break
        for uid,evidence in hits.items():
            rank,exact,entry,expression,stem=evidence
            score=math.log((n+1)/(len(hits)+1))-_FTS_RANK_WEIGHT*rank+(_FTS_EXACT_BONUS if exact else 0)
            if uid in candidates:
                c=candidates[uid];c["score"]+=score
                c["matched"]=sorted(set(c["matched"])|set(matched));c["method"]="tags+full_text"
                c.setdefault("fts_evidence",[]).append(evidence)
                c["fts_matched"]=sorted(set(c.get("fts_matched",()))|set(matched))
            else:
                u=max(byunit[uid],key=lambda row:(row["date"] or "",row["record_id"]))
                candidates[uid]=dict(source=u,score=score,matched=list(matched),method="full_text",
                                     fts_evidence=[evidence],fts_matched=list(matched))

    for cue in fallback[:_FALLBACK_CUES]:
        hits=selective(fts_hits(Search.quote_fts(cue)))
        if 0<len(hits)<=max_hits:add_fts(hits,[cue])

    # Ordinary words may be distinctive together even though neither is a
    # name and both appear elsewhere in the tags. If no lead exists, prefer
    # an exact conjunction of the rarest available extracted words over an
    # OR search. Try another pair only if the current pair has no useful hits.
    if not candidates and len(literal)>=2:
        ordered=sorted(literal,key=lambda w:(df[Search.english_singular(w)],literal.index(w)))
        postings={}
        for cue in ordered[:_FALLBACK_CUES]:
            hits=fts_hits(Search.quote_fts(cue))
            if hits:postings[cue]=hits
        # A longer prompt may leave exactly one distinctive searchable cue
        # (e.g. "boxers ... punches" when only "boxer" occurs in Memory).
        # Rescue it only if it is selective; do not OR unrelated pair hits.
        if len(postings)==1:
            cue,hits=next(iter(postings.items()))
            hits=selective(hits)
            if 0<len(hits)<=max_hits:add_fts(hits,[cue])
        pairs=sorted(combinations(postings,2),
                     key=lambda p:(len(postings[p[0]])*len(postings[p[1]]),p))
        for left,right in pairs:
            if not postings[left].keys() & postings[right].keys():continue
            hits=selective(fts_hits(Search.quote_fts(left)+" AND "+Search.quote_fts(right)))
            if 0<len(hits)<=max_hits:
                add_fts(hits,[left,right])
                break
    return sorted(candidates.values(),key=lambda x:(-x["score"],x["source"]["unit_id"]))

def _label_untitled_window(lead,source,window_no):
    # A title copied from the provider's conversation identifier is not a
    # separately supplied title. Preserve actual titles, and never write any
    # generated label back into Memory or its search indexes.
    original=source["title"]
    if original and original.strip() and original not in (
        source["conversation_key"],source["conversation_external_id"]):
        return
    phrases=list(dict.fromkeys(part.strip() for part in (source["tag"] or "").split(";") if part.strip()))
    if phrases:
        label=_LABEL_SEPARATOR.join(phrases[:_LABEL_TAG_COUNT]);kind=_LABEL_CONTEXT_TAGS
    elif lead["cues"]:
        label=_LABEL_SEPARATOR.join(lead["cues"]);kind=_LABEL_MATCHED_CUES
    else:
        label=_LABEL_WINDOW_PREFIX+str(window_no);kind=_LABEL_WINDOW
    lead.update(title=label,source_title=original,title_kind=kind)


def _lead(db,item):
    from Applications.Memory.MemoryWindowSearch import WindowSearch, attributes
    u=item["source"]
    lead=dict(record_id=u["record_id"],title=u["title"],date=u["date"],
              via=item["method"],cues=item["matched"],context_tag=u["tag"])
    if u["project_id"] is not None:
        lead.update(project_id=u["project_id"],project=u["project"])
    # The existing FTS highlight supplies the actual surface word, even if
    # the prompt used a plural or another grammatical form.
    forms=set()
    if evidence:=item.get("fts_evidence"):
        for _,exact,entry,expression,stem in evidence:
            sql=C.MEMORY_PERSISTENT_SEARCH_STEM_HIGHLIGHT if stem else C.MEMORY_PERSISTENT_SEARCH_HIGHLIGHT
            forms.update(_LEX.matched_words(db,sql,entry,expression,columns=2))
        lead["match_kind"]="exact" if all(e[1] for e in evidence) else "word_form"
        if forms:lead["matched_forms"]=sorted(forms)
    if u["window_id"] is None:
        row=db.execute(C.MEMORY_PERSISTENT_SEARCH_RECORD_EVIDENCE,(u["unit_id"],)).fetchone()
        lead["read"]={"id":row["record_revision_id"]}
        body=row["body"] or ""
    else:
        row=attributes(db.execute(C.MEMORY_PERSISTENT_SEARCH_WINDOW,(u["window_id"],)).fetchone())
        members=WindowSearch._members(db,u["window_id"])
        # Directly address an original matching turn rather than an opaque
        # derived window ID. The conversation metadata also identifies its window.
        query={Search.english_singular(w) for w in set(item["matched"])|forms}
        member=max(members,key=lambda m:len(query&set(_words(m.body,True))))
        lead.update(record_id=member.record_id,conversation_id=row.record_id,
                    window_no=row.window_no,read={"id":member.record_revision_id})
        _label_untitled_window(lead,u,row.window_no)
        body=member.body or ""
    # Show a small source cue when the archived summary omitted the lookup word.
    if "full_text" in item["method"]:
        choices=sorted(forms-set(item["matched"]))+item["matched"]+sorted(forms)
        cue=next((w for w in choices if w.casefold() in body.casefold()),None)
        if cue:lead["excerpt"]=Search.excerpt(body,cue,before=50,after=85)
    return lead

# Current titles and paths already have authoritative providers. Project
# folders need no synthetic search-unit rows or duplicate persistent index.
_TITLE_SOURCES = """
SELECT r.record_id,r.record_revision_id,r.title,'document' AS type,
       r.title AS leaf,coalesce(t.source_utc,r.changed_utc,r0.created_utc) AS date,
       CASE WHEN t.source_generation=t.tag_generation AND t.algorithm_version=?
            THEN t.context_tag ELSE '' END AS tag,p.project_id,p.name AS project
FROM record r0 JOIN record_revision r
  ON r.record_id=r0.record_id AND r.revision=r0.current_revision
LEFT JOIN context_tags t ON t.record_id=r.record_id
LEFT JOIN project p ON p.project_id=r0.project_id AND p.hidden=0
WHERE r0.type='document' AND r0.record_id<>?
UNION ALL
SELECT p.project_id,p.record_revision_id,p.name,'project',p.folder_name,
       p.created_utc,coalesce(t.content_tags,''),p.project_id,p.name
FROM project p LEFT JOIN project_tags t ON t.project_id=p.project_id
WHERE p.hidden=0
"""

def _title_words(text):
    return tuple(_LEX.words(_LEX.plain(text or "")))

def _contains(sequence,phrase):
    return bool(phrase) and any(sequence[i:i+len(phrase)]==phrase
                                for i in range(len(sequence)-len(phrase)+1))

def _title_leads(db,raw,current):
    # Preserve the literal prompt, including words discarded by the statistical
    # archive extractor. Ordinary lexical noise alone cannot trigger a lead.
    raw_words=_title_words(raw)
    q=set(_words(raw))
    if not q:return [],[]
    sources=[dict(row) for row in db.execute(_TITLE_SOURCES,(C.MEMORY_DISCOVERY_VERSION,current))]
    for row in sources:
        row["leaf_words"]=_title_words(row["leaf"])
        row["title_words"]=_title_words(row["title"])
    df=Counter(w for row in sources for w in set(row["leaf_words"])&q)
    rare={w for w in q if 0<df[w]<=max(2,math.ceil(len(sources)*_RARE_TAG_FRACTION))}
    matches=[]
    for row in sources:
        leaf,full=row["leaf_words"],row["title_words"]
        # Full paths identify a folder precisely; partial parent-folder words
        # should not emit every descendant automatically.
        exact=raw_words in (leaf,full)
        complete=_contains(raw_words,leaf) or _contains(raw_words,full)
        hit=q&set(leaf)
        if not hit and not (exact or complete):continue
        phrases=max((size for size in range(2,min(len(raw_words),len(leaf))+1)
                     if any(_contains(raw_words,leaf[i:i+size]) and q&set(leaf[i:i+size])
                            for i in range(len(leaf)-size+1))),default=0)
        # A standalone meaningful word must match within a longer title.
        # For a short conversational query, allow a selective single word;
        # longer prose needs a title phrase or a complete title.
        if not (exact or complete or phrases or len(q)==1 and hit or len(q)<=3 and hit&rare):continue
        hit=hit or (q&set(full))
        if not hit:continue
        strong=bool(exact or complete or phrases or len(q)==1 or len(hit)>=2)
        rank=(strong,exact,complete,phrases,len(hit),len(hit)/max(1,len(set(leaf))))
        lead=dict(record_id=row["record_id"],title=row["title"],date=row["date"],
                  type=row["type"],via="title",cues=sorted(hit),context_tag=row["tag"],
                  read={"id":row["record_revision_id"]})
        if row["project_id"] is not None:
            lead.update(project_id=row["project_id"],project=row["project"])
        matches.append((rank,lead))
    matches.sort(key=lambda item:(item[0],item[1]["date"] or "",-item[1]["record_id"]),reverse=True)
    return ([lead for rank,lead in matches if rank[0]],
            [lead for rank,lead in matches if not rank[0]])

def associations_in_db(db,prompt,current_record_id,limit,*,trace=None):
    cues=prompt_tags(prompt)
    statistical_cues=cues
    raw_fallback=not cues
    # Empty statistical cues are not a veto on the existing selective FTS.
    # Use the shared lexical noise filter only for this fallback; don't change
    # archive tag generation or relax normal tag ranking indiscriminately.
    if raw_fallback:cues="; ".join(dict.fromkeys(w for w in _words(prompt)
        if w.replace("'", "").replace("’", "") not in _LEX.stop))
    if trace is not None:
        trace.update(prompt_tags=statistical_cues,effective_cues=cues,raw_fallback=raw_fallback,
                     tag_candidates=0,full_text_queries=[],title_candidates=0,body_search_run=False,body_search_reason=None,evidence={})
    titles,partial=_title_leads(db,prompt,current_record_id)
    if trace is not None:trace["title_candidates"]=len(titles)+len(partial)
    # If statistical extraction found nothing, a selective title match
    # should precede speculative raw full-text rescue.
    if raw_fallback:titles+=partial;partial=[]
    if len(titles)>=limit:
        if trace is not None:trace["body_search_reason"]="title_limit"
        return titles[:limit]
    if not cues:
        if trace is not None:trace["body_search_reason"]="no_cues"
        return (titles+partial)[:limit]
    if not db.execute(C.MEMORY_SEARCH_SQL_INCREMENTAL_PRESENT).fetchone():
        if trace is not None:trace["body_search_reason"]="no_index"
        return (titles+partial)[:limit]
    if trace is not None:trace["body_search_run"]=True
    ranked=_rank(db,prompt,cues,current_record_id,raw_fallback=raw_fallback,trace=trace)
    seen={lead["record_id"] for lead in titles}
    leads=titles[:limit]
    # Distinctive literal title cues omitted by the archive extractor must
    # not be buried by incidental singleton tag matches. Combined body
    # evidence still precedes weak partial titles (banana + dolphin).
    extracted={w for phrase in _tags(cues,True) for w in phrase}
    rescued=[lead for lead in partial if any(Search.english_singular(w) not in extracted
                                             for w in lead["cues"])]
    def add(group,ranked_items=False):
        for item in group:
            if len(leads)>=limit:break
            if ranked_items:
                u=item["source"]
                if u["window_id"] is None and u["record_id"] in seen:continue
                lead=_lead(db,item)
            else:lead=item
            if lead["record_id"] not in seen:
                leads.append(lead);seen.add(lead["record_id"])
                if trace is not None and ranked_items:
                    trace["evidence"][lead["record_id"]]=dict(tag_cues=item.get("tag_matched",[]),
                        full_text_cues=item.get("fts_matched",[]))
    if rescued:
        add((item for item in ranked if len(item["matched"])>=2),True)
        add(rescued)
        add((item for item in ranked if len(item["matched"])<2),True)
    else:add(ranked,True)
    add(partial)
    return leads


def associations(store,prompt,current_record_id,limit):
    with store.transaction() as db:
        return associations_in_db(db,prompt,current_record_id,limit)
