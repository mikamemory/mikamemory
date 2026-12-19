"""Stable values owned by this package; runtime state and user configuration are separate."""
import re
from Toolbox.Search.StopWords import ENGLISH_LEXICAL_STOP_WORDS

# From Skills.py
SKILLS_DEFAULTS = {"database":"skills.sqlite3","port":9012,"public_origin":"","local_session_seconds":3600,"import_bytes":134217728,"extracted_bytes":134217728,"lexical_candidates":20000,"global_candidates":10000,"nearness_chars":2000000,"snippet_chars":400,"index_key_chars":200,"index_label_chars":140,"index_ranked_nodes":14,"index_additional_words":16,"pdf_passage_chars":700,"evidence_per_result":3,"evidence_context_chars":100,"catalog_books":100,"query_chars":500,"search_page":50,"read_page_chars":12000,"sqlite_wait_seconds":10}

# From Skills.py
SKILLS_REASONS = {"import_bytes":"Local document input budget; independent of MCP request size","extracted_bytes":"Decoded text memory budget per import","lexical_candidates":"Retired compatibility setting; indexed retrieval does not use this value","global_candidates":"Retired compatibility setting; indexed retrieval does not use this value","nearness_chars":"Retired compatibility setting; indexed retrieval does not use this value","snippet_chars":"Retired compatibility setting; excerpts are indexed","index_key_chars":"Retired compatibility setting; no graph index","index_label_chars":"Retired compatibility setting; no graph index","index_ranked_nodes":"Retired compatibility setting; no graph index","index_additional_words":"Retired compatibility setting; no graph index","pdf_passage_chars":"Target extracted PDF passage size; whole sentences retained","evidence_per_result":"Representative passages per NDX result; select distinct sections first","evidence_context_chars":"Retired compatibility setting; source evidence is an original passage","catalog_books":"Default result page size; callers may request any positive result count.","query_chars":"Shared search-input budget for parsing and query planning.","search_page":"Default search page size; callers may request any positive result count.","read_page_chars":"Text per read response; follow continuation for remaining text.","sqlite_wait_seconds":"Maximum wait for a SQLite lock, independent of SQL execution deadline."}

# From Skills.py

# From Skills.py
SKILLS_STOP = set('a an the and or but if then of to in on at by for from with as is are was were be been being do does did have has had can could may might must will would i me my we us our you your he him his she her it its they them their this that these those who what when where why how which not no so also very just more most some any all each other such than too only about up down out now new think know like said say tell thing things first one two three because while however chapter section book story text'.split())

# From Skills.py
SKILLS_NOTICE = ('Skills is a lexical index. Nearby terms and content tags are leads, not proof. '
          'PDF page numbers are PDF positions, not printed page numbers; extraction can join speakers or split passages. '
          'Read source evidence and verify attribution; an absent match does not prove absence.')

# From Skills.py
SKILLS_LEXICAL_STOP = set(ENGLISH_LEXICAL_STOP_WORDS)

# From Skills.py
SKILLS_WEIGHTS = (1.0, .70, .45, .25)

# From Skills.py
SKILLS_MASK = re.compile(r"```[\s\S]*?(?:```|\Z)|https?://[^\s>)]+|<[^>\r\n]+>")

# From Skills.py
SKILLS_SENTENCES = re.compile(r"[^.!?;\r\n]+")

# From Skills.py
SKILLS_BRIDGE = re.compile(r"[\s*+–—→/-]+")

# From Skills.py
SKILLS_SEPARATOR = re.compile(r"[\s+–—→/-]")

# From Skills.py
SKILLS_STOPWORDS = (SKILLS_LEXICAL_STOP - {"context", "history", "choice", "memory"}) | {
    "absolutely", "actually", "agree", "different", "enough", "exactly", "find",
    "good", "instead", "interesting", "merely", "particularly", "probably",
    "really", "simply", "something", "thing", "things", "worth",
}

# From Skills.py

# From Skills.py

SKILLS_SCHEMA_FILE = 'Skills_schema.sql'


# Indexed retrieval and shared content map.

