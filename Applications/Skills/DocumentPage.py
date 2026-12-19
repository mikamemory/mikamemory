"""Session-bound extraction previews over the existing Skills import pipeline."""
from codecs import BOM_UTF8
from dataclasses import dataclass
from pathlib import Path
import time
from threading import Lock
from Toolbox.Files.constants import FILES_FIELD_SHORT_PAGES
from Toolbox.Authentication import Authentication
from Applications.Skills import constants as C

PREVIEW_AGAIN = "Preview the document again."
PREVIEW_PAGED = "The preview is paged. You can review the complete extraction before indexing."


@dataclass(frozen=True, slots=True)
class ImportDraft:
    session: str
    expires: float
    name: str
    text: str
    has_bom: bool
    pdf: bool
    report: dict | None


class DocumentPage:
    def __init__(self,core):
        self.core=core
        self.drafts={}
        self.draft_lock=Lock()

    def settings(self):
        return {"search_page":self.core.limit("search_page")}

    def search(self,data):
        allowed={"query","book_id","offset","limit"}
        if set(data)-allowed:raise ValueError("Invalid search parameters.")
        return self.core.search(**data)

    def read(self,data):
        allowed={"book_id","paragraph_id","book_sha256","scope","offset"}
        if set(data)-allowed:raise ValueError("Invalid passage parameters.")
        return self.core.read(**data)

    def _expire_drafts(self, now):
        for ticket in [ticket for ticket, draft in self.drafts.items() if draft.expires <= now]:
            del self.drafts[ticket]

    def _get_draft(self, ticket, session, *, consume=False):
        if not isinstance(ticket,str):
            raise ValueError(PREVIEW_AGAIN)
        with self.draft_lock:
            self._expire_drafts(time.monotonic())
            draft=self.drafts.get(ticket)
            if draft is None or draft.session != session:
                return None
            if consume:
                del self.drafts[ticket]
            return draft

    def _preview_page(self, draft, offset):
        size=self.core.limit("read_page_chars")
        total=len(draft.text)
        if type(offset) is not int or not 0 <= offset < total:
            raise ValueError("Invalid preview position.")
        end=min(total,offset+size)
        return {"chars":total,"preview":draft.text[offset:end],"offset":offset,"end_offset":end,
                "previous_offset":max(0,offset-size) if offset else None,
                "next_offset":end if end<total else None}

    def preview(self,name,raw,session):
        name=Path(name).name
        raw,pdf,report=self.core.prepare_import(name,raw)
        text=raw.decode(C.SKILLS_IMPORT_UTF8_BOM)
        ticket=Authentication.secret()
        now=time.monotonic()
        draft=ImportDraft(session,now+self.core.limit("local_session_seconds"),name,text,
                          raw.startswith(BOM_UTF8),pdf,report)
        page=self._preview_page(draft,0)
        warnings=[]
        if report and report.get(FILES_FIELD_SHORT_PAGES):
            short_pages=len(report[FILES_FIELD_SHORT_PAGES])
            label="page has" if short_pages==1 else "pages have"
            warnings.append(f"{short_pages} PDF {label} little or no extractable text. Scanned pages may be missing text.")
        if page["next_offset"] is not None:
            warnings.append(PREVIEW_PAGED)
        with self.draft_lock:
            self._expire_drafts(now)
            self.drafts[ticket]=draft
        return {**page,"draft":ticket,"title":Path(name).stem,"warnings":warnings}

    def preview_page(self,data,session):
        if set(data)!={"draft","offset"}:
            raise ValueError("Invalid preview parameters.")
        draft=self._get_draft(data["draft"],session)
        if draft is None:
            raise ValueError(PREVIEW_AGAIN)
        return self._preview_page(draft,data["offset"])

    def discard(self,data,session):
        if set(data)!={"draft"}:
            raise ValueError("Invalid preview parameters.")
        self._get_draft(data["draft"],session,consume=True)
        return {"discarded":True}

    def commit(self,data,session):
        if set(data)!={"draft","title"}:raise ValueError("Invalid import parameters.")
        title=data["title"]
        if not isinstance(title,str) or not title.strip():raise ValueError("Supply a document title.")
        draft=self._get_draft(data["draft"],session,consume=True)
        if draft is None:
            raise ValueError(PREVIEW_AGAIN)
        # Reconstruct the exact prepared bytes, including any original UTF-8 BOM,
        # without retaining both the full text and its byte encoding in each draft.
        raw=draft.text.encode(C.SKILLS_IMPORT_UTF8_BOM if draft.has_bom else C.SKILLS_IMPORT_UTF8)
        result=self.core.commit_import(draft.name,raw,draft.pdf,title,draft.report)
        return {**result,"browse":"/documents?book="+str(result["book_id"])}
