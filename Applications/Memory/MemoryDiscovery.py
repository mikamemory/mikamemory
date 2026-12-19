"""Shared Memory retrieval support: nearby-keyword ranking and tag maintenance."""
from Toolbox.Search.Search import Search
from Toolbox.Files.Files import Files


from Applications.Memory import constants as C
from Applications.Memory.constants import (
    MEMORY_DISCOVERY_STOP, MEMORY_DISCOVERY_WEIGHTS, MEMORY_DISCOVERY_MASK,
    MEMORY_DISCOVERY_SENTENCES, MEMORY_DISCOVERY_BRIDGE, MEMORY_DISCOVERY_SEPARATOR,
    MEMORY_DISCOVERY_STOPWORDS,
    MEMORY_DISCOVERY_VERSION,
    MEMORY_DISCOVERY_EXTRACT, MEMORY_DISCOVERY_UPDATE,
    MEMORY_DEFAULTS, MEMORY_CONTEXT_BATCH_KEY, MEMORY_CONTEXT_TARGET_CHARS_KEY,
    MEMORY_TAG_IDS_PLACEHOLDER, MEMORY_SEARCH_LIST_SEPARATOR,
)

lexical=Search(stop_words=MEMORY_DISCOVERY_STOP,stem=Search.english_singular)
proximity=Search(stop_words=MEMORY_DISCOVERY_STOPWORDS)
words=lexical.words


def extract(text):return proximity.nearness(text,max_gap=3,max_span=85,mask=MEMORY_DISCOVERY_MASK,sentences=MEMORY_DISCOVERY_SENTENCES,bridge=MEMORY_DISCOVERY_BRIDGE,separator=MEMORY_DISCOVERY_SEPARATOR)


quote=Search.quote_fts


def add_lead(leads, label, normalized_label, row, start, end, weight, gap=None):
    evidence={k:row[k] for k in ('kind','title','project','speaker','revision','record_id')}
    evidence.update(match=row['window'][start:end],match_start=start+row.get('base_offset',0),match_end=end+row.get('base_offset',0),gap=gap)
    Search.add_ranked_lead(leads,label,normalized_label,row['source_group'],weight,evidence)


def rank_windows(rows, query, raw, mode, limit,scan_offset=0,offset=0,form_sets=None,*,window_limit,notice,anchor_terms=None):
    if mode!=C.MEMORY_DISCOVERY_NDX:raise ValueError(C.MEMORY_NDX_ONLY)
    def add_nearby(leads,label,row,start,end,weight,gap):
        normalized_label=raw if C.MEMORY_NDX_PAIR_SEPARATOR in label else label
        add_lead(leads,label,normalized_label,row,start,end,weight,gap)
    leads=Search.nearness_leads(rows[:window_limit],query,extract=extract,weights=MEMORY_DISCOVERY_WEIGHTS,
        add=add_nearby,anchors=set(anchor_terms) if anchor_terms is not None else None,form_sets=form_sets,text=lambda row:row[C.MEMORY_NDX_WINDOW_FIELD])
    results,total_leads=Search.ranked_leads(leads,offset=offset,limit=limit,
        evidence_limit=C.MEMORY_RANK_EVIDENCE_COUNT,kind=lambda item:item['kind'])
    count=min(len(rows),window_limit);more=len(rows)>window_limit
    next_page=(dict(scan_offset=scan_offset,offset=offset+limit) if limit is not None and offset+limit<total_leads
               else dict(scan_offset=scan_offset+count,offset=0) if more else None)
    return dict(results=results,matched_records=count,total_leads=total_leads,
                scan_offset=scan_offset,scan_complete=not more,sampled=more,
                next_page=next_page,ranking_scope='candidate_page' if scan_offset or more else 'all_candidates',
                configured_limit_notice=notice('ndx_windows',effect='Follow next_page to examine all matching records. Ranking is local to this candidate batch.') if more else None)


def tag_batch_ids(candidates,target_chars):
    ids=[];total=0
    for ident,n in candidates:
        if ids and total+n>target_chars:break
        ids.append(int(ident));total+=n
    return ids