SKILLS_RETRIEVAL_STEM_PRESENT = "SELECT 1 FROM sqlite_schema WHERE name='cdx_paragraph_stem_fts'"
SKILLS_RETRIEVAL_STEM_REBUILD = "INSERT INTO cdx_paragraph_stem_fts(cdx_paragraph_stem_fts) VALUES('rebuild')"
SKILLS_RETRIEVAL_SELECT = """
SELECT p.paragraph_id AS id,p.book_id,p.title,p.book_sha256,p.section,p.section_id,p.content,
 {rank} AS rank,{exact_match} AS exact_match
 FROM {source} {join}
 WHERE {condition} AND (:book_id IS NULL OR p.book_id=:book_id)
 ORDER BY rank,exact_match DESC,p.paragraph_id LIMIT :limit OFFSET :offset
"""
SKILLS_RETRIEVAL_EXACT = SKILLS_RETRIEVAL_SELECT.format(rank="cdx_paragraph_fts.rank",exact_match="1",
 source="cdx_paragraph_fts",join="JOIN skills_passage_info p ON p.paragraph_id=cdx_paragraph_fts.rowid",condition="cdx_paragraph_fts MATCH :query")
SKILLS_RETRIEVAL_STEM = SKILLS_RETRIEVAL_SELECT.format(rank="cdx_paragraph_stem_fts.rank",
 exact_match="p.paragraph_id IN (SELECT rowid FROM cdx_paragraph_fts WHERE cdx_paragraph_fts MATCH :query)",
 source="cdx_paragraph_stem_fts",join="JOIN skills_passage_info p ON p.paragraph_id=cdx_paragraph_stem_fts.rowid",condition="cdx_paragraph_stem_fts MATCH :query")
SKILLS_RETRIEVAL_RECENT = SKILLS_RETRIEVAL_SELECT.format(rank="NULL",exact_match="0",source="skills_passage_info p",join="",condition="1")
SKILLS_RETRIEVAL_EXACT_HIGHLIGHT = "SELECT highlight(cdx_paragraph_fts,0,?,?) FROM cdx_paragraph_fts WHERE rowid=? AND cdx_paragraph_fts MATCH ?"
SKILLS_RETRIEVAL_STEM_HIGHLIGHT = "SELECT highlight(cdx_paragraph_stem_fts,0,?,?) FROM cdx_paragraph_stem_fts WHERE rowid=? AND cdx_paragraph_stem_fts MATCH ?"
SKILLS_RETRIEVAL_EXACT_EXCERPT = "SELECT snippet(cdx_paragraph_fts,0,'','',' … ',?) FROM cdx_paragraph_fts WHERE rowid=? AND cdx_paragraph_fts MATCH ?"
SKILLS_RETRIEVAL_STEM_EXCERPT = "SELECT snippet(cdx_paragraph_stem_fts,0,'','',' … ',?) FROM cdx_paragraph_stem_fts WHERE rowid=? AND cdx_paragraph_stem_fts MATCH ?"
SKILLS_RETRIEVAL_TAG_TEMPLATE = """WITH RECURSIVE selected AS MATERIALIZED (
 SELECT paragraph_id AS record_id,content AS body FROM skills_passage_info WHERE paragraph_id IN (SELECT value FROM json_each(?))
), units AS MATERIALIZED (
 SELECT record_id cid,record_id rid,'' role,body,length(body) n,0 is_turn FROM selected
), /*SHARED_TAG_ALGORITHM*/ output AS (
 SELECT s.record_id,coalesce(f.tag,'') AS tag FROM selected s LEFT JOIN final_tags f ON s.record_id=f.cid
) SELECT record_id,tag FROM output ORDER BY record_id"""
SKILLS_RETRIEVAL_STOP_SQL = ",".join("'"+word.replace("'","''")+"'" for word in sorted(set(SKILLS_STOPWORDS)|{"pdf","page","chapter","figure","fig","table","isbn"}))
SKILLS_RETRIEVAL_USER_WEIGHT = 0
SKILLS_RETRIEVAL_SMALL_PAGE = 3
SKILLS_RETRIEVAL_MIN_FREQ = 2
SKILLS_RETRIEVAL_FREQ_DIVISOR = 10
SKILLS_RETRIEVAL_READY = "ready"
SKILLS_RETRIEVAL_EMPTY = "empty"
SKILLS_RETRIEVAL_EXACT_KIND = "exact"
SKILLS_RETRIEVAL_WORD_FORM = "word_form"
SKILLS_RETRIEVAL_AUTOMATIC = "automatic"
SKILLS_RETRIEVAL_SNIPPET_TOKENS = 60
SKILLS_RETRIEVAL_EVIDENCE_SCOPE = "passage"
SKILLS_RETRIEVAL_METHOD = "sqlite_fts5_porter"
SKILLS_RETRIEVAL_ERR_STEM = "Prepare the Skills stem index before using shared retrieval."
SKILLS_RETRIEVAL_ERR_PAGE = "Use a positive result count and nonnegative offset."

