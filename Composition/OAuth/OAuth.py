"""MikaMemory OAuth policy, restored from the original CommonLib provider.
SDK owns registration, redirect validation, PKCE, token endpoint and discovery.
Authentication owns persistent grants, atomic exchange, rotation and revocation.
No manually issued MCP access tokens and no HTTP Basic browser login.
"""
from Composition.OAuth import constants as C
import html,hmac,secrets,time,os
from pathlib import Path
from urllib.parse import urlparse,urlsplit
from mcp.server.auth.provider import (AccessToken,AuthorizationCode,AuthorizationParams,
    AuthorizeError,OAuthAuthorizationServerProvider,RefreshToken,RegistrationError,TokenError,construct_redirect_uri)
from mcp.shared.auth import OAuthClientInformationFull,OAuthToken,InvalidRedirectUriError
from mcp.server.auth.settings import AuthSettings,ClientRegistrationOptions,RevocationOptions
from starlette.responses import HTMLResponse,RedirectResponse
from Toolbox.Authentication import Authentication
from Toolbox.Database import Database
from Toolbox.Files import Files

def oauth_callback_hosts(value=None):
    if value is None:value=C.OAUTH_DEFAULT_CALLBACK_HOSTS
    if not isinstance(value,list) or any(not isinstance(host,str) or not host.strip() for host in value):
        raise ValueError(C.OAUTH_ERR_CALLBACK_HOSTS_TYPE)
    from urllib.parse import urlsplit
    result=[]
    for host in value:
        host=host.strip().lower()
        parsed=urlsplit(C.OAUTH_HTTPS_PREFIX+host)
        if parsed.hostname!=host or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
            raise ValueError(C.OAUTH_ERR_CALLBACK_HOST_FORMAT)
        result.append(host)
    return result

def L(key):return C.OAUTH_LIMITS[key]
def N(key):return C.OAUTH_ERR_TEMPLATE_REDIRECT_LIMIT.format(L(key))

def public_origin(value):
    """Optional bare HTTPS origin, independent of tunnel provider."""
    if not isinstance(value,str):raise ValueError(C.OAUTH_ERR_ORIGIN_TYPE)
    value=value.strip()
    if not value:return C.OAUTH_EMPTY_TEXT
    value=value.rstrip(C.OAUTH_SLASH)
    from Toolbox.MCP import MCP
    MCP.validate_endpoint(value)
    parsed=urlsplit(value)
    if parsed.scheme!=C.OAUTH_HTTPS_SCHEME or parsed.path or parsed.query or parsed.fragment or value!=C.OAUTH_HTTPS_PREFIX+parsed.netloc:
        raise ValueError(C.OAUTH_ERR_ORIGIN_FORMAT)
    # Normalize case, IDNA and default HTTPS port as the HTTP client does.
    from httpx import URL
    return C.OAUTH_HTTPS_PREFIX+URL(value).netloc.decode(C.OAUTH_ASCII_ENCODING)

def mcp_origin(settings):
    return public_origin(settings.get(C.OAUTH_PUBLIC_ORIGIN_KEY)) or C.OAUTH_TEMPLATE_LOCAL_ORIGIN.format(C.OAUTH_LOCAL_HOST, settings.get(C.OAUTH_PORT_KEY))

def local_issuer(issuer):
    u=urlparse(issuer)
    return u.scheme==C.OAUTH_HTTP_SCHEME and u.hostname in C.OAUTH_LOOPBACK_HOSTS and not u.username and not u.password

class LocalOAuthClient(OAuthClientInformationFull):
    """Owner-registered confidential native client; callback port is ephemeral."""
    def validate_redirect_uri(self, redirect_uri):
        if redirect_uri is not None:
            url=urlparse(str(redirect_uri))
            if (url.scheme==C.OAUTH_HTTP_SCHEME and url.hostname in C.OAUTH_LOOPBACK_HOSTS
                    and url.port is not None and url.path==C.OAUTH_CALLBACK_PATH and not url.query
                    and not url.fragment and not url.username and not url.password):
                return redirect_uri
        raise InvalidRedirectUriError(C.OAUTH_ERR_NATIVE_REDIRECT)

