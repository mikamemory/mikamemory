"""Read captured conversations regardless of original capture source."""
from Applications.PromptLog.constants import PROMPTLOG_SOURCE

class ConversationBrowser:
    def __init__(self,core):self.core=core
    def read(self,params):
        record_id=int(params["record_id"]) if params.get("record_id") else None
        thread=params.get("conversation_id")
        before=int(params["before"]) if params.get("before") else None
        seq=int(params["sequence"]) if params.get("sequence") else None
        size=self.core.limit("list_page")
        with self.core.db.transaction() as tx:
            if record_id is None and thread:
                item=tx.one("capture_conversation_info",where={"source":PROMPTLOG_SOURCE,"conversation_id":thread})
                if item:record_id=item["id"]
            rows=tx.query("SELECT * FROM capture_conversation_info WHERE (? IS NULL OR id<?) ORDER BY id DESC LIMIT ?",(before,before,size+1))
            item=tx.one("capture_conversation_info",where={"id":record_id}) if record_id is not None else None
            messages=[]
            if item:
                messages=tx.query("SELECT * FROM capture_message_info WHERE conversation_record_id=? AND (? IS NULL OR sequence<?) ORDER BY sequence DESC LIMIT ?",(record_id,seq,seq,size+1))
        return {"conversations":rows[:size],"selected":item,"messages":list(reversed(messages[:size])),
                "record_id":record_id,"before":before,"sequence":seq,
                "next_before":rows[size-1]["id"] if len(rows)>size else None,
                "next_sequence":messages[size-1]["sequence"] if len(messages)>size else None}
