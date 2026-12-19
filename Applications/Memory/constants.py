"""Stable values owned by this package; runtime state and user configuration are separate."""
import re
from pathlib import Path
from mcp.types import ToolAnnotations
from Toolbox.Search.StopWords import ENGLISH_LEXICAL_STOP_WORDS


def _memory_source(filename):
    return Path(__file__).with_name(filename).read_text(encoding="utf-8").removesuffix("\n")

# Memory-owned configuration keys used by search maintenance and defaults.
MEMORY_SEARCH_WINDOW_SIZE_KEY = "search_window_chars"
MEMORY_CONTEXT_BATCH_KEY = "context_batch"
MEMORY_CONTEXT_TARGET_CHARS_KEY = "context_target_chars"

MEMORY_SEARCH_QUERY_LIMIT_KEY = "search_query_chars"

MEMORY_TEXT_PAGE_CHARS_KEY = "text_page_chars"

# From Memory.py
MEMORY_DEFAULTS = {"gmm_cache_directory":"Runtime/tmp/GMM","gmm_enabled":True,"gmm_publish_memory":True,"gmm_orientation_interval_seconds":86400,"gmm_poll_seconds":300,"gmm_private_terms":[],"gmm_extra_stop_terms":[],"gmm_project_aliases":{},"database":"memory.sqlite3","port":9011,"public_origin":"","local_session_seconds":3600,"page_size":10,MEMORY_CONTEXT_BATCH_KEY:60,MEMORY_CONTEXT_TARGET_CHARS_KEY:1400000,"sqlite_wait_seconds":10,"direct_write_bytes":8388608,MEMORY_TEXT_PAGE_CHARS_KEY:12000,"list_page":100,"search_page":50,MEMORY_SEARCH_QUERY_LIMIT_KEY:500,"ndx_query_chars":500,"ndx_windows":360,"ndx_global_leads":14,"cursor_chars":8192}

# GMM cache coordination file (visible).
GMM_REFRESH_LOCK_FILE = "refresh.lock"

# From Memory.py
MEMORY_REASONS = {"sqlite_wait_seconds":"Maximum wait for a SQLite lock, independent of SQL execution deadline.","direct_write_bytes":"Maximum decoded direct write payload. Allow room for base64 and JSON in request_bytes.",MEMORY_TEXT_PAGE_CHARS_KEY:"Text per read response; follow continuation for remaining text.","list_page":"Browser page size; MCP callers may request any positive result count or omit it.","search_page":"Browser search page size; MCP callers may request any positive result count or omit it.",MEMORY_SEARCH_QUERY_LIMIT_KEY:"Shared search-input budget for parsing and query planning.","ndx_query_chars":"Shared search-input budget for parsing and query planning.","ndx_windows":"Maximum NDX candidate windows per resumable batch","ndx_global_leads":"NDX browser initial result count","cursor_chars":"Maximum encoded continuation token; must accommodate supported path and query data."}

# From Memory.py
MEMORY_READ = ToolAnnotations(readOnlyHint=True)

# From Memory.py
MEMORY_WRITE = ToolAnnotations(readOnlyHint=False,destructiveHint=False)

# From Memory.py
MEMORY_INITIAL_TYPES = (
 ("archive_project","Archive project","Historical project identities from archived conversations, including their original names and context. Not current project progress.",
  "Preserve the external project identity and its original metadata; do not confuse it with a living project-status record.","immutable"),
 ("capture_original","Original capture asset","Original exported conversation files and attachments, preserved as source material.",
  "Preserve the exact original bytes and their provenance. Link the imported snapshot to this record; never rewrite it.","immutable"),
 ("capture_snapshot","Capture snapshot","Evidence of what a conversation import contained at a particular capture, including its coverage and provenance.",
  "Preserve the import's observed identity, coverage, ordering and provenance. A later capture is a separate record.","immutable"),
 ("conversation","Original conversation","Original conversation as a whole: its title, identity and ordered messages. Search conversation for conversation-level information; search turn for what was actually said. Read a conversation with part='children' to retrieve its messages.",
  "Use for original conversation containers, not a summary or reconciled interpretation. Preserve the source and child message ordering.","immutable"),
 ("document","Document","Written material such as notes, manuscripts, specifications and reference documents, including earlier revisions and original files where available.",
  "Preserve the document and its original asset when available. Create revisions rather than overwriting earlier content.","versioned"),
 ("mailbox_message","Mailbox message","Original historical mailbox communications, their senders and message content.",
  "Preserve the original source and metadata.","immutable"),
 ("project","Project folder","Internal versioned folder record.","Create, rename and assign folders through project tools.","versioned"),
 ("turn","Original message","The actual words exchanged in original conversations: user messages and assistant replies, in context and sequence. Include this type when searching for discussions, historical evidence or exact statements.",
  "Preserve the recorded speaker, text, provenance and sequence. New interpretation belongs in a separate linked record, not a rewrite of the message.","immutable"),
)

# From Memory.py
MEMORY_SOURCE_TYPES = {"archive_project","capture_original","capture_snapshot","conversation","turn","mailbox_message","project"}

# From Memory.py
MEMORY_DIGITS = r"[1-9][0-9]{0,17}"

# From Memory.py
MEMORY_TAIL = r"(?![0-9A-Za-z_/:-]|\.[0-9])"

# From Memory.py
MEMORY_CANONICAL = re.compile(r"\[ref:\s*("+MEMORY_DIGITS+r")\s*\]",re.I)

# From Memory.py
MEMORY_FIELDS = re.compile(r"(?<![\w])(?P<field>record_revision_id|record_asset_id|record_id|project_id)[\"']?\s*[:=]\s*[\"']?(?P<id>"+MEMORY_DIGITS+r")"+MEMORY_TAIL,re.I)

# From Memory.py
MEMORY_CALL = re.compile(r"(?<![\w])(?:memory_read|document_read|memory_document_read)\s*\(\s*(?:id\s*=\s*)?("+MEMORY_DIGITS+r")\s*\)",re.I)

# From Memory.py
MEMORY_NATURAL = re.compile(r"(?<![\w])(?P<kind>record|turn|conversation|document|episode|revision|asset|project)\s+(?:#\s*)?(?P<id>"+MEMORY_DIGITS+r")(?:(?:\s*(?:revision|rev)\s*#?\s*|/)(?P<revision>[1-9][0-9]{0,8}))?"+MEMORY_TAIL,re.I)

# From Memory.py
MEMORY_PROJECTION = "SELECT * FROM record_version r"

# From Memory.py
MEMORY_SUMMARY = "record_id,type,key,project_id,project,parent_record_id,position,revision,record_revision_id,title,changed_utc,origin_table,origin_id"

# From Memory.py
MEMORY_READ_SECTIONS = {
    "children":("memory_child_info","parent_id=?",("local",),"position,record_id","child"),
    "references":("reference_index","source_record_revision_id=?",("id",),"record_relation_id IS NULL,position,record_relation_id,target_id","reference"),
    "assets":("asset_info","record_id=? AND revision=?",("local","rev"),"record_asset_id",None),
    "revisions":("memory_revision_info","record_id=?",("local",),"revision DESC",None),
}

# From Memory.py
MEMORY_PUBLIC_PROVIDERS = frozenset({"record_info","record_search_info",*(v[0] for v in MEMORY_READ_SECTIONS.values())})

# From MemoryDiscovery.py
MEMORY_DISCOVERY_STOP = set(ENGLISH_LEXICAL_STOP_WORDS)

# From MemoryDiscovery.py

# From MemoryDiscovery.py
MEMORY_DISCOVERY_WEIGHTS = (1.0, .70, .45, .25)

# From MemoryDiscovery.py
MEMORY_DISCOVERY_MASK = re.compile(r"```[\s\S]*?(?:```|\Z)|https?://[^\s>)]+|<[^>\r\n]+>")

# From MemoryDiscovery.py
MEMORY_DISCOVERY_SENTENCES = re.compile(r"[^.!?;\r\n]+")

# From MemoryDiscovery.py
MEMORY_DISCOVERY_BRIDGE = re.compile(r"[\s*+–—→/-]+")

# From MemoryDiscovery.py
MEMORY_DISCOVERY_SEPARATOR = re.compile(r"[\s+–—→/-]")

# From MemoryDiscovery.py
MEMORY_DISCOVERY_STOPWORDS = (MEMORY_DISCOVERY_STOP - {"context", "history", "choice", "memory"}) | {
    "absolutely", "actually", "agree", "different", "enough", "exactly", "find",
    "good", "instead", "interesting", "merely", "particularly", "probably",
    "really", "simply", "something", "thing", "things", "worth",
}

# From MemoryDiscovery.py

# From MemoryDiscovery.py

# From MemoryDiscovery.py
MEMORY_DISCOVERY_NDX = "ndx"

# From MemoryDiscovery.py

# From MemoryDiscovery.py
MEMORY_DISCOVERY_VERSION = "context-tags-v1"

# From MemoryDiscovery.py
MEMORY_DISCOVERY_EXTRACT = Path(__file__).with_name("Memory_context_extract.sql")

# From MemoryDiscovery.py
MEMORY_DISCOVERY_PENDING = "(t.source_generation<>t.tag_generation OR t.algorithm_version<>?)"

