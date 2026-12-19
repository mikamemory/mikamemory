"""UsageLog — settings, ledger schema, SQL, protocol vocabulary and errors."""
from Composition.global_constants import GLB_SETTINGS_LOCK_FILE

USAGE_LOG_SETTINGS_LOCK_FILE = GLB_SETTINGS_LOCK_FILE
USAGE_LOG_ERR_TEMPLATE_JOURNAL_MODE = "Usage ledger could not select journal_mode {0}"
USAGE_LOG_SQL_SET_JOURNAL = "PRAGMA journal_mode={0}"
USAGE_LOG_SQL_FILTERED_CALLS = "SELECT id,started_utc,module,tool,duration_ms,status,host FROM usage_log WHERE {0} ORDER BY id DESC LIMIT ? OFFSET ?"
USAGE_LOG_SQL_AND = " AND "
USAGE_LOG_SQL_EQUAL_FILTER = "{0} = ?"

# Vocabulary and local values.
USAGE_LOG_TEXT_ENCODING = 'utf-8-sig'
USAGE_LOG_ENABLED_KEY = 'enabled'
USAGE_LOG_DATABASE_KEY = 'database'
USAGE_LOG_TIMEOUT_KEY = 'sqlite_timeout_seconds'
USAGE_LOG_INFINITE_FLOAT = 'inf'
USAGE_LOG_JOURNAL_MODE_KEY = 'journal_mode'
USAGE_LOG_JOURNAL_WAL = 'wal'
USAGE_LOG_JOURNAL_DELETE = 'delete'
USAGE_LOG_TERMINAL_ARGUMENTS_KEY = 'terminal_arguments'
USAGE_LOG_PAGE_SIZE_KEY = 'page_size'
USAGE_LOG_HOST_INVALID_CHARACTERS = '[^A-Za-z0-9._-]'
USAGE_LOG_HOST_REPLACEMENT = '_'
USAGE_LOG_HOST_PLACEHOLDER = '{host}'
USAGE_LOG_SQL_GET_JOURNAL = 'PRAGMA journal_mode'
USAGE_LOG_SQLITE_ERRORCODE_ATTR = 'sqlite_errorcode'
USAGE_LOG_MODEL_DUMP_ATTR = 'model_dump'
USAGE_LOG_JSON_MODE = 'json'
USAGE_LOG_COMMA = ','
USAGE_LOG_COLON = ':'
USAGE_LOG_DIAGNOSTIC_DATABASE_EXISTS = 'database_exists'
USAGE_LOG_DIAGNOSTIC_SETTINGS = 'settings'
USAGE_LOG_DIAGNOSTIC_LAST_ERROR = 'last_error'
USAGE_LOG_DIAGNOSTIC_LOGGING_FAILURES = 'logging_failures'
USAGE_LOG_SCHEMA_FILE = "usage_log_schema.sql"
USAGE_LOG_SQL_INSERT_CALL = 'INSERT INTO usage_log(started_utc,module,tool,host,process_id,request_id,session_id,request_json,status) VALUES(?,?,?,?,?,?,?,?,?)'
USAGE_LOG_STATUS_PENDING = 'pending'
USAGE_LOG_SQL_FINISH_CALL = 'UPDATE usage_log SET completed_utc=?,response_json=?,duration_ms=?,status=? WHERE id=?'
USAGE_LOG_TERMINAL_ARGS_LABEL = 'args'
USAGE_LOG_TERMINAL_ARGUMENT_NAMES_LABEL = 'argument names'
USAGE_LOG_REQUEST_HEADERS_ATTR = 'headers'
USAGE_LOG_SESSION_HEADER = 'mcp-session-id'
USAGE_LOG_STATUS_CANCELLED = 'cancelled'
USAGE_LOG_STATUS_ERROR = 'error'
USAGE_LOG_EXCEPTION_TYPE_FIELD = 'exception_type'
USAGE_LOG_EXCEPTION_MESSAGE_FIELD = 'message'
USAGE_LOG_RESULT_ROOT_ATTR = 'root'
USAGE_LOG_RESULT_IS_ERROR_ATTR = 'isError'
USAGE_LOG_STATUS_SUCCESS = 'success'
USAGE_LOG_EMPTY_TEXT = ''
USAGE_LOG_RESULT_PATH = 'path'
USAGE_LOG_RESULT_ROWS = 'rows'
USAGE_LOG_RESULT_MODULES = 'modules'
USAGE_LOG_RESULT_TOOLS = 'tools'
USAGE_LOG_RESULT_ANCHOR = 'anchor'
USAGE_LOG_RESULT_MORE = 'more'
USAGE_LOG_RESULT_NOTICE = 'notice'
USAGE_LOG_NOTICE_DATABASE_MISSING = 'The configured database has not been created. Make a tool call while recording is enabled.'
USAGE_LOG_SQLITE_READ_ONLY_QUERY = '?mode=ro'
USAGE_LOG_SQL_QUERY_ONLY = 'PRAGMA query_only=ON'
USAGE_LOG_SQL_TABLE_EXISTS = "SELECT 1 FROM sqlite_master WHERE type='table' AND name='usage_log'"
USAGE_LOG_NOTICE_NO_CALLS = 'No tool calls have been recorded in this database.'
USAGE_LOG_SQL_MODULES = 'SELECT DISTINCT module FROM usage_log ORDER BY module'
USAGE_LOG_SQL_TOOLS = 'SELECT DISTINCT tool FROM usage_log ORDER BY tool'
USAGE_LOG_SQL_ANCHOR = 'SELECT coalesce(max(id),0) FROM usage_log'
USAGE_LOG_SQL_ANCHOR_FILTER = 'id <= ?'
USAGE_LOG_FILTER_MODULE = 'module'
USAGE_LOG_FILTER_TOOL = 'tool'
USAGE_LOG_FILTER_STATUS = 'status'
USAGE_LOG_SQL_START_FILTER = 'substr(started_utc,1,10) >= ?'
USAGE_LOG_SQL_END_FILTER = 'substr(started_utc,1,10) <= ?'
USAGE_LOG_NOTICE_NO_MATCHES = 'No calls match the selected filters.'
USAGE_LOG_SQL_GET_CALL = 'SELECT * FROM usage_log WHERE id=?'
USAGE_LOG_NEWLINE = '\n'
USAGE_LOG_INITIALIZATION_MODULE = 'UsageLog'

