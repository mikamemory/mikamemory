"""Stable values owned by this package; runtime state and user configuration are separate."""

# From PromptLog.py
PROMPTLOG_SOURCE = "PromptLog"

# From PromptLog.py
PROMPTLOG_FIELDS = ("id","conversation_id","sequence","role","timestamp","content")

# From PromptLog.py
PROMPTLOG_DEFAULTS = {"database":"archive.sqlite3","port":9014,"public_origin":"","list_page":100,
          "search_page":50,"identifier_chars":200,"search_query_chars":500,
          "sqlite_wait_seconds":10,"local_session_seconds":3600,"text_page_chars":12000,"integrated_memory":False}

# From PromptLog.py

PROMPTLOG_SCHEMA_FILE = 'PromptLog_schema.sql'


PROMPTLOG_PAGE_SETTING = "list_page"
PROMPTLOG_FIRST_PAGE = 1
PROMPTLOG_INVALID_PAGE = "Page number must be a positive integer."
PROMPTLOG_MESSAGE_VIEW = "prompt_message_info"
PROMPTLOG_ID_FIELD = "id"
PROMPTLOG_SEQUENCE_FIELD = "sequence"
PROMPTLOG_CONVERSATION_FIELD = "conversation_id"
PROMPTLOG_CONVERSATION_FILTER = {"source": PROMPTLOG_SOURCE}
PROMPTLOG_PAGE_SQL = (
    "SELECT id,timestamp,role,content AS prompt,sequence FROM prompt_message_info "
    "WHERE source=? AND conversation_id=? ORDER BY sequence DESC LIMIT ? OFFSET ?"
)
PROMPTLOG_NEWER_COUNT_SQL = (
    "SELECT COUNT(*) AS count FROM prompt_message_info "
    "WHERE source=? AND conversation_id=? AND sequence>?"
)
PROMPTLOG_SAVE_DESCRIPTION = "Record one public conversation message; returns its committed record identity."
PROMPTLOG_COUNT_DESCRIPTION = "Count recorded entries in the supplied conversation."
PROMPTLOG_READ_DESCRIPTION = "Read a numbered page of recorded messages, newest first. Omit pageNumber to read page 1. The result includes total_pages."
