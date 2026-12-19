"""Standalone Memory, using the current unified global-ID schema and API.
Domain rules derived from the checked-out Memory implementation.
Experimental, owner-local; no original application imports.
"""
from __future__ import annotations
# Direct script entry; ordinary imports never modify sys.path.
if not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0,str(_Path(__file__).resolve().parents[2]))

from datetime import datetime,timezone,date
from contextlib import nullcontext,contextmanager
from pathlib import Path
from typing import Any,Annotated
import base64,hashlib,json,sqlite3,uuid
from pydantic import BaseModel,ConfigDict,Field
from Toolbox.Files.Files import Files
from Toolbox.Database.Database import Database
from Toolbox.Configuration.Configuration import Configuration
from Toolbox.MCP.MCP import MCP
from Applications.Instructions import module_instructions
from Toolbox.UI.UI import UI
from Composition.LocalApplication import launch
from Applications.Memory.MemoryDiscovery import refresh_once
from Applications.Memory import constants as C
from Applications.Memory.MemoryWindowSearch import WindowSearch
from Applications.Memory.MemorySearchIndex import materialize_search,flush_dirty,prepare_search_service,install_membership_view
from Applications.Memory.constants import MEMORY_WINDOW_SEARCH_CURSOR, MEMORY_WINDOW_READ_CURSOR, MEMORY_SEARCH_MATERIALIZE_ACTION, MEMORY_CONTEXT_BATCH_KEY, MEMORY_CONTEXT_TARGET_CHARS_KEY, MEMORY_TAG_REFRESH_ACTION, MEMORY_TAG_REFRESH_SCANNED, MEMORY_TAG_REFRESH_PUBLISHED, MEMORY_SEARCH_QUERY_LIMIT_KEY, MEMORY_TEXT_PAGE_CHARS_KEY


# Origin eligibility is independent of mutability. These initial choices are
# catalogue data, not a runtime list of forbidden types.

from Applications.Memory.constants import (
    MEMORY_DEFAULTS, MEMORY_REASONS, MEMORY_READ, MEMORY_WRITE, MEMORY_INITIAL_TYPES,
    MEMORY_SOURCE_TYPES, MEMORY_CANONICAL, MEMORY_FIELDS, MEMORY_CALL,
    MEMORY_NATURAL, MEMORY_PROJECTION, MEMORY_SUMMARY, MEMORY_READ_SECTIONS, MEMORY_PUBLIC_PROVIDERS,
)

from Applications.Memory.constants import (MEMORY_SCHEMA_FILE, MEMORY_VIEWS_FILE, MEMORY_TAG_STATUS_VIEW,
    MEMORY_TAG_STATUS_VIEW_READ, MEMORY_TAG_STATUS_VIEW_DROP, MEMORY_SCHEMA_SEPARATOR)

from Applications.Memory.constants import MEMORY_BOOTSTRAP_FILE
from Applications.Memory.constants import (MEMORY_SEARCH_FIELD_QUERY, MEMORY_SEARCH_FIELD_WINDOW_DATE, MEMORY_SEARCH_FIELD_CONTINUATION, MEMORY_SEARCH_FIELD_PAGE_SIZE, MEMORY_SEARCH_FIELD_PROJECT)

DEFAULTS = MEMORY_DEFAULTS

def seed(tx):
    now=datetime.now(timezone.utc).isoformat()
    tx.execute_many("INSERT INTO record_type(type,title,description,instructions,revision_policy,created_utc,creation_policy) VALUES(?,?,?,?,?,?,?)",
                   ((*row,now,'source_only' if row[0] in MEMORY_SOURCE_TYPES else 'assistant') for row in MEMORY_INITIAL_TYPES))


def require_type(db, type):
    row=db.execute("SELECT type,title,description,instructions,revision_policy,creation_policy FROM record_type WHERE type=?",(type,)).fetchone()
    if row is None:
        raise ValueError(f"Unknown record type {type!r}. This is an internal storage type.")
    return row

def list_types(db):
    return [dict(row) for row in db.execute("SELECT type,title,description,instructions,revision_policy,creation_policy FROM record_type ORDER BY type")]


# Reject partial numbers, versions and ambiguous old record/revision pairs.
def context(text,start,end):
    left=max(0,start-100);right=min(len(text),end+100)
    return ("…" if left else "")+text[left:right]+("…" if right<len(text) else "")

def candidates(text,*,historical=False):
    if not text:return
    seen=[]
    def overlaps(m):
        return any(m.start()<b and m.end()>a for a,b in seen)
    for m in MEMORY_CANONICAL.finditer(text):
        seen.append(m.span())
        yield int(m[1]),None,None,context(text,*m.span())
    for m in MEMORY_FIELDS.finditer(text):
        field=m["field"].lower()
        # Older archives use local record/asset/project IDs. The new exact
        # revision field did not exist in those databases.
        if historical and field!="record_revision_id":continue
        if overlaps(m):continue
        seen.append(m.span())
        kind={"record_id":"record","project_id":"project","record_asset_id":"asset","record_revision_id":"revision"}[field]
        yield int(m["id"]),kind,None,context(text,*m.span())
    if historical:return
    for m in MEMORY_CALL.finditer(text):
        if overlaps(m):continue
        seen.append(m.span())
        yield int(m[1]),None,None,context(text,*m.span())
    for m in MEMORY_NATURAL.finditer(text):
        if overlaps(m):continue
        # A bare "revision 2" means an ordinal, not a global ID.
        kind=m["kind"].lower()
        if kind=="revision":continue
        if m["revision"] and kind in ("asset","project"):continue
        yield int(m["id"]),kind,int(m["revision"]) if m["revision"] else None,context(text,*m.span())

def extract(db,source_record_revision_id,title,body,*,historical=False):
    """Replace the parsed index for one immutable text revision in its write transaction."""
    source=db.execute("SELECT record_id FROM record_revision WHERE record_revision_id=?",(source_record_revision_id,)).fetchone()
    if source is None:raise ValueError("Reference source revision not found.")
    source_record_id=source[0]
    resolved={}
    for text in (title,body):
        for target,kind,ordinal,excerpt in candidates(text,historical=historical):
            obj=db.execute("SELECT kind FROM memory_object WHERE memory_object_id=?",(target,)).fetchone()
            if obj is None:continue
            actual=obj[0]
            if kind in ("asset","revision") and actual!=kind:continue
            if kind in ("record","turn","conversation","document","episode","project"):
                if actual!="record":continue
                if kind in ("turn","conversation","document","episode","project"):
                    row=db.execute("SELECT type FROM record WHERE record_id=?",(target,)).fetchone()
                    if not row or row[0]!=("document" if kind=="episode" else kind):continue
            if ordinal is not None:
                if actual!="record":continue
                row=db.execute("SELECT record_revision_id FROM record_revision WHERE record_id=? AND revision=?",(target,ordinal)).fetchone()
                if not row:continue
                target=row[0]
            # Do not index self mentions; references to earlier revisions are valid.
            if target in (source_record_id,source_record_revision_id):continue
            resolved.setdefault(target,excerpt)
    db.execute("DELETE FROM record_reference WHERE source_record_revision_id=?",(source_record_revision_id,))
    db.executemany("INSERT INTO record_reference(source_record_revision_id,target_id,context) VALUES(?,?,?)",
                   ((source_record_revision_id,target,excerpt) for target,excerpt in resolved.items()))
    return len(resolved)

def index_revision(db,record_id,revision,title,body,*,historical=False):
    row=db.execute("SELECT record_revision_id FROM record_revision WHERE record_id=? AND revision=?",(record_id,revision)).fetchone()
    if row is None:raise ValueError("Reference source revision not found.")
    return extract(db,row[0],title,body,historical=historical)

def backfill(db):
    n=0
    # Cursor streams complete revisions one by one, including conversation turns.
    for rid,title,body in db.execute("SELECT record_revision_id,title,body FROM record_revision ORDER BY record_revision_id"):
        n+=extract(db,rid,title,body,historical=True)
    return n

def dump(v):return json.dumps(v,ensure_ascii=False,allow_nan=False,separators=(",",":"))
def utc():return datetime.now(timezone.utc).isoformat()

def allocate_object(db,kind):
    return db.execute("INSERT INTO memory_object(kind) VALUES(?)",(kind,)).lastrowid

def create_folder(db,name,parent_project_id=None,*,hidden=False,actor="project"):
    if not isinstance(name,str) or not name.strip() or name!=name.strip() or " / " in name:
        raise ValueError("Use a nonempty, trimmed folder name.")
    now=utc()
    project_id=allocate_object(db,"record")
    db.execute("""INSERT INTO record(record_id,type,project_id,created_utc,current_revision,attributes)
        VALUES(?,'project',?,?,1,?)""",(project_id,parent_project_id,now,dump({"hidden":1} if hidden else {})))
    db.execute("""INSERT INTO record_revision(record_revision_id,record_id,revision,title,changed_utc,actor,reason)
        VALUES(?,?,1,?,?,?,'Create project folder')""",(allocate_object(db,"revision"),project_id,name,now,actor))
    index_revision(db,project_id,1,name,None)
    return project_id

def ensure_project(db,name,*,hidden=False):
    if name is None:return None
    if not isinstance(name,str) or not name.strip() or name!=name.strip():
        raise ValueError("Project name must be nonempty and trimmed.")
    row=db.execute("SELECT project_id FROM project WHERE name=?",(name,)).fetchone()
    if row:return row[0]
    parent,sep,leaf=name.rpartition(" / ")
    parent_id=ensure_project(db,parent) if sep else None
    return create_folder(db,leaf,parent_id,hidden=hidden)

def conversation_project(db):
    return ensure_project(db,"Conversations",hidden=True)

def link(id,revision=None,**args):
    return {"tool_call":"memory_document_read","arguments":{"record_id":id,**({"revision":revision} if revision is not None else {}),**args}}

