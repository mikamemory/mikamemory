"""Stable values owned by this package; runtime state and user configuration are separate."""
from Toolbox.Runtime.constants import RUNTIME_LOCAL_HOST

GLB_LOCAL_HOST = RUNTIME_LOCAL_HOST

GLB_SETTINGS_FILE = 'settings.json'

GLB_OWNER_FILE = 'owner.json'

GLB_OAUTH_FILE = 'oauth.sqlite3'

GLB_GRANTS_FILE = GLB_OAUTH_FILE

GLB_DOWNLOAD_ROUTE = '/library-files'

GLB_MCP_ROUTE = '/mcp'

GLB_HEALTH_ROUTE = '/health'


GLB_IGNORED_FILE_NAMES = ('.DS_Store', 'Thumbs.db', 'desktop.ini')

# Workspace resource names are also consumed by the shared private-file policy.
GLB_WORKSPACE_LOCK_FILE = 'workspace.lock'
GLB_WORKSPACE_TRASH_DIR = 'workspace-trash'
# Visible installation-owned lock directory. Paths are relative to the installation.
GLB_LOCK_DIRECTORY = "Runtime/tmp/locks"
GLB_SETTINGS_LOCK_FILE = "settings.lock"
GLB_OAUTH_LOCK_FILE = "oauth-client.lock"

def runtime_lock_directory(installation, document=None):
    from pathlib import Path
    import json
    root=Path(installation).resolve()
    if document is None:
        config=root/GLB_SETTINGS_FILE
        document=json.loads(config.read_text(encoding="utf-8-sig")) if config.exists() else {}
    value=document.get("lock_directory",GLB_LOCK_DIRECTORY)
    if not isinstance(value,str) or not value.strip():
        raise ValueError("Choose a lock directory.")
    path=Path(value).expanduser()
    return (path if path.is_absolute() else root/path).resolve()

def runtime_lock_path(installation, name, document=None):
    return runtime_lock_directory(installation,document)/name
