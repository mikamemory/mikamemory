"""Shared composition of toolbox objects for disposable local applications.
Shared OAuth and local browser composition; no separate token issuer.
Data directory and command execution are trusted owner-local inputs.
"""
from Composition.LocalApplication import constants as C
import argparse, json, time
from pathlib import Path
from urllib.parse import parse_qs
from Toolbox.Files.Files import Files
from Toolbox.Database.Database import Database
from Toolbox.Authentication.Authentication import Authentication
from Toolbox.Configuration.Configuration import Configuration
from Toolbox.Runtime.Runtime import Runtime
from Toolbox.MCP.MCP import MCP
from Toolbox.UI.UI import UI


from Composition.OAuth import OAuthSecurity,mcp_origin

def launch(factory, defaults, *, namespace, extra_actions=None, maintenance_actions=None, resource_key=C.LOCAL_APP_DATABASE_RESOURCE, backup=True):
    """Common CLI; modules supply their constructor, service and page methods."""
    extras=extra_actions or {}
    maintenance=maintenance_actions or {}
    parser=argparse.ArgumentParser(description=C.LOCAL_APP_CLI_DESCRIPTION_PREFIX+namespace+C.LOCAL_APP_CLI_DESCRIPTION_SUFFIX)
    parser.add_argument(C.LOCAL_APP_CLI_DIRECTORY,type=Path,help=C.LOCAL_APP_CLI_DIRECTORY_HELP)
    parser.add_argument(C.LOCAL_APP_CLI_ACTION,choices=[C.LOCAL_APP_ACTION_INIT,C.LOCAL_APP_ACTION_STDIO,C.LOCAL_APP_ACTION_HTTP,C.LOCAL_APP_ACTION_UI,*([C.LOCAL_APP_ACTION_BACKUP] if backup else []),*extras,*maintenance])
    parser.add_argument(C.LOCAL_APP_CLI_SOURCE_OPTION,type=Path);args=parser.parse_args()
    root=args.directory.resolve();files=Files(follow_links=False)
    if args.action==C.LOCAL_APP_ACTION_INIT:
        files.mkdir(root,parents=True,exist_ok=True)
        config=Configuration(defaults);config.save(root/C.LOCAL_APP_SETTINGS_FILE,expected=None)
        factory(root/config.get(resource_key),settings=config,initialize=True,**({C.LOCAL_APP_STATE_ROOT_KEY:root} if resource_key!=C.LOCAL_APP_DATABASE_RESOURCE else {}))
        return
    config=Configuration.load(root/C.LOCAL_APP_SETTINGS_FILE,defaults=defaults)
    app=factory(root/config.get(resource_key),settings=config,**({C.LOCAL_APP_STATE_ROOT_KEY:root} if resource_key!=C.LOCAL_APP_DATABASE_RESOURCE else {}))
    if args.action==C.LOCAL_APP_ACTION_STDIO:app.service().run(transport=C.LOCAL_APP_ACTION_STDIO);return
    if args.action==C.LOCAL_APP_ACTION_BACKUP:
        if args.source is None:raise ValueError(C.LOCAL_APP_ERR_BACKUP_DESTINATION)
        app.db.copy_to(args.source);return
    if args.action in extras:
        if args.source is None:raise ValueError(C.LOCAL_APP_ERR_SOURCE_REQUIRED)
        result=extras[args.action](app,args.source)
        if result is not None:print(json.dumps(result,ensure_ascii=False))
        return
    if args.action in maintenance:
        if args.source is not None:raise ValueError(C.LOCAL_APP_ERR_UNEXPECTED_SOURCE)
        result=maintenance[args.action](app)
        if result is not None:print(json.dumps(result,ensure_ascii=False))
        return
    auth=OAuthSecurity(root,app.limit(C.LOCAL_APP_SESSION_SECONDS_KEY),namespace=namespace,callback_hosts=config.as_dict().get(C.LOCAL_APP_CALLBACK_HOSTS_KEY))
    socket=Runtime.bind_available(host=C.LOCAL_APP_LOCAL_HOST,exclude={app.limit(C.LOCAL_APP_PORT_KEY)}) if args.action==C.LOCAL_APP_ACTION_UI else Runtime.bind_socket(app.limit(C.LOCAL_APP_PORT_KEY),host=C.LOCAL_APP_LOCAL_HOST)
    with socket as listener:
        port=listener.getsockname()[1]
        host=C.LOCAL_APP_TEMPLATE_HOST_PORT.format(C.LOCAL_APP_LOCAL_HOST, port);origin=C.LOCAL_APP_HTTP_SCHEME_PREFIX+host
        if args.action==C.LOCAL_APP_ACTION_UI:
            from ControlCenter.BrowserAccess import BrowserAccess
            browser=BrowserAccess(auth,origin,Authentication.secret(),port)
            page=UI.app(None,allowed_hosts=[host],authorize=lambda scope:bool(scope.get(C.LOCAL_APP_SESSION_SCOPE_KEY)),request_document=lambda scope:app.page(parse_qs(scope.get(C.LOCAL_APP_QUERY_STRING_KEY,C.LOCAL_APP_EMPTY_BYTES).decode())))
            async def server(scope,receive,send):
                if scope[C.LOCAL_APP_ASGI_TYPE_KEY]==C.LOCAL_APP_ASGI_LIFESPAN:return await page(scope,receive,send)
                if [v for k,v in scope.get(C.LOCAL_APP_ASGI_HEADERS_KEY,[]) if k==C.LOCAL_APP_ASGI_HOST_HEADER]!=[host.encode()]:
                    from starlette.responses import PlainTextResponse
                    return await PlainTextResponse(C.LOCAL_APP_ERR_FORBIDDEN_HOST,403)(scope,receive,send)
                return await browser.dispatch(scope,receive,send,page)
            print(C.LOCAL_APP_BROWSER_URL_PREFIX+browser.launch_url(),flush=True)
        else:
            provider=auth.provider(mcp_origin(config))
            service=app.service(**auth.options(provider))
            auth.register_approval_route(service.mcp,provider)
            server=auth.guard_http(service.http_app(),provider.issuer)
        Runtime.serve_asgi(server,host=C.LOCAL_APP_LOCAL_HOST,port=port,sockets=[listener],proxy_headers=False)