# From MemoryDiscovery.py
MEMORY_DISCOVERY_UPDATE = """UPDATE context_tags SET context_tag=?, source_utc=?, source_date_basis=?,
 tag_generation=?, updated_utc=strftime('%Y-%m-%dT%H:%M:%fZ','now'), algorithm_version=?
 WHERE record_id=? AND source_generation=?"""

MEMORY_SCHEMA_FILE = 'Memory_schema.sql'

MEMORY_VIEWS_FILE = 'Memory_views.sql'

MEMORY_BOOTSTRAP_FILE = 'bootstrap.md'

# Persistent conversation window search. These are domain-owned settings.
MEMORY_PERSISTENT_SEARCH_RESULT_SIZE_KEY = "search_result_page_size"
MEMORY_PERSISTENT_SEARCH_KEYWORD_COUNT_KEY = "search_keyword_count"
MEMORY_WINDOW_SEARCH_DEFAULTS = {MEMORY_SEARCH_WINDOW_SIZE_KEY:4000,MEMORY_PERSISTENT_SEARCH_KEYWORD_COUNT_KEY:14,MEMORY_PERSISTENT_SEARCH_RESULT_SIZE_KEY:30}
MEMORY_DEFAULTS.update(MEMORY_WINDOW_SEARCH_DEFAULTS)
MEMORY_WINDOW_SEARCH_CURSOR = "window_search"
MEMORY_WINDOW_READ_CURSOR = "window_read"
MEMORY_WINDOW_SMALL_PAGE = 3
MEMORY_WINDOW_MIN_FREQ = 2
MEMORY_WINDOW_FREQ_DIVISOR = 10
MEMORY_WINDOW_LEXICAL_QUERY = r"[^\W\d_]+(?:['’][^\W\d_]+)?(?:\s+[^\W\d_]+(?:['’][^\W\d_]+)?)*"
MEMORY_WINDOW_SNIPPET_TOKENS = 60
MEMORY_WINDOW_SNIPPET_CHARS = 1000

# Persistent derived search schema (migration and maintenance follow separately).
MEMORY_SEARCH_SCHEMA_FILE = "Memory_search_schema.sql"

# Persistent search maintenance: literals and complete SQL definitions.
MEMORY_SEARCH_SCHEMA_PATH = Path(__file__).with_name(MEMORY_SEARCH_SCHEMA_FILE)
MEMORY_SEARCH_MATERIALIZE_ACTION = "materialize-search"
MEMORY_SEARCH_TEXT_ENCODING = 'utf-8'
MEMORY_SEARCH_EMPTY_TEXT = ''
MEMORY_SEARCH_ERR_INCOMPLETE_SCHEMA = 'Incomplete persistent search schema statement'
MEMORY_SEARCH_ERR_DIGEST_COLLISION = 'Search window content digest collision'
MEMORY_SEARCH_ERR_MEMBERSHIP = 'Search membership is incomplete'
MEMORY_SEARCH_ERR_TAG_COVERAGE = 'Window tag extraction did not cover the selected batch'
MEMORY_SEARCH_TITLE_ALIAS_SEPARATOR = '\n'
MEMORY_SEARCH_LIST_SEPARATOR = ','
MEMORY_SEARCH_SQL_PARAMETER = '?'
MEMORY_TAG_INPUT_RECORD = 'current_record'
MEMORY_SEARCH_TAG_INPUT_RECORD = 'window_tag_record'
MEMORY_TAG_INPUT_STATE = 'context_tags'
MEMORY_SEARCH_TAG_INPUT_STATE = 'window_tag_state'
MEMORY_TAG_IDS_PLACEHOLDER = '/*RECORD_IDS*/'
MEMORY_SEARCH_STATUS_TARGET = 'target_chars'
MEMORY_SEARCH_STATUS_WINDOWS = 'windows'
MEMORY_SEARCH_STATUS_WINDOW_UNITS = 'window_units'
MEMORY_SEARCH_STATUS_ORDINARY_UNITS = 'ordinary_units'
MEMORY_SEARCH_STATUS_MEMBERS = 'members'
MEMORY_SEARCH_STATUS_PENDING_TAGS = 'pending_window_tags'
MEMORY_SEARCH_STATUS_NONEMPTY_TAGS = 'nonempty_window_tags'
MEMORY_SEARCH_STATUS_REBUILT = 'rebuilt'
MEMORY_SEARCH_STATUS_TAGGED = 'tagged'

MEMORY_SEARCH_SQL_TARGET = "SELECT target_chars FROM search_window_config WHERE config_id=1"

MEMORY_SEARCH_SQL_FTS_CLEAR = "INSERT INTO search_unit_fts(search_unit_fts) VALUES('delete-all')"

MEMORY_SEARCH_SQL_DELETE_TAGS = "DELETE FROM search_window_tags"

MEMORY_SEARCH_SQL_DELETE_MEMBERS = "DELETE FROM search_window_turn"

MEMORY_SEARCH_SQL_DELETE_WINDOWS = "DELETE FROM search_window"

MEMORY_SEARCH_SQL_DELETE_UNITS = "DELETE FROM search_unit"

MEMORY_SEARCH_SQL_SET_TARGET = """INSERT INTO search_window_config VALUES(1,?)
            ON CONFLICT(config_id) DO UPDATE SET target_chars=excluded.target_chars"""

MEMORY_SEARCH_SQL_SOURCE_TURN_COUNT = "SELECT count(*) FROM record WHERE type='turn'"

MEMORY_SEARCH_SQL_SOURCE_WINDOWS = """SELECT c.record_id,c.revision,coalesce(c.title,''),w.window_no,w.first_date,w.last_date,w.body
        FROM search_window_source w JOIN current_base c ON c.record_id=w.conversation_id AND c.type='conversation'
        UNION ALL
        SELECT c.record_id,c.revision,coalesce(c.title,''),1,
               coalesce(date(c.created_utc),date(c.changed_utc)),
               coalesce(date(t.source_utc),date(c.created_utc),date(c.changed_utc)),''
        FROM current_base c LEFT JOIN context_tags t USING(record_id)
        WHERE c.type='conversation' AND NOT EXISTS(
             SELECT 1 FROM record a WHERE a.parent_record_id=c.record_id AND a.type='turn')
        ORDER BY 1,4"""

MEMORY_SEARCH_SQL_UNIT_BODY = "SELECT body FROM search_unit WHERE unit_id=?"

MEMORY_SEARCH_SQL_INSERT_UNIT = """INSERT INTO search_unit(kind,body,body_digest)
                    VALUES('window',?,?)"""

MEMORY_SEARCH_SQL_INSERT_WINDOW = """INSERT INTO search_window(conversation_id,conversation_revision,window_no,unit_id,first_date,last_date)
                VALUES(?,?,?,?,?,?)"""


MEMORY_SEARCH_SQL_INSERT_MEMBERS = """INSERT INTO search_window_turn(window_id,ordinal,turn_record_id,turn_revision,position)
            SELECT w.window_id,a.ordinal,a.turn_record_id,a.turn_revision,a.position
            FROM search_window_assignment a JOIN search_window w
              ON w.conversation_id=a.conversation_id AND w.window_no=a.window_no"""

MEMORY_SEARCH_SQL_MEMBER_COUNT = "SELECT count(*) FROM search_window_turn"

MEMORY_SEARCH_SQL_SEED_TAGS = "INSERT INTO search_window_tags(window_id) SELECT window_id FROM search_window"

MEMORY_SEARCH_SQL_INSERT_RECORDS = """INSERT INTO search_unit(kind,record_id,revision,title,body)
            SELECT 'record',record_id,revision,coalesce(title,''),coalesce(body,'')
            FROM current_base WHERE type NOT IN ('project','conversation','turn')
             AND (trim(coalesce(title,''))<>'' OR trim(coalesce(body,''))<>'') ORDER BY record_id"""

MEMORY_SEARCH_SQL_FTS_REBUILD = "INSERT INTO search_unit_fts(search_unit_fts) VALUES('rebuild')"

MEMORY_SEARCH_SQL_FTS_CHECK = "INSERT INTO search_unit_fts(search_unit_fts,rank) VALUES('integrity-check',1)"

MEMORY_SEARCH_SQL_PENDING_TAG_BATCH = """SELECT t.window_id,length(u.body)
            FROM search_window_tags t JOIN search_window w USING(window_id)
            JOIN search_unit u USING(unit_id)
            WHERE """ + MEMORY_DISCOVERY_PENDING + " ORDER BY t.window_id LIMIT ?"

MEMORY_SEARCH_SQL_TAG_RECORD_SCHEMA = """CREATE TEMP TABLE window_tag_record(
            record_id INTEGER PRIMARY KEY,type TEXT,title TEXT,body TEXT,
            created_utc TEXT,changed_utc TEXT,identity_attributes TEXT,parent_record_id INTEGER)"""

MEMORY_SEARCH_SQL_TAG_RECORD_INDEX = "CREATE INDEX temp.window_tag_parent ON window_tag_record(parent_record_id)"

MEMORY_SEARCH_SQL_TAG_STATE_SCHEMA = """CREATE TEMP TABLE window_tag_state(
            record_id INTEGER PRIMARY KEY,source_generation INTEGER,tag_generation INTEGER,algorithm_version TEXT)"""

MEMORY_SEARCH_SQL_TAG_CONVERSATIONS = """INSERT INTO window_tag_record
            SELECT w.window_id,'conversation',v.title,NULL,v.created_utc,v.changed_utc,v.identity_attributes,NULL
            FROM search_window w JOIN record_base v ON v.record_id=w.conversation_id AND v.revision=w.conversation_revision
            WHERE w.window_id IN ({marks})"""

