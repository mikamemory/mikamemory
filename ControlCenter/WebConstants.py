"""Prototype-owned conventions."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
WEB=Path(__file__).resolve().parent/"Web"
API="/api"
from Composition.global_constants import GLB_LOCAL_HOST
HOST=GLB_LOCAL_HOST
FRONTEND_HEADERS={"Cache-Control":"no-store"}
MEDIA={".html":"text/html",".css":"text/css",".js":"application/javascript",".png":"image/png"}
ASSETS={"/MikaMemory.png":"MikaMemory.png","/app.js":"app.js","/app.css":"app.css","/constants.js":"constants.js","/ui.js":"ui.js","/settings.html":"settings.html","/general.html":"general.html","/general.js":"general.js","/document.html":"document.html","/skills-import.html":"skills-import.html","/skills-documents.html":"skills-documents.html","/usage.html":"usage.html","/memory-content-browser.html":"memory-content-browser.html","/content-browser.js":"content-browser.js","/content-browser.css":"content-browser.css","/memory-search.html":"memory-search.html","/orientation.css":"orientation.css","/orientation.html":"orientation.html","/orientation.js":"orientation.js","/promptlog-conversations.html":"promptlog-conversations.html","/promptlog-test.html":"promptlog-test.html","/promptlog-test.js":"promptlog-test.js","/tdx-current-task.html":"tdx-current-task.html","/tdx-task-archive.html":"tdx-task-archive.html","/tdx-task-detail.html":"tdx-task-detail.html","/memory-context-tags.html":"memory-context-tags.html","/authentication.html":"authentication.html","/promptlog-conversations.js":"promptlog-conversations.js","/tdx.js":"tdx.js","/context-tags.js":"context-tags.js","/authentication.js":"authentication.js","/web-api.js":"web-api.js","/render.js":"render.js","/memory-search.js":"memory-search.js","/skills.js":"skills.js","/usage.js":"usage.js","/settings.js":"settings.js","/diagnostics.html":"diagnostics.html","/diagnostics.js":"diagnostics.js","/diagnostics.css":"diagnostics.css"}

# Explicit browser-facing transport paths and bindings for existing providers.
PROMPTLOG_TEST_ROUTE="/promptlog/test"
BROWSE_PREFIX="/memory/browse/"
BROWSE_ACTIONS=("catalog","list","detail","section")
DIAGNOSTIC_PATHS={
    "/memory/window-search":"/memory/search",
    "/memory/context-tags":"/memory/context-tags",
}
EXTRA_ROUTES={
    "workspace_list":"/workspace/list",
    "workspace_search":"/workspace/search",
    "library_list":"/library/list",
    "library_search":"/library/search",
    "skills_import":"/skills/import",
    "skills_books":"/skills/books",
    "usage_page":"/usage/page",
    "usage_detail":"/usage/detail",
    "usage_options":"/usage/options",
    "service_start_all":"/service/start-all",
    "service_stop_all":"/service/stop-all",
}

SKILLS_IMPORT_PREVIEW_ROUTE="/skills/import-preview"
SKILLS_IMPORT_COMMIT_ROUTE="/skills/import-commit"
SKILLS_IMPORT_PAGE_ROUTE="/skills/import-preview-page"
SKILLS_IMPORT_DISCARD_ROUTE="/skills/import-discard"
ADMIN_MODULES_ROUTE="/admin/modules"
ADMIN_READ_ROUTE="/admin/read"
MODULE_DIAGNOSTICS_ROUTE="/diagnostics"
ADMIN_UPDATE_ROUTE="/admin/update"
ADMIN_GENERAL_ROUTE="/admin/general"
ADMIN_SELECT_FOLDER_ROUTE="/admin/select-folder"
ADMIN_SELECT_UNSLOTH_FILE_ROUTE="/admin/select-unsloth-file"
OFFLINE_CATALOG_STATUS={"status":"offline UI"}

# Control Center browser lifetime; never applies to MCP services.
WEB_CONTROL_MODULE="web-controlcenter"
WEB_CONTROL_LOG="web-controlcenter.log"
WEB_CONTROL_PROFILE="controlcenter-browser"
WEB_CONTROL_SETTINGS_FILE="controlcenter.json"
WEB_CONTROL_PORT_KEY="port"
WEB_CONTROL_REQUEST_BYTES_KEY="request_bytes"
WEB_CONTROL_IDLE_SECONDS_KEY="idle_shutdown_seconds"
WEB_CONTROL_IDLE_SECONDS=60
WEB_CONTROL_PRESENCE_ROUTE="/control-center/presence"
WEB_CONTROL_PRESENCE_PING_SECONDS=10
WEB_CONTROL_SESSION_ISSUER="local-controlcenter-installation"
WEB_CONTROL_SESSION_EXPIRY=float("inf")
BROWSER_APP_ARGUMENT="--app="
BROWSER_PROFILE_ARGUMENT="--user-data-dir="
WINDOWS_BROWSER_SIZE_ARGUMENT="--window-size=1360,900"
WINDOWS_BROWSER_NAMES=("Microsoft/Edge/Application/msedge.exe","Google/Chrome/Application/chrome.exe")
MAC_SYSTEM_BROWSER_OPEN="/usr/bin/open"
MAC_BROWSER_NAMES=("Microsoft Edge.app/Contents/MacOS/Microsoft Edge","Google Chrome.app/Contents/MacOS/Google Chrome","Chromium.app/Contents/MacOS/Chromium")
LINUX_BROWSER_NAMES=("microsoft-edge","google-chrome","chromium","chromium-browser")

# These read-only providers may perform disk or operating-system index I/O.
# Keep their synchronous work off the HTTP event loop.
BACKGROUND_READ_ROUTES=frozenset((EXTRA_ROUTES["library_list"],EXTRA_ROUTES["library_search"],"/library/read",PROMPTLOG_TEST_ROUTE))
# Native modal selection also must not block other HTTP requests.
BACKGROUND_ROUTES=BACKGROUND_READ_ROUTES | set(DIAGNOSTIC_PATHS) | {ADMIN_SELECT_FOLDER_ROUTE,ADMIN_SELECT_UNSLOTH_FILE_ROUTE,MODULE_DIAGNOSTICS_ROUTE,ADMIN_GENERAL_ROUTE}