SearchOffset=Annotated[int,Field(ge=0,description="Use next_offset with the same query/types/limit.")]
ReadOffset=Annotated[int,Field(ge=0,description="Copy next_page; characters, bytes or items.")]
Types=Annotated[list[str]|None,Field(description='Optional JSON array of record type names, e.g. ["knowledge","episode"]. Omit to include all types. Use memory_record_types_list to learn what each type covers.')]

class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid")
class Relation(Strict):
    relationship:str=Field(min_length=1,description="Outgoing relationship, e.g. supported_by, derived_from, contradicted_by, related_to.")
    target_record_id:int|None=Field(default=None,description="Record ID of the supporting record.")
    target_revision:int|None=Field(default=None,description="Exact target revision; omitted pins current.")
    first_turn_record_id:int|None=Field(default=None,description="First original turn in target conversation; both endpoints required.")
    last_turn_record_id:int|None=Field(default=None,description="Last original turn in target conversation; ordered endpoints.")
    position:int|None=Field(default=None,description="Relationship order.")
    reference:str|None=Field(default=None,description="External reference if no target_record_id.")
    attributes:dict[str,Any]=Field(default_factory=dict,description="Relationship metadata.")
class Asset(Strict):
    role:str=Field(min_length=1,description="Asset role.")
    data_base64:str=Field(description="Original bytes, base64.")
    media_type:str|None=Field(default=None,description="MIME type if known.")
    encoding:str|None=Field(default=None,description="Original text encoding if applicable.")
    attributes:dict[str,Any]=Field(default_factory=dict,description="Optional asset metadata.")
class Changes(Strict):
    title:str|None=Field(default=None,description="Replacement title.")
    body:str|None=Field(default=None,description="Complete replacement body.")
    attributes:dict[str,Any]|None=Field(default=None,description="Complete replacement metadata.")
    relations:list[Relation]|None=Field(default=None,description="Complete replacement relations; retain still-relevant links.")
    assets:list[Asset]|None=Field(default=None,description="Complete replacement assets.")

