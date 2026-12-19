"""Installation — module registry, settings vocabulary, policy and anticipated errors."""
from Composition.OAuth.constants import (
    OAUTH_DEFAULT_CALLBACK_HOSTS,
)
from Composition.global_constants import (
    GLB_SETTINGS_FILE,
    GLB_OWNER_FILE,
    GLB_GRANTS_FILE,
    GLB_LOCK_DIRECTORY,
)
from ControlCenter.constants import (
    CONTROL_RUNTIME_DIRECTORY,
    CONTROL_PROCESS_DIRECTORY,
    CONTROL_LEGACY_PRIVATE_DIRECTORY,
    CONTROL_RESOURCE_DIRECTORY,
    CONTROL_LOG_DIRECTORY,
    CONTROL_CONFIG_VERSION,
    CONTROL_SETTINGS_LOCK_FILE,
    CONTROL_SETTINGS_LOCK_SECONDS,
    CONTROL_AUTH_UI,
    CONTROL_AUTH_NAMESPACE,
)
from Applications.Memory.Memory import Memory
from Applications.Memory.constants import MEMORY_DEFAULTS
from Applications.PromptLog.PromptLog import PromptLog
from Applications.PromptLog.constants import PROMPTLOG_DEFAULTS
from Applications.Skills.Skills import Skills
from Applications.Skills.constants import SKILLS_DEFAULTS
from Applications.TDX.TDX import TDX
from Applications.TDX.constants import TDX_DEFAULTS
from Applications.Workspace.Workspace import Workspace
from Applications.Workspace.constants import WORKSPACE_DEFAULTS
from Applications.Library.Library import Library
from Applications.Library.constants import LIBRARY_DEFAULTS


# Local views of genuinely shared conventions.
INSTALL_DEFAULT_CALLBACK_HOSTS = OAUTH_DEFAULT_CALLBACK_HOSTS
INSTALL_SETTINGS_FILE = GLB_SETTINGS_FILE
INSTALL_OWNER_FILE = GLB_OWNER_FILE
INSTALL_GRANTS_FILE = GLB_GRANTS_FILE
INSTALL_LOCK_DIRECTORY = GLB_LOCK_DIRECTORY
INSTALL_RUNTIME_DIRECTORY = CONTROL_RUNTIME_DIRECTORY
INSTALL_PROCESS_DIRECTORY = CONTROL_PROCESS_DIRECTORY
INSTALL_LEGACY_PRIVATE_DIRECTORY = CONTROL_LEGACY_PRIVATE_DIRECTORY
INSTALL_RESOURCE_DIRECTORY = CONTROL_RESOURCE_DIRECTORY
INSTALL_LOG_DIRECTORY = CONTROL_LOG_DIRECTORY
INSTALL_CONFIG_VERSION = CONTROL_CONFIG_VERSION
INSTALL_SETTINGS_LOCK_FILE = CONTROL_SETTINGS_LOCK_FILE
INSTALL_SETTINGS_LOCK_SECONDS = CONTROL_SETTINGS_LOCK_SECONDS
INSTALL_AUTH_UI = CONTROL_AUTH_UI
INSTALL_AUTH_NAMESPACE = CONTROL_AUTH_NAMESPACE

# Module-specific backup and migration names.
INSTALL_TEMPLATE_ORIENTATION_BACKUP = "{0}.before-orientation-{1}"
INSTALL_TEMPLATE_CAPTURE_BACKUP = "{0}.before-capture-mode-{1}"
INSTALL_TEMPLATE_MIGRATED_BACKUP = "{0}.migrated-{1}"
INSTALL_ERR_TEMPLATE_MISSING_DATABASE = "{0} database is missing: {1}. Copy it back or choose another compatible database."