SKILLS_RETRIEVAL_EMPTY_TEXT = ""

SKILLS_RETRIEVAL_SCHEMA_BEGIN = "-- BEGIN STEM RETRIEVAL"
SKILLS_RETRIEVAL_SCHEMA_END = "-- END STEM RETRIEVAL"
SKILLS_RETRIEVAL_STEM_CHECK = "INSERT INTO cdx_paragraph_stem_fts(cdx_paragraph_stem_fts,rank) VALUES('integrity-check',1)"
SKILLS_RETRIEVAL_QUERY_LIMIT = "query_chars"
SKILLS_RETRIEVAL_PAGE_SIZE = "search_page"
SKILLS_RETRIEVAL_CATALOG_SIZE = "catalog_books"
SKILLS_RETRIEVAL_CATALOG_VIEW = "skills_book_info"
SKILLS_RETRIEVAL_CATALOG_ORDER = [("title","asc"),("id","asc")]
SKILLS_RETRIEVAL_QUERY_DESC = "Empty lists documents. Plain words bend automatically; quoted phrases and explicit FTS operators retain exact semantics. Search returns ranked passages, content overview and nearby keywords."
SKILLS_RETRIEVAL_BOOK_DESC = "Optional document ID from the catalogue. Copy database_scope when set."
SKILLS_RETRIEVAL_OFFSET_DESC = "Start at zero; copy next_page for continuation."
SKILLS_RETRIEVAL_LIMIT_DESC = "Optional page size; defaults to the configured page size."
SKILLS_RETRIEVAL_SCOPE_DESC = "Copy database_scope from the current catalogue or search for a selected document or continuation."

SKILLS_RETRIEVAL_MAX_GAP = 3
SKILLS_RETRIEVAL_MAX_SPAN = 85
SKILLS_RETRIEVAL_FIELD_ID = 'id'
SKILLS_RETRIEVAL_FIELD_BOOK_ID = 'book_id'
SKILLS_RETRIEVAL_FIELD_TITLE = 'title'
SKILLS_RETRIEVAL_FIELD_BOOK_SHA = 'book_sha256'
SKILLS_RETRIEVAL_FIELD_SECTION = 'section'
SKILLS_RETRIEVAL_FIELD_RANK = 'rank'
SKILLS_RETRIEVAL_FIELD_MATCHED_FORMS = 'matched_forms'
SKILLS_RETRIEVAL_FIELD_MATCH_KIND = 'match_kind'
SKILLS_RETRIEVAL_FIELD_EXACT_MATCH = 'exact_match'
SKILLS_RETRIEVAL_FIELD_EXCERPT = 'excerpt'
SKILLS_RETRIEVAL_FIELD_CONTENT = 'content'
SKILLS_RETRIEVAL_FIELD_EVIDENCE_COUNT = 'evidence_per_result'
SKILLS_RETRIEVAL_FIELD_READ_WITH = 'read_with'
SKILLS_RETRIEVAL_FIELD_LABEL = 'label'
SKILLS_RETRIEVAL_FIELD_GROUPS = 'groups'
SKILLS_RETRIEVAL_FIELD_EVIDENCE = 'evidence'

