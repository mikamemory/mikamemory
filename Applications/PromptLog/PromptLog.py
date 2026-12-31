"""Standalone PromptLog or explicitly selected direct Memory capture."""
from __future__ import annotations

# Direct script entry; ordinary imports never modify sys.path.
if not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0,str(_Path(__file__).resolve().parents[2]))

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from Toolbox.Files.Files import Files
from Toolbox.Database.Database import Database
from Toolbox.Configuration.Configuration import Configuration
from Toolbox.Search.Search import Search
from Toolbox.MCP.MCP import MCP
from Applications.Instructions import module_instructions
from Toolbox.UI.UI import UI
from Composition.LocalApplication import  launch
from mcp.types import ToolAnnotations

from Applications.PromptLog.constants import (
    PROMPTLOG_SOURCE, PROMPTLOG_FIELDS, PROMPTLOG_DEFAULTS,
)

from Applications.PromptLog.constants import (
    PROMPTLOG_SCHEMA_FILE, PROMPTLOG_PAGE_SETTING, PROMPTLOG_FIRST_PAGE,
    PROMPTLOG_INVALID_PAGE, PROMPTLOG_CONVERSATION_FILTER, PROMPTLOG_PAGE_SQL,
    PROMPTLOG_MESSAGE_VIEW, PROMPTLOG_ID_FIELD, PROMPTLOG_SEQUENCE_FIELD,
    PROMPTLOG_CONVERSATION_FIELD,
    PROMPTLOG_NEWER_COUNT_SQL, PROMPTLOG_SAVE_DESCRIPTION,
    PROMPTLOG_COUNT_DESCRIPTION, PROMPTLOG_READ_DESCRIPTION,
)

DEFAULTS = PROMPTLOG_DEFAULTS

def utc():return datetime.now(timezone.utc).isoformat(timespec="microseconds")

