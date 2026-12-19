"""File resource policy: names, patterns, separators and anticipated errors."""
import re
from Composition.global_constants import (
    GLB_OAUTH_FILE, GLB_OWNER_FILE, GLB_WORKSPACE_LOCK_FILE, GLB_WORKSPACE_TRASH_DIR,
)
from Toolbox.Files.constants import FILES_STAGE_PREFIX

# File adapters use the same starting budgets; each module can override them.
RESOURCE_FILE_ADAPTER_DEFAULTS = {
    "scan_seconds": 8,
    "cursor_chars": 8192,
    "download_link_seconds": 600,
    "text_page_chars": 12000,
    "search_query_chars": 500,
    "list_page": 100,
    "search_page": 50,
}

# Protected names and legacy credential locations.
RESOURCE_OAUTH_FILE = GLB_OAUTH_FILE
RESOURCE_OWNER_FILE = GLB_OWNER_FILE
RESOURCE_LEGACY_AUTH_PARENT = "commonlib"
RESOURCE_LEGACY_AUTH_DIRECTORY = "auth"
RESOURCE_LEGACY_AUTH_PREFIX = ".auth-"
RESOURCE_LEGACY_GRANTS_FILE = "grants.sqlite"
RESOURCE_CREDENTIAL_NAMES = (RESOURCE_OAUTH_FILE, RESOURCE_OWNER_FILE, RESOURCE_LEGACY_GRANTS_FILE)
RESOURCE_CREDENTIAL_PREFIXES = (
    RESOURCE_OAUTH_FILE + "-", RESOURCE_OWNER_FILE + ".", RESOURCE_LEGACY_GRANTS_FILE + "-",
)
RESOURCE_PRIVATE_NAMES = frozenset({
    ".git", ".venv", ".venv-win", ".venv-mac", ".venv-linux", ".workspace-trash",
    GLB_WORKSPACE_TRASH_DIR, GLB_WORKSPACE_LOCK_FILE, "venv", ".env",
    RESOURCE_OWNER_FILE, "pyvenv.cfg",
})
RESOURCE_PRIVATE_PREFIXES = (".env.", FILES_STAGE_PREFIX)
RESOURCE_PRIVATE_PATTERN = re.compile(r"\.(?:sqlite3?|db)(?:-|$)|\.(?:pem|key|pfx|p12)$")

# Path syntax.
RESOURCE_INVALID_NAME = re.compile(r'[<>:"|?*\x00-\x1f]')
RESOURCE_SEPARATOR = "/"
RESOURCE_WINDOWS_SEPARATOR = "\\"
RESOURCE_RELATIVE_COMPONENTS = frozenset({".", ".."})
RESOURCE_INVALID_ENDINGS = (".", " ")

# Anticipated errors.
RESOURCE_ERR_RELATIVE_PATH = "Use a relative path inside workspace, with a valid filename."
RESOURCE_ERR_PRIVATE_FILE = "Private runtime files are outside WFA access."