def extract_tag_rows(db,template,ids):
    # Only database-derived integer IDs enter the SQL template. The algorithm
    # version has a single owner and is bound as a normal SQLite parameter.
    return db.execute(template.replace(MEMORY_TAG_IDS_PLACEHOLDER,MEMORY_SEARCH_LIST_SEPARATOR.join(map(str,ids))),
                      (MEMORY_DISCOVERY_VERSION,)).fetchall()

def refresh_record_tags_once(store,*,limit,target_chars,stop=None):
    """Existing record tag maintenance: read snapshot, then generation-checked publish."""
    if type(limit) is not int or limit<1:
        raise ValueError(C.MEMORY_TAG_ERR_BATCH_SIZE)
    if stop is not None and stop.is_set():return 0,0
    template=Search.tag_sql(Files(readonly=True).read_text(MEMORY_DISCOVERY_EXTRACT),stop_words_sql=C.MEMORY_TAG_STOP_WORDS_SQL,user_weight=C.MEMORY_TAG_USER_WEIGHT)
    with store.transaction() as db:
        if stop is not None:db.set_progress_handler(lambda:int(stop.is_set()),C.MEMORY_TAG_PROGRESS_STEPS)
        candidates=db.execute(C.MEMORY_TAG_SQL_RECORD_BATCH,(MEMORY_DISCOVERY_VERSION,limit)).fetchall()
        ids=tag_batch_ids(candidates,target_chars)
        if not ids:return 0,0
        if any(ident<=0 for ident in ids):raise ValueError(C.MEMORY_TAG_ERR_SOURCE_ID)
        rows=extract_tag_rows(db,template,ids)
    if stop is not None and stop.is_set():return len(ids),0
    with store.transaction(True) as db:
        cur=db.executemany(MEMORY_DISCOVERY_UPDATE,[(tag,date,basis,g,MEMORY_DISCOVERY_VERSION,ident,g) for ident,g,tag,date,basis in rows])
        return len(ids),cur.rowcount

def refresh_window_tags_once(store,*,limit=None,target_chars=None,stop=None):
    """Generate only pending persistent window tags. Extraction and publication
    share one bounded write transaction, so neither generation reuse nor a
    concurrent source write can publish a stale result. No idle writer lock.
    """
    if stop is not None and stop.is_set():return 0
    if limit is None:limit=store.limit(MEMORY_CONTEXT_BATCH_KEY)
    if target_chars is None:target_chars=store.limit(MEMORY_CONTEXT_TARGET_CHARS_KEY)
    if type(limit) is not int or limit<1:raise ValueError(C.MEMORY_TAG_ERR_BATCH_SIZE)
    with store.transaction() as db:
        if not db.execute(C.MEMORY_SEARCH_SQL_INCREMENTAL_PRESENT).fetchone():return 0
        if not db.execute(C.MEMORY_TAG_SQL_WINDOW_PENDING,(MEMORY_DISCOVERY_VERSION,)).fetchone():return 0
    template=Search.tag_sql(Files(readonly=True).read_text(MEMORY_DISCOVERY_EXTRACT),stop_words_sql=C.MEMORY_TAG_STOP_WORDS_SQL,user_weight=C.MEMORY_TAG_USER_WEIGHT)
    with store.transaction(True) as db:
        if stop is not None and stop.is_set():return 0
        # A previous owner SQL edit may have queued source changes; reconcile
        # those before extracting tags, not at transaction exit afterwards.
        from Applications.Memory.MemorySearchIndex import flush_dirty
        flush_dirty(db)
        candidates=db.execute(C.MEMORY_SEARCH_SQL_PENDING_TAG_BATCH,(MEMORY_DISCOVERY_VERSION,limit)).fetchall()
        ids=tag_batch_ids(candidates,target_chars)
        if not ids:return 0
        marks=C.MEMORY_SEARCH_LIST_SEPARATOR.join(C.MEMORY_SEARCH_SQL_PARAMETER for _ in ids)
        if stop is not None:db.set_progress_handler(lambda:int(stop.is_set()),C.MEMORY_TAG_PROGRESS_STEPS)
        try:
            db.execute(C.MEMORY_SEARCH_SQL_TAG_RECORD_SCHEMA)
            db.execute(C.MEMORY_SEARCH_SQL_TAG_RECORD_INDEX)
            db.execute(C.MEMORY_SEARCH_SQL_TAG_STATE_SCHEMA)
            db.execute(C.MEMORY_SEARCH_SQL_TAG_CONVERSATIONS.format(marks=marks),ids)
            db.execute(C.MEMORY_SEARCH_SQL_TAG_TURNS.format(marks=marks),ids)
            db.execute(C.MEMORY_SEARCH_SQL_TAG_STATE.format(marks=marks),ids)
            sql=template.replace(C.MEMORY_TAG_INPUT_RECORD,C.MEMORY_SEARCH_TAG_INPUT_RECORD).replace(C.MEMORY_TAG_INPUT_STATE,C.MEMORY_SEARCH_TAG_INPUT_STATE)
            rows=extract_tag_rows(db,sql,ids)
        finally:
            if stop is not None:db.set_progress_handler(None,0)
        if stop is not None and stop.is_set():return 0
        if {r[0] for r in rows}!=set(ids) or len(rows)!=len(ids):
            raise ValueError(C.MEMORY_SEARCH_ERR_TAG_COVERAGE)
        cur=db.executemany(C.MEMORY_SEARCH_SQL_PUBLISH_TAG,
            [(tag,g,MEMORY_DISCOVERY_VERSION,ident,g) for ident,g,tag,_,_ in rows])
        if cur.rowcount!=len(rows):raise ValueError(C.MEMORY_TAG_ERR_PUBLICATION)
        return cur.rowcount

