"""Product conventions for the local OO application."""
CONTROL_VERSION = "1.0.0"
CONTROL_STATUS_RUNNING = "Running"
CONTROL_STATUS_PORT_KEY = "port"
CONTROL_STATUS_PORT_FORMAT = "{0}  {1}"
CONTROL_RELEASE_NAME = "MikaMemory"
CONTROL_DESKTOP_BRAND = CONTROL_RELEASE_NAME
# Preserve the existing Qt preference namespace and Windows application identity.
CONTROL_DESKTOP_SETTINGS_ORGANIZATION = "MikaMemoryOO"
CONTROL_DESKTOP_ICON_FILE = "MikaMemory.png"
CONTROL_DESKTOP_APP_ID = CONTROL_DESKTOP_SETTINGS_ORGANIZATION + ".ControlCenter"
CONTROL_DESKTOP_WINDOWS_PLATFORM = "win32"
CONTROL_DESKTOP_POLL_MS = 100
CONTROL_DESKTOP_REFRESH_MS = 5000
CONTROL_RUNTIME_DIRECTORY = "Runtime/tmp"
CONTROL_PROCESS_DIRECTORY = "processes"
CONTROL_LEGACY_PRIVATE_DIRECTORY = "private"
CONTROL_RESOURCE_DIRECTORY = "resources"
CONTROL_LOG_DIRECTORY = "Logs"
CONTROL_CONFIG_VERSION = 6
CONTROL_START_SECONDS = 35
CONTROL_STOP_SECONDS = 12
CONTROL_HEALTH_SECONDS = 1
CONTROL_REFRESH_SECONDS = 5

# Local browser handoff follows the original UI's fragment -> session cookie flow.
from Toolbox.UI.constants import UI_BROWSER_OPEN_ROUTE as CONTROL_BROWSER_OPEN_ROUTE
from Toolbox.UI.constants import UI_BROWSER_SESSION_ROUTE as CONTROL_BROWSER_SESSION_ROUTE
CONTROL_BROWSER_SCRIPT_ROUTE = "/_bootstrap.js"
CONTROL_BROWSER_SCRIPT_FILE = "browser_bootstrap.js"
CONTROL_BROWSER_TICKET_SECONDS = 60
CONTROL_BROWSER_REQUEST_BYTES = 1024
CONTROL_BROWSER_COOKIE_PREFIX = "mmui_"
CONTROL_BROWSER_BOOTSTRAP_KIND = "browser-bootstrap"
CONTROL_BROWSER_SESSION_KIND = "browser-session"
from Composition.global_constants import GLB_SETTINGS_LOCK_FILE
CONTROL_SETTINGS_LOCK_FILE = GLB_SETTINGS_LOCK_FILE
CONTROL_SETTINGS_LOCK_SECONDS = 15
CONTROL_UI_REQUEST_BYTES = 1048576
CONTROL_STOP_ROUTE = "/_local_stop"

CONTROL_AUTH_UI = "authentication"
CONTROL_AUTH_NAMESPACE = "_installation_ui"

CONTROL_UI_HEADERS={"Cache-Control":"no-store","Referrer-Policy":"same-origin","X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY"}

# Local maintenance settings reference the Memory-owned configuration contract.
from Applications.Memory.constants import MEMORY_CONTEXT_BATCH_KEY as CONTROL_MEMORY_CONTEXT_BATCH_KEY
from Applications.Memory.constants import MEMORY_CONTEXT_TARGET_CHARS_KEY as CONTROL_MEMORY_CONTEXT_TARGET_CHARS_KEY
CONTROL_MEMORY_MODULE = "memory"
CONTROL_MAINTENANCE_STATUS = "status"
CONTROL_MAINTENANCE_CAPTURE = "capture"
CONTROL_MAINTENANCE_STATE = "state"
CONTROL_MAINTENANCE_ERROR = "error"
CONTROL_MAINTENANCE_UPDATED = "updated_total"
CONTROL_MAINTENANCE_STARTING = "starting"
CONTROL_MAINTENANCE_STOPPED = "stopped"
CONTROL_MAINTENANCE_DISABLED = "disabled"
CONTROL_MAINTENANCE_UNAVAILABLE = "unavailable"
CONTROL_MAINTENANCE_RESTART = "restart-required"
CONTROL_MAINTENANCE_INDEXING = "indexing"
CONTROL_MAINTENANCE_IDLE = "idle"
CONTROL_MAINTENANCE_FAILED = "error"
CONTROL_MAINTENANCE_NO_SOURCE = "Unsloth source is not configured"
CONTROL_MAINTENANCE_LOG_ERROR = "Memory maintenance failed"