MEMORY_SEARCH_SQL_TAG_TURNS = """INSERT INTO window_tag_record
            SELECT -record_id,'turn',NULL,body,created_utc,changed_utc,identity_attributes,window_id
            FROM search_window_evidence WHERE window_id IN ({marks})"""

MEMORY_SEARCH_SQL_TAG_STATE = """INSERT INTO window_tag_state SELECT window_id,source_generation,tag_generation,algorithm_version
            FROM search_window_tags WHERE window_id IN ({marks})"""

MEMORY_SEARCH_SQL_PUBLISH_TAG = """UPDATE search_window_tags SET context_tag=?,tag_generation=?,
            algorithm_version=?,updated_utc=strftime('%Y-%m-%dT%H:%M:%fZ','now')
            WHERE window_id=? AND source_generation=?"""

MEMORY_SEARCH_SQL_STATUS_TARGET = "SELECT target_chars FROM search_window_config"

MEMORY_SEARCH_SQL_STATUS_WINDOWS = "SELECT count(*) FROM search_window"

MEMORY_SEARCH_SQL_STATUS_WINDOW_UNITS = "SELECT count(*) FROM search_unit WHERE kind='window'"

MEMORY_SEARCH_SQL_STATUS_ORDINARY_UNITS = "SELECT count(*) FROM search_unit WHERE kind='record'"

MEMORY_SEARCH_SQL_STATUS_PENDING_TAGS = """SELECT count(*) FROM search_window_tags
                WHERE source_generation<>tag_generation OR algorithm_version<>?"""

MEMORY_SEARCH_SQL_STATUS_NONEMPTY_TAGS = "SELECT count(*) FROM search_window_tags WHERE context_tag<>''"

MEMORY_SEARCH_SQL_SCHEMA_PRESENT = "SELECT 1 FROM sqlite_schema WHERE name=\'search_window_text_policy\' AND type=\'view\'"

# Persistent search: shared partition query, full or scoped to one conversation/tail.
MEMORY_SEARCH_PARTITION_SQL = _memory_source("Memory_search_partition.sql")

MEMORY_SEARCH_PARTITION_ALL = ""
MEMORY_SEARCH_PARTITION_CONVERSATION = "AND r.parent_record_id=?"
MEMORY_SEARCH_PARTITION_TAIL = "AND r.parent_record_id=? AND (r.position>? OR (r.position=? AND r.record_id>=?))"
MEMORY_SEARCH_PARTITION_FIRST = "1"
MEMORY_SEARCH_PARTITION_PARAMETER = MEMORY_SEARCH_SQL_PARAMETER
MEMORY_SEARCH_SQL_CREATE_PARTITION_VIEW = "CREATE VIEW search_window_assignment AS " + MEMORY_SEARCH_PARTITION_SQL.format(selection=MEMORY_SEARCH_PARTITION_ALL,first_window=MEMORY_SEARCH_PARTITION_FIRST)
MEMORY_SEARCH_SQL_LOCAL_PARTITION = MEMORY_SEARCH_PARTITION_SQL.format(selection=MEMORY_SEARCH_PARTITION_CONVERSATION,first_window=MEMORY_SEARCH_PARTITION_FIRST)
MEMORY_SEARCH_SQL_TAIL_PARTITION = MEMORY_SEARCH_PARTITION_SQL.format(selection=MEMORY_SEARCH_PARTITION_TAIL,first_window=MEMORY_SEARCH_PARTITION_PARAMETER)
# New schema version indicator: view definition is shared and the write
# triggers are installed only after the explicit persistent backfill succeeds.
MEMORY_SEARCH_INCREMENTAL_SCHEMA = Path(__file__).with_name("Memory_search_incremental.sql")
MEMORY_SEARCH_SQL_INCREMENTAL_PRESENT = "SELECT 1 FROM sqlite_schema WHERE name='search_dirty' AND type='table'"
MEMORY_SEARCH_SQL_DIRTY = "SELECT source_id,kind,full_refresh FROM search_dirty ORDER BY kind,source_id"
MEMORY_SEARCH_SQL_DIRTY_CLEAR = "DELETE FROM search_dirty WHERE source_id=? AND kind=?"
MEMORY_SEARCH_KIND_CONVERSATION = "conversation"
MEMORY_SEARCH_KIND_RECORD = "record"
MEMORY_SEARCH_SQL_SOURCE_RECORD = """SELECT record_id,revision,coalesce(title,''),coalesce(body,'') FROM current_base
 WHERE record_id=? AND type NOT IN ('project','conversation','turn')
 AND (trim(coalesce(title,''))<>'' OR trim(coalesce(body,''))<>'')"""
MEMORY_SEARCH_SQL_RECORD_UNIT = "SELECT unit_id,revision,title,body FROM search_unit WHERE kind='record' AND record_id=?"
MEMORY_SEARCH_SQL_INSERT_RECORD = "INSERT INTO search_unit(kind,record_id,revision,title,body) VALUES('record',?,?,?,?)"
MEMORY_SEARCH_SQL_UPDATE_RECORD = "UPDATE search_unit SET revision=?,title=?,body=? WHERE unit_id=?"
MEMORY_SEARCH_SQL_REMOVE_UNIT = "DELETE FROM search_unit WHERE unit_id=?"
MEMORY_SEARCH_SQL_CONVERSATION = """SELECT r.record_id,r.revision,coalesce(r.title,''),coalesce(date(r.created_utc),date(r.changed_utc)),
 coalesce(date(t.source_utc),date(r.created_utc),date(r.changed_utc))
 FROM current_base r LEFT JOIN context_tags t USING(record_id) WHERE r.record_id=? AND r.type='conversation'"""
MEMORY_SEARCH_SQL_WINDOW_MEMBERS = """SELECT turn_record_id,turn_revision,position FROM search_window_turn WHERE window_id=? ORDER BY ordinal"""
MEMORY_SEARCH_SQL_TURN_BODIES = """SELECT a.*,coalesce(v.body,'') AS body FROM ({partition}) a
 JOIN record_revision v ON v.record_revision_id=a.turn_revision_id ORDER BY a.window_no,a.ordinal"""
MEMORY_SEARCH_SQL_FIND_CONTENT = "SELECT unit_id,body FROM search_unit WHERE kind='window' AND body_digest=? AND body<>''"
MEMORY_SEARCH_SQL_INSERT_WINDOW_MEMBER = "INSERT INTO search_window_turn(window_id,ordinal,turn_record_id,turn_revision,position) VALUES(?,?,?,?,?)"
MEMORY_SEARCH_SQL_REMOVE_WINDOW = "DELETE FROM search_window WHERE window_id=?"
MEMORY_SEARCH_SQL_REMOVE_MEMBERS = "DELETE FROM search_window_turn WHERE window_id=?"
MEMORY_SEARCH_SQL_UPDATE_WINDOW = """UPDATE search_window SET unit_id=?,conversation_revision=?,first_date=?,last_date=? WHERE window_id=?"""
MEMORY_SEARCH_SQL_SEED_ONE_TAG = "INSERT INTO search_window_tags(window_id) VALUES(?)"
MEMORY_SEARCH_SQL_INVALIDATE_TAG = """UPDATE search_window_tags SET source_generation=source_generation+1 WHERE window_id=?"""
MEMORY_SEARCH_SQL_UNIT_TITLES = """SELECT DISTINCT coalesce(v.title,'') FROM search_window w
 JOIN record_revision v ON v.record_id=w.conversation_id AND v.revision=w.conversation_revision
 WHERE w.unit_id=? ORDER BY 1"""
MEMORY_SEARCH_SQL_UPDATE_TITLE_IF_CHANGED = "UPDATE search_unit SET title=? WHERE unit_id=? AND title<>?"
MEMORY_SEARCH_SQL_DIRTY_UNITS = """SELECT unit_id FROM search_dirty_unit ORDER BY unit_id"""
MEMORY_SEARCH_SQL_DIRTY_UNIT_ADD = "INSERT OR IGNORE INTO search_dirty_unit VALUES(?)"
MEMORY_SEARCH_MEMBERSHIP_SCHEMA = Path(__file__).with_name("Memory_search_membership.sql")
MEMORY_SEARCH_MEMBERSHIP_TABLES = """SELECT count(*) FROM sqlite_schema
 WHERE type='table' AND name IN ('search_window','search_window_turn')"""
MEMORY_SEARCH_MEMBERSHIP_VIEWS = """SELECT count(*) FROM sqlite_schema
 WHERE type='view' AND name IN ('search_window_membership','search_window_evidence')"""
MEMORY_SEARCH_SQL_LAST_WINDOW = """SELECT window_id,window_no,position,turn_record_id
 FROM search_window_membership WHERE conversation_id=? AND ordinal=1
 ORDER BY window_no DESC LIMIT 1"""
MEMORY_SEARCH_SQL_LAST_MEMBER = """SELECT position,turn_record_id FROM search_window_membership
 WHERE conversation_id=? ORDER BY window_no DESC,ordinal DESC LIMIT 1"""
MEMORY_SEARCH_SQL_UNSAFE_APPEND = """SELECT 1 FROM record r WHERE r.parent_record_id=? AND r.type='turn'
 AND NOT EXISTS(SELECT 1 FROM search_window_turn t WHERE t.turn_record_id=r.record_id)
 AND (r.position IS NULL OR r.position<? OR (r.position=? AND r.record_id<=?)) LIMIT 1"""