class PromptLog:
    def __init__(self,path,*,settings=None,initialize=False,runtime=None):
        self.settings=settings or Configuration(PROMPTLOG_DEFAULTS)
        self.files=Files(follow_links=False)
        self.path=self.files.select(path)
        self.db=Database(self.path,timeout=self.limit("sqlite_wait_seconds"),
                         configure=lambda db,write:db.create_function("casefold",1,lambda s:(s or "").casefold(),deterministic=True))
        if runtime is None and self.settings.get("integrated_memory") is True:
            from Applications.Memory.Memory import Store
            runtime=Store(self.path)
        self.runtime=runtime
        if runtime is not None:
            if initialize or Path(runtime.path).resolve()!=self.path.resolve():
                raise ValueError("Select an existing, matching experimental Memory database.")
            self.db=runtime.db
            with self.db.transaction() as tx:tx.query("SELECT * FROM prompt_message_info LIMIT 0")
            return
        if initialize:
            self.db.create(script=self.files.read_text(Path(__file__).with_name(PROMPTLOG_SCHEMA_FILE)),
                           validate=self.validate,parents=True)
        self.validate_database(self.db)

    @classmethod
    def validate_database(cls,database):
        with database.transaction() as tx:cls.validate(tx)

    def limit(self,key):return self.settings.integer(key,minimum=1)

    @staticmethod
    def validate(tx):
        names={r["name"] for r in tx.inspect() if r["type"]=="table"}
        if names & {"record_revision","memory_identity","search_record","prompts"}:
            raise ValueError("Select an independent standalone archive; import legacy data separately.")
        for table,columns in {
            "archive_Projects":"Id ExternalId Name Source CreatedAt UpdatedAt ImportedAt",
            "archive_Conversations":"Id ExternalId Title Source Project ExternalProjectId CreatedAt UpdatedAt ImportedAt ProjectId",
            "archive_Messages":"Id ConversationId ExternalId ParentExternalId SequenceNumber Role Content CreatedAt"
        }.items():
            if [r["name"] for r in tx.columns(table)]!=columns.split():
                raise ValueError("Incompatible archive schema: "+table)
        if tx.query("SELECT 1 FROM archive_Conversations WHERE Source=? GROUP BY ExternalId HAVING COUNT(*)>1 LIMIT 1",(PROMPTLOG_SOURCE,)):
            raise ValueError("Ambiguous conversation identifiers.")
        if tx.query("SELECT 1 FROM archive_Messages GROUP BY ConversationId,SequenceNumber HAVING COUNT(*)>1 LIMIT 1"):
            raise ValueError("Duplicate sequence.")
        tx.query("SELECT * FROM prompt_message_info LIMIT 0")

    def check_id(self,thread):
        if not isinstance(thread,str) or not thread.strip() or len(thread)>self.limit("identifier_chars"):raise ValueError("Invalid conversation ID.")


    def append(self,tx,thread,role,body,ts,expected=None):
        self.check_id(thread)
        if role not in ("user","assistant") or not isinstance(body,str) or "\x00" in body:raise ValueError("Invalid public message.")
        if self.runtime is not None:return self.runtime.append_prompt(tx.native_writer,thread,role,body,ts,expected_sequence=expected)
        rows=tx.select("archive_Conversations",where={"Source":PROMPTLOG_SOURCE,"ExternalId":thread},limit=2)
        if len(rows)>1:raise ValueError("Ambiguous conversation.")
        cid=rows[0]["Id"] if rows else tx.insert("archive_Conversations",dict(ExternalId=thread,Title=thread,Source=PROMPTLOG_SOURCE,Project="promptlog",ImportedAt=ts))
        prior=tx.one("archive_Messages",where={"ConversationId":cid},order_by=[("SequenceNumber","desc")])
        seq=prior["SequenceNumber"]+1 if prior else 1
        if expected is not None and expected!=seq:raise ValueError("History sequence collision.")
        return tx.insert("archive_Messages",dict(ConversationId=cid,ExternalId=f"promptlog:{seq}",SequenceNumber=seq,Role=role,Content=body,CreatedAt=ts))

    def save_prompt(self,conversation_id,role,prompt):
        with self.db.transaction(True) as tx:
            timestamp=utc();mid=self.append(tx,conversation_id,role,prompt,timestamp)
            sequence=tx.one(PROMPTLOG_MESSAGE_VIEW,where={PROMPTLOG_ID_FIELD:mid})[PROMPTLOG_SEQUENCE_FIELD]
        result=dict(id=mid,conversation_id=conversation_id,timestamp=timestamp,sequence=sequence)
        # Capture is already committed. Association failure must never turn a
        # successful save into a retryable failure or duplicate the message.
        if role=="user" and self.runtime is not None and self.settings.get("associative_recall",default=True):
            try:
                from Applications.Memory.MemoryAssociativeRecall import associations
                leads=associations(self.runtime,prompt,mid,self.settings.integer("association_limit",minimum=1))
                if leads:result["associations"]=leads
            except Exception:
                import logging
                logging.getLogger(__name__).exception("Post-commit associative recall unavailable")
                result["association_status"]="unavailable"
        return result

    def read_prompts(self,conversation_id,pageNumber=PROMPTLOG_FIRST_PAGE):
        self.check_id(conversation_id)
        if type(pageNumber) is not int or pageNumber<PROMPTLOG_FIRST_PAGE:
            raise ValueError(PROMPTLOG_INVALID_PAGE)
        size=self.limit(PROMPTLOG_PAGE_SETTING)
        with self.db.transaction() as tx:
            total=tx.count(PROMPTLOG_MESSAGE_VIEW,where={**PROMPTLOG_CONVERSATION_FILTER,PROMPTLOG_CONVERSATION_FIELD:conversation_id})
            total_pages=(total+size-1)//size
            rows=tx.query(PROMPTLOG_PAGE_SQL,(PROMPTLOG_SOURCE,conversation_id,size,(pageNumber-PROMPTLOG_FIRST_PAGE)*size)) if pageNumber<=total_pages else []
        return dict(conversation_id=conversation_id,total_entries=total,total_pages=total_pages,
                    page_number=pageNumber,prompts=rows,
                    next_page_number=pageNumber+1 if pageNumber<total_pages else None)

    def count_prompts(self,conversation_id):
        self.check_id(conversation_id)
        with self.db.transaction() as tx:
            return dict(conversation_id=conversation_id,count=tx.count(PROMPTLOG_MESSAGE_VIEW,where={**PROMPTLOG_CONVERSATION_FILTER,PROMPTLOG_CONVERSATION_FIELD:conversation_id}))

    def search_prompts(self,query,conversation_id=None,role=None,date_from=None,date_to=None,before_id=None,limit=None):
        if self.runtime is not None:raise ValueError("Historical discovery belongs to Memory in integrated mode.")
        if not isinstance(query,str) or not query.strip() or len(query)>self.limit("search_query_chars"):raise ValueError("Invalid search text.")
        fetch_limit=Database.fetch_limit(limit,extra=1)
        clauses=["source=?","instr(casefold(content),?)>0"];args=[PROMPTLOG_SOURCE,query.casefold()]
        if conversation_id is not None:self.check_id(conversation_id);clauses.append("conversation_id=?");args.append(conversation_id)
        if role is not None:
            if role not in ("user","assistant"):raise ValueError("Invalid role.")
            clauses.append("role=?");args.append(role)
        for value,op in ((date_from,">="),(date_to,"<=")):
            if value is not None:
                if len(value)==10:value+="T00:00:00+00:00" if op==">=" else "T23:59:59.999999+00:00"
                dt=datetime.fromisoformat(value.replace("Z","+00:00"))
                if dt.tzinfo is None:raise ValueError("Use a timezone-aware timestamp.")
                clauses.append("julianday(timestamp)"+op+"julianday(?)");args.append(dt.astimezone(timezone.utc).isoformat())
        if before_id is not None:
            if type(before_id) is not int or before_id<1:raise ValueError("Invalid continuation.")
            clauses.append("id<?");args.append(before_id)
        with self.db.transaction() as tx:
            rows=tx.query("SELECT id,conversation_id,sequence,role,timestamp,content FROM prompt_message_info WHERE "+" AND ".join(clauses)+" ORDER BY id DESC LIMIT ?",(*args,fetch_limit))
        page,next_offset=Database.page_rows(rows,limit)
        more=next_offset is not None
        matches=[{**{k:v for k,v in row.items() if k!="content"},"excerpt":Search.excerpt(row["content"],query)} for row in page]
        return dict(matches=matches,next_before_id=matches[-1]["id"] if more else None,configured_limit_notice="Follow next_before_id." if more else None)

    def prompts_where(self,where="",limit=None,offset=0):
        if self.runtime is not None:raise ValueError("Historical discovery belongs to Memory in integrated mode.")
        with self.db.transaction() as tx:
            result=tx.filter_page(projection="SELECT "+",".join(PROMPTLOG_FIELDS)+" FROM prompt_message_info WHERE source=?",fields=PROMPTLOG_FIELDS,where=where,order="id DESC",select="id,conversation_id,sequence,role,timestamp,substr(content,1,600) AS excerpt",base_params=(PROMPTLOG_SOURCE,),limit=limit,offset=offset)
            for row in result["matches"]:
                newer=tx.query(PROMPTLOG_NEWER_COUNT_SQL,(PROMPTLOG_SOURCE,row["conversation_id"],row["sequence"]))[0]["count"]
                row["link_to_source"]={"tool_call":"prompts_read","arguments":{"conversation_id":row["conversation_id"],"pageNumber":newer//self.limit(PROMPTLOG_PAGE_SETTING)+PROMPTLOG_FIRST_PAGE}}
        return result

    def import_history(self,source,*,verify_only=False):
        other=Database(self.files.select(source),readonly=True)
        if other.path.resolve()==self.path.resolve():raise ValueError("Choose a different source.")
        with other.transaction() as tx:
            names={r["name"] for r in tx.inspect() if r["type"]=="table"}
            if names & {"memory_identity","record_revision","search_record"}:raise ValueError("Memory import not supported.")
            if "prompts" in names:
                if names & {"archive_Messages","legacy_prompts"}:raise ValueError("Mixed history.")
                rows=tx.query("SELECT id,conversation_id,role,prompt AS content,timestamp FROM prompts ORDER BY id")
                seq={}
                for row in rows:
                    thread=row["conversation_id"];seq[thread]=seq.get(thread,0)+1;row["sequence"]=seq[thread]
            else:
                self.validate(tx)
                rows=tx.query("SELECT "+",".join(PROMPTLOG_FIELDS)+" FROM prompt_message_info WHERE source=? ORDER BY id",(PROMPTLOG_SOURCE,))
        mapping=[];inserted=0
        with self.db.transaction(not verify_only) as tx:
            for r in rows:
                if type(r["id"]) is not int or r["id"]<1 or datetime.fromisoformat(r["timestamp"].replace("Z","+00:00")).tzinfo is None:raise ValueError("Invalid source identity or timestamp.")
                self.check_id(r["conversation_id"])
                if r["role"] not in ("user","assistant") or not isinstance(r["content"],str) or "\x00" in r["content"]:raise ValueError("Invalid source message.")
                hit=tx.one("prompt_message_info",where={"source":PROMPTLOG_SOURCE,"conversation_id":r["conversation_id"],"sequence":r["sequence"]})
                if hit:
                    if any(hit[k]!=r[k] for k in ("role","content","timestamp")):raise ValueError("Conflicting history; import rolled back.")
                    mid=hit["id"]
                else:
                    if verify_only:raise ValueError("Source not fully imported.")
                    mid=self.append(tx,r["conversation_id"],r["role"],r["content"],r["timestamp"],r["sequence"]);inserted+=1
                mapping.append(dict(source_id=r["id"],target_id=mid))
        return dict(source_messages=len(rows),inserted=inserted,id_mapping=mapping)

    def service(self,**options):
        server=MCP(PROMPTLOG_SOURCE)
        server.build_server(strict_arguments=True,instructions=module_instructions(__file__),**options)
        @server.tool(description=PROMPTLOG_SAVE_DESCRIPTION,annotations=ToolAnnotations(readOnlyHint=False,destructiveHint=False),structured_output=True)
        def prompt_save(conversation_id:str,role:Literal["user","assistant"],prompt:str)->dict[str,Any]:
            return self.save_prompt(conversation_id,role,prompt)
        @server.tool(description=PROMPTLOG_READ_DESCRIPTION,annotations=ToolAnnotations(readOnlyHint=True),structured_output=True)
        def prompts_read(conversation_id:str,pageNumber:int=PROMPTLOG_FIRST_PAGE)->dict[str,Any]:
            return self.read_prompts(conversation_id,pageNumber)
        @server.tool(description=PROMPTLOG_COUNT_DESCRIPTION,annotations=ToolAnnotations(readOnlyHint=True),structured_output=True)
        def prompts_count(conversation_id:str)->dict[str,Any]:
            return self.count_prompts(conversation_id)
        return server

    def page(self,params):
        thread=params.get("conversation_id",[None])[0];query=params.get("query",[""])[0]
        before=int(params["before"][0]) if "before" in params else None
        page=self.limit(PROMPTLOG_PAGE_SETTING)
        # Select a finite page; generic UI renders all fields in these rows.
        with self.db.transaction() as tx:
            conversations=tx.query("SELECT id,conversation_id,message_count,latest FROM prompt_conversation_info WHERE source=? AND (? IS NULL OR id<?) ORDER BY id DESC LIMIT ?",(PROMPTLOG_SOURCE,before,before,page+1))
        sections=[dict(title="Conversations",data={"items":conversations[:page],"next_before":conversations[page-1]["id"] if len(conversations)>page else None},options={"links":["conversation_id","next_before"],"expand":True})]
        if thread:
            result=self.read_prompts(thread,int(params["pageNumber"][0]) if "pageNumber" in params else PROMPTLOG_FIRST_PAGE)
            sections.insert(0,dict(title="Messages",data=result,options={"links":["next_page_number"],"expand":True}))
        if query and self.runtime is None:
            result=self.search_prompts(query,before_id=int(params["before_id"][0]) if "before_id" in params else None,limit=self.limit("search_page"))
            sections.insert(0,dict(title="Matches",data=result,options={"links":["conversation_id","next_before_id"],"expand":True}))
        if self.runtime is None:sections.append(dict(title="Search",form={"action":"search","submitLabel":"Search","fields":[{"name":"query","value":query,"required":True}]}))
        sections.append(dict(title="Diagnostics",data={"archive_integrity":self.db.verify(),"configuration":self.settings.as_dict()}))
        navigation={"links":{"conversation_id":{},"next_page_number":{"param":"pageNumber","keep":["conversation_id"]},"next_before_id":{"param":"before_id","keep":["query"]},"next_before":{"param":"before"}},"forms":{"search":{"fields":["query"]}}}
        return UI().document("PromptLog",sections,description=("Integrated Memory capture" if self.runtime is not None else "Standalone public message archive")+" — read-only browser",navigation=navigation)

def main():
    launch(PromptLog,PROMPTLOG_DEFAULTS,namespace=PROMPTLOG_SOURCE,extra_actions={"import":lambda app,source:app.import_history(source)})
if __name__=="__main__":main()
