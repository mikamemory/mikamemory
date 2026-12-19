"""Read-only Unsloth capture into the unified record store.

Only source adapters can create these source_only records. Changed source
messages create immutable historical revisions, never assistant edits.
Source deletions are not propagated: Memory preserves captured evidence.
"""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import json
import sqlite3

from Applications.Memory.UnslothSource import THREAD_VIEW, MESSAGE_VIEW, LazyUnsloth
from Applications.Memory.Memory import dump, utc, allocate_object, conversation_project

def fingerprint(value):
    return sha256(dump(value).encode("utf-8")).hexdigest()

def origin_key(*parts):
    return dump(parts)

def capture_record(store,db,*,kind,key,origin,origin_id,parent,position,created,title,body,identity,metadata,assets):
    prior=db.execute("""SELECT record_id,revision AS current_revision,attributes
        FROM current_base WHERE origin_table=? AND origin_id=?""",(origin,origin_id)).fetchone()
    digest=fingerprint({"title":title,"body":body,"metadata":metadata,"assets":assets})
    if prior and json.loads(prior["attributes"]).get("source_hash")==digest:
        return prior["record_id"],"unchanged"
    now=utc()
    if prior:
        rid=prior["record_id"];revision=prior["current_revision"]+1
        status="revised"
        store.retire(db,rid)
    else:
        project_id=conversation_project(db) if parent is None else db.execute("SELECT project_id FROM record WHERE record_id=?",(parent,)).fetchone()[0]
        rid=allocate_object(db,"record")
        db.execute("""INSERT INTO record(record_id,type,key,project_id,parent_record_id,position,created_utc,
            current_revision,attributes,origin_table,origin_id) VALUES(?,?,?,?,?,?,?,1,?,?,?)""",
            (rid,kind,key,project_id,parent,position,created,dump(identity),origin,origin_id))
        revision=1;status="new"
    attributes={**metadata,"source_hash":digest,"capture_source":"Unsloth"}
    db.execute("""INSERT INTO record_revision(record_revision_id,record_id,revision,title,body,attributes,changed_utc,actor,reason)
        VALUES(?,?,?,?,?,?,?,'source:unsloth',?)""",
        (allocate_object(db,"revision"),rid,revision,title,body,dump(attributes),now,"Initial source capture" if revision==1 else "Source changed; prior capture preserved"))
    for role,raw in assets.items():
        if raw is None:continue
        data=raw.encode("utf-8")
        db.execute("""INSERT INTO record_asset(record_asset_id,record_id,revision,role,data,sha256,media_type,encoding,attributes)
            VALUES(?,?,?,?,?,?,'application/json','utf-8','{}')""",
            (allocate_object(db,"asset"),rid,revision,role,data,sha256(data).hexdigest()))
    store.index(db,rid,revision,title,body)
    if prior:db.execute("UPDATE record SET current_revision=? WHERE record_id=?",(revision,rid))
    return rid,status

def ingest(store,source):
    source=Path(source).resolve(strict=True)
    if source==store.path:raise ValueError("Unsloth source must be a different database.")
    counts=dict(new_threads=0,new_messages=0,revised_messages=0,updated_threads=0)
    # A consistent source snapshot on an independent read-only connection.
    # No ATTACH/write locks on Studio, and no credentials/settings copied.
    with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True)) as src:
        src.row_factory=sqlite3.Row
        # TEMP views are connection-local. Main database is opened mode=ro.
        src.execute(THREAD_VIEW.replace("studio.","main."))
        src.execute(MESSAGE_VIEW.replace("studio.","main."))
        src.execute("PRAGMA query_only=ON")
        src.execute("BEGIN")
        with store.transaction(True) as db:
            for t in src.execute("SELECT * FROM unsloth_threads ORDER BY created,external_id"):
                thread=dict(t);tid=thread["external_id"]
                cid,state=capture_record(store,db,kind="conversation",key=tid,
                    origin="unsloth.chat_threads",origin_id=origin_key(tid),parent=None,position=None,
                    created=thread["created"],title=thread["title"] or tid,body=None,
                    identity={"original_thread_id":tid,"capture_source":"Unsloth"},metadata=thread,assets={})
                if state=="new":counts["new_threads"]+=1
                elif state=="revised":counts["updated_threads"]+=1
                sequence=db.execute("SELECT coalesce(max(position),0) FROM record WHERE parent_record_id=?",(cid,)).fetchone()[0]
                for m in src.execute("SELECT * FROM unsloth_messages WHERE thread_id=? ORDER BY created,external_id",(tid,)):
                    item=dict(m);mid=item["external_id"]
                    raw={k:item.pop(k) for k in ("content_json","metadata_json")}
                    body=item.pop("body").replace("\x00","\ufffd")
                    _,state=capture_record(store,db,kind="turn",key=mid,
                        origin="unsloth.chat_messages",origin_id=origin_key(tid,mid),parent=cid,
                        position=sequence+1,created=item["created"],title=None,body=body,
                        identity={"original_thread_id":tid,"original_message_id":mid,
                            "Role":item["role"],"ParentExternalId":item["parent_id"],"capture_source":"Unsloth"},
                        metadata=item,assets={"unsloth_content_json":raw["content_json"],"unsloth_metadata_json":raw["metadata_json"]})
                    if state=="new":sequence+=1;counts["new_messages"]+=1
                    elif state=="revised":counts["revised_messages"]+=1
    return counts

def synchronization(store,source):
    return LazyUnsloth(store,source,ingest_function=ingest)
