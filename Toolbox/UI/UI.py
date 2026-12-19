"""Independent UI toolbox: inert JSON, escaped templates, explicit local hosting.

The UI renders supplied data; it does not select private records, authorize
mutations, infer database schemas beyond supplied JSON, or implement an
application's session/CSRF policy. Trusted callers supply action handlers.
"""
from __future__ import annotations

from Toolbox.UI import constants as C

import base64
import hashlib
import json
from html import escape
from pathlib import Path
from string import Template
from collections.abc import Mapping

from Toolbox.Files.Files import Files
from Toolbox.Runtime.Runtime import Runtime


from Toolbox.UI.constants import UI_JAVASCRIPT_ASSET, UI_STYLESHEET_ASSET, UI_STATIC_DIRECTORY, UI_THEME_ASSET


class HTML(str):
    """Trusted application-generated HTML, never raw user data."""


class UI:
    def __init__(self, *, assets=None, files=None):
        self.files=files if files is not None else Files(readonly=True)
        self.assets=Path(assets) if assets is not None else Path(__file__).resolve().parent

    @staticmethod
    def json(value):
        return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(C.UI_COMMA,C.UI_COLON))

    @staticmethod
    def template(source,data=None,**values):
        if not isinstance(data,(Mapping,type(None))):raise TypeError(C.UI_ERR_TEMPLATE_DATA_TYPE)
        data={**(data or {}),**values}
        escaped={k:str(v) if isinstance(v,HTML) else escape(C.UI_EMPTY_TEXT if v is None else str(v),quote=True)
                 for k,v in data.items()}
        return HTML(Template(source).substitute(escaped))

    def render_from(self,directory,template,data=None,**values):
        if Path(template).name!=template or not template.endswith(C.UI_HTML_SUFFIX):
            raise ValueError(C.UI_ERR_INVALID_HTML_TEMPLATE_NAME)
        source=self.files.read_text(Path(directory)/template,normalize_newlines=True)
        return self.template(source,data,**values)

    @staticmethod
    def join(fragments):
        items=list(fragments)
        if not all(isinstance(item,HTML) for item in items):raise TypeError(C.UI_ERR_UNTRUSTED_FRAGMENT)
        return HTML(C.UI_EMPTY_TEXT.join(items))

    @staticmethod
    def json_view(value,title=C.UI_STORED_FIELDS_TITLE):
        return UI.template(C.UI_JSON_VIEW_TEMPLATE,
                           {C.UI_FIELD_TITLE:title,C.UI_FIELD_DATA:UI.json(value)})

    def asset(self,name):
        if name not in (UI_JAVASCRIPT_ASSET,UI_STYLESHEET_ASSET):raise ValueError(C.UI_ERR_UNKNOWN_UI_ASSET)
        return self.files.read_bytes(self.assets/name)

    @staticmethod
    def _hash(text):
        return C.UI_CSP_HASH_PREFIX+base64.b64encode(hashlib.sha256(text.encode(C.UI_UTF8_ENCODING)).digest()).decode(C.UI_ASCII_ENCODING)+C.UI_SINGLE_QUOTE

    def document(self,title,sections,*,description=None,script=None,navigation=None,language=C.UI_DEFAULT_LANGUAGE):
        """Self-contained HTML with offline assets; section data is inert JSON.

        script, if supplied, is trusted application code, not document data.
        It may install client-side callbacks before the automatic mount.
        """
        model=self.json({C.UI_FIELD_SECTIONS:sections,C.UI_FIELD_NAVIGATION:navigation})
        js=self.asset(UI_JAVASCRIPT_ASSET).decode(C.UI_UTF8_ENCODING)
        css=self.files.read_text(self.assets/UI_STATIC_DIRECTORY/UI_THEME_ASSET)+C.UI_LINE_FEED+self.asset(UI_STYLESHEET_ASSET).decode(C.UI_UTF8_ENCODING)
        scripts=[js]+([script] if script is not None else [])
        # HTML parser normalizes CRLF before CSP hashes inline source.
        scripts=[s.replace(C.UI_CRLF,C.UI_LINE_FEED).replace(C.UI_CARRIAGE_RETURN,C.UI_LINE_FEED) for s in scripts]
        css=css.replace(C.UI_CRLF,C.UI_LINE_FEED).replace(C.UI_CARRIAGE_RETURN,C.UI_LINE_FEED)
        if any(C.UI_SCRIPT_CLOSE_PREFIX in s.lower() for s in scripts) or C.UI_STYLE_CLOSE_PREFIX in css.lower():
            raise ValueError(C.UI_ERR_ASSET_CLOSING_ELEMENT)
        policy=C.UI_SEMICOLON_SPACE.join((C.UI_CSP_DEFAULT_SOURCE,C.UI_CSP_SCRIPT_SOURCE_PREFIX+C.UI_SPACE.join(map(self._hash,scripts)),
            C.UI_CSP_STYLE_SOURCE_PREFIX+self._hash(css),C.UI_CSP_CONNECT_SOURCE,C.UI_CSP_FORM_ACTION,
            C.UI_CSP_BASE_URI,C.UI_CSP_OBJECT_SOURCE))
        text=escape(str(title),quote=True)
        desc=C.UI_EMPTY_TEXT if description is None else C.UI_DOCUMENT_DESCRIPTION_TEMPLATE.format(content=escape(str(description)))
        return C.UI_DOCUMENT_TEMPLATE.format(
            language=escape(language, quote=True), policy=escape(policy, quote=True),
            title=text, css=css, description=desc, model=escape(model, quote=True),
            scripts=C.UI_EMPTY_TEXT.join(C.UI_SCRIPT_OPEN_TAG+s+C.UI_SCRIPT_CLOSE_TAG for s in scripts))

    @staticmethod
    def write(path,document,*,replace=False,files=None):
        target=files if files is not None else Files()
        return target.write_text(path,document,replace=replace,parents=True)

    @staticmethod
    def app(document,*,allowed_hosts,authorize=None,public=False,request_document=None,challenge=None):
        """Read-only ASGI page. Explicit host list; private data requires a
        caller-supplied authorization callback. No login, cookies or POST API.
        document may be a function evaluated after authorization on each GET.
        """
        hosts=frozenset(h.lower().encode(C.UI_ASCII_ENCODING) for h in allowed_hosts)
        if not hosts:raise ValueError(C.UI_ERR_HOSTS_REQUIRED)
        if authorize is None and not public:raise ValueError(C.UI_ERR_AUTHORIZATION_POLICY_REQUIRED)
        async def application(scope,receive,send):
            if scope[C.UI_ASGI_TYPE]==C.UI_ASGI_LIFESPAN:
                while True:
                    message=await receive()
                    if message[C.UI_ASGI_TYPE]==C.UI_ASGI_STARTUP:await send({C.UI_ASGI_TYPE:C.UI_ASGI_STARTUP_COMPLETE})
                    elif message[C.UI_ASGI_TYPE]==C.UI_ASGI_SHUTDOWN:
                        await send({C.UI_ASGI_TYPE:C.UI_ASGI_SHUTDOWN_COMPLETE});return
            if scope[C.UI_ASGI_TYPE]!=C.UI_ASGI_HTTP:return
            headers=scope.get(C.UI_ASGI_HEADERS,[])
            actual=[v.lower() for k,v in headers if k.lower()==C.UI_HEADER_HOST]
            site=[v.lower() for k,v in headers if k.lower()==C.UI_HEADER_FETCH_SITE]
            status=200;content_type=C.UI_HTML_CONTENT_TYPE
            if len(actual)!=1 or actual[0] not in hosts or any(s not in (C.UI_FETCH_SITE_NONE,C.UI_FETCH_SITE_SAME_ORIGIN) for s in site):
                status=403;body=C.UI_ERR_FORBIDDEN_HOST_OR_CROSS_SITE
            elif scope.get(C.UI_ASGI_METHOD) not in (C.UI_HTTP_GET,C.UI_HTTP_HEAD):
                status=405;body=C.UI_ERR_READ_ONLY
            elif scope.get(C.UI_ASGI_PATH)!=C.UI_BROWSER_HOME_ROUTE:
                status=404;body=C.UI_ERR_UNKNOWN_PAGE
            elif authorize is not None and not authorize(scope):
                status=401;body=C.UI_ERR_AUTHORIZATION_REQUIRED
            else:
                value=request_document(scope) if request_document is not None else (document() if callable(document) else document)
                if not isinstance(value,str):raise TypeError(C.UI_ERR_EXPECTED_HTML_DOCUMENT)
                body=value.encode(C.UI_UTF8_ENCODING)
            if status!=200:content_type=C.UI_TEXT_CONTENT_TYPE
            response=[(C.UI_HEADER_CONTENT_TYPE,content_type),(C.UI_HEADER_CONTENT_LENGTH,str(len(body)).encode()),
                      (C.UI_HEADER_CACHE_CONTROL,C.UI_CACHE_NO_STORE),(C.UI_HEADER_CONTENT_TYPE_OPTIONS,C.UI_CONTENT_TYPE_NOSNIFF),
                      (C.UI_HEADER_FRAME_OPTIONS,C.UI_FRAME_DENY),(C.UI_HEADER_REFERRER_POLICY,C.UI_REFERRER_NONE),
                      (C.UI_HEADER_CSP,C.UI_CSP_NO_FRAME_ANCESTORS)]
            if status==401 and challenge is not None:response.append((C.UI_HEADER_AUTHENTICATE,challenge.encode(C.UI_ASCII_ENCODING)))
            if status==405:response.append((C.UI_HEADER_ALLOW,C.UI_HTTP_ALLOWED_METHODS))
            await send({C.UI_ASGI_TYPE:C.UI_ASGI_RESPONSE_START,C.UI_ASGI_STATUS:status,C.UI_ASGI_HEADERS:response})
            await send({C.UI_ASGI_TYPE:C.UI_ASGI_RESPONSE_BODY,C.UI_ASGI_BODY:C.UI_EMPTY_BYTES if scope.get(C.UI_ASGI_METHOD)==C.UI_HTTP_HEAD else body})
        return application

    @staticmethod
    def serve(app,*,host=C.UI_SERVER_HOST,port=C.UI_SERVER_PORT,**options):
        return Runtime.serve_asgi(app,host=host,port=port,**options)
