"""Stable values owned by this package; runtime state and user configuration are separate."""

UI_JAVASCRIPT_ASSET = 'UI.js'

UI_STYLESHEET_ASSET = 'UI.css'

# Browser presentation, kept with the UI.
UI_EDITOR_ROWS = 20

# UI handoff and native folder-picker contracts.
from Toolbox.Runtime.constants import (RUNTIME_LOCAL_HOST, RUNTIME_DEFAULT_ASGI_PORT)

UI_SERVER_HOST = RUNTIME_LOCAL_HOST
UI_SERVER_PORT = RUNTIME_DEFAULT_ASGI_PORT
UI_BROWSER_OPEN_ROUTE = "/_open"
UI_BROWSER_SESSION_ROUTE = "/_session"
UI_BROWSER_HOME_ROUTE = "/"
UI_FOLDER_PICKER_ROUTE = "/_choose_folder"
UI_FOLDER_PICKER_FIELD = "configuration-root"

# Shared asset names and routes.
UI_STATIC_DIRECTORY = "static"
UI_TEMPLATE_DIRECTORY = "templates"
UI_THEME_ASSET = "theme.css"
UI_JSON_RENDERER_ROUTE = "/_json-renderer.js"
UI_STATIC_ASSETS = {
    "/_theme.css": (UI_THEME_ASSET, "text/css"),
    "/_style.css": ("style.css", "text/css"),
    "/_json-renderer.css": ("json-renderer.css", "text/css"),
    "/data-browser-assets/browser.js": ("data-browser.js", "application/javascript"),
    "/data-browser-assets/browser.css": ("data-browser.css", "text/css"),
}

# Presentation and markup templates
UI_TABS_MARKUP_TEMPLATE = '<nav class="section-tabs" aria-label="{label}">{items}</nav>'
UI_SELECT_MARKUP_TEMPLATE = '<select name="{name}" required>{choices}</select>'
UI_LINK_MARKUP_TEMPLATE = '<a href="{path}">{label}</a>'
UI_TEXT_EDITOR_MARKUP_TEMPLATE = (
    '<form method="post" class="document-editor advertisement-editor" action="{url}">'
    '<input type="hidden" name="csrf" value="{csrf}"><input type="hidden" name="revision" value="{revision}">'
    '<label for="{field_id}">{label}</label><p class="muted">{status}</p>'
    '<textarea id="{field_id_2}" name="text" rows="{rows}">{current}</textarea><div class="advertisement-actions">'
    '<button name="action" value="save">Save</button>'
    '<button name="action" value="reset"{attribute}>Reset to original</button></div>'
    '<p class="muted">{explanation}</p><details><summary>Show original</summary><pre>{original}</pre></details>'
    '</form>'
)
UI_SECTION_MARKUP_TEMPLATE = '<section><h1>{title}</h1>{body}</section>'
UI_OPTION_MARKUP_TEMPLATE = '<option value="{value}"{attribute}>{label}</option>'
UI_EXPLORER_ACTIONS_MARKUP = '<span class="readonly"><span aria-hidden="true">●</span> Read-only</span><button id="sources" type="button">Data sources</button>'
UI_DOCUMENT_TEMPLATE = (
    '<!doctype html><html lang="{language}"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width, initial-scale=1">'
    '<meta http-equiv="Content-Security-Policy" content="{policy}"><title>{title}</title><style>{css}</style></head>'
    '<body><main class="ui-shell"><header><h1>{title}</h1>{description}</header>'
    '<div id="interface" data-ui-model="{model}"></div>'
    '<noscript>JavaScript is required to display the supplied data.</noscript></main>{scripts}</body></html>'
)
UI_DOCUMENT_DESCRIPTION_TEMPLATE = '<p class="muted">{content}</p>'
UI_JSON_VIEW_TEMPLATE = '<details><summary>$title</summary><div data-json-view="$data"></div></details>'
UI_SCRIPT_CLOSE_PREFIX = '</script'
UI_STYLE_CLOSE_PREFIX = '</style'
UI_SCRIPT_OPEN_TAG = '<script>'
UI_SCRIPT_CLOSE_TAG = '</script>'

# Errors and failure messages
UI_ERR_EXPECTED_RENDERED_COMPONENT = 'Expected rendered component.'
UI_ERR_TEMPLATE_DATA_TYPE = 'Template data must be a mapping.'
UI_ERR_INVALID_HTML_TEMPLATE_NAME = 'Invalid HTML template name.'
UI_ERR_UNTRUSTED_FRAGMENT = 'Expected trusted rendered fragments.'
UI_ERR_UNKNOWN_UI_ASSET = 'Unknown UI asset.'
UI_ERR_ASSET_CLOSING_ELEMENT = 'Unexpected closing element in trusted asset.'
UI_ERR_HOSTS_REQUIRED = 'Supply the allowed host headers.'
UI_ERR_AUTHORIZATION_POLICY_REQUIRED = 'Supply authorization or explicitly mark public data.'
UI_ERR_EXPECTED_HTML_DOCUMENT = 'Expected HTML document.'
UI_ERR_FORBIDDEN_HOST_OR_CROSS_SITE = b'Forbidden host or cross-site request'
UI_ERR_READ_ONLY = b'Read-only interface'
UI_ERR_UNKNOWN_PAGE = b'Unknown page'
UI_ERR_AUTHORIZATION_REQUIRED = b'Authorization required'