MEMORY_SEARCH_SQL_WINDOWS_FROM = """SELECT w.window_id,w.window_no,w.unit_id,w.conversation_revision,w.first_date,w.last_date,u.body
 FROM search_window w JOIN search_unit u USING(unit_id) WHERE w.conversation_id=? AND w.window_no>=? ORDER BY w.window_no"""
MEMORY_SEARCH_SQL_SEPARATOR = "SELECT separator FROM search_window_text_policy"
MEMORY_SEARCH_FIELD_WINDOW_NO = "window_no"
MEMORY_SEARCH_FIELD_RECORD_ID = "turn_record_id"
MEMORY_SEARCH_FIELD_REVISION = "turn_revision"
MEMORY_SEARCH_FIELD_POSITION = "position"
MEMORY_SEARCH_FIELD_BODY = "body"
MEMORY_SEARCH_FIELD_DATE = "source_date"

MEMORY_SEARCH_SQL_DIRTY_TURNS = "SELECT turn_record_id FROM search_dirty_turn"
MEMORY_SEARCH_SQL_CLEAR_DIRTY_TURNS = "DELETE FROM search_dirty_turn"
MEMORY_SEARCH_SQL_UNIT_EXISTS = "SELECT 1 FROM search_unit WHERE unit_id=? AND kind='window'"
MEMORY_SEARCH_SQL_CLEAR_DIRTY_UNITS = "DELETE FROM search_dirty_unit"
MEMORY_SEARCH_SQL_DIRTY_UNITS_PRESENT = "SELECT 1 FROM search_dirty_unit LIMIT 1"
MEMORY_SEARCH_SQL_TURN_DIRTY_PRESENT = "SELECT 1 FROM search_dirty_turn LIMIT 1"
MEMORY_SEARCH_SQL_WINDOW_ORPHAN_CHECK = "SELECT 1 FROM search_window WHERE unit_id=? LIMIT 1"

# Context-tag maintenance shares its original batch settings, extractor,
# algorithm version and cancellation cadence with the persistent window index.
MEMORY_TAG_PROGRESS_STEPS = 10000
MEMORY_TAG_ERR_BATCH_SIZE = "Invalid context-tag batch size"
MEMORY_TAG_ERR_SOURCE_ID = "Unexpected nonpositive source record ID"
MEMORY_TAG_ERR_PUBLICATION = "Window tag publication did not cover the extracted generation"
MEMORY_TAG_REFRESH_ACTION = "refresh-index"
MEMORY_TAG_REFRESH_SCANNED = "scanned"
MEMORY_TAG_REFRESH_PUBLISHED = "published"
MEMORY_TAG_COVERAGE = "tag_coverage"
MEMORY_TAG_COVERAGE_WINDOWS = "windows"
MEMORY_TAG_COVERAGE_DOCUMENTS = "documents"
MEMORY_TAG_COVERAGE_OTHER = "ordinary_records_without_tags"
MEMORY_TAG_COVERAGE_FIELDS = ("total","ready_nonempty","ready_empty","pending")

MEMORY_TAG_SQL_RECORD_BATCH = """SELECT t.record_id, CASE WHEN r.type='conversation' THEN coalesce(
              (SELECT sum(length(v.body)) FROM current_record v WHERE v.parent_record_id=r.record_id AND v.type='turn'),0)
              ELSE coalesce(length(r.body),0) END AS n
              FROM context_tags t JOIN current_record r ON r.record_id=t.record_id WHERE """ + MEMORY_DISCOVERY_PENDING + " ORDER BY t.record_id LIMIT ?"
MEMORY_TAG_SQL_WINDOW_PENDING = """SELECT 1 WHERE EXISTS(SELECT 1 FROM search_window_tags t WHERE """ + MEMORY_DISCOVERY_PENDING + """)
 OR EXISTS(SELECT 1 FROM search_dirty) OR EXISTS(SELECT 1 FROM search_dirty_unit)
 OR EXISTS(SELECT 1 FROM search_dirty_turn)"""
# Same readiness predicate for both coverage populations. Missing tag state
# (if any) counts as pending, not as a successfully processed empty tag.
MEMORY_TAG_SQL_COVERAGE_COUNTS = """SELECT count(*),
 count(CASE WHEN t.source_generation=t.tag_generation AND t.algorithm_version=? AND t.context_tag<>'' THEN 1 END),
 count(CASE WHEN t.source_generation=t.tag_generation AND t.algorithm_version=? AND t.context_tag='' THEN 1 END)"""
MEMORY_TAG_SQL_WINDOW_COVERAGE = MEMORY_TAG_SQL_COVERAGE_COUNTS + """
 FROM search_window w LEFT JOIN search_window_tags t USING(window_id)"""
MEMORY_TAG_SQL_DOCUMENT_COVERAGE = MEMORY_TAG_SQL_COVERAGE_COUNTS + """
 FROM search_unit u JOIN record r ON r.record_id=u.record_id
 LEFT JOIN context_tags t ON t.record_id=r.record_id WHERE u.kind='record' AND r.type='document'"""
MEMORY_TAG_SQL_OTHER_COVERAGE = """SELECT count(*) FROM search_unit u JOIN record r ON r.record_id=u.record_id
 WHERE u.kind='record' AND r.type<>'document'"""

# Complete persisted tag status view, derived from the same algorithm version as extraction.
MEMORY_TAG_STATUS_VIEW = _memory_source("Memory_context_tags_view.sql").format(algorithm_version=MEMORY_DISCOVERY_VERSION)

MEMORY_TAG_STATUS_VIEW_READ = "SELECT sql FROM sqlite_schema WHERE name='context_tags_view' AND type='view'"
MEMORY_TAG_STATUS_VIEW_DROP = "DROP VIEW IF EXISTS context_tags_view"
MEMORY_SCHEMA_SEPARATOR = ";\n"

# Distinct title representations share the canonical body. All entries use
# one FTS corpus; negative entry IDs are internal alternate title row IDs.
MEMORY_SEARCH_SQL_VARIANTS_PRESENT = "SELECT 1 FROM sqlite_schema WHERE name='search_title_variant' AND type='table'"
MEMORY_SEARCH_SQL_VARIANTS = "SELECT title FROM search_title_variant WHERE unit_id=?"
MEMORY_SEARCH_SQL_ADD_VARIANT = "INSERT INTO search_title_variant(unit_id,title) VALUES(?,?)"
MEMORY_SEARCH_SQL_DELETE_VARIANT = "DELETE FROM search_title_variant WHERE unit_id=? AND title=?"
MEMORY_SEARCH_SQL_ALL_WINDOWS = "SELECT unit_id FROM search_unit WHERE kind='window' ORDER BY unit_id"
MEMORY_SEARCH_SQL_DROP_FTS = "DROP TABLE search_unit_fts"
MEMORY_SEARCH_SQL_FTS_TRIGGER_NAMES = ("search_unit_insert","search_unit_delete","search_unit_update")
MEMORY_SEARCH_SQL_DROP_FTS_TRIGGER = "DROP TRIGGER IF EXISTS {}"
MEMORY_SEARCH_FTS_SCHEMA_BEGIN = "-- BEGIN SEARCH FTS SCHEMA"
MEMORY_SEARCH_FTS_SCHEMA_END = "-- END SEARCH FTS SCHEMA"

# Persistent read-only search. Named parameter bindings are the public query
# selection, not interpolated SQL. Page ranking selects eligible occurrences
# before collapsing canonical units.
MEMORY_PERSISTENT_SEARCH_HITS = """SELECT rowid AS entry_id,rank,1 AS exact_match FROM search_unit_fts WHERE search_unit_fts MATCH :query"""
MEMORY_PERSISTENT_SEARCH_STEM_HITS = _memory_source("Memory_search_stem_hits.sql")
MEMORY_PERSISTENT_SEARCH_RECENT = """SELECT unit_id AS entry_id,NULL AS rank,NULL AS exact_match FROM search_unit"""
MEMORY_PERSISTENT_SEARCH_PAGE = _memory_source("Memory_search_results_page.sql")
MEMORY_PERSISTENT_SEARCH_QUERY_SQL = MEMORY_PERSISTENT_SEARCH_PAGE.format(hits=MEMORY_PERSISTENT_SEARCH_HITS)
MEMORY_PERSISTENT_SEARCH_STEM_SQL = MEMORY_PERSISTENT_SEARCH_PAGE.format(hits=MEMORY_PERSISTENT_SEARCH_STEM_HITS)
MEMORY_PERSISTENT_SEARCH_RECENT_SQL = MEMORY_PERSISTENT_SEARCH_PAGE.format(hits=MEMORY_PERSISTENT_SEARCH_RECENT)
MEMORY_PERSISTENT_SEARCH_WINDOW = """SELECT i.conversation_id AS record_id,i.conversation_revision_id AS record_revision_id,
 v.revision,'conversation' AS type,i.title,i.project_id,i.project,i.window_no,i.first_sequence,i.last_sequence,
 i.turn_count,i.first_turn_id,i.last_turn_id,i.first_date,i.last_date AS date,
 i.context_tag,i.source_generation,i.tag_generation,i.algorithm_version
 FROM search_window_info i JOIN record_revision v ON v.record_revision_id=i.conversation_revision_id WHERE i.window_id=?"""