# Vocabulary and local values.
INSTALL_DATABASE_KEY = 'database'
INSTALL_DATABASE_FOLDER_KEY = 'database_folder'  # legacy installations only
INSTALL_DATABASE_LAYOUT_KEY = 'database_layout'
INSTALL_DATABASE_LAYOUT_FIXED = 1
INSTALL_DATABASE_DIRECTORY = 'Databases'
INSTALL_ERR_DATABASE_LAYOUT = 'The installation database layout is invalid.'
INSTALL_APPLICATIONS_DIRECTORY = 'Applications'
INSTALL_TOOLBOX_DIRECTORY = 'Toolbox'
INSTALL_AUTHENTICATION_DIRECTORY = 'Authentication'
INSTALL_VERSION_KEY = 'version'
INSTALL_LOCK_DIRECTORY_KEY = 'lock_directory'
INSTALL_CALLBACK_HOSTS_KEY = 'oauth_callback_hosts'
INSTALL_SHARED_KEY = 'shared'
INSTALL_MODULES_KEY = 'modules'
INSTALL_ENABLED_KEY = 'enabled'
INSTALL_SETTINGS_KEY = 'settings'
INSTALL_ROOT_KEY = 'root'
INSTALL_MEMORY_MODULE = 'memory'
INSTALL_GMM_CACHE_KEY = 'gmm_cache_directory'
INSTALL_PROMPTLOG_MODULE = 'promptlog'
INSTALL_CAPTURE_MODE_KEY = 'capture_mode'
INSTALL_CAPTURE_UNSLOTH = 'unsloth'
INSTALL_UNSLOTH_DATABASE_KEY = 'unsloth_database'
INSTALL_WORKSPACE_MODULE = 'workspace'
INSTALL_PORT_KEY = 'port'
INSTALL_PUBLIC_ORIGIN_KEY = 'public_origin'
INSTALL_CONNECTION_MODE_KEY = 'connection_mode'
INSTALL_CONNECTION_LOCAL = 'local'
INSTALL_CONNECTION_PUBLIC = 'public'
INSTALL_CONNECTION_MODES = (INSTALL_CONNECTION_LOCAL, INSTALL_CONNECTION_PUBLIC)
INSTALL_EMPTY_ORIGIN = ''
INSTALL_ERR_CONNECTION_MODE = 'Choose Local or Public connection.'
INSTALL_ERR_PUBLIC_ORIGIN_REQUIRED = 'Public connection requires a public HTTPS address.'
INSTALL_WORKFOLDER_KEY = 'workfolder'
INSTALL_LIBRARY_KEY = 'library'
INSTALL_ADVERTISEMENT_KEY = 'advertisement'
INSTALL_BOOTSTRAP_KEY = 'bootstrap'
INSTALL_CAPTURE_MCP = 'mcp'
INSTALL_INSTRUCTIONS_KEY = 'instructions'
INSTALL_DESCRIPTIONS_KEY = 'descriptions'
INSTALL_ORIENTATION_BACKUP_SUFFIX = '.before-orientation'
INSTALL_MIGRATED_GLOB_SUFFIX = '.migrated*'
INSTALL_LEGACY_UI_PORT_KEY = 'ui_port'
INSTALL_LEGACY_TOKEN_SECONDS_KEY = 'token_seconds'
INSTALL_SESSION_SECONDS_KEY = 'local_session_seconds'
INSTALL_LEGACY_INTEGRATED_MEMORY_KEY = 'integrated_memory'
INSTALL_CAPTURE_BACKUP_SUFFIX = '.before-capture-mode'
INSTALL_MIGRATED_SUFFIX = '.migrated'

# Templates.
INSTALL_ERR_TEMPLATE_INCOMPATIBLE_DATABASE = 'Incompatible {0} database: {1}: {2}'
INSTALL_ERR_TEMPLATE_WRONG_TYPE = '{0}.{1} has wrong type.'
INSTALL_ERR_TEMPLATE_POSITIVE_VALUE = '{0}.{1} must be positive.'
INSTALL_ERR_TEMPLATE_PORT_CONFLICT = 'Port {0} reused by {1} and {2}.'
INSTALL_ERR_TEMPLATE_MISSING_SOURCE = '{0} source is not configured or missing.'
INSTALL_ERR_TEMPLATE_UNINITIALIZED_DATABASE = '{0} database is missing; select an initialized database, not an implicit creation.'
INSTALL_ERR_TEMPLATE_MISSING_CONFIGURATION = 'Configuration missing: {0}'
INSTALL_TEMPLATE_PREVIOUS_DATABASE = '{0}-previous-{1}{2}'

