"""Stable values owned by this package; runtime state and user configuration are separate."""
import re

# From SearchStream.py
SEARCH_STREAM_CHUNK_BYTES = 1024*1024

SEARCH_TOKEN = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?", re.UNICODE)

SEARCH_PROPER = re.compile(r"\b[A-ZÀ-ÖØ-Þ][\w’'-]{2,}(?:(?:\s+(?:of|the|and|de|von))?\s+[A-ZÀ-ÖØ-Þ][\w’'-]{2,}){0,4}")

SEARCH_MASK = re.compile(r"\x60\x60\x60[\s\S]*?(?:\x60\x60\x60|\Z)|https?://[^\s>)]+|<[^>\r\n]+>")

SEARCH_SENTENCES = re.compile(r"[^.!?;\r\n]+")

SEARCH_BRIDGE = re.compile(r"[\s*+–—→/-]+")

SEARCH_SEPARATOR = re.compile(r"[\s+–—→/-]")

# Errors and failure messages
SEARCH_ERR_INVALID_WINDOW_SIZE_OVERLAP = 'Invalid window size/overlap.'
SEARCH_ERR_INVALID_PREFERRED_BOUNDARY = 'Invalid preferred boundary.'
SEARCH_ERR_INVALID_PHRASE_LENGTHS = 'Invalid phrase lengths.'
SEARCH_ERR_INVALID_PROXIMITY_BOUND = 'Invalid proximity bound.'
SEARCH_ERR_MATCH_MODE = 'Expected and/or matching.'
SEARCH_ERR_VARIANT_LIMIT = 'Too many phrase variants for supplied policy.'
SEARCH_ERR_INVALID_FTS_EXPRESSION_MODE = 'Invalid FTS expression mode.'
SEARCH_ERR_INVALID_ROW_BOUND = 'Invalid row bound.'
SEARCH_ERR_INVALID_CHARACTER_BOUND = 'Invalid character bound.'
SEARCH_ERR_STALE_SEARCH_CURSOR = 'File changed or search continuation is invalid; restart the search.'
SEARCH_ERR_CHANGED_DURING_SEARCH = 'File changed during search; restart.'
SEARCH_ERR_BINARY_DATA = 'Binary data'

# Local contracts and vocabulary
SEARCH_CURLY_APOSTROPHE = '’'
SEARCH_PLURAL_XES = 'xes'
SEARCH_PLURAL_CHES = 'ches'
SEARCH_PLURAL_SHES = 'shes'
SEARCH_PLURAL_SSES = 'sses'
SEARCH_PLURAL_ZES = 'zes'
SEARCH_PLURAL_IES = 'ies'
SEARCH_SINGULAR_Y = 'y'
SEARCH_PLURAL_S = 's'
SEARCH_UNTRIMMED_SS = 'ss'
SEARCH_UNTRIMMED_US = 'us'
SEARCH_UNTRIMMED_IS = 'is'
SEARCH_UNTRIMMED_OUS = 'ous'
SEARCH_UNCHANGED_SERIES = 'series'
SEARCH_UNCHANGED_SPECIES = 'species'
SEARCH_UNCHANGED_JAMES = 'james'
SEARCH_UNCHANGED_CHARLES = 'charles'
SEARCH_HTML_TAG_PATTERN = '<[^>]*>'
SEARCH_URL_PATTERN = 'https?://\\S+'
SEARCH_PARAGRAPH_PATTERN = '\\S[\\s\\S]*?(?=\\n\\s*\\n|\\Z)'
SEARCH_KIND_WORD = 'word'
SEARCH_KIND_PHRASE = 'phrase'
SEARCH_KIND_ENTITY = 'entity'
SEARCH_TERM_EDGE_CHARACTERS = ' -*_.,:;"\''
SEARCH_MATCH_AND = 'and'
SEARCH_MATCH_OR = 'or'
SEARCH_MATCH_ALL = 'all'
SEARCH_FTS_AND = ' AND '
SEARCH_FTS_OR = ' OR '
SEARCH_ELLIPSIS = '…'

# Text, encoding and platform vocabulary
SEARCH_APOSTROPHE = "'"
SEARCH_EMPTY_TEXT = ''
SEARCH_SPACE = ' '
SEARCH_NUL = '\x00'
SEARCH_DOUBLE_QUOTE = '"'
SEARCH_ESCAPED_DOUBLE_QUOTE = '""'
SEARCH_OPEN_PAREN = '('
SEARCH_CLOSE_PAREN = ')'
SEARCH_UTF16_ENCODING = 'utf-16'
SEARCH_UTF16_LE_BOM = b'\xff\xfe'
SEARCH_UTF16_BE_BOM = b'\xfe\xff'
SEARCH_UTF8_BOM_ENCODING = 'utf-8-sig'

# Indexed lexical retrieval: shared algorithm, caller-owned SQL and filters.
SEARCH_FTS_OPERATORS = frozenset(("AND","OR","NOT","NEAR"))
SEARCH_FTS_ERRORS = ("fts5","no such column","unterminated","syntax error")
SEARCH_HIGHLIGHT_OPEN = "mm_match_open_"
SEARCH_HIGHLIGHT_CLOSE = "mm_match_close_"
SEARCH_HIGHLIGHT_PATTERN = "(.*?)"
SEARCH_QUERY_PARAM = "query"
SEARCH_TAG_READY = "ready"
SEARCH_TAG_EMPTY = "empty"
SEARCH_TAG_PENDING = "pending"
SEARCH_TAG_UNSUPPORTED = "unsupported"
SEARCH_TAG_SEPARATOR = ";"
SEARCH_TAG_ALGORITHM_MARKER = "/*SHARED_TAG_ALGORITHM*/"
SEARCH_TAG_STOP_MARKER = "/*TAG_STOP_WORDS*/"
SEARCH_TAG_WEIGHT_MARKER = "/*TAG_USER_WEIGHT*/"
SEARCH_TAG_SQL_NAME = "Search_tags.sql"
SEARCH_SQL_ENCODING = "utf-8-sig"

SEARCH_ORDERED_PAIR = "{} → {}"

SEARCH_LEAD_LABEL = "label"
SEARCH_LEAD_EXAMPLES = "examples"

SEARCH_ERR_INCOMPLETE_INDEX_SCHEMA = "Incomplete search schema statement"
