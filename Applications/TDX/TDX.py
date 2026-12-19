"""TDX — persistent collaborative current-task planner."""
from __future__ import annotations
if not __package__:
    import sys
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import datetime,json
from pathlib import Path
from typing import Any,Literal
from pydantic import BaseModel,Field
from mcp.types import ToolAnnotations
from Toolbox.Database.Database import Database
from Toolbox.Files.Files import Files
from Toolbox.Configuration.Configuration import Configuration
from Toolbox.MCP.MCP import MCP
from Applications.Instructions import module_instructions
from Toolbox.UI.UI import UI
from Composition.LocalApplication import launch
from Applications.TDX import constants as C
from Applications.TDX.constants import TDX_DEFAULTS

DEFAULTS=TDX_DEFAULTS

def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonblank(value, field):
    require(isinstance(value, str) and value.strip(), C.ERR_BLANK.format(field=field))
    return value.strip()


def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class Subtask(BaseModel):
    objective: str = Field(description="Concrete sub-objective contributing to the parent.")
    acceptance: str = Field(description="Observable criterion for this sub-objective.")


class Change(BaseModel):
    action:Literal["add","link","route","suggest","answer","revise","reopen","supersede"]
    question_id:int|None=None
    item_ids:list[int]=Field(default_factory=list)
    question:str|None=None
    kind:Literal["fact","decision"]|None=None
    route:Literal["investigate","investigate_and_add_suggested"]|None=None
    options:list[str]|None=None
    answer:str|None=None
    finding:str|None=None
    source_ref:str|None=None
    provenance:Literal["tool","owner","document","inference","other"]|None=None
    reason:str|None=None
    recommendation:str|None=None
    rationale:str|None=None
    can_investigate:bool|None=None