# Templates.
USAGE_LOG_TEMPLATE_EXCEPTION = '{0}: {1}'
USAGE_LOG_TEMPLATE_FAULT = 'UsageLog ({0}): {1}'
USAGE_LOG_TEMPLATE_TERMINAL_CALL = 'MCP {0} #{1} CALL {2} {3}={4}'
USAGE_LOG_TEMPLATE_TERMINAL_UNAVAILABLE = 'MCP #{0} CALL [preview unavailable]'
USAGE_LOG_TEMPLATE_TERMINAL_RESULT = 'MCP {0} #{1} {2} {3:.1f} ms'

# Anticipated errors.
USAGE_LOG_ERR_SETTINGS_TYPE = 'UsageLog settings must be an object.'
USAGE_LOG_ERR_UNKNOWN_SETTING = 'Unknown UsageLog setting.'
USAGE_LOG_ERR_ENABLED_DATABASE = 'UsageLog requires a boolean enabled and a database path.'
USAGE_LOG_ERR_TIMEOUT = 'UsageLog sqlite_timeout_seconds must be finite and nonnegative.'
USAGE_LOG_ERR_JOURNAL_MODE = 'UsageLog journal_mode must be wal or delete.'
USAGE_LOG_ERR_TERMINAL_ARGUMENTS = 'terminal_arguments must be a boolean.'
USAGE_LOG_ERR_PAGE_SIZE = 'Usage Log browser page size must be a positive integer.'

# Shipped settings.
USAGE_LOG_SETTINGS_FILE = "usage_log.json"
USAGE_LOG_DEFAULTS = {
    USAGE_LOG_ENABLED_KEY: True,
    USAGE_LOG_DATABASE_KEY: "usage_log.sqlite",
    USAGE_LOG_TIMEOUT_KEY: 5.0,
    USAGE_LOG_JOURNAL_MODE_KEY: USAGE_LOG_JOURNAL_WAL,
    USAGE_LOG_TERMINAL_ARGUMENTS_KEY: True,
    USAGE_LOG_PAGE_SIZE_KEY: 100,
}

USAGE_LOG_EXCEPTION_ERROR_ATTR = "error"
