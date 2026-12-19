"""OAuth — local policy, protocol vocabulary, templates and anticipated errors."""
from Composition.global_constants import GLB_GRANTS_FILE, GLB_OWNER_FILE, GLB_LOCAL_HOST, GLB_OAUTH_LOCK_FILE, GLB_MCP_ROUTE

OAUTH_GRANTS_FILE = GLB_GRANTS_FILE
OAUTH_OWNER_FILE = GLB_OWNER_FILE
OAUTH_LOCAL_HOST = GLB_LOCAL_HOST
OAUTH_LOCK_FILE = GLB_OAUTH_LOCK_FILE

# Default compatibility; the owner may set any HTTPS callback hostname.
OAUTH_DEFAULT_CALLBACK_HOSTS = ["chatgpt.com","chat.openai.com"]

OAUTH_LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
OAUTH_TEMPLATE_LOCAL_ORIGIN = "http://{0}:{1}"
OAUTH_TEMPLATE_APPROVAL_FORM = '<h1>{heading}</h1><p>Client: {name}. Permissions: {scopes}</p><form method="post"><input type="hidden" name="csrf" value="{csrf}"><label>Shared owner passphrase <input name="password" type="password"></label><button name="decision" value="approve">Approve</button><button name="decision" value="deny">Deny</button></form>'

# Vocabulary and local values.
OAUTH_HTTPS_PREFIX = 'https://'
OAUTH_EMPTY_TEXT = ''
OAUTH_SLASH = '/'
OAUTH_HTTPS_SCHEME = 'https'
OAUTH_ASCII_ENCODING = 'ascii'
OAUTH_PUBLIC_ORIGIN_KEY = 'public_origin'
OAUTH_PORT_KEY = 'port'
OAUTH_HTTP_SCHEME = 'http'
OAUTH_CALLBACK_PATH = '/callback'
OAUTH_COLON = ':'
OAUTH_READ_SCOPE_SUFFIX = ':read'
OAUTH_WRITE_SCOPE_SUFFIX = ':write'
OAUTH_MCP_PATH = GLB_MCP_ROUTE
OAUTH_CLIENT_ID_FIELD = 'client_id'
OAUTH_CLIENT_SECRET_FIELD = 'client_secret'
OAUTH_SCOPE_FIELD = 'scope'
OAUTH_SPACE = ' '
OAUTH_CLIENT_GRANT_KIND = 'client'
OAUTH_CODE_INVALID_REDIRECT_URI = 'invalid_redirect_uri'
OAUTH_REDIRECT_LIMIT_KEY = 'oauth_redirect_uris'
OAUTH_CODE_INVALID_CLIENT_METADATA = 'invalid_client_metadata'
OAUTH_JSON_MODE = 'json'
OAUTH_CLIENT_LIFETIME_KEY = 'oauth_client_seconds'
OAUTH_CODE_TEMPORARILY_UNAVAILABLE = 'temporarily_unavailable'
OAUTH_CODE_INVALID_REQUEST = 'invalid_request'
OAUTH_CODE_INVALID_SCOPE = 'invalid_scope'
OAUTH_PENDING_GRANT_KIND = 'pending'
OAUTH_PENDING_LIFETIME_KEY = 'oauth_pending_seconds'
OAUTH_APPROVAL_REQUEST_PREFIX = '/approve?request='
OAUTH_CSRF_FIELD = 'csrf'
OAUTH_PARAMETERS_FIELD = 'params'
OAUTH_CODE_ACCESS_DENIED = 'access_denied'
OAUTH_SCOPES_FIELD = 'scopes'
OAUTH_CODE_LIFETIME_KEY = 'oauth_code_seconds'
OAUTH_OWNER_SUBJECT = 'owner'
OAUTH_CODE_GRANT_KIND = 'code'
OAUTH_ACCESS_LIFETIME_KEY = 'oauth_access_seconds'
OAUTH_REFRESH_LIFETIME_KEY = 'oauth_refresh_seconds'
OAUTH_CODE_INVALID_GRANT = 'invalid_grant'
OAUTH_BEARER_TOKEN_TYPE = 'Bearer'
OAUTH_REFRESH_GRANT_KIND = 'refresh'
OAUTH_ACCESS_GRANT_KIND = 'access'
OAUTH_WINDOWS_OS = 'nt'
OAUTH_INSTALLATION_NAMESPACE = '_installation'
OAUTH_SHARED_CLIENT_KIND = 'shared-local-client'
OAUTH_INSTALLATION_ISSUER = 'installation'
OAUTH_OWNER_MANAGED_HANDLE = 'owner-managed'
OAUTH_NATIVE_CLIENT_ID_PREFIX = 'MikaMemory-'
OAUTH_NATIVE_CLIENT_NAME = 'Owner-approved local OAuth client'
OAUTH_NATIVE_CLIENT_AUTH_METHOD = 'client_secret_post'
OAUTH_NATIVE_CLIENT_REDIRECT = 'http://localhost/callback'
OAUTH_AUTHORIZATION_CODE_GRANT = 'authorization_code'
OAUTH_REFRESH_TOKEN_GRANT = 'refresh_token'
OAUTH_INFINITE_EXPIRY = 'inf'
OAUTH_MEMORY_NAMESPACE = 'memory'
OAUTH_LIBRARY_NAMESPACE = 'library'
OAUTH_ASGI_TYPE_KEY = 'type'
OAUTH_ASGI_HEADERS_KEY = 'headers'
OAUTH_ASGI_HOST_HEADER = b'host'
OAUTH_ASGI_SCHEME_KEY = 'scheme'
OAUTH_APPROVAL_HEADING_PREFIX = 'Connect '
OAUTH_APPROVAL_PATH = '/approve'
OAUTH_METHOD_GET = 'GET'
OAUTH_METHOD_POST = 'POST'
OAUTH_HEADER_CACHE_CONTROL = 'Cache-Control'
OAUTH_CACHE_NO_STORE = 'no-store'
OAUTH_HEADER_REFERRER_POLICY = 'Referrer-Policy'
OAUTH_REFERRER_POLICY = 'same-origin'
OAUTH_HEADER_CSP = 'Content-Security-Policy'
OAUTH_APPROVAL_CSP = "default-src 'none'; frame-ancestors 'none'; form-action 'self'"
OAUTH_APPROVAL_REQUEST_FIELD = 'request'
OAUTH_ORIGIN_HEADER = 'origin'
OAUTH_PASSWORD_FIELD = 'password'
OAUTH_DECISION_FIELD = 'decision'
OAUTH_DECISION_APPROVE = 'approve'
OAUTH_REDIRECT_URI_FIELD = 'redirect_uri'
OAUTH_DEFAULT_CLIENT_NAME = 'MCP client'
OAUTH_LIST_SEPARATOR = ', '

