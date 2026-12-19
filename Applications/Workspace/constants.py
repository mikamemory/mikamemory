"""Stable values owned by this package; runtime state and user configuration are separate."""

from Composition.FileResourcePolicy.constants import RESOURCE_FILE_ADAPTER_DEFAULTS

# From Workspace.py
WORKSPACE_DEFAULTS = {
    **RESOURCE_FILE_ADAPTER_DEFAULTS,
    "workfolder": "workfolder",
    "port": 9015,
    "public_origin": "",
    "local_session_seconds": 3600,
    "allow_write": True,
    "enable_delete": True,
    "enable_execute": True,
    "inline_bytes": 262144,
    "search_total_bytes": 16777216,
    "lock_seconds": 15,
    "sqlite_value_bytes": 8388608,
    "sqlite_seconds": 10,
    "script_seconds": 300,
    "script_log_retention_seconds": 604800,
    "write_bytes": 8388608,
    "sqlite_wait_seconds": 10,
}

# Old installation settings accepted only for migration.
WORKSPACE_RETIRED_SETTINGS = frozenset({"sql_rows","sql_result_bytes","schema_objects"})

# From Workspace.py
WORKSPACE_TEXT_TYPES = {'.txt','.md','.json','.csv','.tsv','.html','.htm','.svg','.xml','.yaml','.yml','.log','.css','.js','.py','.sql','','.ini','.ps1','.psm1','.toml','.ts','.tsx','.jsx','.sh','.command','.cmd','.bat','.bash','.zsh','.pyw','.rst','.adoc','.ipynb','.cs','.java','.rb','.rs','.go'}

WORKSPACE_SCRIPT_STATUS_FILE = 'status.json'

WORKSPACE_SCRIPT_OUTPUT_DIR = 'script-output'
WORKSPACE_DATABASE_SUFFIXES = ('.db', '.sqlite', '.sqlite3')

WORKSPACE_DESC_WORKSPACE_DIRECTORY_LIST = 'List one level of the owner-selected Workspace directory, with file and folder metadata. Omit directory for the root. Follow next_cursor for additional entries.'

WORKSPACE_DESC_WORKSPACE_FILE_READ = 'Read a file by its Workspace-relative path. Returns metadata and current SHA-256 with text or Base64 bytes as requested; follow next_cursor for remaining content. Obtain the current hash before replacing, deleting or executing an existing file.'

WORKSPACE_DESC_WORKSPACE_FILE_SEARCH = 'Recursively search filenames, paths and supported text-file contents for a case-insensitive substring. Optionally select a starting directory. Returns matching excerpts and relative paths; follow next_cursor to continue the scan.'

WORKSPACE_DESC_WORKSPACE_FILE_WRITE = "Create a new file or replace an existing file in Workspace with UTF-8 text or Base64 bytes. Supply the current expected_sha256 for replacement. Returns the written file's hash and read locator; verify important writes."

WORKSPACE_DESC_WORKSPACE_DIRECTORY_CREATE = 'Create a directory at a Workspace-relative path using the existing filesystem rules.'

WORKSPACE_DESC_SQLITE_DATABASE_CREATE = 'Create a new SQLite database at the supplied Workspace-relative path. Does not replace an existing database; use sqlite_database_inspect and sqlite_commands_execute to work with it.'

WORKSPACE_DESC_SQLITE_COMMANDS_EXECUTE = 'Run a batch of SQL statements against one Workspace SQLite database. Read-only unless write=true; batches are atomic. Inspect the schema first, and verify consequential writes. max_rows controls returned rows.'

WORKSPACE_DESC_WORKSPACE_DIRECTORY_DELETE = 'Delete an empty Workspace directory. Does not recursively delete its contents. Available when owner-enabled deletion is enabled.'

WORKSPACE_DESC_WORKSPACE_SCRIPT_RUN = "Execute an existing Python script on the owner's machine, not in ChatGPT's sandbox. Supply the current file SHA-256 and optional argument list. Runs synchronously and returns exit status and output; optional keep_logs retains logs. Available when owner-enabled execution is enabled."