class Store:
    def __init__(self,path,*,settings=None,initialize=False):
        self.settings=settings or Configuration(MEMORY_DEFAULTS)
        self.files=Files(follow_links=False)
        self.path=self.files.select(path)
        self.db=Database(self.path,timeout=self.limit("sqlite_wait_seconds"))
        view_script=self.files.read_text(Path(__file__).with_name(MEMORY_VIEWS_FILE))
        if initialize:
            def init(tx):
                seed(tx)
                tx.insert("database_identity",{"database_identity_id":1,"reference_scope":"mika-memory:"+str(uuid.uuid4())})
            self.db.create(script=MEMORY_SCHEMA_SEPARATOR.join((self.files.read_text(Path(__file__).with_name(MEMORY_SCHEMA_FILE)),view_script,MEMORY_TAG_STATUS_VIEW)),initialize=init,parents=True)
        self.scope=self.validate_database(self.db)
        install_membership_view(self)
        self.install_orientation()
        self.install_tag_status_view()
        with self.transaction() as db:
            installed={r[0] for r in db.execute("SELECT name FROM sqlite_schema WHERE type='view'")}
        if not {"memory_recent_info","memory_project_info","memory_knowledge_info","memory_child_info","memory_revision_info","prompt_message_info","prompt_message_metadata","prompt_conversation_info","capture_conversation_base","capture_message_info","capture_conversation_info"}.issubset(installed):
            with self.transaction(True) as db:
                for statement in view_script.split(";"):
                    if statement.strip():db.execute(statement)
        self.install_project_tags()
        self.install_context_history_catalogue()
        self.install_content_map_guide()

    def install_context_history_catalogue(self):
        # Rename only the orientation catalogue. The underlying GMM source
        # record and all its historical revisions retain their identities.
        args=(C.MEMORY_CONTEXT_HISTORY_LEGACY_KEY,C.MEMORY_CONTEXT_HISTORY_KEY)
        def legacy(db):
            return [r for r in db.execute(C.MEMORY_CONTEXT_HISTORY_CATALOGUE_READ,args)
                    if r[C.MEMORY_ORIENTATION_FIELD_KEY]==C.MEMORY_CONTEXT_HISTORY_LEGACY_KEY]
        with self.transaction() as db:
            if not legacy(db):return
        with self.transaction(True) as db:
            if legacy(db):
                db.execute(C.MEMORY_CONTEXT_HISTORY_CATALOGUE_RENAME,
                    (C.MEMORY_CONTEXT_HISTORY_KEY,C.MEMORY_CONTEXT_HISTORY_TITLE,
                     C.MEMORY_CONTEXT_HISTORY_DESCRIPTION,C.MEMORY_CONTEXT_HISTORY_LEGACY_KEY))

    def install_content_map_guide(self):
        def revised(body):
            if body is None:return None
            for old,new in C.MEMORY_CONTENT_MAP_BOOTSTRAP_REPLACEMENTS:
                body=body.replace(old,new)
            return C.MEMORY_DOCUMENT_TOOL_RENAME_PATTERN.sub(lambda match:C.MEMORY_DOCUMENT_TOOL_RENAMES[match[0]],body)

        def changes(db):
            row=db.execute(C.MEMORY_CONTENT_MAP_ROW_SQL,(C.MEMORY_CONTENT_MAP_BOOTSTRAP_KEY,)).fetchone()
            original=row[C.MEMORY_CONTENT_MAP_BOOTSTRAP_FIELD_ORIGINAL]
            body=row[C.MEMORY_CONTENT_MAP_BOOTSTRAP_FIELD_BODY]
            return row,revised(original),revised(body)

        with self.transaction() as db:
            row,original,body=changes(db)
            if (original==row[C.MEMORY_CONTENT_MAP_BOOTSTRAP_FIELD_ORIGINAL]
                    and body==row[C.MEMORY_CONTENT_MAP_BOOTSTRAP_FIELD_BODY]):return
        with self.transaction(True) as db:
            row,original,body=changes(db)
            if original!=row[C.MEMORY_CONTENT_MAP_BOOTSTRAP_FIELD_ORIGINAL]:
                db.execute(C.MEMORY_CONTENT_MAP_BOOTSTRAP_ORIGINAL,(original,C.MEMORY_CONTENT_MAP_BOOTSTRAP_KEY))
            if row[C.MEMORY_CONTENT_MAP_BOOTSTRAP_FIELD_RECORD] is not None and body!=row[C.MEMORY_CONTENT_MAP_BOOTSTRAP_FIELD_BODY]:
                self.update(row[C.MEMORY_CONTENT_MAP_BOOTSTRAP_FIELD_RECORD],row[C.MEMORY_CONTENT_MAP_BOOTSTRAP_FIELD_REVISION],
                    Changes(body=body),C.MEMORY_CONTENT_MAP_BOOTSTRAP_REASON,C.MEMORY_CONTENT_MAP_BOOTSTRAP_ACTOR,self.scope,transaction=db)

    def install_project_tags(self):
        with self.transaction() as db:
            if db.execute(C.MEMORY_PROJECT_TAG_INSTALLED).fetchone():return
        with self.transaction(True) as db:
            for statement in C.MEMORY_PROJECT_TAG_SCHEMA:db.execute(statement)
            db.execute(C.MEMORY_PROJECT_TAG_DESCRIPTION_UPDATE,(C.MEMORY_CONTENT_MAP_DESCRIPTION,C.MEMORY_CONTENT_MAP_KEY,C.MEMORY_CONTENT_MAP_DESCRIPTION))

    def install_tag_status_view(self):
        # The stored view must reflect the current extractor version even
        # on a database created by an earlier release. No idle schema write.
        with self.transaction() as db:
            row=db.execute(MEMORY_TAG_STATUS_VIEW_READ).fetchone()
            if row is not None and row[0]==MEMORY_TAG_STATUS_VIEW:return
        with self.transaction(True) as db:
            row=db.execute(MEMORY_TAG_STATUS_VIEW_READ).fetchone()
            if row is not None and row[0]==MEMORY_TAG_STATUS_VIEW:return
            db.execute(MEMORY_TAG_STATUS_VIEW_DROP)
            db.execute(MEMORY_TAG_STATUS_VIEW)

    def install_orientation(self):
        # Additive upgrade; selection validation remains read-only. Only seed
        # on initial installation, never overwrite a database's catalogue.
        with self.transaction() as db:
            if db.execute("SELECT 1 FROM sqlite_schema WHERE name='orientation' AND type='table'").fetchone():
                if (db.execute(C.MEMORY_CONTENT_MAP_CATALOGUE_EXISTS,(C.MEMORY_CONTENT_MAP_KEY,)).fetchone()
                        and db.execute(C.MEMORY_CONTENT_MAP_COLUMN_SQL,(C.MEMORY_CONTENT_MAP_GENERATED_COLUMN,)).fetchone()):return
        script=self.files.read_text(Path(__file__).with_name("Memory_orientation.sql"))
        original=self.files.read_text(Path(__file__).with_name(MEMORY_BOOTSTRAP_FILE))
        rows=(
            ("bootstrap","Bootstrap","Bootstrap introduces the LLM to its working environment and established practices. You and the LLM can maintain it together. It belongs to this Memory database.","shared",10,"mika-memory","orientation-bootstrap",original,0),
            (C.MEMORY_CONTEXT_HISTORY_KEY,C.MEMORY_CONTEXT_HISTORY_TITLE,C.MEMORY_CONTEXT_HISTORY_DESCRIPTION,"system",20,"good-morning-mika","orientation",None,1),
            ("ip","Intellectual Present","The Intellectual Present is an optional document maintained by the LLM in the selected archive. It carries forward current understanding, interests and open questions when continuity becomes useful. Read-only here.","llm",30,"mika-memory","intellectual-present",None,1),
            ("persistent_attention","Persistent Attention","Things you or the LLM want to encounter at the beginning of every conversation. Keep this concise and remove items when they no longer need attention. You and the LLM can edit it.","shared",40,"mika-memory","persistent-attention","",0),
        )
        with self.transaction(True) as db:
            if not db.execute("SELECT 1 FROM sqlite_schema WHERE name='orientation' AND type='table'").fetchone():
                for statement in script.split(";"):
                    if statement.strip():db.execute(statement)
                db.executemany("INSERT INTO orientation(key,title,description,maintained_by,position,project,record_key,original_body,legacy_fallback) VALUES(?,?,?,?,?,?,?,?,?)",rows)
            if not db.execute(C.MEMORY_CONTENT_MAP_COLUMN_SQL,(C.MEMORY_CONTENT_MAP_GENERATED_COLUMN,)).fetchone():
                db.execute(C.MEMORY_CONTENT_MAP_ADD_COLUMN)
                db.execute(C.MEMORY_CONTENT_MAP_DROP_VIEW)
                for statement in script.split(";"):
                    if statement.strip().startswith(C.MEMORY_CONTENT_MAP_VIEW_PREFIX):db.execute(statement)
            db.execute(C.MEMORY_CONTENT_MAP_CATALOGUE_INSERT,C.MEMORY_CONTENT_MAP_ROW)

    @staticmethod
    def validate_database(database):
        with database.transaction(native=True) as db:
            if not db.execute("SELECT 1 FROM pragma_table_info('record_revision') WHERE name='record_revision_id'").fetchone():
                raise ValueError("Memory database requires global revision IDs; use the migrated database or migration procedure.")
            if not db.execute("SELECT 1 FROM sqlite_schema WHERE name='record_type' AND type='table'").fetchone():
                raise ValueError("Registered record type catalogue required")
            if not db.execute("SELECT 1 FROM sqlite_schema WHERE name='record_reference' AND type='table'").fetchone():
                raise ValueError("Memory database requires automatic-reference migration.")
            if not db.execute("SELECT 1 FROM sqlite_schema WHERE name='import_provenance' AND type='table'").fetchone():
                raise ValueError("Memory database requires import-provenance migration.")
            required={"record_base","current_base","record_version","record_tree","record_info","current_info","record_search_info","project_descendants","asset_catalog","asset_info","object_catalog","reference_link","reference_index","import_provenance_view","archive_Conversations","archive_Messages"}
            if not required.issubset({r[0] for r in db.execute("SELECT name FROM sqlite_schema WHERE type='view'")}):
                raise ValueError("Memory database requires shared read-view migration.")
            if not db.execute("SELECT 1 FROM sqlite_schema WHERE name='project' AND type='view'").fetchone():
                raise ValueError("Memory database requires project-record migration.")
            row=db.execute("SELECT reference_scope FROM database_identity WHERE database_identity_id=1").fetchone()
            if not row:raise ValueError("Memory database identity required")
            db.execute("SELECT record_id,revision,type,body FROM current_record LIMIT 0")
            # Older compatible archives need only the additive PromptLog views.
            db.execute("SELECT Id,ExternalId,Title,Source FROM archive_Conversations LIMIT 0")
            db.execute("SELECT Id,ConversationId,SequenceNumber,Role,CreatedAt,Content FROM archive_Messages LIMIT 0")
            db.execute("SELECT rowid FROM record_fts LIMIT 0")
            return row[0]

    def limit(self,key):return self.settings.integer(key,minimum=1)

    def notice(self,key,*,observed=None,effect=None):
        return self.settings.limit_notice("Memory",key,MEMORY_REASONS[key],observed=observed,effect=effect)

    @contextmanager
    def transaction(self,write=False,*,promptlog=False):
        # Flush affected search owners before the existing write transaction commits.
        with self.db.transaction(write,native=True) as db:
            yield db
            if write:flush_dirty(db)

    def scoped(self,result):
        return dict(result,database_scope=self.scope)
    def check_scope(self,scope):
        if scope is not None and scope!=self.scope:raise ValueError("Reference belongs to a different database")
    def record(self,db,id,revision=None):
        row=db.execute(MEMORY_PROJECTION+" WHERE r.record_id=? AND r.revision=coalesce(?,r.current_revision)",(id,revision)).fetchone()
        if row is None:raise ValueError("Record or revision not found. Use a record_id and optional revision from a search result.")
        return row
    def summary(self,row):
        d={k:row[k] for k in MEMORY_SUMMARY.split(",")}
        return dict(d,read_record=link(row["record_id"],row["revision"],database_scope=self.scope))
    @staticmethod
    def pagination(rows,limit,offset):
        next_offset=Database.next_offset(offset,limit,offset+len(rows))
        return {"more_available":next_offset is not None,"next_offset":next_offset}
    def types(self):
        with self.transaction() as db:
            return self.scoped({"types":list_types(db)})

    def add_relations(self,db,id,revision,relations):
        for r in relations:
            if r.relationship in ('observed_in_capture', 'captured_in_project', 'original_capture_bytes', 'unresolved_import_source', 'legacy_entry_identity', 'imported_from_document'):
                raise ValueError("Import provenance is internal and cannot be added as an intellectual relation.")
            if r.target_record_id is None and not r.reference:raise ValueError("Relation needs a target ID or external reference")
            if r.target_revision is not None and r.target_record_id is None:raise ValueError("Target revision requires a target ID")
            # Pin target revision by default, rather than silently reinterpreting evidence later.
            target=self.record(db,r.target_record_id,r.target_revision) if r.target_record_id is not None else None
            target_revision=target["revision"] if target is not None else None
            if r.first_turn_record_id is not None or r.last_turn_record_id is not None:
                if r.first_turn_record_id is None or r.last_turn_record_id is None or target is None or target["type"]!="conversation":
                    raise ValueError("Evidence range requires a target conversation and both original turn endpoints")
                first,last=(self.record(db,i) for i in (r.first_turn_record_id,r.last_turn_record_id))
                if any(t["type"]!="turn" or t["parent_record_id"]!=r.target_record_id for t in (first,last)):
                    raise ValueError("Evidence range endpoints must be original turns of the target conversation")
                if first["position"] is None or last["position"] is None or first["position"]>last["position"]:
                    raise ValueError("Evidence range must follow the recorded turn order")
            db.execute("""INSERT INTO record_relation(source_record_id,source_revision,target_record_id,target_revision,relationship,
               first_turn_record_id,last_turn_record_id,position,reference,attributes) VALUES(?,?,?,?,?,?,?,?,?,?)""",
               (id,revision,r.target_record_id,target_revision,r.relationship,r.first_turn_record_id,r.last_turn_record_id,r.position,r.reference,dump(r.attributes)))
    def add_assets(self,db,id,revision,assets):
        for a in assets:
            data=base64.b64decode(a.data_base64,validate=True)
            if len(data)>self.limit("direct_write_bytes"):raise ValueError("Asset exceeds configured direct_write_bytes")
            asset_id=allocate_object(db,"asset")
            db.execute("""INSERT INTO record_asset(record_asset_id,record_id,revision,role,data,sha256,media_type,encoding,attributes)
              VALUES(?,?,?,?,?,?,?,?,?)""",(asset_id,id,revision,a.role,data,hashlib.sha256(data).hexdigest(),a.media_type,a.encoding,dump(a.attributes)))
    def index(self,db,id,revision,title,body):
        index_revision(db,id,revision,title,body)
        if (title or "").strip() or (body or "").strip():
            db.execute("INSERT INTO record_fts(rowid,title,body) VALUES(?,?,?)",(id,title,body))
    def retire(self,db,id):
        db.execute("DELETE FROM record_fts WHERE rowid=?",(id,))
    def insert(self,type,key,project,title,body,attributes,parent_record_id,position,relations,assets,reason,actor,*,project_id=None,transaction=None):
        if not type.strip():raise ValueError("Record type must not be blank")
        now=utc()
        with (self.transaction(True) if transaction is None else nullcontext(transaction)) as db:
            definition=require_type(db,type)
            if definition["creation_policy"]!="assistant":
                raise ValueError("This record type is source_only: only original capture/import can create it. Save an episode, document or other assistant-created interpretation linked to the source instead.")
            if project_id is None:
                project_id=ensure_project(db,project)
            elif not db.execute("SELECT 1 FROM project WHERE project_id=?",(project_id,)).fetchone():
                raise ValueError("Project not found")
            if parent_record_id is not None:
                parent=db.execute("SELECT project_id FROM record WHERE record_id=?",(parent_record_id,)).fetchone()
                if parent is None:raise ValueError("Parent record not found")
                project_id=parent[0]
            if key is not None and db.execute("SELECT 1 FROM record WHERE type=? AND project_id IS ? AND key=?",(type,project_id,key)).fetchone():
                raise ValueError("Record key already exists for this type and project")
            if parent_record_id is not None and position is None:
                position=db.execute("SELECT coalesce(max(position),0)+1 FROM record WHERE parent_record_id=?",(parent_record_id,)).fetchone()[0]
            id=allocate_object(db,"record")
            db.execute("""INSERT INTO record(record_id,type,key,project_id,parent_record_id,position,created_utc,current_revision)
                   VALUES(?,?,?,?,?,?,?,1)""",(id,type,key,project_id,parent_record_id,position,now))
            db.execute("""INSERT INTO record_revision(record_revision_id,record_id,revision,title,body,attributes,changed_utc,actor,reason)
                   VALUES(?,?,1,?,?,?,?,?,?)""",(allocate_object(db,"revision"),id,title,body,dump(attributes or {}),now,actor,reason))
            self.add_relations(db,id,1,relations or [])
            self.add_assets(db,id,1,assets or [])
            self.index(db,id,1,title,body)
            return self.scoped(dict(self.summary(self.record(db,id)),created=True))
    def update(self,id,expected_revision,changes,reason,actor,scope,*,transaction=None):
        self.check_scope(scope)
        fields=changes.model_fields_set
        if not fields:raise ValueError("Specify changes")
        if any(getattr(changes,k) is None for k in fields&{"attributes","relations","assets"}):raise ValueError("Use {} or [] to clear; omit unchanged fields")
        with (self.transaction(True) if transaction is None else nullcontext(transaction)) as db:
            row=self.record(db,id);old=row["revision"]
            if expected_revision is not None and old!=expected_revision:raise ValueError(f"Revision conflict: current revision is {old}")
            if require_type(db,row["type"])["revision_policy"]=="immutable":
                raise ValueError("This record type is immutable; insert a separate interpretation linked to it")
            new=old+1
            title=changes.title if "title" in fields else row["title"]
            body=changes.body if "body" in fields else row["body"]
            attributes=dump(changes.attributes) if "attributes" in fields else row["attributes"]
            db.execute("""INSERT INTO record_revision(record_revision_id,record_id,revision,title,body,attributes,changed_utc,actor,reason)
                         VALUES(?,?,?,?,?,?,?,?,?)""",(allocate_object(db,"revision"),id,new,title,body,attributes,utc(),actor,reason))
            if "relations" in fields:self.add_relations(db,id,new,changes.relations)
            else:db.execute("""INSERT INTO record_relation(source_record_id,source_revision,target_record_id,target_revision,relationship,
                  first_turn_record_id,last_turn_record_id,position,reference,attributes)
                  SELECT source_record_id,?,target_record_id,target_revision,relationship,first_turn_record_id,last_turn_record_id,position,reference,attributes
                  FROM record_relation WHERE source_record_id=? AND source_revision=?""",(new,id,old))
            if "assets" in fields:self.add_assets(db,id,new,changes.assets)
            else:
                asset_rows=db.execute("""SELECT role,data,sha256,media_type,encoding,attributes FROM record_asset
                  WHERE record_id=? AND revision=? ORDER BY record_asset_id""",(id,old)).fetchall()
                for asset in asset_rows:
                    db.execute("""INSERT INTO record_asset(record_asset_id,record_id,revision,role,data,sha256,media_type,encoding,attributes)
                      VALUES(?,?,?,?,?,?,?,?,?)""",(allocate_object(db,"asset"),id,new,*asset))
            self.retire(db,id)
            if row['type']!='project':self.index(db,id,new,title,body)
            else:index_revision(db,id,new,title,body)
            db.execute("UPDATE record SET current_revision=? WHERE record_id=?",(new,id))
            return self.scoped(dict(self.summary(self.record(db,id)),previous_revision=old))


    def append_prompt(self, db, conversation_id, role, body, timestamp, *, expected_sequence=None):
        """Append one public message and its search evidence in the caller's write transaction."""
        if not isinstance(conversation_id,str) or not conversation_id.strip() or role not in ("user","assistant") or not isinstance(body,str) or "\x00" in body:
            raise ValueError("Invalid public conversation message.")
        rows=db.execute("""SELECT record_id,project_id FROM record WHERE type='conversation'
            AND key=? AND json_extract(attributes,'$.Source')='PromptLog'""",(conversation_id,)).fetchall()
        if len(rows)>1:raise ValueError("Ambiguous PromptLog conversation.")
        if rows:
            cid=rows[0]["record_id"]
            project_id=rows[0]["project_id"]
        else:
            project_id=conversation_project(db)
            cid=allocate_object(db,"record")
            db.execute("""INSERT INTO record(record_id,type,key,project_id,created_utc,current_revision,attributes)
                VALUES(?,'conversation',?,?,?,1,?)""",
                (cid,conversation_id,project_id,timestamp,dump({"Source":"PromptLog","ExternalId":conversation_id})))
            db.execute("""INSERT INTO record_revision(record_revision_id,record_id,revision,title,attributes,changed_utc,actor,reason)
                VALUES(?,?,1,?,'{}',?,'source:promptlog','Original PromptLog conversation')""",(allocate_object(db,"revision"),cid,conversation_id,timestamp))
            self.index(db,cid,1,conversation_id,None)
        seq=db.execute("SELECT coalesce(max(position),0)+1 FROM record WHERE parent_record_id=? AND type='turn'",(cid,)).fetchone()[0]
        if expected_sequence is not None and seq!=expected_sequence:
            raise ValueError("History sequence collision; no changes committed.")
        key=f"promptlog:{seq}"
        mid=allocate_object(db,"record")
        db.execute("""INSERT INTO record(record_id,type,key,project_id,parent_record_id,position,created_utc,current_revision,attributes)
            VALUES(?,'turn',?,?,?,?,?,1,?)""",
            (mid,key,project_id,cid,seq,timestamp,dump({"Role":role,"Source":"PromptLog","ExternalId":key,"CreatedAt":timestamp})))
        db.execute("""INSERT INTO record_revision(record_revision_id,record_id,revision,body,attributes,changed_utc,actor,reason)
            VALUES(?,?,1,?,'{}',?,'source:promptlog','Original PromptLog capture')""",(allocate_object(db,"revision"),mid,body,timestamp))
        self.index(db,mid,1,None,body)
        # Integrated PromptLog supplies its own write transaction.
        flush_dirty(db)
        return mid