# Shared import policies, owned by Skills.
SKILLS_IMPORT_SOURCE_LIBRARY = "library"
SKILLS_IMPORT_SOURCE_WORKSPACE = "workspace"
SKILLS_IMPORT_SOURCES = (SKILLS_IMPORT_SOURCE_LIBRARY,SKILLS_IMPORT_SOURCE_WORKSPACE)
SKILLS_IMPORT_PDF = ".pdf"
SKILLS_IMPORT_TEXT_SUFFIXES = (".txt",".md")
SKILLS_IMPORT_UTF8 = "utf-8"
SKILLS_IMPORT_UTF8_BOM = "utf-8-sig"
SKILLS_IMPORT_MARKER = "[[PDF PAGE "
SKILLS_IMPORT_INPUT_LIMIT = "import_bytes"
SKILLS_IMPORT_OUTPUT_LIMIT = "extracted_bytes"
SKILLS_IMPORT_PASSAGE_SIZE = "pdf_passage_chars"
SKILLS_IMPORT_EXTRACTED_FIELD = "total_extracted_characters"
SKILLS_IMPORT_ERR_FORMAT = "Import UTF-8 text, Markdown or PDF."
SKILLS_IMPORT_ERR_EMPTY = "No text to import."
SKILLS_IMPORT_ERR_PDF_TEXT = "PDF has no extractable text; supply OCR text separately."
SKILLS_IMPORT_ERR_INPUT = "File exceeds the configured import budget."
SKILLS_IMPORT_ERR_OUTPUT = "Extracted text exceeds the configured budget."
SKILLS_IMPORT_ERR_TITLE = "Supply a document title."
SKILLS_IMPORT_ERR_SOURCE = "Choose a configured Library or Workspace source."
SKILLS_IMPORT_SOURCE_DESC = "The configured Library or Workspace file source."
SKILLS_IMPORT_PATH_DESC = "Exact relative_path from the chosen file source, including filename and extension."
SKILLS_IMPORT_TITLE_DESC = "Optional catalogue title. Defaults to filename without extension; duplicate content retains its existing title."
SKILLS_IMPORT_TOOL_DESC = "Import a PDF, UTF-8 TXT or Markdown file from the configured Library or Workspace into Skills. Extracts and indexes text with original page references; duplicate content returns the existing book. Does not change the source file."
SKILLS_IMPORT_FIELD_BOOK_ID = "book_id"
SKILLS_IMPORT_FIELD_TITLE = "title"
SKILLS_IMPORT_BOOK_TABLE = "book"
SKILLS_IMPORT_FIELD_ID = "id"
SKILLS_IMPORT_FIELD_ALREADY_INDEXED = "already_indexed"
SKILLS_IMPORT_FIELD_EXTRACTION = "extraction"

SKILLS_DESC_SKILLS_DOCUMENT_SEARCH = 'List available books by omitting the query, or search their indexed text for ranked passages. Plain words match grammatical forms; quoted phrases and explicit FTS operators retain exact semantics. Includes content overview, nearby keywords and source locators. Follow read_with for original evidence and copy next_page for continuation.'

SKILLS_DESC_SKILLS_DOCUMENT_READ = 'Read the original extracted passage, adjacent paragraphs or section using the exact read_with locator returned by search. Preserve book_sha256 and database_scope; refresh search if the scope is stale. PDF page numbers identify positions in the original PDF. Continue with next_offset.'

SKILLS_DESC_SKILLS_DOCUMENT_SEARCH_SQL_WHERE = 'Browse or filter original passages with a single SQLite WHERE expression over the advertised fields. Omit the expression to browse. Use book_id to inspect a selected book without knowing a search term. Follow link_to_source for evidence and next_offset for more results.'




# Whole-book content tags: derived, persistent, explicitly rebuildable.
SKILLS_BOOK_TAGS_SCHEMA = """CREATE TABLE IF NOT EXISTS book_content_tags(
 book_id INTEGER PRIMARY KEY REFERENCES book(id) ON DELETE CASCADE,
 tags TEXT NOT NULL)"""
SKILLS_BOOK_TAGS_PRESENT = "SELECT name FROM sqlite_master WHERE type='table' AND name='book_content_tags'"
SKILLS_BOOK_TAGS_EXISTS = "SELECT book_id FROM book_content_tags WHERE book_id=?"
SKILLS_BOOK_TAGS_UPSERT = "INSERT INTO book_content_tags(book_id,tags) VALUES(?,?) ON CONFLICT(book_id) DO UPDATE SET tags=excluded.tags"
SKILLS_BOOK_TAG_IDS = "SELECT id FROM book WHERE (? IS NULL OR id=?) ORDER BY id"
SKILLS_CATALOGUE_FILE = "Skills_catalogue_view.sql"
SKILLS_CATALOGUE_PRESENT = "SELECT 1 FROM sqlite_schema WHERE type='view' AND name='skills_catalogue'"
SKILLS_BOOK_TAG_FIELD = "tags"
SKILLS_BOOK_TAG_TERM = "term"
SKILLS_BOOK_TAG_ERR_ID = "Book not found."
SKILLS_BOOK_TAG_ERR_COUNT = "Tag count must be a positive integer or omitted."
SKILLS_BOOK_TAGS_TEMPLATE = """WITH RECURSIVE selected AS MATERIALIZED (
 SELECT id AS record_id FROM book WHERE id=?
), units AS MATERIALIZED (
 SELECT p.book_id cid,p.paragraph_id rid,'' role,p.content body,length(p.content) n,0 is_turn
 FROM skills_passage_info p JOIN selected s ON s.record_id=p.book_id
), /*SHARED_TAG_ALGORITHM*/ output AS (
 SELECT term,seq FROM ranked
) SELECT term FROM output ORDER BY seq"""