class OAuthProvider(OAuthAuthorizationServerProvider[AuthorizationCode, RefreshToken, AccessToken]):
    """OAuth provider with service-specific scopes and injectable token storage."""

    def __init__(self, store, issuer: str, owner, *,
                 service_name: str, scope_prefix: str,
                 allow_origin_resource: bool = False, shared_local_client=None, callback_hosts=None):
        if not service_name or not scope_prefix or any(
                ch.isspace() or ch == C.OAUTH_COLON for ch in scope_prefix):
            raise ValueError(C.OAUTH_ERR_SCOPE_PREFIX)
        self.store, self.issuer, self.owner = store, issuer.rstrip(C.OAUTH_SLASH), owner
        self.service_name = service_name
        self.read_scope = scope_prefix + C.OAUTH_READ_SCOPE_SUFFIX
        self.write_scope = scope_prefix + C.OAUTH_WRITE_SCOPE_SUFFIX
        self.scopes = (self.read_scope, self.write_scope)
        self.allow_origin_resource = allow_origin_resource
        self.resource = self.issuer + C.OAUTH_MCP_PATH
        self.on_grant_revoked = None
        self.shared_local_client = shared_local_client
        self.callback_hosts = oauth_callback_hosts(callback_hosts)

    async def get_client(self, client_id):
        if local_issuer(self.issuer):
            shared=self.shared_local_client() if self.shared_local_client else None
            if shared and shared.get(C.OAUTH_CLIENT_ID_FIELD)==client_id and shared.get(C.OAUTH_CLIENT_SECRET_FIELD):
                return LocalOAuthClient.model_validate({**shared,C.OAUTH_SCOPE_FIELD:C.OAUTH_SPACE.join(self.scopes)})
        data = self.store.auth_get(C.OAUTH_CLIENT_GRANT_KIND, self.issuer, client_id)
        return OAuthClientInformationFull.model_validate(data) if data else None

    async def register_client(self, client_info):
        # Owner-configured HTTPS callback hosts and native loopback callbacks.
        for uri in client_info.redirect_uris:
            url = urlparse(str(uri))
            valid = (url.scheme == C.OAUTH_HTTPS_SCHEME and url.hostname in self.callback_hosts) or (
                url.scheme == C.OAUTH_HTTP_SCHEME and url.hostname in C.OAUTH_LOOPBACK_HOSTS)
            if not valid or url.username or url.password or url.fragment:
                raise RegistrationError(C.OAUTH_CODE_INVALID_REDIRECT_URI, C.OAUTH_ERR_CALLBACK_URI)
        if len(client_info.redirect_uris) > L(C.OAUTH_REDIRECT_LIMIT_KEY):
            raise RegistrationError(C.OAUTH_CODE_INVALID_CLIENT_METADATA, N(C.OAUTH_REDIRECT_LIMIT_KEY))
        self.store.auth_put(C.OAUTH_CLIENT_GRANT_KIND, self.issuer, client_info.client_id,
                            client_info.model_dump(mode=C.OAUTH_JSON_MODE), int(time.time()) + L(C.OAUTH_CLIENT_LIFETIME_KEY))

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams):
        if not self.owner.configured():
            raise AuthorizeError(C.OAUTH_CODE_TEMPORARILY_UNAVAILABLE, C.OAUTH_ERR_OWNER_SETUP)
        resources = {None, self.resource}
        # Preserve the existing per-server policy for ChatGPT origin aliases.
        if self.allow_origin_resource:
            resources.update((self.issuer, self.issuer + C.OAUTH_SLASH))
        if params.resource not in resources:
            raise AuthorizeError(C.OAUTH_CODE_INVALID_REQUEST, C.OAUTH_ERR_TEMPLATE_RESOURCE_SCOPE.format(self.service_name))
        scopes = list(params.scopes or self.scopes)
        if not set(scopes).issubset(self.scopes) or self.read_scope not in scopes:
            raise AuthorizeError(C.OAUTH_CODE_INVALID_SCOPE,
                                 C.OAUTH_ERR_TEMPLATE_SCOPE_REQUIREMENT.format(self.read_scope, self.write_scope))
        if isinstance(client,LocalOAuthClient) and local_issuer(self.issuer):
            # The owner explicitly registered this confidential client locally.
            # The SDK still verifies its secret, redirect URI and PKCE at /token.
            # A client ID alone cannot obtain a bearer token.
            return self._authorization_redirect(client.client_id,params,scopes)
        pending = secrets.token_urlsafe(32)
        self.store.auth_put(C.OAUTH_PENDING_GRANT_KIND, self.issuer, pending,
            dict(client_id=client.client_id, params=params.model_dump(mode=C.OAUTH_JSON_MODE),
                 csrf=secrets.token_urlsafe(32), scopes=scopes), int(time.time()) + L(C.OAUTH_PENDING_LIFETIME_KEY))
        return self.issuer + C.OAUTH_APPROVAL_REQUEST_PREFIX + pending

    async def complete(self, pending_id, password, csrf, approve=True):
        pending = self.store.auth_get(C.OAUTH_PENDING_GRANT_KIND, self.issuer, pending_id)
        if not pending or not hmac.compare_digest(pending[C.OAUTH_CSRF_FIELD], csrf):
            raise ValueError(C.OAUTH_ERR_APPROVAL_INVALID)
        if approve and not self.owner.check(password):
            raise ValueError(C.OAUTH_ERR_PASSWORD)
        pending = self.store.auth_get(C.OAUTH_PENDING_GRANT_KIND, self.issuer, pending_id, consume=True)
        if not pending:
            raise ValueError(C.OAUTH_ERR_APPROVAL_USED)
        params = AuthorizationParams.model_validate(pending[C.OAUTH_PARAMETERS_FIELD])
        if not approve:
            return construct_redirect_uri(str(params.redirect_uri), error=C.OAUTH_CODE_ACCESS_DENIED, state=params.state)
        return self._authorization_redirect(pending[C.OAUTH_CLIENT_ID_FIELD],params,pending[C.OAUTH_SCOPES_FIELD])

    def _authorization_redirect(self,client_id,params,scopes):
        code = secrets.token_urlsafe(40)
        grant = AuthorizationCode(code=code, client_id=client_id, scopes=scopes,
             expires_at=time.time() + L(C.OAUTH_CODE_LIFETIME_KEY), code_challenge=params.code_challenge,
             redirect_uri=params.redirect_uri,
             redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
             resource=self.resource, subject=C.OAUTH_OWNER_SUBJECT)
        self.store.auth_put(C.OAUTH_CODE_GRANT_KIND, self.issuer, code, grant.model_dump(mode=C.OAUTH_JSON_MODE, exclude={C.OAUTH_CODE_GRANT_KIND}), grant.expires_at)
        return construct_redirect_uri(str(params.redirect_uri), code=code, state=params.state)

    async def load_authorization_code(self, client, authorization_code):
        data = self.store.auth_get(C.OAUTH_CODE_GRANT_KIND, self.issuer, authorization_code)
        return AuthorizationCode(code=authorization_code, **data) if data and data[C.OAUTH_CLIENT_ID_FIELD] == client.client_id else None

    def _lifetimes(self):
        return dict(access_seconds=L(C.OAUTH_ACCESS_LIFETIME_KEY),refresh_seconds=L(C.OAUTH_REFRESH_LIFETIME_KEY))

    @staticmethod
    def _token(result,scopes):
        if result is None:raise TokenError(C.OAUTH_CODE_INVALID_GRANT,C.OAUTH_ERR_INVALID_GRANT)
        return OAuthToken(**result,token_type=C.OAUTH_BEARER_TOKEN_TYPE,scope=C.OAUTH_SPACE.join(scopes))

    async def exchange_authorization_code(self,client,authorization_code):
        return self._token(self.store.exchange_code(self.issuer,authorization_code.code,
            client_id=client.client_id,**self._lifetimes()),authorization_code.scopes)

    async def load_refresh_token(self, client, refresh_token):
        data = self.store.auth_get(C.OAUTH_REFRESH_GRANT_KIND, self.issuer, refresh_token)
        return RefreshToken(token=refresh_token, **data) if data and data[C.OAUTH_CLIENT_ID_FIELD] == client.client_id else None

    async def exchange_refresh_token(self,client,refresh_token,scopes):
        return self._token(self.store.rotate_pair(self.issuer,refresh_token.token,
            client_id=client.client_id,scopes=scopes,**self._lifetimes()),scopes)

    async def load_access_token(self, token):
        data = self.store.auth_get(C.OAUTH_ACCESS_GRANT_KIND, self.issuer, token)
        return AccessToken(token=token, **data) if data else None

    async def revoke_token(self, token):
        self._revoke_token_pair(token)
        if self.on_grant_revoked is not None:
            self.on_grant_revoked(self.issuer, token.client_id)

    def _revoke_token_pair(self, token):
        kind = C.OAUTH_REFRESH_GRANT_KIND if isinstance(token, RefreshToken) else C.OAUTH_ACCESS_GRANT_KIND
        self.store.auth_revoke_pair(kind,self.issuer,token.token)