MEMORY_PERSISTENT_SEARCH_RECORD = """SELECT v.record_id,v.record_revision_id,v.revision,v.type,v.title,v.project_id,p.name AS project,
 coalesce(date(t.source_utc),date(v.created_utc),date(v.changed_utc)) AS date,
 v.position,v.created_utc,v.changed_utc,v.speaker,v.parent_record_id,
 t.context_tag,t.source_generation,t.tag_generation,t.algorithm_version
 FROM search_unit u JOIN record_base v ON v.record_id=u.record_id AND v.revision=u.revision
 LEFT JOIN project p ON p.project_id=v.project_id LEFT JOIN context_tags t ON t.record_id=v.record_id WHERE u.unit_id=?"""
MEMORY_PERSISTENT_SEARCH_MEMBERS = """SELECT e.record_id,e.record_revision_id,e.revision,e.position,e.speaker,
 e.created_utc,e.body,'turn' AS type FROM search_window_evidence e WHERE e.window_id=? ORDER BY e.ordinal"""
MEMORY_PERSISTENT_SEARCH_RECORD_EVIDENCE = """SELECT v.record_id,v.record_revision_id,v.revision,v.position,v.speaker,
 v.created_utc,v.body,v.type FROM search_unit u JOIN record_base v ON v.record_id=u.record_id AND v.revision=u.revision WHERE u.unit_id=?"""
MEMORY_PERSISTENT_SEARCH_ALIASES = """SELECT conversation_id AS record_id,conversation_revision_id AS record_revision_id,
 window_no,title,last_date AS date,first_turn_id,last_turn_id,project_id,project
 FROM search_window_info WHERE unit_id=? AND window_id<>? ORDER BY conversation_id,window_no"""
MEMORY_PERSISTENT_SEARCH_READ_WINDOW = """SELECT window_id FROM search_window WHERE conversation_id=? AND window_no=?"""
MEMORY_PERSISTENT_SEARCH_EXCERPT = """SELECT substr(snippet(search_unit_fts,-1,'','',' … ',?),1,?) FROM search_unit_fts WHERE rowid=? AND search_unit_fts MATCH ?"""
MEMORY_PERSISTENT_SEARCH_HIGHLIGHT = """SELECT highlight(search_unit_fts,0,?,?),highlight(search_unit_fts,1,?,?)
 FROM search_unit_fts WHERE rowid=? AND search_unit_fts MATCH ?"""
MEMORY_PERSISTENT_SEARCH_PROJECT_EXISTS = "SELECT 1 FROM project WHERE project_id=?"
MEMORY_PERSISTENT_SEARCH_DIRTY = """SELECT EXISTS(SELECT 1 FROM search_dirty) OR EXISTS(SELECT 1 FROM search_dirty_unit) OR EXISTS(SELECT 1 FROM search_dirty_turn)"""
MEMORY_PERSISTENT_SEARCH_FIELDS = ("record_id","record_revision_id","revision","type","title","project_id","project","window_no",
 "first_sequence","last_sequence","turn_count","first_turn_id","last_turn_id","first_date","date","position","created_utc","changed_utc","speaker","parent_record_id")
MEMORY_PERSISTENT_READ_FIELDS = ("record_id","record_revision_id","position","speaker","created_utc")
MEMORY_PERSISTENT_SEARCH_CURSOR_FIELDS = frozenset(("query","date_from","date_to","limit","offset","project_id"))
MEMORY_PERSISTENT_READ_CURSOR_FIELDS = frozenset(("id","window_no","member_key","offset"))
MEMORY_PERSISTENT_SEARCH_ERR_UNAVAILABLE = "Persistent search index is not ready. Run Memory's materialize-search maintenance action."
MEMORY_PERSISTENT_SEARCH_ERR_CONTINUE = "For more results, copy next_page alone."
MEMORY_PERSISTENT_SEARCH_ERR_CURSOR = "Invalid window search continuation."
MEMORY_PERSISTENT_SEARCH_ERR_DATES = "date_from must not be after date_to."
MEMORY_PERSISTENT_SEARCH_ERR_QUERY = "Query exceeds configured search_query_chars."
MEMORY_PERSISTENT_SEARCH_ERR_OFFSET = "Invalid continuation offset."
MEMORY_PERSISTENT_SEARCH_ERR_LIMIT = "Use a positive result count."
MEMORY_PERSISTENT_SEARCH_ERR_PROJECT = "Project not found."
MEMORY_PERSISTENT_READ_ERR_CURSOR = "Invalid window read continuation."
MEMORY_PERSISTENT_READ_ERR_OFFSET = "Invalid window offset."
MEMORY_PERSISTENT_READ_ERR_MISSING = "Window no longer exists; repeat the search."
MEMORY_PERSISTENT_READ_ERR_CHANGED = "Window changed; repeat the search or read original revision IDs."
MEMORY_PERSISTENT_SEARCH_NOT_APPLICABLE = "not_applicable"
MEMORY_PERSISTENT_SEARCH_READY = "ready"
MEMORY_PERSISTENT_SEARCH_PENDING = "pending"
MEMORY_PERSISTENT_SEARCH_EMPTY = "empty"
MEMORY_PERSISTENT_SEARCH_UNSUPPORTED = "unsupported"
MEMORY_PERSISTENT_SEARCH_NO_QUERY = "No query anchor."
MEMORY_PERSISTENT_SEARCH_NO_LEXICAL = "No lexical word anchors in matching text."
MEMORY_PERSISTENT_SEARCH_SCOPE = "distinct results on this page"
# Parallel derived index, same SQLite Porter tokenizer used by discovery.
MEMORY_SEARCH_EXACT_FTS = "search_unit_fts"
MEMORY_SEARCH_STEM_FTS = "search_unit_stem_fts"
MEMORY_SEARCH_STEM_SCHEMA_BEGIN = "-- BEGIN SEARCH STEM SCHEMA"
MEMORY_SEARCH_STEM_SCHEMA_END = "-- END SEARCH STEM SCHEMA"
MEMORY_SEARCH_INDEX_TRIGGERS_BEGIN = "-- BEGIN SEARCH INDEX TRIGGERS"
MEMORY_SEARCH_INDEX_TRIGGERS_END = "-- END SEARCH INDEX TRIGGERS"
MEMORY_SEARCH_EXACT_TRIGGER_PREFIX = ("search_unit_", "search_variant_")
MEMORY_SEARCH_STEM_TRIGGER_PREFIX = ("search_stem_unit_", "search_stem_variant_")
MEMORY_SEARCH_TRIGGER_DECLARATION = "CREATE TRIGGER IF NOT EXISTS "
MEMORY_SEARCH_SQL_STEM_PRESENT = "SELECT 1 FROM sqlite_schema WHERE name='search_unit_stem_fts' AND type='table'"
MEMORY_SEARCH_SQL_STEM_TRIGGERS_PRESENT = "SELECT count(*) FROM sqlite_schema WHERE type='trigger' AND name IN ('search_stem_unit_insert','search_stem_unit_delete','search_stem_unit_update','search_stem_variant_insert','search_stem_variant_delete')"
MEMORY_SEARCH_STEM_TRIGGER_COUNT = 5
MEMORY_SEARCH_SQL_STEM_REBUILD = MEMORY_SEARCH_SQL_FTS_REBUILD.replace(MEMORY_SEARCH_EXACT_FTS,MEMORY_SEARCH_STEM_FTS)
MEMORY_SEARCH_SQL_STEM_CHECK = MEMORY_SEARCH_SQL_FTS_CHECK.replace(MEMORY_SEARCH_EXACT_FTS,MEMORY_SEARCH_STEM_FTS)
MEMORY_PERSISTENT_SEARCH_STEM_EXCERPT = MEMORY_PERSISTENT_SEARCH_EXCERPT.replace(MEMORY_SEARCH_EXACT_FTS,MEMORY_SEARCH_STEM_FTS)
MEMORY_PERSISTENT_SEARCH_STEM_HIGHLIGHT = MEMORY_PERSISTENT_SEARCH_HIGHLIGHT.replace(MEMORY_SEARCH_EXACT_FTS,MEMORY_SEARCH_STEM_FTS)
MEMORY_SEARCH_BENDING_METHOD = "sqlite_fts5_porter"
MEMORY_SEARCH_BENDING_AUTOMATIC = "automatic"
MEMORY_SEARCH_BENDING_EXACT = "exact"
MEMORY_SEARCH_BENDING_NONE = "not_applicable"
MEMORY_SEARCH_BENDING_WORD_FORM = "word_form"
MEMORY_SEARCH_BENDING_SCOPE = "matched forms in returned page"
MEMORY_SEARCH_BENDING_GUIDE = _memory_source("Memory_search_guide.md")
MEMORY_PERSISTENT_SEARCH_ALIAS_NOTICE = "Other occurrences of identical body text; not necessarily matches to this query or its filters."
MEMORY_PERSISTENT_SEARCH_QUOTE = '"'
MEMORY_PERSISTENT_SEARCH_TAG_SEPARATOR = ";"
MEMORY_PERSISTENT_SEARCH_NDX = MEMORY_DISCOVERY_NDX
MEMORY_PERSISTENT_SEARCH_CONVERSATION = "conversation"
MEMORY_PERSISTENT_SEARCH_DOCUMENT = "document"
MEMORY_PERSISTENT_SEARCH_JSON_SEPARATORS = (",",":")


