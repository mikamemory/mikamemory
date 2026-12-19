"""Local browser authorization: the original one-time fragment/cookie handoff.

The locally launched desktop issues short-lived launch grants in the existing namespaced
grant store. Only the matching service instance can redeem them. No MCP access
token or owner password is passed to the browser. UI remains a generic renderer.
"""
from pathlib import Path
from http.cookies import SimpleCookie
import json, re, time
from starlette.responses import HTMLResponse, PlainTextResponse, Response
from Toolbox.Authentication import Authentication
from ControlCenter.constants import (
    CONTROL_BROWSER_OPEN_ROUTE, CONTROL_BROWSER_SESSION_ROUTE,
    CONTROL_BROWSER_SCRIPT_ROUTE, CONTROL_BROWSER_SCRIPT_FILE,
    CONTROL_BROWSER_TICKET_SECONDS, CONTROL_BROWSER_REQUEST_BYTES,
    CONTROL_BROWSER_COOKIE_PREFIX, CONTROL_BROWSER_BOOTSTRAP_KIND,
    CONTROL_BROWSER_SESSION_KIND,
)

class BrowserAccess:
    def __init__(self,access,origin,instance,port,*,session_issuer=None,session_expiry=None):
        self.access=access
        self.origin=origin
        self.instance=instance
        self.session_issuer=session_issuer if session_issuer is not None else instance
        self.session_expiry=session_expiry
        self.cookie=CONTROL_BROWSER_COOKIE_PREFIX+str(port)

    def launch_url(self):
        """Trusted owner-local caller only; the OS user launched the desktop."""
        self.access.grants.purge_expired()
        token=Authentication.secret()
        self.access.grants.auth_put(CONTROL_BROWSER_BOOTSTRAP_KIND,self.instance,token,{},time.time()+CONTROL_BROWSER_TICKET_SECONDS)
        return self.origin+CONTROL_BROWSER_OPEN_ROUTE+"#"+token

    def session(self,scope):
        try:
            values=[v for k,v in scope.get("headers",[]) if k==b"cookie"]
            cookies=SimpleCookie(b"; ".join(values).decode("ascii"))
            value=cookies.get(self.cookie)
            return self.access.grants.auth_get(CONTROL_BROWSER_SESSION_KIND,self.session_issuer,value.value) if value else None
        except (ValueError,TypeError,UnicodeError):
            return None

    def authorized(self,scope):
        return self.session(scope) is not None

    async def dispatch(self,scope,receive,send,ui_app):
        path=scope["path"];method=scope["method"]
        headers=scope.get("headers",[])
        def values(name):return [v for k,v in headers if k==name]
        safe_headers={"Cache-Control":"no-store","Referrer-Policy":"same-origin",
            "X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY",
            "Content-Security-Policy":"default-src 'none'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"}
        def reply(message,status):
            return PlainTextResponse(message,status_code=status,headers=safe_headers)
        if any(v not in (b"none",b"same-origin") for v in values(b"sec-fetch-site")):
            response=reply("Cross-site request denied",403)
        elif path==CONTROL_BROWSER_OPEN_ROUTE and method=="GET":
            # Never redirect an already authenticated browser before the fragment
            # has been removed; a new handoff may belong to a new service instance.
            response=HTMLResponse(
                '<!doctype html><meta charset="utf-8"><title>MikaMemory</title>'
                '<body data-session="'+CONTROL_BROWSER_SESSION_ROUTE+'"><p>Opening MikaMemory...</p>'
                '<script src="'+CONTROL_BROWSER_SCRIPT_ROUTE+'" defer></script></body>',
                headers=safe_headers)
        elif path==CONTROL_BROWSER_SCRIPT_ROUTE and method=="GET":
            response=Response(Path(__file__).with_name(CONTROL_BROWSER_SCRIPT_FILE).read_bytes(),
                media_type="application/javascript",headers=safe_headers)
        elif path==CONTROL_BROWSER_SESSION_ROUTE and method=="POST":
            if values(b"origin")!=[self.origin.encode("ascii")]:
                response=reply("Invalid origin",403)
            elif values(b"content-type")!=[b"application/json"]:
                response=reply("Expected JSON",415)
            else:
                data=bytearray()
                while True:
                    message=await receive()
                    if message["type"]=="http.disconnect":return
                    data.extend(message.get("body",b""))
                    if len(data)>CONTROL_BROWSER_REQUEST_BYTES:
                        return await reply("Request too large",413)(scope,receive,send)
                    if not message.get("more_body"):break
                try:
                    payload=json.loads(data)
                    token=payload.get("token") if isinstance(payload,dict) else None
                except (ValueError,UnicodeError):token=None
                grant=None
                if isinstance(token,str) and re.fullmatch(r"[A-Za-z0-9_-]+",token):
                    grant=self.access.grants.auth_get(CONTROL_BROWSER_BOOTSTRAP_KIND,self.instance,token,consume=True)
                if grant is None:
                    response=reply("Invalid or expired browser launch",403)
                else:
                    response=reply("OK",200)
                    # An authorized browser already has an installation credential.
                    # Preserve it (and its CSRF value) for other open windows.
                    if self.session(scope) is None:
                        session=Authentication.secret()
                        expires=self.session_expiry if self.session_expiry is not None else time.time()+self.access.seconds
                        self.access.grants.auth_put(CONTROL_BROWSER_SESSION_KIND,self.session_issuer,session,{"csrf":Authentication.secret()},expires)
                        response.set_cookie(self.cookie,session,httponly=True,samesite="strict",path="/")
        else:
            session=self.session(scope)
            if session is None:
                response=reply("Open this browser from the local Control Center.",401)
            elif method not in ("GET","HEAD","POST"):
                response=reply("Method not allowed",405)
            elif method=="POST" and values(b"origin")!=[self.origin.encode("ascii")]:
                response=reply("Invalid origin",403)
            else:
                return await ui_app({**scope,"mm_session":session},receive,send)
        return await response(scope,receive,send)
