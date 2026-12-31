"""Read-only owner preview of the same recall pipeline used after prompt capture."""
from Toolbox.Database.Database import Database
from Applications.Memory.MemoryAssociativeRecall import associations_in_db
from Applications.PromptLog.constants import (
    PROMPTLOG_RECALL_INVALID_PROMPT, PROMPTLOG_RECALL_INVALID_LIMIT,
    PROMPTLOG_RECALL_UNSAVED_ID,
)


def preview_settings(settings):
    return dict(default_limit=settings.integer("association_limit",minimum=1),
                enabled=settings.get("associative_recall",default=True) is True)


def preview_recall(path,settings,prompt,limit=None):
    if not isinstance(prompt,str) or not prompt.strip() or "\x00" in prompt:
        raise ValueError(PROMPTLOG_RECALL_INVALID_PROMPT)
    options=preview_settings(settings)
    count=options["default_limit"] if limit is None else limit
    if type(count) is not int or count<1:
        raise ValueError(PROMPTLOG_RECALL_INVALID_LIMIT)
    result=dict(**options,limit=count,associations=[],trace=None)
    if not options["enabled"]:return result
    # Open only the configured archive, without constructing Store (which can
    # perform migrations). The original database is genuinely read-only.
    archive=Database(path,readonly=True,timeout=settings.integer("sqlite_wait_seconds",minimum=1))
    trace={}
    with archive.transaction(native=True) as db:
        result["associations"]=associations_in_db(db,prompt,PROMPTLOG_RECALL_UNSAVED_ID,count,trace=trace)
    result["trace"]=trace
    return result