MEMORY_READ_SECTIONS.update(relations=MEMORY_READ_SECTIONS["references"],history=MEMORY_READ_SECTIONS["revisions"])


class MemoryAPI:
    def __init__(self,store:Store):
        self.store=store

    @staticmethod
    def original_bootstrap():
        return Configuration().text(Path(__file__).with_name(MEMORY_BOOTSTRAP_FILE))

    @staticmethod
    def _local(db,id,kind=None):
        if type(id) is not int or id<1:raise ValueError("Use a positive ID returned by Memory.")
        row=db.execute("SELECT kind FROM memory_object WHERE memory_object_id=?",(id,)).fetchone()
        if row is None:raise ValueError("ID not found. Use memory_document_search or memory_project_search.")
        if kind=="project":
            if row["kind"]!="record" or not db.execute("SELECT 1 FROM record WHERE record_id=? AND type='project'",(id,)).fetchone():
                raise ValueError(f"Destination {id} is not a project.")
        elif kind is not None and row["kind"]!=kind:raise ValueError(f"ID must identify a {kind}.")
        return row["kind"],id

    def _cursor(self,tool,**state):
        data={"scope":self.store.scope,"tool":tool,"state":state}
        return base64.urlsafe_b64encode(json.dumps(data,ensure_ascii=False,separators=(",",":")).encode()).decode().rstrip("=")

    def _decode_cursor(self,cursor):
        try:
            if not isinstance(cursor,str) or len(cursor)>self.store.limit("cursor_chars"):raise ValueError()
            d=json.loads(base64.b64decode(cursor+"="*(-len(cursor)%4),altchars=b"-_",validate=True))
            if d["scope"]!=self.store.scope or d["tool"] not in ("project_search","read",MEMORY_WINDOW_SEARCH_CURSOR,MEMORY_WINDOW_READ_CURSOR) or not isinstance(d["state"],dict):raise ValueError()
            return d["tool"],d["state"]
        except (ValueError,TypeError,KeyError,UnicodeError) as error:
            raise ValueError("Invalid continuation. Copy next_page unchanged from the current database.") from error

    def _resume(self,tool,cursor):
        selected,state=self._decode_cursor(cursor)
        if selected!=tool:raise ValueError("Continuation belongs to a different tool.")
        return state

    def _page(self,tool,**state):
        return {"cursor":self._cursor(tool,**state)}

    def _read_page(self,id,rev,section,offset=0,**extra):
        return {"id":id,**self._page("read",id=id,revision=rev,section=section,offset=offset,**extra)}

    @staticmethod
    def _revision_id(db,record_id,revision):
        if record_id is None or revision is None:return None
        row=db.execute("SELECT record_revision_id FROM record_revision WHERE record_id=? AND revision=?",(record_id,revision)).fetchone()
        if row is None:raise ValueError("Referenced revision no longer exists.")
        return row[0]

    def _ref(self,db,local,revision=None):
        result={"record_id":local}
        if revision is not None:
            result.update(revision=revision,record_revision_id=self._revision_id(db,local,revision))
        return result

    def _summary(self,db,row):
        r=dict(row)
        local=r["record_id"]
        out=self._ref(db,local,r.get("revision"))
        for k in ("type","title","project_id","project","position","created_utc","changed_utc","date","speaker","excerpt","rank"):
            if r.get(k) is not None:out[k]=r[k]
        if r.get("parent_record_id") is not None:out["parent_record_id"]=r["parent_record_id"]
        return out

    def initialize(self):
        return self.orientation_documents()

    def _orientation_result(self,db,row,*,include_original=False):
        result={"status":row["status"],"key":row["key"],"title":row["title"],
            "description":row["description"],"maintained_by":row["maintained_by"]}
        if row["record_id"] is not None:
            current=db.execute("SELECT * FROM current_record WHERE record_id=?",(row["record_id"],)).fetchone()
            result.update(self._summary(db,current))
            result["title"]=row["title"]  # display title comes from the catalogue
        if row["status"]=="ok":result["body"]=row["body"] or ""
        result["edit_revision"]=self.store.scope+":"+row["key"]+":"+str(row["record_revision_id"] or row["status"])
        result["revision"]=row["revision"]
        result["modified"]=row["record_id"] is not None and (row["original_body"] is None or row["body"]!=row["original_body"])
        result["editable"]=row["maintained_by"] in ("shared","llm")
        if include_original:result["original_body"]=row["original_body"]
        guidance=C.MEMORY_ORIENTATION_EDITOR_GUIDANCE.get(row[C.MEMORY_ORIENTATION_FIELD_KEY])
        if guidance is not None:
            tool,purpose,when=guidance
            result[C.MEMORY_ORIENTATION_FIELD_MAINTENANCE]={
                C.MEMORY_ORIENTATION_FIELD_TOOL:tool,
                C.MEMORY_ORIENTATION_FIELD_PURPOSE:purpose,
                C.MEMORY_ORIENTATION_FIELD_WHEN_TO_MAINTAIN:when,
                C.MEMORY_ORIENTATION_FIELD_INSTRUCTIONS:C.MEMORY_ORIENTATION_EDITOR_INSTRUCTIONS.format(tool=tool)}
        return result

    def orientation_documents(self,*,include_original=False):
        with self.store.transaction() as db:
            return {row["key"]:self._orientation_result(db,row,include_original=include_original)
                for row in db.execute("SELECT * FROM orientation_current ORDER BY position,key").fetchall()}

    def _orientation_row(self,db,key):
        row=db.execute("SELECT * FROM orientation_current WHERE key=?",(key,)).fetchone()
        if row is None:raise ValueError("Unknown orientation document. Read memory_initialize for available keys.")
        return row

    def _orientation_writable(self,row,actor_kind):
        if row[C.MEMORY_ORIENTATION_FIELD_MAINTAINED_BY] not in (C.MEMORY_ORIENTATION_SHARED,actor_kind):
            raise ValueError(C.MEMORY_ORIENTATION_READONLY_ERROR)
        if row[C.MEMORY_ORIENTATION_FIELD_STATUS]==C.MEMORY_ORIENTATION_AMBIGUOUS:
            raise ValueError(C.MEMORY_ORIENTATION_AMBIGUOUS_ERROR)

    def _save_orientation(self,db,row,body,actor):
        """One persistent write path for public document operations and browser edits."""
        if row[C.MEMORY_ORIENTATION_FIELD_RECORD_ID] is None:
            if row[C.MEMORY_ORIENTATION_FIELD_STATUS]==C.MEMORY_ORIENTATION_MISSING or body!=row[C.MEMORY_ORIENTATION_FIELD_ORIGINAL_BODY]:
                self.store.insert(C.MEMORY_ORIENTATION_RECORD_TYPE,row[C.MEMORY_ORIENTATION_FIELD_RECORD_KEY],row[C.MEMORY_ORIENTATION_FIELD_PROJECT],row[C.MEMORY_ORIENTATION_FIELD_TITLE],
                    body,None,None,None,[],[],C.MEMORY_ORIENTATION_CREATE_REASON,actor,transaction=db)
        elif (row[C.MEMORY_ORIENTATION_FIELD_BODY] or C.MEMORY_ORIENTATION_EMPTY)!=body:
            self.store.update(row[C.MEMORY_ORIENTATION_FIELD_RECORD_ID],row[C.MEMORY_ORIENTATION_FIELD_REVISION],Changes(body=body),
                C.MEMORY_ORIENTATION_UPDATE_REASON,actor,self.store.scope,transaction=db)
        return self._orientation_result(db,self._orientation_row(db,row[C.MEMORY_ORIENTATION_FIELD_KEY]))

    def update_orientation(self,key,body,expected_revision,*,actor,actor_kind="llm",reset=False,legacy_revision=False):
        """Preserve the revision-checked browser and internal edit interface."""
        if not isinstance(body,str):raise ValueError(C.MEMORY_ORIENTATION_BODY_TYPE_ERROR)
        with self.store.transaction(True) as db:
            row=self._orientation_row(db,key)
            current=self._orientation_result(db,row)
            self._orientation_writable(row,actor_kind)
            actual=row["revision"] if legacy_revision else current["edit_revision"]
            if expected_revision!=actual:
                raise ValueError("Orientation document changed; read memory_initialize again.")
            if reset:
                if row["original_body"] is None:raise ValueError("No original text is defined.")
                body=row["original_body"]
            return self._save_orientation(db,row,body,actor)

    def orientation_document(self,key,action=C.MEMORY_ORIENTATION_READ,text=None,target=None):
        """Read or edit the current document without exposing revision mechanics."""
        if action not in C.MEMORY_ORIENTATION_ACTIONS:
            raise ValueError(C.MEMORY_ORIENTATION_ACTION_ERROR)
        needs_text=action in (C.MEMORY_ORIENTATION_APPEND,C.MEMORY_ORIENTATION_REPLACE,C.MEMORY_ORIENTATION_WRITE)
        needs_target=action in (C.MEMORY_ORIENTATION_REPLACE,C.MEMORY_ORIENTATION_REMOVE)
        if ((needs_text and not isinstance(text,str)) or (not needs_text and text is not None)
                or (needs_target and not isinstance(target,str)) or (not needs_target and target is not None)):
            raise ValueError(C.MEMORY_ORIENTATION_ARGUMENT_ERROR)
        if action==C.MEMORY_ORIENTATION_READ:
            with self.store.transaction() as db:
                return self._orientation_result(db,self._orientation_row(db,key))
        with self.store.transaction(True) as db:
            row=self._orientation_row(db,key)
            self._orientation_writable(row,C.MEMORY_ORIENTATION_LLM)
            body=row[C.MEMORY_ORIENTATION_FIELD_BODY] or C.MEMORY_ORIENTATION_EMPTY
            if action==C.MEMORY_ORIENTATION_WRITE:
                revised=text
            elif action==C.MEMORY_ORIENTATION_APPEND:
                if not text:raise ValueError(C.MEMORY_ORIENTATION_APPEND_ERROR)
                separator=C.MEMORY_ORIENTATION_EMPTY
                if body and not body.endswith(C.MEMORY_ORIENTATION_LINE_ENDINGS) and not text.startswith(C.MEMORY_ORIENTATION_LINE_ENDINGS):
                    separator=C.MEMORY_ORIENTATION_CRLF if C.MEMORY_ORIENTATION_CRLF in body else C.MEMORY_ORIENTATION_NEWLINE
                revised=body+separator+text
            else:
                start=body.find(target) if target else -1
                if start<0 or body.find(target,start+1)>=0:
                    raise ValueError(C.MEMORY_ORIENTATION_TARGET_ERROR)
                replacement=text if action==C.MEMORY_ORIENTATION_REPLACE else C.MEMORY_ORIENTATION_EMPTY
                revised=body[:start]+replacement+body[start+len(target):]
            result=self._save_orientation(db,row,revised,C.MEMORY_ORIENTATION_EDITOR_ACTOR)
            return {C.MEMORY_ORIENTATION_FIELD_KEY:result[C.MEMORY_ORIENTATION_FIELD_KEY],C.MEMORY_ORIENTATION_FIELD_TITLE:result[C.MEMORY_ORIENTATION_FIELD_TITLE],
                    C.MEMORY_ORIENTATION_FIELD_STATUS:result[C.MEMORY_ORIENTATION_FIELD_STATUS],C.MEMORY_ORIENTATION_FIELD_ACTION:action,
                    C.MEMORY_ORIENTATION_FIELD_CHANGED:result[C.MEMORY_ORIENTATION_FIELD_REVISION]!=row[C.MEMORY_ORIENTATION_FIELD_REVISION],
                    C.MEMORY_ORIENTATION_FIELD_REVISION:result[C.MEMORY_ORIENTATION_FIELD_REVISION],C.MEMORY_ORIENTATION_FIELD_MAINTENANCE:result[C.MEMORY_ORIENTATION_FIELD_MAINTENANCE]}

    def update_ip(self,body,expected_revision,*,actor):
        # Compatibility with the previously advertised numeric IP revision.
        if expected_revision is not None and (type(expected_revision) is not int or expected_revision<1):
            raise ValueError("Copy ip.revision from memory_initialize; use null only if IP is missing.")
        return self.update_orientation("ip",body,expected_revision,actor=actor,legacy_revision=True)

    def import_bootstrap_override(self,body):
        # Idempotent crash retry: never overwrite a different existing DB edit.
        record=self.orientation_documents()["bootstrap"]
        if record["status"]!="ok":raise ValueError("Bootstrap migration requires an unambiguous bootstrap.")
        if record["body"]==body:return record
        if record["modified"]:raise ValueError("Existing database Bootstrap differs from the legacy settings override; both have been preserved.")
        return self.update_orientation("bootstrap",body,record["edit_revision"],actor="installation-migration",actor_kind="user")

    def context_history(self):
        with self.store.transaction() as db:
            return self._orientation_result(db,self._orientation_row(db,C.MEMORY_CONTEXT_HISTORY_KEY))

    def content_map(self):
        with self.store.transaction() as db:
            return self._orientation_result(db,self._orientation_row(db,C.MEMORY_CONTENT_MAP_KEY))


    @staticmethod
    def _date(value):
        if value is None:return None
        if not isinstance(value,str):raise ValueError("Use YYYY-MM-DD dates.")
        try:d=date.fromisoformat(value)
        except ValueError as error:raise ValueError("Use YYYY-MM-DD dates.") from error
        if d.isoformat()!=value:raise ValueError("Use YYYY-MM-DD dates.")
        return value


    def _project_records(self,query=None,offset=0,*,project_id=None,top_level=False,limit=None):
        if not isinstance(offset,int) or offset<0:raise ValueError("Invalid continuation offset.")
        if query is not None and (not isinstance(query,str) or len(query)>self.store.limit(MEMORY_SEARCH_QUERY_LIMIT_KEY)):raise ValueError("Use a short word or phrase search.")
        query=(query or "").strip() or None
        where=["r.type<>'project'"];args=[]
        with self.store.transaction() as db:
            if project_id is not None:
                where.append("r.project_id IN (SELECT descendant_id FROM project_descendants WHERE ancestor_id=?)" if query else "r.project_id=?");args.append(project_id)
            if top_level:where.append("r.parent_record_id IS NULL")
            cols="r.*"
            joins=""
            if query:
                # Quoted phrases and FTS operators remain available, with a literal fallback for punctuation.
                table="record_fts JOIN record_search_info r ON r.record_id=record_fts.rowid"
                conditions=["record_fts MATCH ?",*where]
                cols+=",record_fts.rank AS rank,substr(snippet(record_fts,-1,'','',' … ',60),1,1000) AS excerpt"
                order="record_fts.rank,r.record_id"
                args=[query,*args]
            else:
                table="memory_recent_info r";conditions=where
                order="date DESC,r.record_id DESC"
            sql=f"SELECT {cols} FROM {table}{joins}"+(" WHERE "+" AND ".join(conditions) if conditions else "")+f" ORDER BY {order} LIMIT ? OFFSET ?"
            try:rows=db.execute(sql,(*args,Database.fetch_limit(limit,extra=1),offset)).fetchall()
            except sqlite3.OperationalError as error:
                if not query or not any(x in str(error).lower() for x in ("fts5","no such column","unterminated")):raise
                args[0]='"'+query.replace('"','""')+'"'
                rows=db.execute(sql,(*args,Database.fetch_limit(limit,extra=1),offset)).fetchall()
            page,next_offset=Database.page_rows(rows,limit,offset)
            matches=[]
            for row in page:
                item={k:v for k,v in dict(row).items() if v is not None}
                item["title"]=item.pop("context_title",item.get("title"))
                item.pop("inherited_title",None);item.pop("source_group",None)
                matches.append(item)
        nxt=self._page("project_search",project_id=project_id,query=query,offset=next_offset,limit=limit) if next_offset is not None else None
        return {"matches":matches,"next_page":nxt}

    @staticmethod
    def _child_item(row):
        item={k:v for k,v in row.items() if v is not None}
        if row["type"]=="turn":item.update(body=row["body"],body_complete=row["body_chars"]<=1500)
        return item

    def _reference_item(self,r,id,rev):
        item={}
        if r["target_id"] is not None:
            item.update(target_id=r["target_id"],record_id=r["target_record_id"],title=r["target_title"],type=r["target_type"])
            if r["target_kind"]=="revision":item["revision"]=r["target_revision"]
        if r["context"] is not None:item["context"]=r["context"]
        if r["record_relation_id"] is not None:
            item["relationship"]=r["relationship"]
            for k in ("reference","first_turn_record_id","last_turn_record_id"):
                if r[k] is not None:item[k]=r[k]
            if r["attributes"]!="{}":
                if len(r["attributes"])<=1000:item["attributes"]=json.loads(r["attributes"])
                else:item["details"]=self._read_page(id,rev,"relation_metadata",record_relation_id=r["record_relation_id"])
        return item

    def _read_section(self,db,local,id,rev,section,offset):
        if section=="referenced_by":return self._incoming(db,(local,id),id,rev,offset)
        if section not in MEMORY_READ_SECTIONS:raise ValueError("Invalid read continuation.")
        view,where,keys,order,formatter=MEMORY_READ_SECTIONS[section]
        values={"local":local,"id":id,"rev":rev}
        size=self.store.limit("page_size")
        result=Database.view_page(db,view,allowed=MEMORY_PUBLIC_PROVIDERS,where=where,params=tuple(values[k] for k in keys),order=order,limit=size,offset=offset)
        format_item={"child":self._child_item,"reference":lambda r:self._reference_item(r,id,rev),None:lambda r:r}[formatter]
        return {"items":[format_item(r) for r in result["items"]],
                "next_page":self._read_page(id,rev,section,offset+size) if result["more"] else None}

    def _incoming(self,db,targets,id,rev,offset):
        marks=",".join("?" for _ in targets)
        rows=db.execute(f"""SELECT source_record_revision_id,target_id,context,record_relation_id,
                   source_record_id AS record_id,source_title AS title,source_revision AS revision,
                   source_type AS type,source_current AS current,relationship,reference,first_turn_record_id,last_turn_record_id
                FROM reference_index WHERE target_id IN ({marks})
                ORDER BY current DESC,source_record_revision_id DESC,record_relation_id,target_id
                LIMIT ? OFFSET ?""",(*targets,self.store.limit('page_size')+1,offset)).fetchall()
        items=[]
        for r in rows[:self.store.limit('page_size')]:
            item={"source_id":r["source_record_revision_id"],"record_id":r["record_id"],"target_id":r["target_id"],
                  "title":r["title"],"type":r["type"],"revision":r["revision"],"current":bool(r["current"])}
            for k in ("context","relationship","reference","first_turn_record_id","last_turn_record_id"):
                if r[k] is not None:item[k]=r[k]
            items.append(item)
        return {"items":items,"next_page":self._read_page(id,rev,"referenced_by",offset+self.store.limit('page_size')) if len(rows)>self.store.limit('page_size') else None}

    def read(self,id:int,cursor=None):
        revision=None;section="record";offset=0;record_relation_id=None
        if cursor is not None:
            state=self._resume("read",cursor)
            if state.get("id")!=id:raise ValueError("Continuation belongs to a different object.")
            revision=state.get("revision");section=state.get("section");offset=state.get("offset");record_relation_id=state.get("record_relation_id")
        if type(offset) is not int or offset<0:raise ValueError("Invalid read continuation.")
        with self.store.transaction() as db:
            kind,local=self._local(db,id)
            size=self.store.limit(MEMORY_TEXT_PAGE_CHARS_KEY)
            if kind=="asset":
                if section=="referenced_by":
                    return {"record_asset_id":id,"section":section,**self._incoming(db,(id,),id,None,offset)}
                if revision is not None or section not in ("record","asset"):raise ValueError("Asset IDs identify exact bytes; no revision is needed.")
                r=db.execute("""SELECT record_asset_id,record_id,revision,role,sha256,media_type,encoding,length(data) byte_count,
                   substr(data,?+1,?) AS chunk FROM record_asset WHERE record_asset_id=?""",(offset,size,local)).fetchone()
                if not r:raise ValueError("Asset not found.")
                d={"record_asset_id":id,"type":"asset","record":self._ref(db,r["record_id"],r["revision"])}
                d.update({k:r[k] for k in ("role","sha256","media_type","encoding","byte_count")})
                d.update(offset=offset,data_base64=base64.b64encode(r["chunk"]).decode("ascii"),
                         next_page=self._read_page(id,None,"asset",offset+size) if offset+size<r["byte_count"] else None)
                if section=="record":
                    incoming=self._incoming(db,(id,),id,None,0)
                    if incoming["items"]:d["referenced_by"]=incoming
                return d
            if kind=="revision":
                selected=db.execute("SELECT record_id,revision FROM record_revision WHERE record_revision_id=?",(local,)).fetchone()
                if selected is None:raise ValueError("Revision not found.")
                if revision is not None and revision!=selected["revision"]:
                    raise ValueError("Continuation belongs to a different revision.")
                local,revision=selected["record_id"],selected["revision"]
            elif kind!="record":raise ValueError("Unsupported memory object.")
            r=self.store.record(db,local,revision);rev=r["revision"]
            revision_id=r["record_revision_id"]
            # Further pages address this exact immutable revision, not a moving current record.
            id=revision_id
            if section in ("children","relations","references","referenced_by","assets","history","revisions"):
                return {"record_id":local,"record_revision_id":revision_id,"revision":rev,"section":section,**self._read_section(db,local,id,rev,section,offset)}
            if section in ("metadata","relation_metadata"):
                if section=="metadata":
                    raw=json.dumps({"attributes":json.loads(r["attributes"]),"identity_attributes":json.loads(r["identity_attributes"]),
                                    "actor":r["actor"],"reason":r["reason"],"origin_table":r["origin_table"],"origin_id":r["origin_id"]},ensure_ascii=False)
                else:
                    row=db.execute("SELECT attributes FROM record_relation WHERE record_relation_id=? AND source_record_id=? AND source_revision=?",(record_relation_id,local,rev)).fetchone()
                    if not row:raise ValueError("Relation not found.")
                    raw=row[0]
                return {"record_id":local,"record_revision_id":revision_id,"revision":rev,"section":section,"text":raw[offset:offset+size],"offset":offset,
                        "next_page":self._read_page(id,rev,section,offset+size,**({"record_relation_id":record_relation_id} if record_relation_id is not None else {})) if offset+size<len(raw) else None}
            if section not in ("record","body"):raise ValueError("Invalid read continuation.")
            body=r["body"];length=len(body or "")
            info=Database.view_one(db,"record_info",allowed=MEMORY_PUBLIC_PROVIDERS,where="record_revision_id=?",params=(revision_id,))
            result={k:v for k,v in info.items() if v is not None}
            attrs=json.loads(r["attributes"]);identity=json.loads(r["identity_attributes"])
            if r["type"]=="turn":
                result["speaker"]=identity.get("Role") or attrs.get("speaker") or identity.get("role") or attrs.get("role")
            result.update(body=None if body is None else body[offset:offset+size],body_chars=length,offset=offset,
                          next_page=self._read_page(id,rev,"body",offset+size) if offset+size<length else None)
            if section=="body":return result
            if attrs or identity or r["actor"] or r["reason"]:
                result["metadata"]=self._read_page(id,rev,"metadata")
            if r["parent_record_id"] is not None:
                result["parent"]=self._ref(db,r["parent_record_id"])
                if r["position"] is not None:
                    for label,sign,order in (("previous","<","DESC"),("next",">","ASC")):
                        neighbor=db.execute(f"""SELECT record_id FROM record WHERE parent_record_id=? AND (position,record_id) {sign} (?,?)
                            ORDER BY position {order},record_id {order} LIMIT 1""",(r["parent_record_id"],r["position"],local)).fetchone()
                        if neighbor:result[label]=self._ref(db,neighbor[0])
            if r["type"]=="project":
                folder=db.execute("SELECT * FROM memory_project_info WHERE project_id=?",(local,)).fetchone()
                if folder is not None:
                    # Historical titles/bodies stay pinned; the path describes current placement.
                    result.update(project_id=local,parent_project_id=folder["parent_project_id"],
                                  name=folder["name"],folder_name=folder["folder_name"],hidden=folder["hidden"],
                                  contents={"tool_call":"memory_project_search","arguments":{"project_name":folder["name"]}})
            for sec in ("children","references","referenced_by","assets","revisions"):
                data=self._read_section(db,local,id,rev,sec,0)
                if data["items"]:
                    result[sec]=data
            return result



    def _relations(self,db,relations):
        if relations is None:return None
        result=[]
        for r in relations:
            fields=r.model_dump()
            for k in ("target_record_id","first_turn_record_id","last_turn_record_id"):
                if fields[k] is not None:fields[k]=self._local(db,fields[k],"record")[1]
            result.append(Relation(**fields))
        return result

    def insert(self,title,body,relations=None,assets=None,*,project_id=None,actor):
        if not isinstance(title,str) or not title.strip():raise ValueError("A meaningful title is required.")
        with self.store.transaction() as db:
            if project_id is not None:self._local(db,project_id,"project")
            rel=self._relations(db,relations)
        result=self.store.insert('document',None,None,title,body,None,None,None,rel,assets,None,actor,project_id=project_id)
        with self.store.transaction() as db:
            count=db.execute("SELECT count(*) FROM record_reference WHERE source_record_revision_id=?",(result["record_revision_id"],)).fetchone()[0]
            return dict(self._summary(db,result),created=True,references_detected=count)

    def update(self,record_id,body,*,actor):
        with self.store.transaction() as db:self._local(db,record_id,"record")
        result=self.store.update(record_id,None,Changes(body=body),None,actor,self.store.scope)
        with self.store.transaction() as db:
            count=db.execute("SELECT count(*) FROM record_reference WHERE source_record_revision_id=?",(result["record_revision_id"],)).fetchone()[0]
            return dict(self._summary(db,result),references_detected=count,previous_revision=result["previous_revision"],
                        previous_record_revision_id=self._revision_id(db,record_id,result["previous_revision"]))

    def project_search(self,project_name=None,query=None,cursor=None,limit=None):
        project_id=None;offset=0
        if cursor is not None:
            if project_name is not None or query is not None or limit is not None:raise ValueError("Copy next_page unchanged.")
            state=self._resume("project_search",cursor)
            if set(state)-{"project_id","query","offset","limit"}:raise ValueError("Invalid project continuation.")
            project_id,query,offset=state.get("project_id"),state.get("query"),state.get("offset",0)
            limit=state.get("limit")
        if type(offset) is not int or offset<0:raise ValueError("Invalid continuation offset.")
        with self.store.transaction() as db:
            if project_name is not None:
                row=db.execute("SELECT project_id FROM project WHERE name=?",(project_name,)).fetchone()
                if row is None:raise ValueError("Project not found. Call memory_project_search() to list folders; use the exact name.")
                project_id=row[0]
            if project_id is not None:
                row=db.execute(C.MEMORY_PROJECT_TAG_INFO,(project_id,)).fetchone()
                if row is None:raise ValueError("Project not found.")
                info=dict(row)
                children=[dict(p) for p in db.execute(C.MEMORY_PROJECT_TAG_CHILDREN,(project_id,))]
            else:
                rows=db.execute(C.MEMORY_PROJECT_TAG_LIST,(query,query,Database.fetch_limit(limit,extra=1),offset)).fetchall()
                page,next_offset=Database.page_rows(rows,limit,offset)
                return {"projects":[dict(r) for r in page],
                        "next_page":self._page("project_search",query=query,offset=next_offset,limit=limit) if next_offset is not None else None}
        result=self._project_records(query=query,offset=offset,project_id=project_id,top_level=not bool((query or "").strip()),limit=limit)
        return {"project":info,"subprojects":children,**result}

    def project_create(self,name,*,actor="project"):
        if not isinstance(name,str) or not name.strip() or name!=name.strip():
            raise ValueError("Use a nonempty, trimmed name or folder path.")
        parent,sep,leaf=name.rpartition(" / ")
        if not leaf.strip() or leaf!=leaf.strip() or leaf.casefold()=="conversations":
            raise ValueError("Use a valid folder name; Conversations is reserved.")
        with self.store.transaction(True) as db:
            if db.execute("SELECT 1 FROM project WHERE name=?",(name,)).fetchone():
                raise ValueError("Project already exists. Use memory_project_search to find it.")
            parent_id=None
            if sep:
                row=db.execute("SELECT project_id FROM project WHERE name=?",(parent,)).fetchone()
                if not row:raise ValueError("Parent folder does not exist. Create it first.")
                parent_id=row[0]
            pid=create_folder(db,leaf,parent_id,actor=actor)
            return dict(db.execute("SELECT * FROM memory_project_info WHERE project_id=?",(pid,)).fetchone())

    def project_rename(self,project_id,name,*,actor="project"):
        if not isinstance(name,str) or not name.strip() or name!=name.strip() or " / " in name or name.casefold()=="conversations":
            raise ValueError("Use a nonempty folder name, not a path; Conversations is reserved.")
        with self.store.transaction() as db:
            self._local(db,project_id,"project")
            row=db.execute("SELECT * FROM memory_project_info WHERE project_id=?",(project_id,)).fetchone()
            if row["hidden"]:raise ValueError("The default Conversations folder cannot be renamed.")
            if row["folder_name"]==name:return dict(row)
            if db.execute("SELECT 1 FROM project WHERE parent_project_id IS ? AND folder_name=? AND project_id<>?",(row["parent_project_id"],name,project_id)).fetchone():
                raise ValueError("A folder already has that name in this destination.")
            revision=row["revision"]
        try:self.store.update(project_id,revision,Changes(title=name),"Rename project folder",actor,self.store.scope)
        except sqlite3.IntegrityError as e:raise ValueError(str(e)) from None
        with self.store.transaction() as db:return dict(db.execute("SELECT * FROM memory_project_info WHERE project_id=?",(project_id,)).fetchone())

    def project_assign(self,project_id,source_id):
        with self.store.transaction(True) as db:
            if project_id is not None:
                if not db.execute("SELECT 1 FROM record WHERE record_id=? AND type='project'",(project_id,)).fetchone():
                    raise ValueError(f"Destination {project_id} is not a project.")
            obj=db.execute("SELECT kind FROM memory_object WHERE memory_object_id=?",(source_id,)).fetchone()
            if not obj:raise ValueError(f"Source {source_id} does not exist.")
            if obj["kind"]!="record":raise ValueError("Source is a revision or asset. Assign its containing record instead.")
            r=db.execute("SELECT type,parent_record_id,project_id FROM record WHERE record_id=?",(source_id,)).fetchone()
            if r is None:raise ValueError(f"Source {source_id} does not exist.")
            if r["parent_record_id"] is not None:
                raise ValueError("Move the containing record, not its individual children.")
            target=conversation_project(db) if project_id is None and r["type"]=="conversation" else project_id
            try:
                # Conversation capture descendants share the folder; project descendants
                # keep their own parent IDs. The database guards destination and cycles.
                db.execute("""WITH RECURSIVE subtree(record_id) AS (
                    SELECT ? UNION SELECT r.record_id FROM record r JOIN subtree t ON r.parent_record_id=t.record_id)
                    UPDATE record SET project_id=? WHERE record_id IN (SELECT record_id FROM subtree)""",(source_id,target))
            except sqlite3.IntegrityError as e:raise ValueError(str(e)) from None
            return {"record_id":source_id,"project_id":target}

