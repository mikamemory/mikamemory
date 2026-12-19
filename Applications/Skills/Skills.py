"""Standalone Skills: shared indexed retrieval and authoritative document evidence.
Owner-local imports, persisted content maps and authoritative source reads.
"""
from __future__ import annotations
# Direct script entry; ordinary imports never modify sys.path.
if not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0,str(_Path(__file__).resolve().parents[2]))

from pathlib import Path
import re,json,hashlib,os
from Toolbox.Files.Files import Files
from Toolbox.Database.Database import Database
from Toolbox.Search.Search import Search
from Toolbox.Configuration.Configuration import Configuration
from Toolbox.MCP.MCP import MCP
from Applications.Instructions import module_instructions
from Toolbox.UI.UI import UI
from Composition.LocalApplication import launch
from typing import Any,Literal,Annotated
from pydantic import Field
from mcp.types import ToolAnnotations


from Applications.Skills.constants import (
    SKILLS_DEFAULTS, SKILLS_REASONS, SKILLS_STOP, SKILLS_NOTICE,
    SKILLS_WEIGHTS, SKILLS_MASK, SKILLS_SENTENCES, SKILLS_BRIDGE, SKILLS_SEPARATOR, SKILLS_STOPWORDS,
)

from Applications.Skills.constants import SKILLS_SCHEMA_FILE
from Applications.Skills import constants as C

DEFAULTS = SKILLS_DEFAULTS

lexical=Search(stop_words=SKILLS_STOP,stem=Search.english_strip_plural)
proximity=Search(stop_words=SKILLS_STOPWORDS)
def extract(text):return proximity.nearness(text,max_gap=C.SKILLS_RETRIEVAL_MAX_GAP,max_span=C.SKILLS_RETRIEVAL_MAX_SPAN,mask=SKILLS_MASK,sentences=SKILLS_SENTENCES,bridge=SKILLS_BRIDGE,separator=SKILLS_SEPARATOR)


def sections(text,pdf_pages=False):
    if pdf_pages:
        markers=list(re.finditer(r'(?m)^\[\[PDF PAGE (\d{4,}) \| ([^\n]+)\]\]\s*$',text))
        if not markers or markers[0].start()!=0:raise ValueError('Missing PDF page markers')
        if [int(m.group(1)) for m in markers]!=list(range(1,len(markers)+1)):raise ValueError('PDF page markers are not sequential')
        return [(f'{m.group(2)} — PDF page {int(m.group(1))}',m.end(),markers[i+1].start() if i+1<len(markers) else len(text)) for i,m in enumerate(markers)]
    # Generic Markdown headings provide useful document structure. Existing
    # indexed sections are left untouched; no reindex is forced.
    headings=list(re.finditer(r'(?m)^#{1,6}[ \t]+([^\n]+)$',text))
    if not headings:return [('Full text',0,len(text))]
    result=[]
    if headings[0].start():result.append(('Introduction',0,headings[0].start()))
    result.extend((m.group(1).strip(),m.start(),headings[i+1].start() if i+1<len(headings) else len(text)) for i,m in enumerate(headings))
    return result


