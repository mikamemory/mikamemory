"""Original Memory explorer provider adapted to the OO Memory/Database objects."""
from pathlib import Path
import json
from Toolbox.Database import Database

PROVIDERS=frozenset({"record_tree","record_info","current_info","asset_info","asset_catalog","object_catalog","reference_index","import_provenance_view"})
DEFINITION=Path(__file__).with_name("browse.json")
# The current archive may represent former record types as folder collections.
OVERVIEW_FOLDER_TITLES={
    "episode":("episodes",), "knowledge":("knowledge","knowledge topics"),
    "project_state":("project states",), "decision":("decisions",),
    "fact":("facts",), "handoff":("handoffs",),
}

class MemoryBrowser:
    def __init__(self,core):
        self.core=core
        self.page_size=core.limit("search_page")
        self.text_size=core.limit("text_page_chars")
    def definition(self):return json.loads(DEFINITION.read_text(encoding="utf-8"))
    def sections(self,obj,record):
        context={**record,"has_more_body":(record.get("body_chars") or 0)>self.text_size}
        return [s["id"] for s in self.definition()["sections"] if s["id"]!="overview" and obj["kind"] in s.get("kinds",["record","revision","asset"]) and (not s.get("when") or context.get(s["when"]))]
    def navigation(self,obj,record):
        return {"id":obj["id"],"open_id":obj["id"] if obj["kind"]=="asset" else obj["record_revision_id"],"type":obj["type"],"revision":obj["revision"],"record_id":obj["record_id"]}

    def rows(self,db,sql,args=()):
        return [dict(r) for r in db.execute(sql,args)]
    def one(self,db,sql,args=()):
        row=db.execute(sql,args).fetchone()
        return dict(row) if row else None

    def page(self,db,sql,args,offset):
        items=self.rows(db,sql+" LIMIT ? OFFSET ?",(*args,self.page_size+1,offset))
        return {"items":items[:self.page_size],"more":len(items)>self.page_size,"offset":offset}

    def collections(self,db):
        groups={typ:{"count":total,"record_type":typ}
                for typ,total in db.execute("SELECT type,count(*) FROM record GROUP BY type")}
        titles={alias:kind for kind,aliases in OVERVIEW_FOLDER_TITLES.items()
                if kind not in groups for alias in aliases}
        if titles:
            bind=",".join("?" for _ in titles)
            folders=db.execute(f"""SELECT id,lower(display_title) FROM record_tree
                WHERE type='project' AND parent_id IS NULL AND hidden=0
                AND lower(display_title) IN ({bind}) ORDER BY id""",tuple(titles)).fetchall()
            by_kind={}
            for ident,title in folders:by_kind.setdefault(titles[title],ident)
            if by_kind:
                bind=",".join("?" for _ in by_kind)
                counts=dict(db.execute(f"""SELECT parent_id,count(*) FROM record_tree
                    WHERE parent_id IN ({bind}) GROUP BY parent_id""",tuple(by_kind.values())))
                groups.update((kind,{"count":counts.get(ident,0),"folder_id":ident})
                              for kind,ident in by_kind.items())
        return groups

    def listing(self,db,parent_id,query,folders,offset,record_type=None):
        where=[];args=[]
        if parent_id is not None or (not record_type and (not query or folders)):
            where.append("parent_id IS ?");args.append(parent_id)
        if folders:where.append("type='project'")
        if record_type:
            where.append("type=?");args.append(record_type)
        if query:
            # Title/ID filter for navigation only; document text search uses the window search engine.
            where.append("(instr(lower(display_title),lower(?))>0 OR CAST(id AS TEXT)=?)")
            args.extend([query,query])
        condition=" AND ".join(where) or "1"
        return Database.view_page(db,"record_tree",allowed=PROVIDERS,where=condition,
            params=args,order="type<>'project',CASE WHEN type='turn' THEN position END,display_title COLLATE NOCASE,id",limit=self.page_size,offset=offset)

    def object_for(self,db,id,revision=None):
        if revision is not None:
            # Compatibility for existing revision links.
            row=self.one(db,"SELECT record_revision_id FROM record_version WHERE record_id=? AND revision=?",(id,revision))
            if not row:raise ValueError("Record revision not found.")
            id=row["record_revision_id"]
        obj=Database.view_one(db,"object_catalog",allowed=PROVIDERS,where="id=?",params=(id,))
        if obj is None:raise ValueError("Object not found.")
        return obj

    def detail(self,db,id,revision=None):
        obj=self.object_for(db,id,revision)
        if obj["kind"]=="asset":
            asset=Database.view_one(db,"asset_info",allowed=PROVIDERS,where="record_asset_id=?",params=(obj["id"],))
            return {"object":obj,"navigation":self.navigation(obj,asset),"record":asset,"sections":self.sections(obj,asset)}
        r=Database.view_one(db,"record_info",allowed=PROVIDERS,where="record_revision_id=?",params=(obj["record_revision_id"],))
        if r is None:raise ValueError("Record not found.")
        r.update(self.one(db,"SELECT substr(body,1,?) AS body FROM record_revision WHERE record_revision_id=?",(self.text_size,obj["record_revision_id"])))
        tree=self.one(db,"SELECT display_title,has_children FROM record_tree WHERE id=?",(r["record_id"],))
        r.update(tree or {})
        return {"object":obj,"navigation":self.navigation(obj,r),"record":r,"sections":self.sections(obj,r)}

    def section(self,db,id,name,offset):
        obj=self.object_for(db,id);vid=obj["record_revision_id"];rid=obj["record_id"]
        if name=="metadata":
            sql=("SELECT * FROM asset_catalog WHERE record_asset_id=?" if obj["kind"]=="asset"
                 else "SELECT record_id,record_revision_id,revision,key,identity_attributes,attributes,origin_table,origin_id,actor,reason FROM record_version WHERE record_revision_id=?")
            return {"items":self.rows(db,sql,(obj["id"] if obj["kind"]=="asset" else vid,)),"more":False,"offset":0}
        spec=next((x for x in self.definition()["sections"] if x["id"]==name),None)
        if spec is None or obj["kind"] not in spec.get("kinds",["record","revision","asset"]):raise ValueError("Unknown record section.")
        if "source" in spec:
            source=spec["source"]
            context={**obj,"incoming_record_id":obj["id"] if obj["kind"]=="asset" else rid,
                     "incoming_revision_id":obj["id"] if obj["kind"]=="asset" else vid}
            allowed=PROVIDERS|{x["source"]["provider"] for x in self.definition()["sections"] if "source" in x}
            result=Database.view_page(db,source["provider"],allowed=allowed,where=source.get("where","1"),
                params=tuple(context[k] for k in source.get("args",[])),order=source.get("order","1"),limit=self.page_size,offset=offset)
            # Keep the existing local open_id/title aliases for old deep-link tests;
            # the generic browser reads the identity/heading hints from the JSON.
            for row in result["items"]:
                if spec.get("identity"):row["open_id"]=row.get(spec["identity"])
                if spec.get("heading") and row.get(spec["heading"]) is not None:row["title"]=row[spec["heading"]]
            return result
        if obj["kind"]=="asset":raise ValueError("Invalid asset section.")
        if name=="body":
            r=self.one(db,"SELECT substr(body,?+1,?) AS body,length(body) AS body_chars FROM record_version WHERE record_revision_id=?",(offset,self.text_size,vid))
            return {"items":[r],"more":offset+self.text_size<(r["body_chars"] or 0),"offset":offset,"step":self.text_size}
        if name=="children":
            if obj["type"]=="conversation":
                return self.page(db,"""SELECT record_id AS id,record_revision_id AS open_id,
                    speaker,position,created_utc,substr(body,1,?) AS body,length(body) AS body_chars
                    FROM record_version WHERE revision=current_revision AND parent_id=?
                    ORDER BY position,record_id""",(self.text_size,rid),offset)
            return self.listing(db,rid,"",False,offset)
        raise ValueError("Unknown record section.")


    def api(self,route,params):
        allowed={"id","parent_id","q","folders","offset","revision","section","record_type"}
        if set(params)-allowed or any(len(v)!=1 for v in params.values()):raise ValueError("Invalid browse parameters.")
        p={k:v[0] for k,v in params.items()}
        def number(key,default=None):
            value=p.get(key)
            if value is None or value=="":return default
            if not value.isascii() or not value.isdecimal() or len(value)>18:raise ValueError("Invalid numeric "+key)
            n=int(value)
            if n<1 and key!="offset":raise ValueError("Expected positive "+key)
            return n
        ident=number("id");parent=number("parent_id");offset=number("offset",0);rev=number("revision")
        if len(p.get("q",""))>self.core.limit("search_query_chars") or p.get("folders","0") not in ("0","1"):
            raise ValueError("Invalid browse request.")
        if route=="catalog":
            definition_data=self.definition()
            definition_data["sections"]=[{k:v for k,v in spec.items() if k not in ("source","kinds","when")} for spec in definition_data["sections"]]
            with self.core.transaction() as db:
                collections=self.collections(db)
            return {**definition_data,"collections":collections,"database":str(self.core.path),
                    "page_size":self.page_size,"text_page_size":self.text_size}
        with self.core.transaction() as db:
            if route=="list":return self.listing(db,parent,p.get("q",""),p.get("folders")=="1",offset,p.get("record_type"))
            if ident is None:raise ValueError("Supply a global object ID.")
            if route=="detail":return self.detail(db,ident,rev)
            if route=="section":return self.section(db,ident,p.get("section",""),offset)
        raise ValueError("Unknown browser endpoint.")
