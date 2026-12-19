"""Shared Administration policy vocabulary and notices."""
from Composition.Installation.constants import (INSTALL_OPERATIONAL_SETTINGS, INSTALL_OPERATIONAL_GROUPS,
    INSTALL_CONNECTION_MODE_KEY, INSTALL_CONNECTION_LOCAL, INSTALL_CONNECTION_PUBLIC)
from Composition.global_constants import GLB_MCP_ROUTE

ADMIN_OPERATIONAL_SETTINGS = INSTALL_OPERATIONAL_SETTINGS
ADMIN_OPERATIONAL_GROUPS = INSTALL_OPERATIONAL_GROUPS
ADMIN_TEMPLATE_CURRENT_DATABASE = 'Currently open: {0}. {1}'
ADMIN_TEMPLATE_RESTART_DATABASE = 'Restart {0} to open {1}.'
ADMIN_TEMPLATE_RESTART_ENDPOINT = 'Current MCP endpoint: {0}/mcp. Restart to use {1}/mcp.'
ADMIN_CONNECTION_MODE_KEY = INSTALL_CONNECTION_MODE_KEY
ADMIN_CONNECTION_OPTIONS = ((INSTALL_CONNECTION_LOCAL, 'Local'), (INSTALL_CONNECTION_PUBLIC, 'Public'))
ADMIN_TAB_CONFIGURATION = 'configuration'
ADMIN_ORIGIN_FIELD = 'origin'
ADMIN_TAB_INSTRUCTIONS = 'instructions'
ADMIN_TAB_TOOLS = 'tools'
ADMIN_EMPTY_TEXT = ''
ADMIN_EDITOR_INSTRUCTIONS_TIMING = 'No MCP restart required. New sessions receive this text at initialization. Reconnect or start a new client session; existing model context is not rewritten.'
ADMIN_DESCRIPTIONS_FIELD = 'descriptions'
ADMIN_EDITOR_DESCRIPTION_TIMING = 'No MCP restart required. The next tools/list returns this description. Refresh tools or reconnect if your client caches them.'
ADMIN_MODULES_FIELD = 'modules'
ADMIN_ADVERTISEMENT_FIELD = 'advertisement'
ADMIN_TEXT_FIELD = 'text'
ADMIN_NOTICE_RESTORED = 'Original restored.'
ADMIN_NOTICE_SAVED_LIVE = 'Saved. No MCP restart required.'
ADMIN_TAB_DIAGNOSTICS = 'diagnostics'
ADMIN_PORT_KEY = 'port'
ADMIN_MCP_ROUTE = GLB_MCP_ROUTE
ADMIN_DESCRIPTION_FIELD = 'description'
ADMIN_DATABASE_KEY = 'database'
ADMIN_CAPTURE_MODE_KEY = 'capture_mode'
ADMIN_UNSLOTH_DATABASE_KEY = 'unsloth_database'
ADMIN_PUBLIC_ORIGIN_KEY = 'public_origin'
ADMIN_ROOT_KEY = 'root'
ADMIN_MODULE_PROMPTLOG = 'promptlog'
ADMIN_RESOURCE_FIELD = 'resource'
ADMIN_MODULE_MEMORY = 'memory'
ADMIN_RESTART_PROMPTLOG_SUFFIX = ' Restart PromptLog too.'
ADMIN_SETTINGS_FIELD = 'settings'
ADMIN_CAPTURE_UNSLOTH = 'unsloth'
ADMIN_NOTICE_SAVED_RESTART = 'Saved. Restart affected modules to apply.'
ADMIN_NOTICE_SAVED_UNSLOTH = "Saved. Automatic import uses Memory's maintenance worker; start Memory if it is stopped."
ADMIN_CAPTURE_MCP = 'mcp'
ADMIN_NOTICE_SAVED_PROMPTLOG = 'Saved. Start PromptLog to receive MCP captures.'
ADMIN_NOTICE_SAVED_MEMORY_DATABASE = 'Saved. Restart Memory and PromptLog to apply the database selection.'
ADMIN_ERR_UNKNOWN_TAB = 'Unknown administration tab.'
ADMIN_ERR_UNKNOWN_OPERATION = 'Unknown administration operation.'
ADMIN_ERR_UNKNOWN_TOOL = 'Unknown tool.'
ADMIN_ERR_INVALID_ADVERTISEMENT_EDIT = 'Invalid advertisement edit.'
ADMIN_ERR_STALE_SETTINGS = 'Settings changed; reload before saving.'
ADMIN_ERR_UNKNOWN_FIELD = 'Unknown configuration field.'
ADMIN_ERR_UNKNOWN_SETTING = 'Unknown module setting.'
ADMIN_ERR_INVALID_BOOLEAN = 'Invalid boolean.'
ADMIN_ERR_NO_FOLDER = 'No folder source for this module.'
ADMIN_ERR_STOP_PROMPTLOG = 'Stop the PromptLog MCP before enabling automatic Unsloth import.'
ADMIN_CAPTURE_OPTIONS = [
    (ADMIN_CAPTURE_MCP, "MCP — receive prompts through tools"),
    (ADMIN_CAPTURE_UNSLOTH, "Unsloth — automatic conversation import"),
]

