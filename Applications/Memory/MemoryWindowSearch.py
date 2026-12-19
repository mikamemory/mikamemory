"""Read-only persistent window search with authoritative original revision evidence."""
import hashlib
import json
import re
from types import SimpleNamespace

from Applications.Memory.MemoryDiscovery import rank_windows, words, lexical
from Toolbox.Search.Search import Search
from Applications.Memory.MemorySearchIndex import stem_installed
from Applications.Memory import constants as C

def fingerprint(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,separators=C.MEMORY_PERSISTENT_SEARCH_JSON_SEPARATORS,default=str).encode(C.MEMORY_SEARCH_TEXT_ENCODING)).hexdigest()

def attributes(row):
    return SimpleNamespace(**dict(row))

def pick(row,fields):
    return {k:getattr(row,k) for k in fields if getattr(row,k,None) is not None}

class WindowSearch:
    def __init__(self,api):
        self.api=api
        self.store=api.store

    def _index(self,db):
        if not db.execute(C.MEMORY_SEARCH_SQL_INCREMENTAL_PRESENT).fetchone() or not db.execute(C.MEMORY_SEARCH_SQL_VARIANTS_PRESENT).fetchone() or not stem_installed(db):
            raise ValueError(C.MEMORY_PERSISTENT_SEARCH_ERR_UNAVAILABLE)
        target=db.execute(C.MEMORY_SEARCH_SQL_TARGET).fetchone()
        if target is None:raise ValueError(C.MEMORY_PERSISTENT_SEARCH_ERR_UNAVAILABLE)
        return dict(target_chars=target[0],configured_target_chars=self.store.limit(C.MEMORY_SEARCH_WINDOW_SIZE_KEY),
                    pending_source_changes=bool(db.execute(C.MEMORY_PERSISTENT_SEARCH_DIRTY).fetchone()[0]))

    @staticmethod
    def _member_key(row,members):
        return fingerprint((row.record_revision_id,[(m.record_id,m.record_revision_id,m.position,m.speaker) for m in members]))

    @staticmethod
    def _members(db,window_id):
        return [attributes(r) for r in db.execute(C.MEMORY_PERSISTENT_SEARCH_MEMBERS,(window_id,))]

    @staticmethod
    def _tag_status(row):
        if row.type not in (C.MEMORY_PERSISTENT_SEARCH_CONVERSATION,C.MEMORY_PERSISTENT_SEARCH_DOCUMENT):
            return C.MEMORY_PERSISTENT_SEARCH_UNSUPPORTED
        if row.source_generation is None or row.source_generation!=row.tag_generation or row.algorithm_version!=C.MEMORY_DISCOVERY_VERSION:
            return C.MEMORY_PERSISTENT_SEARCH_PENDING
        return C.MEMORY_PERSISTENT_SEARCH_READY if row.context_tag else C.MEMORY_PERSISTENT_SEARCH_EMPTY

    def _overview(self,rows):
        return Search.tag_overview(((self._tag_status(row),row.context_tag) for row in rows),
            small_page=C.MEMORY_WINDOW_SMALL_PAGE,min_freq=C.MEMORY_WINDOW_MIN_FREQ,
            divisor=C.MEMORY_WINDOW_FREQ_DIVISOR,
            fallback_limit=self.store.limit(C.MEMORY_PERSISTENT_SEARCH_KEYWORD_COUNT_KEY))


    def _query(self,db,query,date_from,date_to,project_id,limit,offset):
        args=dict(query=query,date_from=date_from,date_to=date_to,project_id=project_id,limit=limit+1,offset=offset)
        rows,query,bending=Search.indexed_page(db,query,args,exact_sql=C.MEMORY_PERSISTENT_SEARCH_QUERY_SQL,
            stem_sql=C.MEMORY_PERSISTENT_SEARCH_STEM_SQL,recent_sql=C.MEMORY_PERSISTENT_SEARCH_RECENT_SQL)
        return [attributes(r) for r in rows],query,bending


    @staticmethod
    def _highlight_anchors(db,entry_id,query,bending=False):
        sql=C.MEMORY_PERSISTENT_SEARCH_STEM_HIGHLIGHT if bending else C.MEMORY_PERSISTENT_SEARCH_HIGHLIGHT
        return lexical.matched_words(db,sql,entry_id,query,columns=2)


    def _keywords(self,query,evidence,exact_ids,anchors,bending=False):
        if not query or not anchors:
            reason=C.MEMORY_PERSISTENT_SEARCH_NO_QUERY if not query else C.MEMORY_PERSISTENT_SEARCH_NO_LEXICAL
            return dict(status=C.MEMORY_PERSISTENT_SEARCH_NOT_APPLICABLE,reason=reason,keywords=[])
        quote=C.MEMORY_PERSISTENT_SEARCH_QUOTE
        literal=query[1:-1] if query.startswith(quote) and query.endswith(quote) else query
        tokens=words(literal) if re.fullmatch(C.MEMORY_WINDOW_LEXICAL_QUERY,literal) else []
        limit=self.store.limit(C.MEMORY_PERSISTENT_SEARCH_KEYWORD_COUNT_KEY)
        exact=bool(len(tokens)==1 and (not bending or anchors<=set(tokens)))
        result=attributes(rank_windows(evidence,tokens if exact else sorted(anchors),literal,C.MEMORY_PERSISTENT_SEARCH_NDX,limit,
                    window_limit=len(evidence),notice=lambda *a,**k:None,anchor_terms=None if exact else anchors))
        leads=[]
        for row in result.results:
            lead=attributes(row)
            item=dict(keyword=lead.label,frequency=lead.groups)
            if lead.evidence:
                match=attributes(lead.evidence[0])
                revision_id=exact_ids.get((match.record_id,match.revision))
                if revision_id is not None:item.update(record_revision_id=revision_id)
            leads.append(item)
        return dict(status=C.MEMORY_PERSISTENT_SEARCH_READY,scope=C.MEMORY_PERSISTENT_SEARCH_SCOPE,
                    anchors=sorted(anchors),total_leads=result.total_leads,keywords=leads)


    def search(self,query=None,date_from=None,date_to=None,cursor=None,limit=None,project_id=None):
        offset=0
        if cursor is not None:
            if any(v is not None for v in (query,date_from,date_to,limit,project_id)):raise ValueError(C.MEMORY_PERSISTENT_SEARCH_ERR_CONTINUE)
            state=self.api._resume(C.MEMORY_WINDOW_SEARCH_CURSOR,cursor)
            if set(state)!=C.MEMORY_PERSISTENT_SEARCH_CURSOR_FIELDS:raise ValueError(C.MEMORY_PERSISTENT_SEARCH_ERR_CURSOR)
            state=attributes(state)
            query,date_from,date_to,limit,offset,project_id=state.query,state.date_from,state.date_to,state.limit,state.offset,state.project_id
        date_from,date_to=self.api._date(date_from),self.api._date(date_to)
        if date_from and date_to and date_from>date_to:raise ValueError(C.MEMORY_PERSISTENT_SEARCH_ERR_DATES)
        if query is not None and (not isinstance(query,str) or len(query)>self.store.limit(C.MEMORY_SEARCH_QUERY_LIMIT_KEY)):raise ValueError(C.MEMORY_PERSISTENT_SEARCH_ERR_QUERY)
        if type(offset)is not int or offset<0:raise ValueError(C.MEMORY_PERSISTENT_SEARCH_ERR_OFFSET)
        limit=self.store.limit(C.MEMORY_PERSISTENT_SEARCH_RESULT_SIZE_KEY) if limit is None else limit
        if type(limit)is not int or limit<1:raise ValueError(C.MEMORY_PERSISTENT_SEARCH_ERR_LIMIT)
        query=(query or C.MEMORY_SEARCH_EMPTY_TEXT).strip() or None
        matches=[];evidence=[];exact_ids={};anchors=set();details=[]
        with self.store.transaction() as db:
            index=self._index(db)
            if project_id is not None and not db.execute(C.MEMORY_PERSISTENT_SEARCH_PROJECT_EXISTS,(project_id,)).fetchone():
                raise ValueError(C.MEMORY_PERSISTENT_SEARCH_ERR_PROJECT)
            rows,actual_query,bending=self._query(db,query,date_from,date_to,project_id,limit,offset)
            for hit in rows[:limit]:
                if hit.window_id is not None:
                    row=attributes(db.execute(C.MEMORY_PERSISTENT_SEARCH_WINDOW,(hit.window_id,)).fetchone())
                    members=self._members(db,hit.window_id)
                    item=pick(row,C.MEMORY_PERSISTENT_SEARCH_FIELDS)
                    item.update(read_window=dict(id=row.record_id,**self.api._page(C.MEMORY_WINDOW_READ_CURSOR,id=row.record_id,window_no=row.window_no,member_key=self._member_key(row,members),offset=0)))
                    aliases=[dict(a) for a in db.execute(C.MEMORY_PERSISTENT_SEARCH_ALIASES,(hit.unit_id,hit.window_id))]
                    if aliases:item.update(identical_windows=aliases,identical_windows_note=C.MEMORY_PERSISTENT_SEARCH_ALIAS_NOTICE)
                else:
                    row=attributes(db.execute(C.MEMORY_PERSISTENT_SEARCH_RECORD,(hit.unit_id,)).fetchone())
                    members=[attributes(db.execute(C.MEMORY_PERSISTENT_SEARCH_RECORD_EVIDENCE,(hit.unit_id,)).fetchone())]
                    item=pick(row,C.MEMORY_PERSISTENT_SEARCH_FIELDS)
                    item.update(read=dict(id=row.record_revision_id))
                if hit.rank is not None:item.update(rank=hit.rank)
                item.update(tag_status=self._tag_status(row))
                details.append(row)
                if actual_query:
                    sql=C.MEMORY_PERSISTENT_SEARCH_STEM_EXCERPT if bending else C.MEMORY_PERSISTENT_SEARCH_EXCERPT
                    excerpt=db.execute(sql,(C.MEMORY_WINDOW_SNIPPET_TOKENS,C.MEMORY_WINDOW_SNIPPET_CHARS,hit.entry_id,actual_query)).fetchone()
                    if excerpt:item.update(excerpt=excerpt[0])
                    matched=self._highlight_anchors(db,hit.entry_id,actual_query,bending)
                    anchors.update(matched)
                    if bending:
                        item.update(match_kind=C.MEMORY_SEARCH_BENDING_EXACT if hit.exact_match else C.MEMORY_SEARCH_BENDING_WORD_FORM,
                                    matched_forms=sorted(matched))
                for member in members if actual_query else ():
                    if not member.body:continue
                    exact_ids[member.record_id,member.revision]=member.record_revision_id
                    evidence.append(dict(kind=member.type,title=row.title,project=row.project,speaker=member.speaker,
                        revision=member.revision,record_id=member.record_id,source_group=str(hit.unit_id),window=member.body))
                matches.append(item)
        nearby=self._keywords(actual_query,evidence,exact_ids,anchors,bending)
        original=sorted(set(words(query))) if bending else []
        bending_info=dict(method=C.MEMORY_SEARCH_BENDING_METHOD if bending else None,
                          mode=C.MEMORY_SEARCH_BENDING_AUTOMATIC if bending else C.MEMORY_SEARCH_BENDING_EXACT if query else C.MEMORY_SEARCH_BENDING_NONE,
                          query=query,original_terms=original,matched_forms=sorted(anchors) if bending else [],
                          expanded_forms=sorted(anchors-set(original)) if bending else [],scope=C.MEMORY_SEARCH_BENDING_SCOPE,
                          notice=C.MEMORY_SEARCH_BENDING_GUIDE)
        nxt=self.api._page(C.MEMORY_WINDOW_SEARCH_CURSOR,query=query,date_from=date_from,date_to=date_to,limit=limit,offset=offset+limit,project_id=project_id) if len(rows)>limit else None
        return dict(matches=matches,content_overview=self._overview(details),nearby_keywords=nearby,
                    next_page=nxt,search_index=index,word_bending=bending_info)

    def read_window(self,id,cursor):
        state=self.api._resume(C.MEMORY_WINDOW_READ_CURSOR,cursor)
        if set(state)!=C.MEMORY_PERSISTENT_READ_CURSOR_FIELDS:raise ValueError(C.MEMORY_PERSISTENT_READ_ERR_CURSOR)
        state=attributes(state)
        if state.id!=id:raise ValueError(C.MEMORY_PERSISTENT_READ_ERR_CURSOR)
        offset=state.offset
        if type(offset)is not int or offset<0:raise ValueError(C.MEMORY_PERSISTENT_READ_ERR_OFFSET)
        with self.store.transaction() as db:
            self._index(db)
            found=db.execute(C.MEMORY_PERSISTENT_SEARCH_READ_WINDOW,(id,state.window_no)).fetchone()
            if found is None:raise ValueError(C.MEMORY_PERSISTENT_READ_ERR_MISSING)
            row=attributes(db.execute(C.MEMORY_PERSISTENT_SEARCH_WINDOW,(found[0],)).fetchone())
            members=self._members(db,found[0])
            if self._member_key(row,members)!=state.member_key:raise ValueError(C.MEMORY_PERSISTENT_READ_ERR_CHANGED)
        budget=self.store.limit(C.MEMORY_TEXT_PAGE_CHARS_KEY);items=[];end=offset
        for member in members[offset:]:
            body=member.body or C.MEMORY_SEARCH_EMPTY_TEXT
            if items and len(body)>budget:break
            chunk=body[:budget]
            items.append(dict(**pick(member,C.MEMORY_PERSISTENT_READ_FIELDS),body=chunk,body_complete=len(chunk)==len(body),read=dict(id=member.record_revision_id)))
            end+=1;budget-=len(chunk)
            if budget<=0:break
        nxt=dict(id=id,**self.api._page(C.MEMORY_WINDOW_READ_CURSOR,id=id,window_no=state.window_no,member_key=state.member_key,offset=end)) if end<len(members) else None
        return dict(record_id=id,record_revision_id=row.record_revision_id,type=C.MEMORY_PERSISTENT_SEARCH_CONVERSATION,
                    title=row.title,window_no=row.window_no,turn_count=len(members),turns=items,next_page=nxt)