class Memory(Store):
    def service(self,**options):
        return build_service(self,**options)

    def page(self,params):
        api=MemoryAPI(self)
        engine=WindowSearch(api)
        query=params.get("query",[""])[0]
        ident=int(params["id"][0]) if "id" in params else None
        cursor=params.get("cursor",[None])[0]
        if cursor:
            tool,state=api._decode_cursor(cursor)
            if tool==MEMORY_WINDOW_READ_CURSOR:data=engine.read_window(ident if ident is not None else state["id"],cursor)
            elif tool=="read":data=api.read(ident if ident is not None else state["id"],cursor)
            else:
                if ident is not None:raise ValueError("Unexpected object ID for continuation.")
                data={MEMORY_WINDOW_SEARCH_CURSOR:engine.search,"project_search":api.project_search}[tool](cursor=cursor)
        elif ident is not None:data=api.read(ident)
        elif "project_name" in params:data=api.project_search(project_name=params["project_name"][0],query=query or None,limit=self.limit("page_size"))
        else:data=engine.search(query or None)
        sections=[dict(title="Memory",data=data,options={"expand":True,"links":["record_id","record_revision_id","record_asset_id","project_id","id","cursor","project_name"]}),
            dict(title="Search",form={"action":"search","submitLabel":"Search","fields":[{"name":"query","value":query}]}),
            dict(title="Projects",data=api.project_search(limit=self.limit("page_size")),options={"expand":True,"links":["project_id","cursor","project_name"]}),
            dict(title="Diagnostics",data={"database_integrity":self.db.verify(),"configuration":self.settings.as_dict()})]
        navigation={"links":{**{k:{"param":"id"} for k in ("record_id","record_revision_id","record_asset_id","project_id","id")},"cursor":[{"require":["id"],"fields":{"id":"id"}},{}],"project_name":{}},"forms":{"search":{"fields":["query"]}}}
        return UI().document("Memory",sections,description="Read-only unified record browser",navigation=navigation)