# Complete module manual: generated from current SDK tool advertisements.
CONTROL_MANUAL_TOOL = "tool_guide"
CONTROL_MANUAL_RUNTIME_TOOL = "get_runtime_info"
CONTROL_MANUAL_RESULT = "manual"
CONTROL_MANUAL_HEADING = "# {module} — MCP manual"
CONTROL_MANUAL_INTRO = "Complete current tool advertisement. Arguments are JSON objects; required/optional refers to presence, and defaults and constraints are shown as advertised. Display-only schema titles are omitted. Unless otherwise specified, results are JSON objects with arbitrary fields. Tool descriptions and instructions are the currently effective text."
CONTROL_MANUAL_INSTRUCTIONS = "## Module instructions"
CONTROL_MANUAL_NO_INSTRUCTIONS = "No module instructions are advertised."
CONTROL_MANUAL_NO_DESCRIPTION = "No tool description is advertised."
CONTROL_MANUAL_GROUP = "## {name}"
CONTROL_MANUAL_GROUP_SHARED = "Shared tools"
CONTROL_MANUAL_GROUP_OTHER = "Other tools"
CONTROL_MANUAL_TOOL_HEADING = "### `{name}`"
CONTROL_MANUAL_ARGUMENTS = "Arguments"
CONTROL_MANUAL_RESULT_LABEL = "Result"
CONTROL_MANUAL_ANNOTATIONS = "Annotations"
CONTROL_MANUAL_METADATA = "Other metadata"
CONTROL_MANUAL_NONE = "No arguments."
CONTROL_MANUAL_FIELD = "- `{name}` ({presence}): `{schema}`{description}"
CONTROL_MANUAL_DESCRIPTION_PREFIX = " — "
CONTROL_MANUAL_REQUIRED = "required"
CONTROL_MANUAL_OPTIONAL = "optional"
CONTROL_MANUAL_SCHEMA_REMAINDER = "Schema: `{schema}`"
CONTROL_MANUAL_DEFINITION = "**Definition `#/$defs/{name}`**"
CONTROL_MANUAL_PROPERTY_MAPS = ("properties", "patternProperties", "$defs", "definitions", "dependentSchemas")
CONTROL_MANUAL_SCHEMA_MAPS = ("items", "additionalProperties", "unevaluatedProperties", "contains", "not", "if", "then", "else", "propertyNames", "additionalItems", "unevaluatedItems")
CONTROL_MANUAL_SCHEMA_LISTS = ("anyOf", "allOf", "oneOf", "prefixItems")
CONTROL_MANUAL_SCHEMA_TITLE = "title"
CONTROL_MANUAL_SCHEMA_PROPERTIES = "properties"
CONTROL_MANUAL_SCHEMA_REQUIRED = "required"
CONTROL_MANUAL_SCHEMA_DESCRIPTION = "description"
CONTROL_MANUAL_SCHEMA_DEFS = "$defs"
CONTROL_MANUAL_INPUT_SCHEMA = "inputSchema"
CONTROL_MANUAL_OUTPUT_SCHEMA = "outputSchema"
CONTROL_MANUAL_CONTRACT_FIELDS = ("basis", "description", "inputSchema", "outputSchema", "annotations")
CONTROL_MANUAL_ANNOTATIONS_FIELD = "annotations"
CONTROL_MANUAL_DEFAULT_OUTPUT = {"type":"object","additionalProperties":True}
CONTROL_MANUAL_SEPARATOR = "_"
CONTROL_MANUAL_SPACE = " "
CONTROL_MANUAL_LINE = "\n"
CONTROL_MANUAL_PARAGRAPH = "\n\n"
CONTROL_MANUAL_EMPTY = ""
CONTROL_MANUAL_JSON_SEPARATORS = (",",":")


# Read-only content maps reuse each module's own generated catalogue.
CONTROL_CONTENT_MAP_PATH = "/content-map"
CONTROL_CONTENT_MAP_LABEL = "Content Map"
CONTROL_CONTENT_MAP_EXPLANATIONS = {
    "skills": "This machine-generated, read-only overview helps an LLM discover available knowledge without knowing what to search for. It shows document titles, indexed content tags, and available bibliographic subjects and descriptions. Tags describe the actual indexed text; external metadata may describe the wider publication. Missing metadata is normal. The map is regenerated from the selected database when opened; it is not editable here.",
}
CONTROL_CONTENT_MAP_UNAVAILABLE = "The content map generator is not available in this version. This page will show the generated map when the module supports it."