class Skills:
    def __init__(self,path,*,settings=None,initialize=False,import_reader=None):
        self.settings=settings or Configuration(SKILLS_DEFAULTS)
        self.import_reader=import_reader
        self.files=Files(follow_links=False)
        self.path=self.files.select(path)
        self.db=Database(self.path,timeout=self.limit("sqlite_wait_seconds"))
        if initialize:
            self.db.create(script=self.files.read_text(Path(__file__).with_name(SKILLS_SCHEMA_FILE)),parents=True)
        self.validate_database(self.db)
        self.prepare_retrieval()
        self.prepare_content_tags()
        self.prepare_bibliography()
        self.install_catalogue_view()
        self.prepare_missing_book_tags()

    @staticmethod
    def validate_database(database):
        with database.transaction() as tx:
            names={r["name"] for r in tx.inspect()}
            if not {"book","section","paragraph","skills_book_info","skills_passage_info","cdx_paragraph_fts"}.issubset(names):
                raise ValueError("Use a current indexed Skills database, or import text into a fresh one.")
    def limit(self,key):return self.settings.integer(key,minimum=1)
    def notice(self,key,*,observed=None,effect=None):
        return self.settings.limit_notice("Skills",key,SKILLS_REASONS[key],observed=observed,effect=effect)

    def prepare_retrieval(self):
        """Install the additive candidate index; preserve original passages and other existing data."""
        with self.db.transaction(native=True) as db:
            if db.execute(C.SKILLS_RETRIEVAL_STEM_PRESENT).fetchone():return False
        # The existing Database native write transaction owns index creation.
        with self.db.transaction(True,native=True) as db:
            if db.execute(C.SKILLS_RETRIEVAL_STEM_PRESENT).fetchone():return False
            schema=self.files.read_text(Path(__file__).with_name(SKILLS_SCHEMA_FILE))
            Search.execute_index_schema(db,schema.split(C.SKILLS_RETRIEVAL_SCHEMA_BEGIN,1)[1].split(C.SKILLS_RETRIEVAL_SCHEMA_END,1)[0])
            db.execute(C.SKILLS_RETRIEVAL_STEM_REBUILD)
            db.execute(C.SKILLS_RETRIEVAL_STEM_CHECK)
        return True

    def prepare_content_tags(self):
        with self.db.transaction() as tx:
            if tx.query(C.SKILLS_BOOK_TAGS_PRESENT):return False
        with self.db.transaction(True) as tx:
            tx.execute(C.SKILLS_BOOK_TAGS_SCHEMA)
        return True

    def install_catalogue_view(self):
        # Older archives get the same view after tag storage and bibliography
        # columns are present. No data backfill is required to add the view.
        with self.db.transaction() as tx:
            if tx.query(C.SKILLS_CATALOGUE_PRESENT):return
        sql=self.files.read_text(Path(__file__).with_name(C.SKILLS_CATALOGUE_FILE))
        with self.db.transaction(True) as tx:
            tx.execute(sql)

    def prepare_missing_book_tags(self):
        with self.db.transaction() as tx:
            missing=tx.query(C.SKILLS_BOOK_TAGS_MISSING)
        if missing:
            with self.db.transaction(True) as tx:
                for row in tx.query(C.SKILLS_BOOK_TAGS_MISSING):
                    self._index_book_tags(tx,row[C.SKILLS_IMPORT_FIELD_ID])

    @staticmethod
    def _index_book_tags(tx,book_id):
        # Shared lexical ranking over every passage; retain ordered nonredundant
        # candidates so presentation density need not cause re-extraction.
        sql=Search.tag_sql(C.SKILLS_BOOK_TAGS_TEMPLATE,
            stop_words_sql=C.SKILLS_RETRIEVAL_STOP_SQL,user_weight=C.SKILLS_RETRIEVAL_USER_WEIGHT)
        used=set();tags=[]
        for row in tx.stream(sql,(book_id,)):
            words=set(row[C.SKILLS_BOOK_TAG_TERM].split())
            if words-used:
                tags.append(row[C.SKILLS_BOOK_TAG_TERM]);used.update(words)
        tx.execute(C.SKILLS_BOOK_TAGS_UPSERT,(book_id,json.dumps(tags)))
        return tags

    def reindex_book_tags(self,book_id=None):
        with self.db.transaction(True) as tx:
            books=tx.query(C.SKILLS_BOOK_TAG_IDS,(book_id,book_id))
            if book_id is not None and not books:raise ValueError(C.SKILLS_BOOK_TAG_ERR_ID)
            return {row[C.SKILLS_IMPORT_FIELD_ID]:self._index_book_tags(tx,row[C.SKILLS_IMPORT_FIELD_ID]) for row in books}

    def prepare_bibliography(self):
        with self.db.transaction() as tx:
            names={row["name"] for row in tx.query(C.SKILLS_BIBLIO_TABLE_INFO)}
        missing={name:kind for name,kind in C.SKILLS_BIBLIO_COLUMNS.items() if name not in names}
        if missing:
            with self.db.transaction(True) as tx:
                names={row["name"] for row in tx.query(C.SKILLS_BIBLIO_TABLE_INFO)}
                for name,kind in C.SKILLS_BIBLIO_COLUMNS.items():
                    if name not in names:tx.execute(C.SKILLS_BIBLIO_ADD_COLUMN.format(name=name,kind=kind))

    def enrich_bibliography(self,book_id,*,title=None,author=None,lookup=None):
        from Applications.Skills.Bibliography import Bibliography
        with self.db.transaction() as tx:
            row=next(iter(tx.query(C.SKILLS_BIBLIO_SELECT,(book_id,book_id))),None)
        if row is None:raise ValueError(C.SKILLS_BIBLIO_ERROR_MISSING)
        lookup=lookup or Bibliography(self.settings)
        try:
            result=lookup.lookup(title or row["title"],row["original"],author=author)
        except Exception as exc:
            result=dict(subjects=[],description=None,sources=[],status=C.SKILLS_BIBLIO_UNAVAILABLE,errors=[str(exc)])
        with self.db.transaction(True) as tx:
            current=tx.one("book",where={"id":book_id,"sha256":row["sha256"]},
                columns=["bibliographic_subjects","published_description","bibliographic_sources","bibliographic_status"])
            if current is None:raise ValueError(C.SKILLS_BIBLIO_ERROR_MISSING)
            old_subjects=json.loads(current["bibliographic_subjects"] or "[]")
            old_desc=current["published_description"]
            old_sources=json.loads(current["bibliographic_sources"] or "[]")
            ss=old_subjects or result["subjects"];desc=old_desc or result["description"]
            fields=[]
            if not old_subjects and ss:fields.append("subjects")
            if not old_desc and desc:fields.append("description")
            sources=list(old_sources)
            for source in result["sources"]:
                incoming=[f for f in source.get("fields",[]) if f in fields]
                if incoming:
                    item=dict(source,fields=incoming)
                    if item not in sources:sources.append(item)
            status="complete" if ss and desc else "partial" if ss or desc else result["status"]
            if current["bibliographic_status"]==C.SKILLS_BIBLIO_SOURCE_SUMMARY:
                return dict(result,status=C.SKILLS_BIBLIO_SOURCE_SUMMARY)
            tx.execute(C.SKILLS_BIBLIO_UPDATE,(
                json.dumps(ss,ensure_ascii=False) if ss else None,desc,json.dumps(sources,ensure_ascii=False),status,
                book_id,row["sha256"]))
        return dict(result,status=status)

    def book_content_map(self,tag_count=None):
        if tag_count is not None and (type(tag_count) is not int or tag_count<1):
            raise ValueError(C.SKILLS_BOOK_TAG_ERR_COUNT)
        with self.db.transaction() as tx:
            rows=tx.query(C.SKILLS_BIBLIO_MAP)
        for row in rows:
            tags=row[C.SKILLS_BOOK_TAG_FIELD]
            row[C.SKILLS_BOOK_TAG_FIELD]=None if tags is None else json.loads(tags)[:tag_count]
            for field in ("bibliographic_subjects","bibliographic_sources"):
                if row[field] is not None:row[field]=json.loads(row[field])
        return rows

    def content_map(self):
        count=self.settings.get(C.SKILLS_CONTENT_MAP_TAG_COUNT,default=C.SKILLS_DEFAULTS[C.SKILLS_CONTENT_MAP_TAG_COUNT])
        rows=self.book_content_map(count)
        tagged=sum(row["tags"] is not None for row in rows)
        subjects=sum(bool(row["bibliographic_subjects"]) for row in rows)
        described=sum(bool(row["published_description"]) for row in rows)
        lines=[C.SKILLS_CONTENT_MAP_TITLE,
               C.SKILLS_CONTENT_MAP_SUMMARY.format(books=len(rows),tagged=tagged,subjects=subjects,described=described,count=count),
               C.SKILLS_CONTENT_MAP_NAVIGATION]
        for row in rows:
            lines.extend(("",C.SKILLS_CONTENT_MAP_BOOK.format(**row),
                C.SKILLS_CONTENT_MAP_SUBJECTS+("; ".join(row["bibliographic_subjects"] or []) or C.SKILLS_CONTENT_MAP_MISSING),
                C.SKILLS_CONTENT_MAP_DESCRIPTION+(row["published_description"] or C.SKILLS_CONTENT_MAP_MISSING),
                C.SKILLS_CONTENT_MAP_TAGS+("; ".join(row["tags"] or []) or C.SKILLS_CONTENT_MAP_MISSING),
                C.SKILLS_CONTENT_MAP_STATUS+(row["bibliographic_status"] or C.SKILLS_CONTENT_MAP_UNATTEMPTED)))
            sources=[x.get("url") or x.get("title") for x in (row["bibliographic_sources"] or []) if x.get("fields")]
            if sources:lines.append(C.SKILLS_CONTENT_MAP_SOURCES+"; ".join(dict.fromkeys(x for x in sources if x)))
        return dict(title=C.SKILLS_CONTENT_MAP_TITLE.lstrip("# "),body="\n".join(lines),
            document_count=len(rows),tagged_documents=tagged,subjects_available=subjects,
            descriptions_available=described,tag_count=count)

    def search(self,query=C.SKILLS_RETRIEVAL_EMPTY_TEXT,book_id=None,offset=0,limit=None):
        """Indexed reference retrieval; empty query lists documents."""
        if not isinstance(query,str) or len(query)>self.limit(C.SKILLS_RETRIEVAL_QUERY_LIMIT):
            raise ValueError(self.notice(C.SKILLS_RETRIEVAL_QUERY_LIMIT))
        query=query.strip()
        limit=self.limit(C.SKILLS_RETRIEVAL_PAGE_SIZE if query else C.SKILLS_RETRIEVAL_CATALOG_SIZE) if limit is None else limit
        if type(limit) is not int or limit<1 or type(offset) is not int or offset<0:
            raise ValueError(C.SKILLS_RETRIEVAL_ERR_PAGE)
        if not query:
            with self.db.transaction() as db:
                books=db.select(C.SKILLS_RETRIEVAL_CATALOG_VIEW,order_by=C.SKILLS_RETRIEVAL_CATALOG_ORDER,limit=limit+1,offset=offset)
            page=books[:limit];next_offset=offset+limit if len(books)>limit else None
            return dict(books=page,books_truncated=next_offset is not None,next_offset=next_offset,
                next_page=dict(query=query,limit=limit,offset=next_offset) if next_offset is not None else None,notice=SKILLS_NOTICE)
        matches=[];anchors=set();evidence=[];tagged=[]
        with self.db.transaction(native=True) as db:
            if not db.execute(C.SKILLS_RETRIEVAL_STEM_PRESENT).fetchone():
                raise ValueError(C.SKILLS_RETRIEVAL_ERR_STEM)
            rows,actual,bending=Search.indexed_page(db,query,dict(query=query,book_id=book_id,limit=limit+1,offset=offset),
                exact_sql=C.SKILLS_RETRIEVAL_EXACT,stem_sql=C.SKILLS_RETRIEVAL_STEM,recent_sql=C.SKILLS_RETRIEVAL_RECENT)
            page=rows[:limit]
            ids=[r[C.SKILLS_RETRIEVAL_FIELD_ID] for r in page]
            tag_sql=Search.tag_sql(C.SKILLS_RETRIEVAL_TAG_TEMPLATE,stop_words_sql=C.SKILLS_RETRIEVAL_STOP_SQL,
                user_weight=C.SKILLS_RETRIEVAL_USER_WEIGHT)
            tags=dict(db.execute(tag_sql,(json.dumps(ids),)).fetchall())
            for row in page:
                ref=dict(book_id=row[C.SKILLS_RETRIEVAL_FIELD_BOOK_ID],paragraph_id=row[C.SKILLS_RETRIEVAL_FIELD_ID],book_sha256=row[C.SKILLS_RETRIEVAL_FIELD_BOOK_SHA],scope=C.SKILLS_RETRIEVAL_EVIDENCE_SCOPE)
                item=dict(book_id=row[C.SKILLS_RETRIEVAL_FIELD_BOOK_ID],title=row[C.SKILLS_RETRIEVAL_FIELD_TITLE],section=row[C.SKILLS_RETRIEVAL_FIELD_SECTION],paragraph_id=row[C.SKILLS_RETRIEVAL_FIELD_ID],
                    rank=row[C.SKILLS_RETRIEVAL_FIELD_RANK],read_with=ref)
                if actual:
                    sql=C.SKILLS_RETRIEVAL_STEM_HIGHLIGHT if bending else C.SKILLS_RETRIEVAL_EXACT_HIGHLIGHT
                    matched=lexical.matched_words(db,sql,row[C.SKILLS_RETRIEVAL_FIELD_ID],actual,columns=1)
                    anchors.update(matched)
                    item[C.SKILLS_RETRIEVAL_FIELD_MATCHED_FORMS]=sorted(matched)
                    item[C.SKILLS_RETRIEVAL_FIELD_MATCH_KIND]=C.SKILLS_RETRIEVAL_EXACT_KIND if row[C.SKILLS_RETRIEVAL_FIELD_EXACT_MATCH] else C.SKILLS_RETRIEVAL_WORD_FORM
                    sql=C.SKILLS_RETRIEVAL_STEM_EXCERPT if bending else C.SKILLS_RETRIEVAL_EXACT_EXCERPT
                    item[C.SKILLS_RETRIEVAL_FIELD_EXCERPT]=db.execute(sql,(C.SKILLS_RETRIEVAL_SNIPPET_TOKENS,row[C.SKILLS_RETRIEVAL_FIELD_ID],actual)).fetchone()[0]
                    evidence.append((row,ref))
                tag=tags[row[C.SKILLS_RETRIEVAL_FIELD_ID]];tagged.append((C.SKILLS_RETRIEVAL_READY if tag else C.SKILLS_RETRIEVAL_EMPTY,tag))
                matches.append(item)
        def add(leads,label,row,start,end,weight,gap):
            p,ref=row
            Search.add_ranked_lead(leads,label,label,p[C.SKILLS_RETRIEVAL_FIELD_ID],weight,dict(read_with=ref,match=p[C.SKILLS_RETRIEVAL_FIELD_CONTENT][start:end],
                gap=gap,section=p[C.SKILLS_RETRIEVAL_FIELD_SECTION],start_offset=start,end_offset=end))
        leads=Search.nearness_leads(evidence,[],extract=extract,weights=SKILLS_WEIGHTS,add=add,anchors=anchors,text=lambda row:row[0][C.SKILLS_RETRIEVAL_FIELD_CONTENT])
        nearby,total=Search.ranked_leads(leads,limit=limit,evidence_limit=self.limit(C.SKILLS_RETRIEVAL_FIELD_EVIDENCE_COUNT),
            kind=lambda e:e[C.SKILLS_RETRIEVAL_FIELD_READ_WITH][C.SKILLS_RETRIEVAL_FIELD_BOOK_ID])
        overview=Search.tag_overview(tagged,small_page=C.SKILLS_RETRIEVAL_SMALL_PAGE,min_freq=C.SKILLS_RETRIEVAL_MIN_FREQ,
            divisor=C.SKILLS_RETRIEVAL_FREQ_DIVISOR,fallback_limit=limit)
        return dict(matches=matches,content_overview=overview,nearby_keywords=dict(anchors=sorted(anchors),total_leads=total,
            keywords=[dict(keyword=r[C.SKILLS_RETRIEVAL_FIELD_LABEL],frequency=r[C.SKILLS_RETRIEVAL_FIELD_GROUPS],evidence=r[C.SKILLS_RETRIEVAL_FIELD_EVIDENCE]) for r in nearby]),
            next_offset=offset+limit if len(rows)>limit else None,word_bending=dict(method=C.SKILLS_RETRIEVAL_METHOD,mode=C.SKILLS_RETRIEVAL_AUTOMATIC if bending else C.SKILLS_RETRIEVAL_EXACT_KIND,
                query=query,original_terms=sorted(set(lexical.words(query))) if bending else [],
                expanded_forms=sorted(anchors-set(lexical.words(query))) if bending else [],matched_forms=sorted(anchors)),next_page=dict(query=query,book_id=book_id,limit=limit,offset=offset+limit) if len(rows)>limit else None)

    def read(self,book_id,paragraph_id,book_sha256,scope='passage',offset=0):
        if type(book_id) is not int or type(paragraph_id) is not int or book_id<1 or paragraph_id<1:raise ValueError('Invalid book or passage ID. Copy the complete read_with object from a search result.')
        if not isinstance(book_sha256,str) or not re.fullmatch('[0-9a-f]{64}',book_sha256):raise ValueError('Use the book_sha256 returned by skills_document_search.')
        if scope not in ('passage','adjacent','section') or type(offset) is not int or offset<0:raise ValueError('Read scope must be passage, adjacent or section; offset must be a nonnegative integer. Copy read_with from search results.')
        with self.db.transaction() as db:
            row=next(db.stream('''SELECT title AS book,book_sha256 AS sha256,section,section_id,ordinal
                FROM skills_passage_info WHERE paragraph_id=? AND book_id=?''',(paragraph_id,book_id)),None)
            if not row:raise ValueError('Passage not found in that book. Repeat the search and copy read_with from a current result.')
            if row['sha256']!=book_sha256:raise ValueError('Book version changed; repeat the search.')
            if scope=='section':
                rows=db.stream('SELECT text FROM paragraph WHERE section_id=? ORDER BY ordinal',(row['section_id'],))
            else:
                end=row['ordinal']+(1 if scope=='adjacent' else 0)
                rows=db.stream('SELECT text FROM paragraph WHERE section_id=? AND ordinal BETWEEN ? AND ? ORDER BY ordinal',(row['section_id'],row['ordinal'],end))
            text='\n\n'.join(x['text'] for x in rows)
            if offset>len(text):raise ValueError('Offset exceeds passage length.')
            end=min(len(text),offset+self.limit('read_page_chars'))
            return dict(book=row['book'],book_sha256=row['sha256'],section=row['section'],scope=scope,
                        paragraph_id=paragraph_id,text=text[offset:end],offset=offset,
                        next_offset=end if end<len(text) else None,
                        truncated_at_limit=False,notice=SKILLS_NOTICE)

    def prepare_import(self,name,raw):
        """One extraction path for GUI, CLI and MCP imports."""
        suffix=Path(name).suffix.lower()
        if suffix!=C.SKILLS_IMPORT_PDF and suffix not in C.SKILLS_IMPORT_TEXT_SUFFIXES:
            raise ValueError(C.SKILLS_IMPORT_ERR_FORMAT)
        if len(raw)>self.limit(C.SKILLS_IMPORT_INPUT_LIMIT):
            raise ValueError(C.SKILLS_IMPORT_ERR_INPUT)
        report=None
        if suffix==C.SKILLS_IMPORT_PDF:
            from Toolbox.Files.FilesPDF import extract_pdf
            text,report=extract_pdf(raw,passage_chars=self.limit(C.SKILLS_IMPORT_PASSAGE_SIZE),max_bytes=self.limit(C.SKILLS_IMPORT_OUTPUT_LIMIT))
            if not report[C.SKILLS_IMPORT_EXTRACTED_FIELD]:raise ValueError(C.SKILLS_IMPORT_ERR_PDF_TEXT)
            raw=text.encode(C.SKILLS_IMPORT_UTF8)
            pdf_pages=True
        else:
            text=raw.decode(C.SKILLS_IMPORT_UTF8_BOM)
            pdf_pages=text.startswith(C.SKILLS_IMPORT_MARKER)
        if not text.strip():raise ValueError(C.SKILLS_IMPORT_ERR_EMPTY)
        if len(raw)>self.limit(C.SKILLS_IMPORT_OUTPUT_LIMIT):raise ValueError(C.SKILLS_IMPORT_ERR_OUTPUT)
        return raw,pdf_pages,report

    def commit_import(self,name,raw,pdf_pages,title=None,report=None):
        title=Path(name).stem if title is None else title.strip()
        if not title:raise ValueError(C.SKILLS_IMPORT_ERR_TITLE)
        result=self.ingest_bytes(raw,title,pdf_pages=pdf_pages,source_name=Path(name).name)
        with self.db.transaction() as tx:
            book=tx.one(C.SKILLS_IMPORT_BOOK_TABLE,columns=[C.SKILLS_IMPORT_FIELD_TITLE],
                where={C.SKILLS_IMPORT_FIELD_ID:result[C.SKILLS_IMPORT_FIELD_BOOK_ID]})
        result.update(title=book[C.SKILLS_IMPORT_FIELD_TITLE],already_indexed=result.get(C.SKILLS_IMPORT_FIELD_ALREADY_INDEXED,False))
        if report is not None:result[C.SKILLS_IMPORT_FIELD_EXTRACTION]=report
        if self.settings.get(C.SKILLS_BIBLIO_AUTO,default=C.SKILLS_BIBLIO_DEFAULTS[C.SKILLS_BIBLIO_AUTO]) and not result["already_indexed"]:
            try:
                metadata=self.enrich_bibliography(result["book_id"])
                result["bibliographic_status"]=metadata["status"]
                if metadata.get("errors"):result["bibliographic_error"]="; ".join(metadata["errors"])
            except Exception as exc:
                # The document and tags have already committed. A failed
                # optional lookup must not misreport a successful import.
                result["bibliographic_status"]=C.SKILLS_BIBLIO_UNAVAILABLE
                result["bibliographic_error"]=str(exc)
        return result

    def import_file(self,name,raw,title=None):
        prepared,pdf_pages,report=self.prepare_import(name,raw)
        return self.commit_import(name,prepared,pdf_pages,title,report)

    def import_from(self,source,relative_path,title=None):
        if self.import_reader is None or source not in C.SKILLS_IMPORT_SOURCES:
            raise ValueError(C.SKILLS_IMPORT_ERR_SOURCE)
        reader=self.import_reader(source)
        path=reader.safe_path(relative_path)
        relative=path.relative_to(reader.root).as_posix()
        # Reuse the source's existing opened-handle checks and Toolbox bounded read.
        files=Files(root=reader.root,readonly=True,reader=lambda value:reader.open_file(value)[0])
        raw=files.read_bytes(relative,max_bytes=self.limit(C.SKILLS_IMPORT_INPUT_LIMIT))
        return self.import_file(path.name,raw,title)

    def ingest(self,path,title=None,*,pdf_pages=False,source_name=None):
        raw=self.files.read_bytes(path,max_bytes=self.limit("import_bytes"))
        return self.ingest_bytes(raw,title or Path(path).stem,pdf_pages=pdf_pages,source_name=source_name or Path(path).name)

    def ingest_bytes(self,raw,title,*,pdf_pages=False,source_name):
        if len(raw)>self.limit("extracted_bytes"):raise ValueError("Extracted text exceeds configured budget.")
        digest=hashlib.sha256(raw).hexdigest()
        text=raw.decode("utf-8-sig");del raw
        sec=sections(text,pdf_pages)
        with self.db.transaction(True) as tx:
            prev=tx.one("book",where={"sha256":digest})
            if prev:
                if not tx.query(C.SKILLS_BOOK_TAGS_EXISTS,(prev["id"],)):
                    self._index_book_tags(tx,prev["id"])
                return {"already_indexed":True,"book_id":prev["id"]}
            bid=tx.insert("book",dict(title=title,sha256=digest,source_name=source_name,original=text))
            count=0
            for num,(name,start,end) in enumerate(sec):
                sid=tx.insert("section",dict(book_id=bid,ordinal=num,title=name,start=start,end=end))
                for i,(a,b,body) in enumerate(Search.windows(text[start:end])):
                    tx.insert("paragraph",dict(section_id=sid,ordinal=i,start=start+a,end=start+b,text=body));count+=1
            self._index_book_tags(tx,bid)
            del text
            return dict(book_id=bid,sections=len(sec),paragraphs=count,sha256=digest)

    def reindex(self):
        with self.db.transaction(True) as tx:
            tx.execute("INSERT INTO cdx_paragraph_fts(cdx_paragraph_fts) VALUES('rebuild')")
            tx.execute("INSERT INTO cdx_paragraph_fts(cdx_paragraph_fts,rank) VALUES('integrity-check',1)")
            tx.execute(C.SKILLS_RETRIEVAL_STEM_REBUILD)
            tx.execute(C.SKILLS_RETRIEVAL_STEM_CHECK)
        self.reindex_book_tags()

    @property
    def scope(self):
        return hashlib.sha256(os.path.normcase(str(self.path.resolve())).encode("utf-8")).hexdigest()

    def check_scope(self,scope,required=False):
        if (required and scope is None) or (scope is not None and scope!=self.scope):
            raise ValueError("Missing or stale database_scope. Refresh the catalogue or search.")

    def scoped(self,result):
        scope=self.scope
        result["database_scope"]=scope
        if result.get("next_page"):result["next_page"]["database_scope"]=scope
        def walk(value):
            if isinstance(value,dict):
                for key,child in value.items():
                    if key == "read_with" and isinstance(child,dict):child["database_scope"]=scope
                    walk(child)
            elif isinstance(value,list):
                for child in value:walk(child)
        walk(result)
        return result

    def passages_where(self,where="",limit=None,offset=0,database_scope=None):
        self.check_scope(database_scope,offset>0)
        fields="book_id title book_sha256 source_name section_id section paragraph_id ordinal content".split()
        with self.db.transaction() as tx:
            result=tx.filter_page(projection="SELECT "+",".join(fields)+" FROM skills_passage_info",
                fields=fields,where=where,order="book_id,section_id,ordinal,paragraph_id",limit=limit,offset=offset,
                select="book_id,title,book_sha256,source_name,section_id,section,paragraph_id,ordinal,substr(content,1,600) AS excerpt")
        for row in result["matches"]:
            row["link_to_source"]={"tool_call":"skills_document_read","arguments":{**{k:row[k] for k in ("book_id","paragraph_id","book_sha256")},"database_scope":self.scope}}
        return self.scoped(result)

    def service(self,**options):
        server=MCP("Skills")
        instructions=module_instructions(__file__)
        server.build_server(strict_arguments=True,instructions=instructions,**options)
        read=ToolAnnotations(readOnlyHint=True)
        @server.tool(description=C.SKILLS_DESC_SKILLS_DOCUMENT_SEARCH,annotations=read, structured_output=True)
        def skills_document_search(
            query: Annotated[str, Field(description=C.SKILLS_RETRIEVAL_QUERY_DESC)]=C.SKILLS_RETRIEVAL_EMPTY_TEXT,
            book_id: Annotated[int|None, Field(description=C.SKILLS_RETRIEVAL_BOOK_DESC)]=None,
            offset: Annotated[int, Field(description=C.SKILLS_RETRIEVAL_OFFSET_DESC)]=0,
            limit: Annotated[int|None, Field(description=C.SKILLS_RETRIEVAL_LIMIT_DESC)]=None,
            database_scope: Annotated[str|None, Field(description=C.SKILLS_RETRIEVAL_SCOPE_DESC)]=None,
        ) -> dict[str,Any]:
            self.check_scope(database_scope,book_id is not None or offset>0)
            return self.scoped(self.search(query,book_id,offset,limit))

        @server.tool(description=C.SKILLS_DESC_SKILLS_DOCUMENT_READ,annotations=read, structured_output=True)
        def skills_document_read(
            book_id: Annotated[int, Field(description="Copy book_id from a search result's read_with.")],
            paragraph_id: Annotated[int, Field(description="Copy paragraph_id from read_with.")],
            book_sha256: Annotated[str, Field(description="Copy exact book_sha256 from read_with; never invent it.")],
            database_scope: Annotated[str, Field(description="Copy exact database_scope from read_with; refresh search if stale.")],
            scope: Annotated[Literal["passage","adjacent","section"], Field(description="Copy scope from read_with; passage is one paragraph, adjacent includes next paragraph, section reads the whole section.")]='passage',
            offset: Annotated[int, Field(description="Copy offset from read_with when present; for continuation use next_offset with the same locator.")]=0,
        ) -> dict[str,Any]:
            self.check_scope(database_scope,True)
            return self.scoped(self.read(book_id,paragraph_id,book_sha256,scope,offset))
    
    
    
        @server.tool(description=C.SKILLS_DESC_SKILLS_DOCUMENT_SEARCH_SQL_WHERE,annotations=read,structured_output=True)
        def skills_document_search_sql_where(where:Annotated[str,Field(description="Single SQLite WHERE expression over book_id,title,book_sha256,source_name,section_id,section,paragraph_id,ordinal,content; no subqueries or statements.")]="",limit:int|None=None,offset:int=0,database_scope:str|None=None)->dict[str,Any]:
            return self.passages_where(where,limit,offset,database_scope)
        @server.tool(description=C.SKILLS_DESC_CONTENT_MAP,annotations=read,structured_output=True)
        def skills_content_map() -> dict[str,Any]:
            return self.scoped(self.content_map())

        if self.import_reader is not None:
            @server.tool(description=C.SKILLS_IMPORT_TOOL_DESC,annotations=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=True),structured_output=True)
            def skills_document_import(
                source: Annotated[Literal[C.SKILLS_IMPORT_SOURCE_LIBRARY,C.SKILLS_IMPORT_SOURCE_WORKSPACE],Field(description=C.SKILLS_IMPORT_SOURCE_DESC)],
                relative_path: Annotated[str,Field(description=C.SKILLS_IMPORT_PATH_DESC)],
                title: Annotated[str|None,Field(description=C.SKILLS_IMPORT_TITLE_DESC)]=None,
            ) -> dict[str,Any]:
                return self.scoped(self.import_from(source,relative_path,title))
        return server

    def page(self,params):
        query=params.get("query",[""])[0]
        book_id=int(params["book_id"][0]) if "book_id" in params else None
        offset=int(params.get("offset",["0"])[0])
        if "paragraph_id" in params:
            data=self.read(book_id,int(params["paragraph_id"][0]),params["book_sha256"][0],params.get("scope",["passage"])[0],offset)
        else:data=self.search(query,book_id,offset)
        sections=[dict(title="Reference",data=data,options={"expand":True,"links":["book_id","id","paragraph_id","next_offset"]}),
                  dict(title="Content map",data=self.content_map(),options={"expand":True}),
                  dict(title="Search",form={"action":"search","submitLabel":"Search","fields":[{"name":"query","value":query},{"name":"book_id","kind":"number","value":book_id}]}),
                  dict(title="Diagnostics",data={"database_integrity":self.db.verify(),"configuration":self.settings.as_dict()})]
        navigation={"links":{"id":{"param":"book_id","keep":["query"]},"book_id":{"keep":["query"]},"paragraph_id":{"require":["book_id","book_sha256"],"fields":{"book_id":"book_id","book_sha256":"book_sha256"},"set":{"scope":"passage"}},"next_offset":{"param":"offset","keep":["book_id","query","paragraph_id","book_sha256","scope"]}},"forms":{"search":{"fields":["query","book_id"]}}}
        return UI().document("Skills",sections,description="Read-only reference knowledge browser",navigation=navigation)

def import_source(app,source):
    raw=app.files.read_bytes(source,max_bytes=app.limit(C.SKILLS_IMPORT_INPUT_LIMIT))
    return app.import_file(source.name,raw)

if __name__=="__main__":
    launch(Skills,SKILLS_DEFAULTS,namespace="Skills",extra_actions={"import":import_source})