# Templates.
OAUTH_ERR_TEMPLATE_REDIRECT_LIMIT = 'Maximum {0} redirect URIs.'
OAUTH_ERR_TEMPLATE_RESOURCE_SCOPE = 'This grant is only for {0}.'
OAUTH_ERR_TEMPLATE_SCOPE_REQUIREMENT = '{0} is required; {1} is optional.'
OAUTH_TEMPLATE_CALLBACK_ORIGIN = ' {0}://{1}'

# Anticipated errors.
OAUTH_ERR_CALLBACK_HOSTS_TYPE = 'oauth_callback_hosts must be a list of hostnames.'
OAUTH_ERR_CALLBACK_HOST_FORMAT = 'Use callback hostnames, without a scheme, port or path.'
OAUTH_ERR_ORIGIN_TYPE = 'Public origin must be text.'
OAUTH_ERR_ORIGIN_FORMAT = 'Use a public HTTPS origin without /mcp, path, query or fragment.'
OAUTH_ERR_NATIVE_REDIRECT = 'Use the native loopback /callback URI with its assigned port.'
OAUTH_ERR_SCOPE_PREFIX = 'A service name and valid scope prefix are required.'
OAUTH_ERR_CALLBACK_URI = 'Use an owner-configured HTTPS callback host or a loopback native-client callback.'
OAUTH_ERR_OWNER_SETUP = 'The owner must finish local setup first.'
OAUTH_ERR_APPROVAL_INVALID = 'Approval expired or invalid. Start the connection again.'
OAUTH_ERR_PASSWORD = 'Password not accepted.'
OAUTH_ERR_APPROVAL_USED = 'This approval was already used.'
OAUTH_ERR_INVALID_GRANT = 'Grant already used, expired or invalid.'
OAUTH_ERR_OWNER_PASSPHRASE = 'Set the shared owner passphrase first.'
OAUTH_ERR_FORBIDDEN_HOST = 'Forbidden host'
OAUTH_ERR_APPROVAL_EXPIRED = 'Approval expired. Start a fresh connection.'
OAUTH_ERR_APPROVAL_ORIGIN = 'Wrong approval origin.'
OAUTH_ERR_APPROVAL_PASSWORD_DISPLAY = 'The shared owner passphrase was not accepted. Go back to the approval form and retry.'
OAUTH_ERR_APPROVAL_INVALID_DISPLAY = 'The approval token expired or did not match. Start a fresh connection.'
OAUTH_ERR_APPROVAL_USED_DISPLAY = 'This approval was already used. Start a fresh connection.'
OAUTH_ERR_APPROVAL_FAILED = 'Approval could not be completed. Start a fresh connection.'

# OAuth lifetimes and registration policy.
OAUTH_LIMITS = {
    OAUTH_CLIENT_LIFETIME_KEY: 31536000,
    OAUTH_REFRESH_LIFETIME_KEY: 2592000,
    OAUTH_REDIRECT_LIMIT_KEY: 8,
    OAUTH_PENDING_LIFETIME_KEY: 600,
    OAUTH_CODE_LIFETIME_KEY: 300,
    OAUTH_ACCESS_LIFETIME_KEY: 3600,
}

# Approval response headers (copied per request before callback-specific extension).
OAUTH_APPROVAL_HEADERS = {
                OAUTH_HEADER_CACHE_CONTROL: OAUTH_CACHE_NO_STORE,
                OAUTH_HEADER_REFERRER_POLICY: OAUTH_REFERRER_POLICY,
                OAUTH_HEADER_CSP: OAUTH_APPROVAL_CSP,
            }

# Safe approval failure descriptions.
OAUTH_APPROVAL_FAILURE_REASONS = {
                        OAUTH_ERR_PASSWORD: OAUTH_ERR_APPROVAL_PASSWORD_DISPLAY,
                        OAUTH_ERR_APPROVAL_INVALID: OAUTH_ERR_APPROVAL_INVALID_DISPLAY,
                        OAUTH_ERR_APPROVAL_USED: OAUTH_ERR_APPROVAL_USED_DISPLAY,
                    }