def build_service(core,**options):
    prepare_search_service(core)
    from Applications.Memory.MemoryContentMap import refresh_content_map
    refresh_content_map(core)
    api=MemoryAPI(core)
    window_api=WindowSearch(api)
    server=MCP("Memory")
    server.build_server(strict_arguments=True,instructions=module_instructions(__file__),**options)
    @server.tool(annotations=MEMORY_READ,structured_output=True)
    def memory_initialize()->dict[str,Any]:
        """Read all orientation documents in the selected database, including Bootstrap, Content Map, Context History, Intellectual Present and Persistent Attention. Use at conversation start; attend to Persistent Attention every time. Each editable document includes its own maintenance guide. Missing optional documents are reported."""
        return api.initialize()

    @server.tool(annotations=MEMORY_WRITE,structured_output=True)
    def memory_bootstrap(action:Annotated[str,Field(description=C.MEMORY_ORIENTATION_ACTION_FIELD)]=C.MEMORY_ORIENTATION_READ,
                         text:Annotated[str|None,Field(description=C.MEMORY_ORIENTATION_TEXT_FIELD)]=None,
                         target:Annotated[str|None,Field(description=C.MEMORY_ORIENTATION_TARGET_FIELD)]=None)->dict[str,Any]:
        """How do I use my capabilities? Read or maintain the shared Bootstrap. Defaults to read; append, replace, remove and write edit the current document atomically. Read returns its maintenance guide. Revision history is automatic."""
        return api.orientation_document(C.MEMORY_ORIENTATION_BOOTSTRAP_KEY,action,text,target)

    @server.tool(annotations=MEMORY_WRITE,structured_output=True)
    def memory_intellectual_present(action:Annotated[str,Field(description=C.MEMORY_ORIENTATION_ACTION_FIELD)]=C.MEMORY_ORIENTATION_READ,
                                    text:Annotated[str|None,Field(description=C.MEMORY_ORIENTATION_TEXT_FIELD)]=None,
                                    target:Annotated[str|None,Field(description=C.MEMORY_ORIENTATION_TARGET_FIELD)]=None)->dict[str,Any]:
        """Where are we in our thinking? Read or maintain the optional Intellectual Present. Use when sustained context makes continuity useful, not routinely. Defaults to read; append, replace, remove and write edit the current document atomically. Read returns its maintenance guide. Revision history is automatic."""
        return api.orientation_document(C.MEMORY_ORIENTATION_IP_KEY,action,text,target)

    @server.tool(annotations=MEMORY_WRITE,structured_output=True)
    def memory_persistent_attention(action:Annotated[str,Field(description=C.MEMORY_ORIENTATION_ACTION_FIELD)]=C.MEMORY_ORIENTATION_READ,
                                    text:Annotated[str|None,Field(description=C.MEMORY_ORIENTATION_TEXT_FIELD)]=None,
                                    target:Annotated[str|None,Field(description=C.MEMORY_ORIENTATION_TARGET_FIELD)]=None)->dict[str,Any]:
        """What must not escape our attention? Read or maintain Persistent Attention jointly with the user. Keep only things worth encountering at every conversation start. Defaults to read; append, replace, remove and write edit the current document atomically. Read returns its maintenance guide. Revision history is automatic."""
        return api.orientation_document(C.MEMORY_ORIENTATION_ATTENTION_KEY,action,text,target)

    @server.tool(annotations=MEMORY_READ,structured_output=True)
    def memory_content_map()->dict[str,Any]:
        """What do we know? Retrieve the current automatically maintained Content Map without reloading the other orientation documents. Shows available projects and subject tags; no search or generation is performed. Use memory_project_search, memory_document_search and memory_document_read to explore original content and evidence."""
        return api.content_map()
    
    @server.tool(annotations=MEMORY_READ,structured_output=True)
    def memory_context_history()->dict[str,Any]:
        """How did we arrive here? Retrieve the current automatically maintained Context History: historical context from previous work, conversations and experiences. Read-only; no search or generation is performed. Original evidence remains available through memory_document_search and memory_document_read."""
        return api.context_history()

    @server.tool(annotations=MEMORY_READ,structured_output=True)
    def memory_document_search(query:Annotated[str|None,Field(description=MEMORY_SEARCH_FIELD_QUERY)]=None,
                      date_from:Annotated[str|None,Field(description=MEMORY_SEARCH_FIELD_WINDOW_DATE)]=None,
                      date_to:Annotated[str|None,Field(description=MEMORY_SEARCH_FIELD_WINDOW_DATE)]=None,
                      cursor:Annotated[str|None,Field(description=MEMORY_SEARCH_FIELD_CONTINUATION)]=None,
                       limit:Annotated[int|None,Field(gt=0,description=MEMORY_SEARCH_FIELD_PAGE_SIZE)]=None,
                       project_id:Annotated[int|None,Field(gt=0,description=MEMORY_SEARCH_FIELD_PROJECT)]=None)->dict[str,Any]:
        """Search documents and other stored records, including distinct conversation windows; omit query for recent activity. FTS5 expressions are accepted. Includes content overview with tag coverage and nearby keywords. Follow read_window with memory_document_read for exact original turns; ordinary records use read. Copy next_page unchanged. Plain alphabetic terms automatically match grammatical word forms; explicit quotes and FTS syntax use exact matching. Word-bending metadata reports actual forms on the result page."""
        return window_api.search(query,date_from,date_to,cursor,limit,project_id)
    
    @server.tool(annotations=MEMORY_READ,structured_output=True)
    def memory_document_read(id:Annotated[int,Field(gt=0,strict=True,description="Global record_id, record_revision_id, record_asset_id or project_id returned by Memory.")],
                    cursor:Annotated[str|None,Field(description="For more content or related items, copy returned arguments unchanged.")]=None)->dict[str,Any]:
        """Read documents, conversations, individual turns, projects, evidence and assets by global ID: record_id gives current text; record_revision_id gives exact historical text. Includes dated revision IDs, outgoing references, incoming references, messages or asset bytes. Follow next_page for more."""
        if cursor is not None and api._decode_cursor(cursor)[0]==MEMORY_WINDOW_READ_CURSOR:
            return window_api.read_window(id,cursor)
        return api.read(id,cursor)
    
    @server.tool(annotations=MEMORY_WRITE,structured_output=True)
    def memory_document_create(title:Annotated[str,Field(min_length=1,description="Meaningful searchable title.")],
                      body:Annotated[str,Field(description="Complete text.")])->dict[str,Any]:
        """Save a new unassigned document and return its record_id. To place it in a project, call memory_project_assign with source_id set to that record_id and project_id from memory_project_search or memory_project_create. If assignment fails, the document still exists; retry assignment, not insertion. Explicit ID references in text, e.g. [ref:123], are stored automatically. Search first; update instead of duplicating."""
        actor="local-owner"
        return api.insert(title,body,actor=actor)
    
    @server.tool(annotations=MEMORY_WRITE,structured_output=True)
    def memory_document_update(record_id:Annotated[int,Field(gt=0,strict=True,description="Record ID to revise.")],
                      body:Annotated[str,Field(description="Complete replacement text.")])->dict[str,Any]:
        """Revise a record's body. Creates a new revision and detects its explicit ID references, e.g. [ref:123]. Earlier content, evidence and assets remain available."""
        actor="local-owner"
        return api.update(record_id,body,actor=actor)
    
    @server.tool(annotations=MEMORY_READ,structured_output=True)
    def memory_project_search(project_name:Annotated[str|None,Field(description="Exact project name. Omit to list projects.")]=None,
                       query:Annotated[str|None,Field(description="Search words inside the project. Omit to list its contents.")]=None,
                       cursor:Annotated[str|None,Field(description="Copy next_page for more results.")]=None,
                       limit:Annotated[int|None,Field(gt=0,description="Optional number of results; omit for all matches in the current scan batch.")]=None)->dict[str,Any]:
        """List project folders, list a named project's records, or search text within that project. Returns project_id and record_id values. Project content_tags describe the entire subtree and do not depend on the query or page; null means not yet generated."""
        return api.project_search(project_name,query,cursor,limit)
    
    @server.tool(annotations=MEMORY_WRITE,structured_output=True)
    def memory_project_create(name:Annotated[str,Field(min_length=1,description="New folder name or full path under an existing folder.")])->dict[str,Any]:
        """Create an empty folder. Use a name for a root folder or an existing parent path plus / and a new name. Returns project_id."""
        actor="local-owner"
        return api.project_create(name,actor=actor)
    
    @server.tool(annotations=MEMORY_WRITE,structured_output=True)
    def memory_project_rename(project_id:Annotated[int,Field(gt=0,strict=True,description="Project ID from memory_project_search.")],
                       name:Annotated[str,Field(min_length=1,description="New folder name.")])->dict[str,Any]:
        """Rename a folder. Creates a name revision; its ID and contents stay unchanged, and descendant paths update automatically."""
        actor="local-owner"
        return api.project_rename(project_id,name,actor=actor)
    
    @server.tool(annotations=MEMORY_WRITE,structured_output=True)
    def memory_project_assign(project_id:Annotated[int|None,Field(gt=0,strict=True,description="Destination project ID, or null to remove from a project.")],
                                source_id:Annotated[int,Field(gt=0,strict=True,description="ID of the record or project to move.")])->dict[str,Any]:
        """Assign an existing record or project folder to a destination project. Use source_id=record_id returned by memory_document_create or an existing record/project ID, and project_id from memory_project_search or memory_project_create. Changes membership, not the document body. Null removes assignment (conversations return to their default folder). Invalid destinations and circular folders are rejected; conversations move with their turns."""
        return api.project_assign(project_id,source_id)
    
    
    
    return server

def import_capture(core,source):
    """Owner-local explicit public message import; all messages commit together."""
    data=core.files.read_json(source)
    if not isinstance(data,list) or not data:raise ValueError("Expected public message objects.")
    with core.transaction(True) as tx:
        ids=[core.append_prompt(tx,row["conversation_id"],row["role"],row["body"],row["timestamp"],expected_sequence=row.get("sequence")) for row in data]
    return {"record_ids":ids}

def refresh_index(core):
    report={}
    scanned,published=refresh_once(core,limit=core.limit(MEMORY_CONTEXT_BATCH_KEY),target_chars=core.limit(MEMORY_CONTEXT_TARGET_CHARS_KEY),report=report)
    report.update({MEMORY_TAG_REFRESH_SCANNED:scanned,MEMORY_TAG_REFRESH_PUBLISHED:published})
    return report

if __name__=="__main__":
    launch(Memory,MEMORY_DEFAULTS,namespace="Memory",extra_actions={"import":import_capture},maintenance_actions={MEMORY_TAG_REFRESH_ACTION:refresh_index,MEMORY_SEARCH_MATERIALIZE_ACTION:materialize_search})