# Local contracts and vocabulary
UI_NAV_ITEM_TEMPLATE = 'nav_item.html'
UI_ACTIVE_CLASS = 'active'
UI_HEADER_TEMPLATE = 'header.html'
UI_PAGE_TEMPLATE = 'page.html'
UI_ADMINISTRATION_SUBTITLE = 'Local administration'
UI_EXPLORER_TEMPLATE = 'data-browser.html'
UI_EXPLORER_SUBTITLE = 'Explorer'
UI_OPTION_SELECTED_ATTRIBUTE = ' selected'
UI_EDITOR_FIELD_ID = 'advertisement-text'
UI_BUTTON_DISABLED_ATTRIBUTE = ' disabled'
UI_NOTICE_TEMPLATE = 'notice.html'
UI_TABLE_HEADER_TEMPLATE = 'table_header.html'
UI_TABLE_ROW_TEMPLATE = 'table_row.html'
UI_TABLE_CELL_TEMPLATE = 'table_cell.html'
UI_TABLE_TEMPLATE = 'table.html'
UI_STORED_FIELDS_TITLE = 'Stored fields'
UI_FIELD_DATA = 'data'
UI_HTML_SUFFIX = '.html'
UI_FIELD_TITLE = 'title'
UI_CSP_HASH_PREFIX = "'sha256-"
UI_DEFAULT_LANGUAGE = 'en'
UI_FIELD_SECTIONS = 'sections'
UI_FIELD_NAVIGATION = 'navigation'
UI_CSP_DEFAULT_SOURCE = "default-src 'none'"
UI_CSP_SCRIPT_SOURCE_PREFIX = 'script-src '
UI_CSP_STYLE_SOURCE_PREFIX = 'style-src '
UI_CSP_CONNECT_SOURCE = "connect-src 'self'"
UI_CSP_FORM_ACTION = "form-action 'none'"
UI_CSP_BASE_URI = "base-uri 'none'"
UI_CSP_OBJECT_SOURCE = "object-src 'none'"
UI_ASGI_TYPE = 'type'
UI_ASGI_LIFESPAN = 'lifespan'
UI_ASGI_STARTUP = 'lifespan.startup'
UI_ASGI_STARTUP_COMPLETE = 'lifespan.startup.complete'
UI_ASGI_SHUTDOWN = 'lifespan.shutdown'
UI_ASGI_SHUTDOWN_COMPLETE = 'lifespan.shutdown.complete'
UI_ASGI_HTTP = 'http'
UI_ASGI_HEADERS = 'headers'
UI_ASGI_METHOD = 'method'
UI_HTTP_GET = 'GET'
UI_HTTP_HEAD = 'HEAD'
UI_ASGI_PATH = 'path'
UI_ASGI_RESPONSE_START = 'http.response.start'
UI_ASGI_STATUS = 'status'
UI_ASGI_RESPONSE_BODY = 'http.response.body'
UI_ASGI_BODY = 'body'

# Text, encoding and platform vocabulary
UI_EMPTY_TEXT = ''
UI_JAVASCRIPT_MIME_TYPE = 'application/javascript'
UI_COMMA = ','
UI_COLON = ':'
UI_UTF8_ENCODING = 'utf-8'
UI_ASCII_ENCODING = 'ascii'
UI_SINGLE_QUOTE = "'"
UI_LINE_FEED = '\n'
UI_CRLF = '\r\n'
UI_CARRIAGE_RETURN = '\r'
UI_SEMICOLON_SPACE = '; '
UI_SPACE = ' '
UI_EMPTY_BYTES = b''

# Protocol byte strings
UI_HEADER_HOST = b'host'
UI_HEADER_FETCH_SITE = b'sec-fetch-site'
UI_HTML_CONTENT_TYPE = b'text/html; charset=utf-8'
UI_FETCH_SITE_NONE = b'none'
UI_FETCH_SITE_SAME_ORIGIN = b'same-origin'
UI_TEXT_CONTENT_TYPE = b'text/plain; charset=utf-8'
UI_HEADER_CONTENT_TYPE = b'content-type'
UI_HEADER_CONTENT_LENGTH = b'content-length'
UI_HEADER_CACHE_CONTROL = b'cache-control'
UI_CACHE_NO_STORE = b'no-store'
UI_HEADER_CONTENT_TYPE_OPTIONS = b'x-content-type-options'
UI_CONTENT_TYPE_NOSNIFF = b'nosniff'
UI_HEADER_FRAME_OPTIONS = b'x-frame-options'
UI_FRAME_DENY = b'DENY'
UI_HEADER_REFERRER_POLICY = b'referrer-policy'
UI_REFERRER_NONE = b'no-referrer'
UI_HEADER_CSP = b'content-security-policy'
UI_CSP_NO_FRAME_ANCESTORS = b"frame-ancestors 'none'"
UI_HEADER_AUTHENTICATE = b'www-authenticate'
UI_HEADER_ALLOW = b'allow'
UI_HTTP_ALLOWED_METHODS = b'GET, HEAD'