class TDX:
    def __init__(self,path,*,settings=None,initialize=False):
        self.settings=settings or Configuration(TDX_DEFAULTS)
        self.path=Files(follow_links=False).select(path)
        self.db=Database(self.path,timeout=self.limit("sqlite_wait_seconds"))
        if initialize:
            self.db.create(script=Files(readonly=True).read_text(Path(__file__).with_name(C.SCHEMA_FILE)),parents=True)
        self.validate_database(self.db)

    @staticmethod
    def validate_database(database):
        with database.transaction() as d:
            names={r["name"] for r in d.inspect() if r["type"]=="table"}
            require({"tree_meta","tree_task","tree_item","tree_event","tree_question","tree_question_item"}<=names,"Expected the collaborative TDX database schema.")
            require(d.one("tree_meta",where={"key":"schema"})=={"key":"schema","value":C.SCHEMA_VERSION},"Expected the collaborative TDX schema version.")
            current=d.one("tree_meta",where={"key":C.CURRENT_KEY})
            require(current is not None,"Missing current task selection.")
            if current["value"]:
                require(d.one("tree_task",where={"task_id":int(current["value"])}) is not None,"Current task does not exist.")

    def limit(self,key):
        return self.settings.get(key)

    def transaction(self,write=False):
        return self.db.transaction(write)

    @staticmethod
    def _current(d):
        value=d.one("tree_meta",where={"key":C.CURRENT_KEY})["value"]
        return int(value) if value else None


    @staticmethod
    def _set_current(d,task_id):
        d.update("tree_meta",{"value":str(task_id)},where={"key":C.CURRENT_KEY})


    def _task(self,d, task_id, revision=None):
        task = d.one("tree_task", where={"task_id": task_id})
        require(task, C.ERR_TASK)
        require(revision is None or task["revision"] == revision,
                C.ERR_REVISION.format(revision=task["revision"]))
        if revision is not None:
            require(task_id==self._current(d),C.ERR_NOT_CURRENT)
        return task


    def _model(self, d, task_id):
        task = self._task(d, task_id)
        nodes = d.select("tree_item", where={"task_id": task_id},
                         order_by=[("position","asc"),("item_id","asc")])
        by = {n["item_id"]: n for n in nodes}
        children = {i: [] for i in by}
        root = next(n for n in nodes if n["parent_id"] is None)
        for n in nodes:
            if n["parent_id"] is not None:
                children[n["parent_id"]].append(n["item_id"])
        order = []
        stack = [(root["item_id"], 0, False)]
        while stack:
            i, depth, inherited_retired = stack.pop()
            n = by[i]
            retired = inherited_retired or bool(n["retired_reason"])
            n.update(depth=depth, effective_status=C.RETIRED if retired else
                     C.COMPLETED if n["completed"] else C.PENDING)
            order.append(n)
            stack.extend((j, depth+1, retired) for j in reversed(children[i]))
        return task, root, by, children, order


    @staticmethod
    def _item(by, item_id, *, allow_retired=False):
        n = by.get(item_id)
        require(n, C.ERR_ITEM)
        require(allow_retired or n["effective_status"] != C.RETIRED, C.ERR_RETIRED)
        return n


    @staticmethod
    def _summary(n):
        return {k:n[k] for k in ("item_id","parent_id","objective","acceptance",
                                 "effective_status","findings",
                                 "retired_reason","evidence","source_ref","provenance")}


    @staticmethod
    def _insert(d, task_id, parent, position, objective, acceptance):
        return d.execute(
            "INSERT INTO tree_item(task_id,parent_id,position,objective,acceptance) VALUES(?,?,?,?,?)",
            (task_id,parent,position,nonblank(objective,"objective"),
             nonblank(acceptance,"acceptance")))["lastrowid"]


    @staticmethod
    def _ancestors(by, item_id):
        while item_id is not None:
            yield item_id
            item_id = by[item_id]["parent_id"]


    @staticmethod
    def _subtree(children, item_id):
        pending = [item_id]
        while pending:
            i = pending.pop()
            yield i
            pending.extend(children[i])


    @staticmethod
    def _reopen(d, ids):
        for i in set(ids):
            d.update("tree_item", {"completed":0, "evidence":"",
                                   "source_ref":"","provenance":""},
                     where={"item_id":i})


    @staticmethod
    def _event(d, task_id, item_id, action, details, *, bump=True):
        if bump:
            d.execute("UPDATE tree_task SET revision=revision+1 WHERE task_id=?", (task_id,))
        revision=d.one("tree_task", where={"task_id":task_id})["revision"]
        d.insert("tree_event", {"task_id":task_id,"item_id":item_id,"revision":revision,
            "action":action,"details":json.dumps(details,ensure_ascii=False),"created_utc":utc()})


    def create(self,objective,acceptance,scope=""):
        with self.db.transaction(True) as d:
            previous=self._current(d)
            task_id=d.execute("INSERT INTO tree_task(scope,created_utc) VALUES(?,?)",(scope,utc()))["lastrowid"]
            item_id=self._insert(d,task_id,None,0,objective,acceptance)
            self._event(d,task_id,item_id,"create",{"objective":objective,"acceptance":acceptance,"scope":scope,"previous_current":previous},bump=False)
            self._set_current(d,task_id)
            return self._view(d,task_id,item_id)


    def add_item(self,task_id,item_id,expected_revision,items,reason=""):
        require(bool(items),"Supply at least one new obligation.")
        with self.db.transaction(True) as d:
            self._task(d,task_id,expected_revision)
            _,_,by,children,_=self._model(d,task_id)
            self._item(by,item_id)
            position=max((by[i]["position"] for i in children[item_id]),default=-1)+1
            ids=[self._insert(d,task_id,item_id,position+j,s["objective"],s["acceptance"]) for j,s in enumerate(items)]
            self._reopen(d,self._ancestors(by,item_id))
            self._event(d,task_id,item_id,"add_item",{"reason":reason,"children":[{"item_id":i,**s} for i,s in zip(ids,items)]})
            return self._view(d,task_id,item_id,review=True)


    def complete(self,task_id,item_id,expected_revision,evidence,source_ref,provenance):
        evidence=nonblank(evidence,"evidence")
        source_ref=nonblank(source_ref,"source_ref")
        require(provenance in C.PROVENANCE,C.ERR_PROVENANCE)
        with self.db.transaction(True) as d:
            self._task(d,task_id,expected_revision)
            _,_,by,children,_=self._model(d,task_id)
            n=self._item(by,item_id)
            require(not n["completed"],C.ERR_DONE)
            outstanding=[i for i in children[item_id]
                         if by[i]["effective_status"] not in (C.COMPLETED,C.RETIRED)]
            require(not outstanding,C.ERR_OUTSTANDING.format(items=outstanding))
            result={"completed":1,"evidence":evidence,"source_ref":source_ref,
                    "provenance":provenance}
            d.update("tree_item",result,where={"item_id":item_id})
            self._event(d,task_id,item_id,"complete",result)
            return self._view(d,task_id,item_id,review=True)


    def content_map(self):
        with self.db.transaction() as d:
            current=self._current(d)
            return self._view(d,current,full=True) if current is not None else {"current_task_id":None}


    def archive(self,task_id=None,confirm=False,expected_current_task_id=None):
        with self.db.transaction(bool(confirm)) as d:
            current=self._current(d)
            if task_id is not None:
                self._task(d,task_id)
                require(task_id!=current,"Task is already current.")
                if not confirm:
                    return {"warning":C.ARCHIVE_WARNING,"current_task_id":current,"selected_task_id":task_id,"confirm_with":{"task_id":task_id,"confirm":True,"expected_current_task_id":current}}
                require(current==expected_current_task_id,"Current task changed. Review the archive selection again.")
                self._set_current(d,task_id)
                return {"archived_task_id":current,"current":self._view(d,task_id,full=True)}
            require(not confirm,"Select an archived task before confirming.")
            archived=[]
            for t in d.select("tree_task",order_by=[("task_id","desc")]):
                if t["task_id"]==current:continue
                v=self._view(d,t["task_id"])
                archived.append({**{k:v[k] for k in ("task_id","revision","objective","accepted","counts")},"created_utc":t["created_utc"],"open_questions":v["missing_information"]["open_count"]})
            return {"current_task_id":current,"archived":archived,"warning":C.ARCHIVE_WARNING}


    def _questions(self,d,task_id):
        rows=d.select("tree_question",where={"task_id":task_id},order_by=[("question_id","asc")])
        links=d.query("SELECT l.question_id,l.item_id FROM tree_question_item l JOIN tree_question q ON q.question_id=l.question_id WHERE q.task_id=? ORDER BY l.item_id",(task_id,))
        by={}
        for link in links:by.setdefault(link["question_id"],[]).append(link["item_id"])
        for q in rows:
            q["item_ids"]=by.get(q["question_id"],[])
            q["options"]=json.loads(q["options"])
            q["can_investigate"]=bool(q["can_investigate"])
            q["investigation_options"]=list(C.ROUTES) if q["can_investigate"] and q["status"] in C.OPEN_STATES else []
        return rows


    def _tree_view(self, d, task_id, focus_id=None, *, full=False, history=False, review=False):
        task, root, by, children, order = self._model(d,task_id)
        active = [n for n in order if n["effective_status"] != C.RETIRED]
        pending = [n for n in active if n["effective_status"] != C.COMPLETED]
        next_node=next((n for n in pending if all(by[i]["effective_status"] in (C.COMPLETED,C.RETIRED) for i in children[n["item_id"]])),None)
        next_action={"action":"consider" if next_node else "done","instruction":C.INSTRUCTION if next_node else C.PROMPT_DONE}
        if next_node:
            next_action.update(item_id=next_node["item_id"],objective=next_node["objective"],acceptance=next_node["acceptance"])
        focus=by[focus_id] if focus_id is not None else (next_node or root)
        parent=by.get(focus["parent_id"])
        def context(n):
            return {"item":self._summary(n),
                    "children":[self._summary(by[i]) for i in children[n["item_id"]]]}
        # Always include the objective of each ancestor; siblings of the current
        # item are visible through the parent's children, with no arbitrary cap.
        result={"task_id":task_id,"revision":task["revision"],"scope":task["scope"],
                "objective":root["objective"],"acceptance":root["acceptance"],
                "counts":{"total":len(order),"pending":len(pending),
                          "completed":len(active)-len(pending),
                          "retired":len(order)-len(active)},
                "accepted":not pending and bool(root["completed"]),
                "focus":context(focus),
                "ancestors":[self._summary(by[i]) for i in
                             reversed(list(self._ancestors(by,focus["parent_id"])))],
                "parent":context(parent) if parent else None,
                "next_action":next_action}
        if next_node and next_node["item_id"]!=focus["item_id"]:
            result["next_context"]=context(next_node)
            next_parent=by.get(next_node["parent_id"])
            result["next_parent"]=context(next_parent) if next_parent else None
            result["next_ancestors"]=[self._summary(by[i]) for i in reversed(list(self._ancestors(by,next_node["parent_id"])))]
        if review:
            result["review"]=C.PROMPT_REVIEW
        if full:
            result["items"]=order
            result["tree"]="\n".join("  "*n["depth"]+f"[{n['effective_status']}] #{n['item_id']} {n['objective']}"
                                     for n in order)
        if history:
            result["history"]=d.select("tree_event",where={"task_id":task_id},
                                      order_by=[("event_id","asc")])
            for event in result["history"]:
                event["details"]=json.loads(event["details"])
        return result


    def _view(self,d,task_id,focus_id=None,*,full=False,history=False,review=False):
        result=self._tree_view(d,task_id,focus_id,full=full,history=history,review=review)
        questions=self._questions(d,task_id)
        active=[q for q in questions if q["status"] in C.OPEN_STATES]
        result["missing_information"]={
            "open_count":len(active),
            "questions":[{"question_id":q["question_id"],"item_ids":q["item_ids"],
                           "question":q["question"],"status":q["status"],"kind":q["kind"]}
                          for q in active],
            "read_with":{"tool":"task_questions","arguments":{"task_id":task_id}},
            "instruction":C.INSTRUCTION}
        if result["next_action"]["action"]!="done":
            result["next_action"]["instruction"]=C.INSTRUCTION + " " + ("Review open questions and investigate or request answers where helpful." if active else "Consider whether additional information is missing; advance sufficiently understood work.")
        if full:
            result["questions"]=questions
            for n in result["items"]:
                n["missing_information"]=[q["question_id"] for q in active if n["item_id"] in q["item_ids"]]
        # Advice, not another gate: unresolved questions stay visible, even on an accepted tree.
        if active and result["accepted"]:
            result["completion_caveat"]="Work acceptance is recorded, but unresolved knowledge questions remain."
        return result


    def read(self,task_id=None,history=False):
        with self.db.transaction() as d:
            task_id=self._current(d) if task_id is None else task_id
            return self._view(d,task_id,full=True,history=history) if task_id is not None else {"current_task_id":None}


    @staticmethod
    def _options(values):
        options=[nonblank(x,"option") for x in (values or [])]
        require(not options or len(set(options))==len(options),C.ERR_OPTIONS)
        return options


    @staticmethod
    def _quality(c, options, previous=None):
        previous=previous or {}
        investigate=c.get("can_investigate",previous.get("can_investigate"))
        require(investigate is not None,"State whether investigation can meaningfully help.")
        recommendation=c.get("recommendation") if "recommendation" in c else previous.get("recommendation")
        if recommendation is not None:
            recommendation=nonblank(recommendation,"recommendation")
            require(recommendation in options,"Recommendation must be one of the suggested answers.")
        rationale=nonblank(c.get("rationale",previous.get("rationale")),"rationale")
        return {"recommendation":recommendation,"rationale":rationale,"can_investigate":int(investigate)}


    def questions(self,task_id,expected_revision=None,changes=None):
        with self.db.transaction(bool(changes)) as d:
            task=self._task(d,task_id,expected_revision)
            if changes:
                require(expected_revision is not None,C.ERR_REVISION.format(revision=task["revision"]))
                _,root,by,_,_=self._model(d,task_id)
                d.execute("UPDATE tree_task SET revision=revision+1 WHERE task_id=?",(task_id,))
                for c in changes:
                    action=c["action"]
                    qid=c.get("question_id")
                    links=list(dict.fromkeys(c.get("item_ids",[])))
                    for i in links:self._item(by,i)
                    if action=="add":
                        question=nonblank(c.get("question"),"question")
                        require(links and c.get("kind"),C.ERR_ACTION)
                        require(not d.one("tree_question",where={"task_id":task_id,"question":question}),C.ERR_DUPLICATE)
                        opts=self._options(c.get("options"))
                        quality=self._quality(c,opts)
                        qid=d.execute("INSERT INTO tree_question(task_id,question,kind,options,recommendation,rationale,can_investigate) VALUES(?,?,?,?,?,?,?)",
                                      (task_id,question,c["kind"],json.dumps(opts,ensure_ascii=False),quality["recommendation"],quality["rationale"],quality["can_investigate"]))["lastrowid"]
                        before=None
                    else:
                        q=d.one("tree_question",where={"question_id":qid,"task_id":task_id})
                        require(q,C.ERR_QUESTION)
                        before=dict(q)
                        if action not in ("link","reopen","supersede"):
                            require(q["status"] in C.OPEN_STATES,C.ERR_ROUTE)
                        if action=="route":
                            require(c.get("route") in C.ROUTES,C.ERR_ACTION)
                            require(bool(q["can_investigate"]),"Investigation is not applicable to this question; revise the question if circumstances changed.")
                            d.update("tree_question",{"status":c["route"]},where={"question_id":qid})
                        elif action=="suggest":
                            opts=self._options(c.get("options"))
                            quality=self._quality(c,opts,dict(q,recommendation=None))
                            finding=nonblank(c.get("finding"),"finding")
                            source=nonblank(c.get("source_ref"),"source_ref")
                            require(c.get("provenance") in C.PROVENANCE,C.ERR_RESOLVE)
                            d.update("tree_question",{"status":"awaiting_decision","options":json.dumps(opts,ensure_ascii=False),**quality,
                                     "finding":finding,"finding_source_ref":source,"finding_provenance":c["provenance"]},where={"question_id":qid})
                        elif action=="answer":
                            require(c.get("provenance") in C.PROVENANCE,C.ERR_RESOLVE)
                            require(q["kind"]!="decision" or c["provenance"]=="owner",C.ERR_KIND)
                            require(q["status"]!="investigate_and_add_suggested" or c["provenance"]=="owner",C.ERR_DECISION)
                            require(q["status"]!="awaiting_decision" or c["provenance"]=="owner",C.ERR_DECISION)
                            d.update("tree_question",{"status":"resolved","answer":nonblank(c.get("answer"),"answer"),
                                     "source_ref":nonblank(c.get("source_ref"),"source_ref"),"provenance":c["provenance"]},where={"question_id":qid})
                        elif action=="revise":
                            reason=nonblank(c.get("reason"),"reason")
                            question=nonblank(c.get("question"),"question")
                            other=d.one("tree_question",where={"task_id":task_id,"question":question})
                            require(not other or other["question_id"]==qid,C.ERR_DUPLICATE)
                            opts=self._options(c.get("options"))
                            quality=self._quality(c,opts,dict(q,recommendation=None))
                            d.update("tree_question",{"question":question,"status":"open","options":json.dumps(opts,ensure_ascii=False),**quality,
                                     "answer":"","finding":"","source_ref":"","provenance":"","finding_source_ref":"","finding_provenance":""},where={"question_id":qid})
                        elif action=="reopen":
                            nonblank(c.get("reason"),"reason")
                            d.update("tree_question",{"status":"open","answer":"","finding":"","source_ref":"","provenance":"","finding_source_ref":"","finding_provenance":"","recommendation":None,"rationale":c["reason"]},where={"question_id":qid})
                        elif action=="supersede":
                            reason=nonblank(c.get("reason"),"reason")
                            d.update("tree_question",{"status":"superseded","disposition_reason":reason},where={"question_id":qid})
                        elif action=="link":
                            require(links,C.ERR_ACTION)
                    for i in links:
                        d.execute("INSERT OR IGNORE INTO tree_question_item(question_id,item_id) VALUES(?,?)",(qid,i))
                    self._event(d,task_id,root["item_id"],"question_"+action,
                                {"question_id":qid,"before":before,"change":c},bump=False)

            qs=self._questions(d,task_id)
            return {"task_id":task_id,"revision":self._task(d,task_id)["revision"],
                    "objective":self._model(d,task_id)[1]["objective"],
                    "questions":qs,"open_count":sum(q["status"] in C.OPEN_STATES for q in qs),
                    "instruction":C.INSTRUCTION}


    def record(self,task_id,item_id,expected_revision,finding,source_ref,provenance):
        finding=nonblank(finding,"finding")
        source_ref=nonblank(source_ref,"source_ref")
        require(provenance in C.PROVENANCE,C.ERR_PROVENANCE)
        with self.db.transaction(True) as d:
            self._task(d,task_id,expected_revision)
            _,_,by,_,_=self._model(d,task_id)
            n=self._item(by,item_id)
            combined="\n".join(x for x in (n["findings"],f"{finding} [{provenance}: {source_ref}]") if x)
            d.update("tree_item",{"findings":combined},where={"item_id":item_id})
            self._event(d,task_id,item_id,"record",{"finding":finding,"source_ref":source_ref,
                                                   "provenance":provenance})
            return self._view(d,task_id,item_id,review=True)


    def refine(self,task_id,item_id,expected_revision,change,reason,objective=None,acceptance=None):
        reason=nonblank(reason,"reason")
        with self.db.transaction(True) as d:
            self._task(d,task_id,expected_revision)
            _,root,by,children,_=self._model(d,task_id)
            n=self._item(by,item_id,allow_retired=change=="restore")
            before=dict(n)
            ancestors=list(self._ancestors(by,item_id))
            if change=="retire":
                require(item_id!=root["item_id"],C.ERR_ROOT)
                d.update("tree_item",{"retired_reason":reason},where={"item_id":item_id})
                self._reopen(d,ancestors[1:])
            elif change=="restore":
                require(bool(n["retired_reason"]),"Item is not explicitly retired.")
                require(not any(by[i]["retired_reason"] for i in ancestors[1:]),C.ERR_RETIRED)
                d.update("tree_item",{"retired_reason":""},where={"item_id":item_id})
                self._reopen(d,ancestors)
            elif change=="revise":
                updates={}
                for k,v in (("objective",objective),("acceptance",acceptance)):
                    if v is not None and v!=n[k]:
                        updates[k]=nonblank(v,k)
                require(updates,C.ERR_NO_CHANGE)
                # Changed meaning reopens the subtree and ancestors. Keep old
                # evidence in immutable event history, never silently delete tasks.
                affected=list(self._subtree(children,item_id))
                self._reopen(d,affected+ancestors)
                d.update("tree_item",updates,where={"item_id":item_id})
            elif change=="reopen":
                self._reopen(d,ancestors)
            else:
                raise ValueError("Unknown refinement.")
            self._event(d,task_id,item_id,change,
                        {"reason":reason,"before":before,"objective":objective,"acceptance":acceptance})
            return self._view(d,task_id,item_id,review=True)


    def service(self,**server_options):
        server=MCP("TDX")
        server.build_server(strict_arguments=True,instructions=module_instructions(__file__),**server_options)
        write=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False)
        read=ToolAnnotations(readOnlyHint=True)

        @server.tool(description=C.CREATE_DESCRIPTION,annotations=write,structured_output=True)
        def task_create(objective:str,acceptance:str,scope:str="")->dict[str,Any]:
            return self.create(objective,acceptance,scope)

        @server.tool(description=C.ADD_DESCRIPTION,annotations=write,structured_output=True)
        def task_add_item(task_id:int,item_id:int,expected_revision:int,items:list[Subtask],reason:str="")->dict[str,Any]:
            return self.add_item(task_id,item_id,expected_revision,[s.model_dump() for s in items],reason)

        @server.tool(description="Return the complete current task tree, findings, acceptance state and questions. No arguments needed.",annotations=read,structured_output=True)
        def task_content_map()->dict[str,Any]:
            return self.content_map()

        @server.tool(description="List archived tasks without arguments. Select a task ID for a warning and confirmation arguments; confirm to atomically replace current task and archive the previous one without loss.",annotations=write,structured_output=True)
        def task_archive(task_id:int|None=None,confirm:bool=False,expected_current_task_id:int|None=None)->dict[str,Any]:
            return self.archive(task_id,confirm,expected_current_task_id)

        @server.tool(description="Read current task or inspect a historical task by ID; history=true includes revision events.",annotations=read,structured_output=True)
        def task_read(task_id:int|None=None,history:bool=False)->dict[str,Any]:
            return self.read(task_id,history)

        @server.tool(description=C.DESC_RECORD,annotations=write,structured_output=True)
        def task_record(task_id:int,item_id:int,expected_revision:int,finding:str,
                source_ref:str,provenance:Literal["tool","owner","document","inference","other"])->dict[str,Any]:
            return self.record(task_id,item_id,expected_revision,finding,source_ref,provenance)

        @server.tool(description="Revise, reopen, retire or restore current task items with reasons. Add new obligations using task_add_item.",annotations=write,structured_output=True)
        def task_refine(task_id:int,item_id:int,expected_revision:int,
                change:Literal["revise","reopen","retire","restore"],reason:str,
                objective:str|None=None,acceptance:str|None=None)->dict[str,Any]:
            return self.refine(task_id,item_id,expected_revision,change,reason,objective,acceptance)

        @server.tool(description="Complete any current task item with acceptance evidence and all required children completed or retired. No prior decomposition required.",annotations=write,structured_output=True)
        def task_complete(task_id:int,item_id:int,expected_revision:int,evidence:str,
                source_ref:str,provenance:Literal["tool","owner","document","inference","other"])->dict[str,Any]:
            return self.complete(task_id,item_id,expected_revision,evidence,source_ref,provenance)


        @server.tool(description=C.INSTRUCTION+" Omit changes to read. Batch changes with expected_revision. Actions: add, link, route, suggest, answer, revise, reopen, supersede. For add: supply kind, item_ids, can_investigate, rationale, optional options and nullable recommendation. For suggest/revise update options, rationale and recommendation. Investigation choices appear only when applicable. Suggestions need findings and sources; decisions require owner provenance.",annotations=ToolAnnotations(readOnlyHint=False),structured_output=True)
        def task_questions(task_id:int,expected_revision:int|None=None,changes:list[Change]|None=None)->dict[str,Any]:
            return self.questions(task_id,expected_revision,[c.model_dump(exclude_unset=True) for c in changes] if changes else None)
        return server


    def page(self,params):
        archive=params.get("task_id",[""])[0]
        if archive:
            data=self.read(int(archive),history=True)
        else:
            data=self.content_map()
        return UI().document("TDX",[
            {"title":"Current Task" if not archive else "Archived Task","data":data,"options":{"expand":True}},
            {"title":"Task Archive","data":self.archive(),"options":{"expand":True,"links":["task_id"]}},
        ],description="Collaborative task working memory",navigation={"links":{"task_id":{}}})

def main():
    launch(TDX,TDX_DEFAULTS,namespace="TDX")

if __name__=="__main__":
    main()