def tag_coverage(store):
    """Coverage of the persistent search population, including valid empty
    tags and ordinary record types for which the existing extractor has no tags."""
    with store.transaction() as db:
        if not db.execute(C.MEMORY_SEARCH_SQL_INCREMENTAL_PRESENT).fetchone():return None
        def coverage(sql):
            total,nonempty,empty=db.execute(sql,(MEMORY_DISCOVERY_VERSION,MEMORY_DISCOVERY_VERSION)).fetchone()
            return dict(zip(C.MEMORY_TAG_COVERAGE_FIELDS,(total,nonempty,empty,total-nonempty-empty)))
        return {
            C.MEMORY_TAG_COVERAGE_WINDOWS:coverage(C.MEMORY_TAG_SQL_WINDOW_COVERAGE),
            C.MEMORY_TAG_COVERAGE_DOCUMENTS:coverage(C.MEMORY_TAG_SQL_DOCUMENT_COVERAGE),
            C.MEMORY_TAG_COVERAGE_OTHER:db.execute(C.MEMORY_TAG_SQL_OTHER_COVERAGE).fetchone()[0],
        }

def refresh_once(store,*,limit=MEMORY_DEFAULTS[MEMORY_CONTEXT_BATCH_KEY],
                 target_chars=MEMORY_DEFAULTS[MEMORY_CONTEXT_TARGET_CHARS_KEY],stop=None,report=None,content_map_monitor=None):
    """One existing maintenance cycle: service both pending populations.
    Each receives the existing configured batch budget; neither can starve
    the other. The legacy record tags remain available during evaluation.
    """
    scanned,published=refresh_record_tags_once(store,limit=limit,target_chars=target_chars,stop=stop)
    if stop is None or not stop.is_set():
        windows=refresh_window_tags_once(store,limit=limit,target_chars=target_chars,stop=stop)
        scanned+=windows;published+=windows
    if stop is None or not stop.is_set():
        from Applications.Memory.MemoryContentMap import refresh_content_map
        if content_map_monitor is None:refresh_content_map(store,stop=stop)
        else:content_map_monitor.refresh(stop=stop)
    if report is not None:
        coverage=tag_coverage(store)
        if coverage is not None:report[C.MEMORY_TAG_COVERAGE]=coverage
    return scanned,published