class FileDownloads:
    """Shared local expiring download capabilities for a selected file source."""
    def __init__(self,server,options,*,scope,prepare_download,seconds):
        from starlette.concurrency import run_in_threadpool
        from starlette.responses import Response,StreamingResponse
        from urllib.parse import quote,urlsplit
        auth=options.get(C.LOCAL_APP_AUTH_PROVIDER_KEY)
        store=auth.store if auth is not None else None
        issuer=str(options[C.LOCAL_APP_AUTH_OPTIONS_KEY].issuer_url).rstrip(C.LOCAL_APP_SLASH) if store is not None else None
        self.store,self.issuer,self.scope,self.seconds=store,issuer,scope,seconds
        if store is not None:
            @server.mcp.custom_route(C.LOCAL_APP_TEMPLATE_DOWNLOAD_ROUTE.format(C.LOCAL_APP_DOWNLOAD_ROUTE),methods=[C.LOCAL_APP_METHOD_GET,C.LOCAL_APP_METHOD_HEAD])
            async def download(request):
                from urllib.parse import urlsplit
                if request.headers.getlist(C.LOCAL_APP_HTTP_HOST_HEADER)!=[urlsplit(issuer).netloc]:return Response(status_code=403)
                grant=store.auth_get(C.LOCAL_APP_DOWNLOAD_GRANT_KIND,issuer,request.path_params[C.LOCAL_APP_TOKEN_PARAM])
                if not grant:return Response(status_code=404,headers={C.LOCAL_APP_HEADER_CACHE_CONTROL:C.LOCAL_APP_CACHE_NO_STORE})
                try:
                    if grant[C.LOCAL_APP_GRANT_SCOPE_KEY]!=scope:raise ValueError(C.LOCAL_APP_ERR_SOURCE_CHANGED)
                    staged,name,mime=await run_in_threadpool(prepare_download,grant[C.LOCAL_APP_GRANT_PATH_KEY],grant[C.LOCAL_APP_GRANT_SHA256_KEY],grant[C.LOCAL_APP_GRANT_BYTES_KEY])
                except (ValueError,OSError):return Response(status_code=409,headers={C.LOCAL_APP_HEADER_CACHE_CONTROL:C.LOCAL_APP_CACHE_NO_STORE})
                headers={C.LOCAL_APP_HEADER_DISPOSITION:C.LOCAL_APP_ATTACHMENT_PREFIX+quote(name,safe=C.LOCAL_APP_EMPTY_TEXT),C.LOCAL_APP_HEADER_LENGTH:str(grant[C.LOCAL_APP_GRANT_BYTES_KEY]),
                    C.LOCAL_APP_HEADER_CACHE_CONTROL:C.LOCAL_APP_CACHE_PRIVATE_NO_STORE,C.LOCAL_APP_HEADER_REFERRER_POLICY:C.LOCAL_APP_REFERRER_POLICY,C.LOCAL_APP_HEADER_CONTENT_TYPE_OPTIONS:C.LOCAL_APP_CONTENT_TYPE_OPTIONS,C.LOCAL_APP_HEADER_CONTENT_SECURITY_POLICY:C.LOCAL_APP_DOWNLOAD_CSP,C.LOCAL_APP_HEADER_SHA256:grant[C.LOCAL_APP_GRANT_SHA256_KEY]}
                if request.method==C.LOCAL_APP_METHOD_HEAD:staged.close();return Response(C.LOCAL_APP_EMPTY_BYTES,media_type=mime,headers=headers)
                def chunks():
                    try:
                        while chunk:=staged.read(1024*1024):yield chunk
                    finally:staged.close()
                return StreamingResponse(chunks(),media_type=mime,headers=headers)
    
    def issue(self,result,relative):
        if self.store is not None:
            token=Authentication.secret()
            self.store.auth_put(C.LOCAL_APP_DOWNLOAD_GRANT_KIND,self.issuer,token,dict(path=relative,sha256=result[C.LOCAL_APP_GRANT_SHA256_KEY],
                  bytes=result[C.LOCAL_APP_GRANT_BYTES_KEY],scope=self.scope),time.time()+self.seconds)
            result.update(download_url=self.issuer+C.LOCAL_APP_DOWNLOAD_ROUTE+C.LOCAL_APP_SLASH+token,download_expires_in_seconds=self.seconds)
        return result