MEMORY_SEARCH_FIELD_QUERY = 'Words or phrase in title or text. Omit to list recent records.'

MEMORY_SEARCH_FIELD_WINDOW_DATE = 'Window latest turn or document source date, inclusive, YYYY-MM-DD (UTC).'

MEMORY_SEARCH_FIELD_CONTINUATION = 'For more results, copy next_page unchanged.'

MEMORY_SEARCH_FIELD_PAGE_SIZE = 'Optional page size; omit for the configured default.'

MEMORY_SEARCH_FIELD_PROJECT = 'Optional project and its descendants; use an ID returned by memory_project_search.'

# Owner-local search page uses the same public search engine and cursors.
MEMORY_SEARCH_UI_PATH = "/search"
MEMORY_SEARCH_UI_PAGE = ("Search", "search.html", "search")
MEMORY_SEARCH_UI_API_PATH = "/memory" + MEMORY_SEARCH_UI_PATH
MEMORY_SEARCH_UI_QUERY_FIELDS = {"action", "arguments"}
MEMORY_SEARCH_UI_SEARCH_FIELDS = "query date_from date_to cursor limit project_id"
MEMORY_SEARCH_UI_WINDOW_FIELDS = "id cursor"
MEMORY_SEARCH_UI_INFO = "info"
MEMORY_SEARCH_UI_SEARCH = "search"
MEMORY_SEARCH_UI_WINDOW = "window"

MEMORY_SEARCH_UI_ACTION_KEY = "action"
MEMORY_SEARCH_UI_PROJECTS_KEY = "projects"
MEMORY_SEARCH_UI_UNKNOWN_ACTION = "Unknown search action."

# Deterministic generated orientation.
MEMORY_CONTENT_MAP_KEY = "content_map"
MEMORY_CONTENT_MAP_TITLE = "Content Map"
MEMORY_CONTENT_MAP_DESCRIPTION = "An automatically generated project and subject map. Counts and latest dates cover direct project content; tags cover the whole project including subprojects and are search leads, not verified claims. Read-only here."
MEMORY_CONTENT_MAP_RECORD_KEY = "orientation-content-map"
MEMORY_CONTENT_MAP_ROW = (MEMORY_CONTENT_MAP_KEY, MEMORY_CONTENT_MAP_TITLE, MEMORY_CONTENT_MAP_DESCRIPTION,
                          "system", 15, "mika-memory", MEMORY_CONTENT_MAP_RECORD_KEY, None, 0)
MEMORY_CONTENT_MAP_CATALOGUE_EXISTS = "SELECT 1 FROM orientation WHERE key=?"
MEMORY_CONTENT_MAP_CATALOGUE_INSERT = "INSERT OR IGNORE INTO orientation(key,title,description,maintained_by,position,project,record_key,original_body,legacy_fallback) VALUES(?,?,?,?,?,?,?,?,?)"
MEMORY_CONTENT_MAP_ROW_SQL = "SELECT * FROM orientation_current WHERE key=?"
MEMORY_CONTENT_MAP_GENERATED_COLUMN = "generated_body"
MEMORY_CONTENT_MAP_COLUMN_SQL = "SELECT 1 FROM pragma_table_info('orientation') WHERE name=?"
MEMORY_CONTENT_MAP_ADD_COLUMN = "ALTER TABLE orientation ADD COLUMN generated_body TEXT"
MEMORY_CONTENT_MAP_DROP_VIEW = "DROP VIEW IF EXISTS orientation_current"
MEMORY_CONTENT_MAP_UPDATE = "UPDATE orientation SET generated_body=? WHERE key=?"
MEMORY_CONTENT_MAP_VIEW_PREFIX = "CREATE VIEW"
MEMORY_CONTENT_MAP_INVENTORY = Path(__file__).with_name("Memory_content_map.sql")
MEMORY_CONTENT_MAP_HEADER = "# Memory content map"
MEMORY_CONTENT_MAP_SCOPE = "{titles} folded titles in {projects} populated projects. Counts and latest dates refer to direct project content. Tags cover each whole project including subprojects and are automatically extracted search leads, not verified claims."
MEMORY_CONTENT_MAP_GUIDE = _memory_source("Memory_content_map_guide.md")
MEMORY_CONTENT_MAP_SECTION = "## Projects"
MEMORY_CONTENT_MAP_NODE = "{indent}- {name} ({count} {label}; {date}): {tags}"
MEMORY_CONTENT_MAP_TITLE_SINGULAR = "title"
MEMORY_CONTENT_MAP_TITLE_PLURAL = "titles"
MEMORY_CONTENT_MAP_SPACE = " "
MEMORY_CONTENT_MAP_INDENT = "  "
MEMORY_CONTENT_MAP_PATH_SEPARATOR = " / "
MEMORY_CONTENT_MAP_LINE_SEPARATOR = "\n"
MEMORY_CONTENT_MAP_UNKNOWN_DATE = "unknown"
MEMORY_CONTENT_MAP_DOCUMENT = "document"
MEMORY_CONTENT_MAP_EMPTY_ATTRIBUTES = "{}"
MEMORY_CONTENT_MAP_SYNTHETIC_RECORDS = "CREATE TABLE current_record(record_id INTEGER PRIMARY KEY,type TEXT,title TEXT,body TEXT,created_utc TEXT,changed_utc TEXT,identity_attributes TEXT,parent_record_id INTEGER)"
MEMORY_CONTENT_MAP_SYNTHETIC_STATE = "CREATE TABLE context_tags(record_id INTEGER PRIMARY KEY,source_generation INTEGER,tag_generation INTEGER,algorithm_version TEXT)"
MEMORY_CONTENT_MAP_SYNTHETIC_INSERT = "INSERT INTO current_record VALUES(?,?,?,?,?,?,?,?)"
MEMORY_CONTENT_MAP_SYNTHETIC_TAG_INSERT = "INSERT INTO context_tags VALUES(?,?,?,?)"
MEMORY_CONTENT_MAP_STATUS = "status"
MEMORY_CONTENT_MAP_AMBIGUOUS = "ambiguous"
MEMORY_CONTENT_MAP_ERROR = "Content Map orientation is missing or ambiguous."

MEMORY_CONTENT_MAP_IN_MEMORY = ":memory:"
MEMORY_CONTENT_MAP_EMPTY = ""
MEMORY_CONTENT_MAP_CACHE_ATTRIBUTE = "_content_map_snapshot"

MEMORY_CONTENT_MAP_READ_URI = "?mode=ro"
MEMORY_CONTENT_MAP_DATA_VERSION = "PRAGMA data_version"

# Maintained tags for an actual project and its complete descendant population.
MEMORY_PROJECT_TAG_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS project_tags(project_id INTEGER PRIMARY KEY REFERENCES record(record_id) ON DELETE CASCADE, input_hash TEXT NOT NULL, content_tags TEXT NOT NULL)",
    "CREATE VIEW IF NOT EXISTS memory_project_tags_info AS SELECT p.*,t.content_tags FROM memory_project_info p LEFT JOIN project_tags t USING(project_id)",
)
MEMORY_PROJECT_TAG_INSTALLED = "SELECT 1 FROM sqlite_schema WHERE name='memory_project_tags_info' AND type='view'"
MEMORY_PROJECT_TAG_PROJECTS = "SELECT project_id,name FROM project ORDER BY name,project_id"
MEMORY_PROJECT_TAG_DESCENDANTS = "SELECT ancestor_id,descendant_id FROM project_descendants ORDER BY ancestor_id,descendant_id"
MEMORY_PROJECT_TAG_STORED = "SELECT project_id,input_hash,content_tags FROM project_tags ORDER BY project_id"
MEMORY_PROJECT_TAG_UPSERT = "INSERT INTO project_tags(project_id,input_hash,content_tags) VALUES(?,?,?) ON CONFLICT(project_id) DO UPDATE SET input_hash=excluded.input_hash,content_tags=excluded.content_tags WHERE input_hash<>excluded.input_hash OR content_tags<>excluded.content_tags"
MEMORY_PROJECT_TAG_DELETE = "DELETE FROM project_tags WHERE project_id=?"
MEMORY_PROJECT_TAG_INFO = "SELECT * FROM memory_project_tags_info WHERE project_id=?"
MEMORY_PROJECT_TAG_CHILDREN = "SELECT * FROM memory_project_tags_info WHERE parent_project_id=? AND hidden=0 ORDER BY name COLLATE NOCASE"
MEMORY_PROJECT_TAG_LIST = "SELECT * FROM memory_project_tags_info WHERE hidden=0 AND (? IS NULL OR instr(lower(name),lower(?))>0) ORDER BY name COLLATE NOCASE,project_id LIMIT ? OFFSET ?"
MEMORY_PROJECT_TAG_ENCODING = "utf-8"

MEMORY_PROJECT_TAG_DESCRIPTION_UPDATE = "UPDATE orientation SET description=? WHERE key=? AND description<>?"

MEMORY_CONTENT_MAP_UNASSIGNED = "## Unassigned content"
MEMORY_CONTENT_MAP_UNASSIGNED_SCOPE = "{titles} folded titles without a project."