# Anticipated errors and recovery messages.
INSTALL_ERR_GMM_CACHE = 'Choose a GMM cache directory.'
INSTALL_ERR_PROMPTLOG_DATABASE = 'PromptLog uses the selected Memory database.'
INSTALL_ERR_FILE_SOURCE = 'Select a file source.'
INSTALL_ERR_UNSLOTH_SOURCE = 'Unsloth source must be a different database.'
INSTALL_ERR_CONFIGURATION_VERSION = 'Unsupported installation configuration version.'
INSTALL_ERR_BOOTSTRAP_TEXT = 'Bootstrap must be text.'
INSTALL_ERR_ENABLED_TYPE = 'Enabled must be boolean.'
INSTALL_ERR_CAPTURE_MODE = 'Choose MCP or Unsloth capture.'
INSTALL_ERR_INSTRUCTIONS_TYPE = 'Instructions must be text.'
INSTALL_ERR_DESCRIPTIONS_TYPE = 'Tool descriptions must be named text values.'
INSTALL_ERR_BOOTSTRAP_SELECTION_CHANGED = 'Memory database selection changed during Bootstrap migration; reopen.'
INSTALL_ERR_RESUME_INSTALLATION = 'Existing installation cannot be resumed as a first run.'
INSTALL_ERR_EXISTING_INSTALLATION = 'Existing installation; configuration and data are not overwritten.'
INSTALL_ERR_ROOT_CONFIGURATION_CHANGED = 'Root configuration changed during initialization; reopen Control Center.'
INSTALL_ERR_LEGACY_CONFIGURATION_CHANGED = 'Previous configuration changed during relocation; root settings were preserved.'
INSTALL_ERR_OWNER_CREDENTIAL = 'Invalid owner credential.'
INSTALL_ALLOW_WRITE_KEY = 'allow_write'
INSTALL_ENABLE_DELETE_KEY = 'enable_delete'
INSTALL_ENABLE_EXECUTE_KEY = 'enable_execute'

# Module registry (display name, factory, defaults, optional resource key).
INSTALL_MODULE_SPECS = (
    ("Memory", Memory, MEMORY_DEFAULTS),
    ("PromptLog", PromptLog, {**{k:v for k,v in PROMPTLOG_DEFAULTS.items() if k not in (INSTALL_DATABASE_KEY,INSTALL_LEGACY_INTEGRATED_MEMORY_KEY)},
        INSTALL_CAPTURE_MODE_KEY:INSTALL_CAPTURE_MCP,INSTALL_UNSLOTH_DATABASE_KEY:"~/.unsloth/studio/studio.db"}),
    ("Skills", Skills, SKILLS_DEFAULTS),
    ("TDX", TDX, TDX_DEFAULTS),
    ("Workspace", Workspace, WORKSPACE_DEFAULTS, INSTALL_WORKFOLDER_KEY),
    ("Library", Library, LIBRARY_DEFAULTS, INSTALL_LIBRARY_KEY)
)

# Owner-visible operational settings.
INSTALL_OPERATIONAL_GROUPS=(
    ("Connection",(INSTALL_PORT_KEY,INSTALL_PUBLIC_ORIGIN_KEY)),
    ("Database",(INSTALL_DATABASE_KEY,)),
    ("Capture mode",(INSTALL_CAPTURE_MODE_KEY,INSTALL_UNSLOTH_DATABASE_KEY)),
    ("Folder and access",(INSTALL_ROOT_KEY,INSTALL_ALLOW_WRITE_KEY,INSTALL_ENABLE_DELETE_KEY,INSTALL_ENABLE_EXECUTE_KEY)),
)
INSTALL_OPERATIONAL_SETTINGS=tuple(key for _,keys in INSTALL_OPERATIONAL_GROUPS for key in keys if key!=INSTALL_ROOT_KEY)
INSTALL_RESOURCE_SETTINGS={INSTALL_WORKFOLDER_KEY,INSTALL_LIBRARY_KEY}

# Installation version and port policy.
INSTALL_LEGACY_CONFIG_VERSIONS = (1, 2, 3, 4, 5)
INSTALL_PORT_MINIMUM = 1024
INSTALL_PORT_MAXIMUM = 65535

# Skills import source wiring: existing file-resource readers, resolved on demand.
INSTALL_SKILLS_MODULE = "skills"
INSTALL_LIBRARY_MODULE = "library"
INSTALL_SKILLS_IMPORT_READER_KEY = "import_reader"
INSTALL_SKILLS_SOURCE_READERS = {
    INSTALL_LIBRARY_MODULE:"reader",
    INSTALL_WORKSPACE_MODULE:"files",
}