# Bibliographic enrichment is optional, external, and separate from indexed evidence.
SKILLS_BIBLIO_DEFAULTS = {
 "bibliographic_auto": True,
 "bibliographic_open_library": "https://openlibrary.org",
 "bibliographic_crossref": "https://api.crossref.org",
 "bibliographic_timeout": 10,
 "bibliographic_open_library_interval": 1.1,
 "bibliographic_search_results": 10,
 "bibliographic_user_agent": "MikaMemory bibliographic enrichment",
}
SKILLS_DEFAULTS.update(SKILLS_BIBLIO_DEFAULTS)
SKILLS_BIBLIO_COLUMNS = {
 "bibliographic_subjects": "TEXT",
 "published_description": "TEXT",
 "bibliographic_sources": "TEXT",
 "bibliographic_status": "TEXT",
}
SKILLS_BIBLIO_UPDATE = """UPDATE book SET bibliographic_subjects=?, published_description=?,
 bibliographic_sources=?, bibliographic_status=? WHERE id=? AND sha256=?"""
SKILLS_BIBLIO_SELECT = """SELECT id,title,sha256,original,bibliographic_status FROM book
 WHERE (? IS NULL OR id=?) ORDER BY id"""
SKILLS_BIBLIO_MAP = """SELECT id,title,tags,bibliographic_subjects,published_description,
 bibliographic_sources,bibliographic_status FROM skills_catalogue
 ORDER BY title COLLATE NOCASE,id"""
SKILLS_BIBLIO_ERROR_MISSING = "Book not found."

# One-call content map. Density is a presentation setting, not a stored-tag cap.
SKILLS_CONTENT_MAP_TAG_COUNT = "content_map_tag_count"
SKILLS_DEFAULTS[SKILLS_CONTENT_MAP_TAG_COUNT] = 50
SKILLS_BOOK_TAGS_MISSING = "SELECT id FROM skills_catalogue WHERE tagged_book_id IS NULL ORDER BY id"
SKILLS_BIBLIO_AUTO = "bibliographic_auto"
SKILLS_BIBLIO_UNAVAILABLE = "unavailable"
SKILLS_BIBLIO_SOURCE_SUMMARY = "source_is_summary"
SKILLS_BIBLIO_TABLE_INFO = "PRAGMA table_info(book)"
SKILLS_BIBLIO_ADD_COLUMN = "ALTER TABLE book ADD COLUMN {name} {kind}"
SKILLS_DESC_CONTENT_MAP = "Discover all indexed reference documents in one call, without knowing what to search for. Returns titles and IDs, available bibliographic subjects and published descriptions, and ranked content tags extracted from the actual indexed text. Missing metadata stays visible. Use the returned book ID and database_scope to search original passages. Catalogue metadata is not evidence about the exact indexed edition."
SKILLS_CONTENT_MAP_TITLE = "# Skills content map"
SKILLS_CONTENT_MAP_SUMMARY = "{books} documents; {tagged} with indexed tags, {subjects} with subjects, {described} with descriptions. Up to {count} ranked content tags per document."
SKILLS_CONTENT_MAP_NAVIGATION = "Bibliographic information describes matched publications, not necessarily the exact indexed text or edition. Content tags describe the indexed material. Missing metadata is explicit. To explore, call skills_document_search with query, book_id and the returned database_scope; follow read_with for evidence."
SKILLS_CONTENT_MAP_BOOK = "## [{id}] {title}"
SKILLS_CONTENT_MAP_SUBJECTS = "Subjects: "
SKILLS_CONTENT_MAP_DESCRIPTION = "Published description: "
SKILLS_CONTENT_MAP_TAGS = "Content tags: "
SKILLS_CONTENT_MAP_STATUS = "Metadata status: "
SKILLS_CONTENT_MAP_SOURCES = "Metadata sources: "
SKILLS_CONTENT_MAP_MISSING = "not available"
SKILLS_CONTENT_MAP_UNATTEMPTED = "not attempted"