# Bootstrap guidance migration for the retired public tool, preserving other owner text.
MEMORY_CONTENT_MAP_BOOTSTRAP_KEY = "bootstrap"
MEMORY_CONTENT_MAP_BOOTSTRAP_REPLACEMENTS = (
    ('memory_document_read to inspect original evidence, and memory_discover to explore relationships.', 'and memory_document_read to inspect original evidence.'),
    ("Use memory_orientation_update with key, complete revised body and expected_revision copied from the document's edit_revision in memory_initialize. A missing optional document can be created with its returned edit_revision. Re-read if there is a revision conflict.", "Use memory_bootstrap(), memory_intellectual_present() or memory_persistent_attention() to read or maintain the corresponding document. Each returned document includes its own maintenance guide outside its body. Use append, replace or remove for targeted edits, and write only for an intentional complete rewrite. Revision history is automatic; no revision argument is needed."),
    ("Use memory_bootstrap_update, memory_intellectual_present_update or memory_persistent_attention_update for the corresponding document. Supply the complete revised body and expected_revision copied from that document's edit_revision in memory_initialize. A missing optional document can be created with its returned edit_revision. Re-read if there is a revision conflict.", "Use memory_bootstrap(), memory_intellectual_present() or memory_persistent_attention() to read or maintain the corresponding document. Each returned document includes its own maintenance guide outside its body. Use append, replace or remove for targeted edits, and write only for an intentional complete rewrite. Revision history is automatic; no revision argument is needed."),
    ("memory_ip_update", "memory_intellectual_present"),
    ("memory_overview", "memory_content_map"),
    ("Use manual_lookup on the corresponding module to inspect its current tools and schemas.", "Use tool_guide() on the corresponding module to discover its capabilities and how to use them."),
    ("Use manual() on the corresponding module to read its complete current tool manual.", "Use tool_guide() on the corresponding module to discover its capabilities and how to use them."),
    ("including Bootstrap, Good Morning Mika (GMM),", "including Bootstrap, Content Map, Good Morning Mika (GMM),"),
    ("Bootstrap page. GMM and IP remain read-only in that page.", "Bootstrap page. Content Map, GMM and IP remain read-only in that page."),
    ("including Bootstrap, Content Map, Good Morning Mika (GMM),", "including Bootstrap, Content Map, Context History,"),
    ("GMM is the automatically maintained orientation to accumulated conversation history.", "Context History answers: How did we arrive here? It is the automatically maintained orientation to accumulated conversation history. Retrieve it at any point with memory_context_history()."),
    ("Bootstrap page. Content Map, GMM and IP remain read-only in that page.", "Bootstrap page. Content Map, Context History and IP remain read-only in that page."),
)
MEMORY_CONTENT_MAP_BOOTSTRAP_ORIGINAL = "UPDATE orientation SET original_body=? WHERE key=?"
MEMORY_CONTENT_MAP_BOOTSTRAP_ACTOR = "content-map-tool-migration"
MEMORY_CONTENT_MAP_BOOTSTRAP_REASON = "Update orientation guidance for renamed Content Map tool"
MEMORY_CONTENT_MAP_BOOTSTRAP_FIELD_ORIGINAL = "original_body"
MEMORY_CONTENT_MAP_BOOTSTRAP_FIELD_RECORD = "record_id"
MEMORY_CONTENT_MAP_BOOTSTRAP_FIELD_REVISION = "revision"
MEMORY_CONTENT_MAP_BOOTSTRAP_FIELD_BODY = "body"

# Named public orientation document editors share one transactional mechanism.
# Context History is the public name of the existing GMM orientation.
# Preserve the generator, source record identity and provenance.
MEMORY_CONTEXT_HISTORY_KEY = "context_history"
MEMORY_CONTEXT_HISTORY_LEGACY_KEY = "gmm"
MEMORY_CONTEXT_HISTORY_TITLE = "Context History"
MEMORY_CONTEXT_HISTORY_DESCRIPTION = "How did we arrive here? Automatically maintained historical context from the selected archive, for reconnecting with previous work and experiences. Read-only here."
MEMORY_CONTEXT_HISTORY_HEADING = "# Context History"
MEMORY_CONTEXT_HISTORY_RECORD_TITLE = "Context History — current orientation"
MEMORY_CONTEXT_HISTORY_CATALOGUE_READ = "SELECT key,title,description FROM orientation WHERE key IN (?,?)"
MEMORY_CONTEXT_HISTORY_CATALOGUE_RENAME = "UPDATE orientation SET key=?,title=?,description=? WHERE key=?"
MEMORY_ORIENTATION_BOOTSTRAP_KEY = MEMORY_CONTENT_MAP_BOOTSTRAP_KEY
MEMORY_ORIENTATION_IP_KEY = "ip"
MEMORY_ORIENTATION_ATTENTION_KEY = "persistent_attention"
MEMORY_ORIENTATION_EDITOR_ACTOR = "local-owner"

# Action vocabulary and the self-orienting metadata have one owning definition.
MEMORY_ORIENTATION_READ = "read"
MEMORY_ORIENTATION_APPEND = "append"
MEMORY_ORIENTATION_REPLACE = "replace"
MEMORY_ORIENTATION_REMOVE = "remove"
MEMORY_ORIENTATION_WRITE = "write"
MEMORY_ORIENTATION_ACTIONS = (MEMORY_ORIENTATION_READ, MEMORY_ORIENTATION_APPEND,
    MEMORY_ORIENTATION_REPLACE, MEMORY_ORIENTATION_REMOVE, MEMORY_ORIENTATION_WRITE)
MEMORY_ORIENTATION_ACTION_FIELD = "Read (default), append, replace, remove, or write the complete body."
MEMORY_ORIENTATION_TEXT_FIELD = "Text to append, replacement text, or complete body for write."
MEMORY_ORIENTATION_TARGET_FIELD = "Unique exact existing text to replace or remove."
MEMORY_ORIENTATION_ACTION_ERROR = "Unknown action. Use read, append, replace, remove or write."
MEMORY_ORIENTATION_ARGUMENT_ERROR = "Use text for append/write; target and text for replace; target for remove; no text or target for read."
MEMORY_ORIENTATION_TARGET_ERROR = "Target must be nonempty and occur exactly once in the current body. Read the document and select a unique exact passage."
MEMORY_ORIENTATION_APPEND_ERROR = "Append text must not be empty."
MEMORY_ORIENTATION_EMPTY = ""
MEMORY_ORIENTATION_NEWLINE = "\n"
MEMORY_ORIENTATION_LINE_ENDINGS = ("\r", "\n")
MEMORY_ORIENTATION_CRLF = "\r\n"
MEMORY_ORIENTATION_SHARED = "shared"
MEMORY_ORIENTATION_LLM = "llm"
MEMORY_ORIENTATION_AMBIGUOUS = "ambiguous"
MEMORY_ORIENTATION_MISSING = "missing"
MEMORY_ORIENTATION_READONLY_ERROR = "This orientation document is read-only for this actor."
MEMORY_ORIENTATION_AMBIGUOUS_ERROR = "Orientation document is ambiguous. Resolve the duplicate documents before editing."
MEMORY_ORIENTATION_BODY_TYPE_ERROR = "Orientation body must be text."
MEMORY_ORIENTATION_RECORD_TYPE = "document"
MEMORY_ORIENTATION_CREATE_REASON = "Initial orientation document"
MEMORY_ORIENTATION_UPDATE_REASON = "Orientation document update"
MEMORY_ORIENTATION_FIELD_KEY = "key"
MEMORY_ORIENTATION_FIELD_STATUS = "status"
MEMORY_ORIENTATION_FIELD_TITLE = "title"
MEMORY_ORIENTATION_FIELD_BODY = "body"
MEMORY_ORIENTATION_FIELD_MAINTAINED_BY = "maintained_by"
MEMORY_ORIENTATION_FIELD_RECORD_ID = "record_id"
MEMORY_ORIENTATION_FIELD_REVISION = "revision"
MEMORY_ORIENTATION_FIELD_RECORD_REVISION_ID = "record_revision_id"
MEMORY_ORIENTATION_FIELD_RECORD_KEY = "record_key"
MEMORY_ORIENTATION_FIELD_PROJECT = "project"
MEMORY_ORIENTATION_FIELD_ORIGINAL_BODY = "original_body"
MEMORY_ORIENTATION_FIELD_EDIT_REVISION = "edit_revision"
MEMORY_ORIENTATION_FIELD_MAINTENANCE = "maintenance"
MEMORY_ORIENTATION_FIELD_TOOL = "tool"
MEMORY_ORIENTATION_FIELD_PURPOSE = "purpose"
MEMORY_ORIENTATION_FIELD_WHEN_TO_MAINTAIN = "when_to_maintain"
MEMORY_ORIENTATION_FIELD_INSTRUCTIONS = "instructions"
MEMORY_ORIENTATION_FIELD_ACTION = "action"
MEMORY_ORIENTATION_FIELD_CHANGED = "changed"
MEMORY_ORIENTATION_EDITOR_GUIDANCE = {
    MEMORY_ORIENTATION_BOOTSTRAP_KEY: (
        "memory_bootstrap",
        "Shared orientation to the working environment, available capabilities and established practices.",
        "Maintain jointly with the user when a lasting improvement to the working environment or established practice warrants it."),
    MEMORY_ORIENTATION_IP_KEY: (
        "memory_intellectual_present",
        "Optional continuity of current understanding, interests, aims and open questions.",
        "Maintain when sustained context makes continuity useful or the user requests it. Do not manufacture an IP or update it routinely."),
    MEMORY_ORIENTATION_ATTENTION_KEY: (
        "memory_persistent_attention",
        "Shared things worth encountering at every conversation start.",
        "Keep concise. Preserve still-relevant items, add persistent cues and remove obsolete ones; do not use as a conversation log."),
}
MEMORY_ORIENTATION_EDITOR_INSTRUCTIONS = _memory_source("Memory_orientation_editor.md")