class OAuthSecurity:
    """One owner and OAuth store, service-specific protocol namespace."""
    def __init__(self,root,seconds,*,namespace,lock_directory=None,callback_hosts=None):
        self.root=Path(root);self.namespace=namespace
        self.callback_hosts=oauth_callback_hosts(callback_hosts)
        from Composition.global_constants import runtime_lock_directory
        self.lock_directory=Path(lock_directory) if lock_directory is not None else runtime_lock_directory(self.root)
        self.password=Authentication.password_file(self.root/C.OAUTH_OWNER_FILE,files=Files(follow_links=False))
        self.grants=Authentication.grants(Database(self.root/C.OAUTH_GRANTS_FILE),namespace=namespace)
        self.seconds=seconds  # local browser session lifetime, not MCP authorization
        if os.name!=C.OAUTH_WINDOWS_OS:(self.root/C.OAUTH_GRANTS_FILE).chmod(0o600)

    def shared_local_client(self):
        store=Authentication.grants(Database(self.root/C.OAUTH_GRANTS_FILE),namespace=C.OAUTH_INSTALLATION_NAMESPACE)
        return store.auth_get(C.OAUTH_SHARED_CLIENT_KIND,C.OAUTH_INSTALLATION_ISSUER,C.OAUTH_OWNER_MANAGED_HANDLE)

    def local_client(self):
        """Create/reuse the owner-approved confidential native OAuth client."""
        if not self.password.configured():raise ValueError(C.OAUTH_ERR_OWNER_PASSPHRASE)
        store=Authentication.grants(Database(self.root/C.OAUTH_GRANTS_FILE),namespace=C.OAUTH_INSTALLATION_NAMESPACE)
        from Toolbox.Files.FilesMutate import resource_mutex
        with resource_mutex(self.root,lock_path=self.lock_directory/C.OAUTH_LOCK_FILE,timeout=15):
            client=self.shared_local_client()
            if client is None:
                client=dict(client_id=C.OAUTH_NATIVE_CLIENT_ID_PREFIX+Authentication.secret(12),
                    client_secret=Authentication.secret(),client_name=C.OAUTH_NATIVE_CLIENT_NAME,
                    client_id_issued_at=int(time.time()),client_secret_expires_at=0,
                    token_endpoint_auth_method=C.OAUTH_NATIVE_CLIENT_AUTH_METHOD,redirect_uris=[C.OAUTH_NATIVE_CLIENT_REDIRECT],
                    grant_types=[C.OAUTH_AUTHORIZATION_CODE_GRANT,C.OAUTH_REFRESH_TOKEN_GRANT],response_types=[C.OAUTH_CODE_GRANT_KIND])
                store.auth_put(C.OAUTH_SHARED_CLIENT_KIND,C.OAUTH_INSTALLATION_ISSUER,C.OAUTH_OWNER_MANAGED_HANDLE,client,float(C.OAUTH_INFINITE_EXPIRY))
            return client

    def provider(self,origin):
        # The provider uses the same grant store as browser handoff, but
        # OAuth claims and issuer keys are separate from browser sessions.
        provider=OAuthProvider(self.grants,origin,self.password,service_name=self.namespace,
            scope_prefix=self.namespace.lower(),allow_origin_resource=self.namespace.lower()!=C.OAUTH_MEMORY_NAMESPACE,
            shared_local_client=self.shared_local_client,callback_hosts=self.callback_hosts)
        if self.namespace.lower()==C.OAUTH_LIBRARY_NAMESPACE:provider.scopes=(provider.read_scope,)
        return provider

    def options(self,provider):
        from Toolbox.MCP import MCP
        return dict(auth_server_provider=provider,auth=self.auth_settings(provider),
            transport_security=MCP.transport_security(allowed_hosts=[urlsplit(provider.issuer).netloc],
                allowed_origins=[provider.issuer]),stateless_http=True,json_response=True,
            streamable_http_path=C.OAUTH_MCP_PATH)

    @staticmethod
    def guard_http(app,issuer):
        """Accept only the configured issuer's Host; never infer it from forwarding headers."""
        from starlette.responses import PlainTextResponse
        parsed=urlsplit(issuer)
        expected=parsed.netloc.lower().encode(C.OAUTH_ASCII_ENCODING)
        async def guarded(scope,receive,send):
            if scope[C.OAUTH_ASGI_TYPE_KEY]==C.OAUTH_HTTP_SCHEME:
                actual=[v.lower() for k,v in scope.get(C.OAUTH_ASGI_HEADERS_KEY,[]) if k.lower()==C.OAUTH_ASGI_HOST_HEADER]
                if actual!=[expected]:
                    return await PlainTextResponse(C.OAUTH_ERR_FORBIDDEN_HOST,status_code=403)(scope,receive,send)
                # The configured public origin is HTTPS even when a local tunnel
                # terminates TLS before forwarding HTTP to this socket.
                scope={**scope,C.OAUTH_ASGI_SCHEME_KEY:parsed.scheme}
            return await app(scope,receive,send)
        return guarded

    @staticmethod
    def auth_settings(provider):
        scopes = list(provider.scopes)
        # Local native clients may request only the scopes in the HTTP challenge.
        # Require the full advertised scope set for owner-authorized loopback MCP.
        # Public issuers retain optional write access; Library advertises read only.
        issuer = urlsplit(provider.issuer)
        loopback = issuer.scheme == C.OAUTH_HTTP_SCHEME and issuer.hostname in C.OAUTH_LOOPBACK_HOSTS
        required = scopes
        return AuthSettings(
            issuer_url=provider.issuer,
            resource_server_url=provider.resource,
            validate_token_resource=True,
            required_scopes=required,
            client_registration_options=ClientRegistrationOptions(
                enabled=True, valid_scopes=scopes, default_scopes=scopes),
            revocation_options=RevocationOptions(enabled=True),
        )

    @staticmethod
    def register_approval_route(mcp, provider, *, title=None):
        """Install the shared OAuth approval page and its same-origin/CSRF checks."""
        origin = provider.issuer
        heading = html.escape(title or (C.OAUTH_APPROVAL_HEADING_PREFIX + provider.service_name))

        @mcp.custom_route(C.OAUTH_APPROVAL_PATH, methods=[C.OAUTH_METHOD_GET, C.OAUTH_METHOD_POST])
        async def approve(request):
            headers = dict(C.OAUTH_APPROVAL_HEADERS)
            pending_id = request.query_params.get(C.OAUTH_APPROVAL_REQUEST_FIELD, C.OAUTH_EMPTY_TEXT)
            pending = provider.store.auth_get(C.OAUTH_PENDING_GRANT_KIND, origin, pending_id)
            if not pending:
                return HTMLResponse(C.OAUTH_ERR_APPROVAL_EXPIRED, 400, headers=headers)
            if request.method == C.OAUTH_METHOD_POST:
                if request.headers.get(C.OAUTH_ORIGIN_HEADER) != origin:
                    return HTMLResponse(C.OAUTH_ERR_APPROVAL_ORIGIN, 403, headers=headers)
                form = await request.form()
                try:
                    target = await provider.complete(
                        pending_id, str(form.get(C.OAUTH_PASSWORD_FIELD, C.OAUTH_EMPTY_TEXT)),
                        str(form.get(C.OAUTH_CSRF_FIELD, C.OAUTH_EMPTY_TEXT)), form.get(C.OAUTH_DECISION_FIELD) == C.OAUTH_DECISION_APPROVE)
                except ValueError as error:
                    # Report only known, non-sensitive approval failure reasons.
                    # Never display raw validation errors, tokens or passwords.
                    reasons = C.OAUTH_APPROVAL_FAILURE_REASONS
                    message = reasons.get(str(error), C.OAUTH_ERR_APPROVAL_FAILED)
                    return HTMLResponse(message, 403, headers=headers)
                return RedirectResponse(target, status_code=303, headers=headers)
            client = await provider.get_client(pending[C.OAUTH_CLIENT_ID_FIELD])
            callback = urlsplit(pending[C.OAUTH_PARAMETERS_FIELD][C.OAUTH_REDIRECT_URI_FIELD])
            headers[C.OAUTH_HEADER_CSP] += C.OAUTH_TEMPLATE_CALLBACK_ORIGIN.format(callback.scheme, callback.netloc)
            csrf = html.escape(pending[C.OAUTH_CSRF_FIELD], quote=True)
            name = html.escape((client.client_name if client else None) or C.OAUTH_DEFAULT_CLIENT_NAME)
            scopes = html.escape(C.OAUTH_LIST_SEPARATOR.join(pending[C.OAUTH_SCOPES_FIELD]))
            return HTMLResponse(
                C.OAUTH_TEMPLATE_APPROVAL_FORM.format(heading=heading, name=name, scopes=scopes, csrf=csrf),
                headers=headers,
            )
        return approve
