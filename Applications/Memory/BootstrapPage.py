"""Render the selected database's orientation catalogue, not a hardcoded tab list."""
from urllib.parse import urlencode
from Toolbox.UI.UI import HTML
from Applications.Memory.Memory import MemoryAPI

class BootstrapPage:
    PATH="/bootstrap"

    def __init__(self,installation,components,page,prepare_core):
        self.c=components
        self.page=page
        self.prepare_core=prepare_core

    @classmethod
    def url(cls,tab):
        return cls.PATH+"?"+urlencode({"tab":tab})

    def render(self,query,csrf,message=""):
        try:documents=MemoryAPI(self.prepare_core()).orientation_documents(include_original=True)
        except (ValueError,OSError,TypeError,KeyError,__import__("sqlite3").Error) as error:
            return self.page(self.PATH,self.c.section("Bootstrap",self.c.render("notice.html",message="The selected archive cannot be opened. "+str(error))))
        if not documents:
            return self.page(self.PATH,self.c.section("Bootstrap",self.c.render("notice.html",message="No orientation documents in this archive.")))
        tab=query.get("tab",next(iter(documents)))
        if tab not in documents:raise ValueError("Unknown orientation document.")
        record=documents[tab]
        e=self.c.text
        navigation=self.c.tabs([(self.url(key),item["title"]) for key,item in documents.items()],self.url(tab),"Orientation")
        explanation=HTML('<p class="muted">'+e(record["description"])+'</p>')
        notice=self.c.render("notice.html",message=message) if message else HTML("")
        editable=record["maintained_by"] in ("shared","user")
        status=record["status"]
        if editable and status!="ambiguous":
            original=record["original_body"]
            content=self.c.text_editor(url=self.url(tab),csrf=csrf,revision=record["edit_revision"],
                label=record["title"]+" document",current=record.get("body",""),original=original or "",
                modified=record["modified"] and original is not None,
                status="Modified — maintained document" if record["modified"] else "Original — default document",
                explanation="Saved changes are available at the next memory_initialize call. No MCP restart required.",
                field_id=tab.replace("_","-")+"-text")
        elif status=="ok":
            content=HTML('<pre class="orientation-document">'+e(record["body"])+'</pre>')
        else:
            detail={"missing":"No document has been created in this archive yet.",
                    "ambiguous":"More than one matching document exists in this archive."}.get(status,"Document unavailable.")
            if record["maintained_by"]=="llm" and status=="missing":
                detail+=" The LLM can create one when it has something worth carrying forward, or when you ask."
            content=self.c.render("notice.html",message=detail)
        section=self.c.section(record["title"],self.c.ui.join([explanation,notice,content]))
        return self.page(self.PATH,self.c.ui.join([navigation,section]))

    def save(self,query,data,csrf):
        if set(data)!={"csrf","revision","action","text"} or data["action"] not in ("save","reset"):
            raise ValueError("Invalid orientation edit.")
        api=MemoryAPI(self.prepare_core())
        key=query.get("tab")
        if key is None:key=next(iter(api.orientation_documents()))
        api.update_orientation(key,data["text"],data["revision"],actor="local-owner",actor_kind="user",reset=data["action"]=="reset")
        return self.render(query,csrf,"Original restored." if data["action"]=="reset" else "Saved. No MCP restart required.")