# Rename active tool references without touching archived conversation text.
MEMORY_DOCUMENT_TOOL_RENAMES = {'memory_search': 'memory_document_search', 'memory_insert': 'memory_document_create', 'memory_update': 'memory_document_update', 'memory_read': 'memory_document_read', 'document_search': 'memory_document_search', 'document_create': 'memory_document_create', 'document_update': 'memory_document_update', 'document_read': 'memory_document_read', 'project_search': 'memory_project_search', 'project_create': 'memory_project_create', 'project_rename': 'memory_project_rename', 'project_assign': 'memory_project_assign'}
MEMORY_DOCUMENT_TOOL_RENAME_PATTERN = re.compile(r"\b(?:" + "|".join(MEMORY_DOCUMENT_TOOL_RENAMES) + r")\b")

MEMORY_TAG_STOP_WORDS_SQL = "'a','ability','able','about','above','accuracy','accurately','achieved','achieving','acknowledged','acknowledges','across','actual','actually','added','adding','additional','af','after','agents','aldrig','align','all','alle','allow','allowed','allowing','allows','almost','already','alright','also','alt','although','altid','altså','always','among','an','analyse','analysed','analysis','analyzed','analyzes','and','anden','andet','andre','another','answer','answers','any','anyone','anything','anyway','appeared','appears','approach','approaches','appropriate','archive','archives','are','args','arguments','around','as','ask','asked','asking','asks','aspectratio','assessed','assesses','assessing','assessment','assistant','assistants','asyncimage','asyncimagegroup','at','attempt','attempted','attempts','attention','available','avoid','avoiding','avoids','background','bare','based','be','because','become','becomes','becoming','been','before','being','below','best','better','between','blev','bliver','bool','border','both','box','burde','but','button','by','bytes','både','bør','came','can','caption','card','case','cases','category','center','certain','cfg','changed','changing','chat','check','check-circle','checkcircle','checked','checks','choice','choices','choose','chose','cite','class','classname','clear','clearly','client','cmd','col','collaborate','collaborating','collaboration','collaborative','color','color-subtle','com','come','coming','compared','comparing','comparison','complete','completed','completion','complex','complexity','component','components','config','confirm','confirmed','confirms','consider','considered','considering','consolidated','consolidation','const','content','contextually','continue','continued','continues','conversation','conversations','correct','correctly','could','couldn','count','counts','creative','creativity','current','currently','data','day','days','de','decide','decided','def','dem','demonstrated','demonstrates','demonstrating','den','dens','der','deres','describe','described','describes','describing','desired','desires','despite','det','detail','detailed','details','dict','did','didn','different','dig','din','dine','directly','directories','directory','discover','discovered','discoveries','discovering','discovery','discussed','discussing','discussion','discussions','distinct','distinction','dit','do','docs','does','doesn','doi','doing','don','done','du','during','e.g.','each','earlier','effective','effectively','efter','eg','eight','eller','else','emotional','emotionally','emphasis','emphasize','emphasizes','emphasizing','en','enable','enabled','enables','encourages','encouraging','end','ending','endnu','enough','ensure','ensures','ensuring','entirely','entity','entitydetail','er','especially','establish','established','establishing','et','etc','evaluate','evaluating','evaluation','even','ever','every','everyone','everything','evidenced','exact','exactly','example','examples','exe','existing','experience','experiences','explain','explained','explanation','explanations','exploration','explore','explored','explores','exploring','express','expressed','expresses','expressing','external','factual','fail','failed','failure','faktisk','false','feature','features','feel','feels','felt','few','field','fields','file','filecite','files','final','find','finding','first','five','flex','focused','focuses','focusing','folder','folders','following','follows','for','fordi','format','found','four','fra','from','function','functions','future','før','gap','general','generally','generate','generated','generating','generation','gennem','get','getting','give','given','gives','gjorde','gjort','goal','goals','god','godt','going','good','got','gov','great','grid','grid-item','gør','gøre','had','ham','han','hans','har','has','havde','have','haven','having','he','height','hello','help','helpful','helps','helt','hende','hendes','her','here','herself','hey','hi','high','higher','highly','him','himself','his','how','however','html','http','httprequest','https','humor','humour','hun','hvad','hvem','hvilke','hvilken','hvis','hvor','hvordan','hvorfor','i','i.e.','icon','id','idempotency','ids','ie','if','ikke','im','image','image_query','images','implement','implementation','implemented','implementing','import','importance','important','improve','improved','improvement','improvements','improving','in','include','included','includes','including','incorrect','indeed','indicated','indicates','indicating','indication','individual','information','ingen','input','inputs','instead','instruction','instructions','int','intellectual','interest','interested','interesting','interests','internal','intet','into','investigate','investigated','investigation','investigations','is','isn','issue','issues','it','item','items','its','itself','jeg','jo','jpg','json','just','kan','key','keys','know','knowing','known','kun','kunne','label','language','large','largely','larger','last','later','leading','learn','learned','less','let','lets','lidt','lige','like','likely','limited','line','lines','link','list','literal','little','ll','local','log','logs','long','longer','look','looked','looking','low','lower','made','main','mainly','make','makes','making','man','manual','many','may','maybe','md','me','mean','meaning','meaningful','means','med','meget','mellem','memorycite','men','mere','merely','message','messages','mest','metadata','method','methods','mig','might','min','mindre','mindst','mine','minheight','mit','more','most','mostly','much','must','mustn','my','må','måske','måtte','name','names','necessarily','necessary','need','needed','needs','never','new','next','nice','nih','nine','no','nogen','noget','nogle','nok','none','nor','not','notable','note','notes','nothing','now','nt','null','number','når','observation','observations','observed','of','og','også','ok','okay','old','om','on','once','one','ongoing','only','option','options','or','org','original','os','other','others','otherwise','our','ours','out','output','outputs','over','overall','own','padding','parameter','parameters','particular','particularly','past','path','paths','people','perhaps','person','personal','photograph','photographed','picture','plan','planned','planning','plans','please','png','possible','potential','practical','practicalities','precise','precision','preference','preferences','presented','presenting','presents','pressable','previous','previously','primary','print','prioritize','prioritizes','prioritizing','probably','problem','problems','process','processes','processing','prompts','proposal','proposed','proposes','provide','provided','provides','providing','put','puts','py','python.exe','på','query','question','questions','quite','radius','rather','re','read','readme','reads','ready','really','recent','recognize','recognized','recognizes','recognizing','ref','reflected','reflecting','reflection','reflects','refs','related','relationship','relationships','relevant','remaining','removed','removing','request','requested','requests','required','research','respective','respond','responded','response','responses','rest','result','results','return','reveal','revealing','reveals','review','reviewed','reviews','right','rigtig','role','roles','row','rows','s','sagde','said','samme','sandbox','saw','say','says','schema','scratch','search_query','second','secondary','see','seek','seeking','seeks','seem','seeming','seems','self','selv','server','seven','shall','she','short','shorter','should','shouldn','show','showed','showing','shown','shows','sig','siger','significant','similar','simple','simply','sin','since','sine','sit','six','size','skal','skulle','small','smaller','so','solution','solutions','som','some','somebody','somehow','someone','something','sometimes','source-ids','source_record_id','sources','spacer','span','specific','stage','stages','start','status','step','steps','still','stop','stopped','str','string','strings','stuff','subject','subjects','success','successful','successfully','such','suggested','suggesting','suggestion','suggests','summarization','summarize','summarized','summarizes','summarizing','support','supports','sure','synes','system','systems','så','sådan','t','take','taken','takes','taking','technical','tell','telling','ten','test','testdata','tested','testing','tests','text','textalign','than','thank','thanks','that','the','their','them','themselves','then','there','therefore','these','they','thing','things','think','thinking','third','this','those','though','thought','thoughts','three','through','til','time','times','title','titles','to','today','token','tokens','told','tomorrow','too','took','tool_call','transcript','trial','tried','tror','true','try','trying','turn','turn-id','turns','twice','two','txt','type','types','tænker','tænkte','unavailable','under','understand','understanding','understands','unknown','unless','until','update','updated','updates','url','usage','use','used','useful','usefulness','user','users','using','usually','utf','utf8','value','var','various','ve','ved','version','versions','very','vi','video','vil','ville','virkelig','vision','vores','være','været','want','wanted','wanting','wants','warning','warnings','was','wasn','way','ways','we','well','went','were','weren','what','when','whenever','where','whether','which','while','who','whose','why','width','will','with','within','without','words','work','worked','working','works','worse','worst','would','wouldn','write','writingblock','written','www','xml','yaml','yeah','yep','yes','yesterday','yet','you','your','youre','yours','zero'"
MEMORY_TAG_USER_WEIGHT = 1.6

MEMORY_NDX_PAIR_SEPARATOR = " → "

MEMORY_RANK_EVIDENCE_COUNT = 3

MEMORY_NDX_ONLY = "Use NDX for nearby-word discovery."
MEMORY_NDX_SCAN_ONLY = "scan_offset applies only to NDX."
MEMORY_NDX_WINDOW_FIELD = "window"
