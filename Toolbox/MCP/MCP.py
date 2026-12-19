"""Application-independent MCP toolbox using the installed MCP SDK.

The object owns protocol operations, not the identity, authorization policy,
application tools, persistence policy, deployment paths or user interface.
"""
from __future__ import annotations

import ast
import json
import hashlib
import ipaddress
from contextlib import asynccontextmanager
from datetime import timedelta
import httpx
from datetime import datetime, timezone
from Toolbox.Files.Files import Files
from Toolbox.Runtime.Runtime import Runtime
from urllib.parse import urlsplit

from Toolbox.Database.Database import Database
from mcp import ClientSession, StdioServerParameters
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import (create_mcp_http_client,
    MCP_DEFAULT_TIMEOUT, MCP_DEFAULT_SSE_READ_TIMEOUT)
from mcp.client.stdio import stdio_client
from mcp.client.sse import sse_client

from Toolbox.MCP import constants as C
from Toolbox.MCP.constants import MCP_DEFAULT_CONTRACT_TABLE, MCP_SSE, MCP_STDIO, MCP_STREAMABLE_HTTP

from Toolbox.Runtime.constants import RUNTIME_LOCAL_HOSTNAME

_UNSET = object()

def _combine(shared, module):
    if not shared:
        return module
    return C.MCP_PARAGRAPH_SEPARATOR.join(x for x in (shared,module) if x)

class MCP:
    """One public entry point for MCP server, client, contracts and optional history."""

    def __init__(self, name=None):
        self.name = name
        self.mcp = None

    def build_server(self, *, strict_arguments=False, descriptions=None,
                     require_descriptions=False, **options):
        """Pass SDK server options through, including authentication and transport.
        No application tools are installed automatically. Strict argument and
        description policies are opt-in. The SDK supplies its own defaults.
        """
        if self.mcp is not None:
            raise RuntimeError(C.MCP_ERR_SERVER_EXISTS)
        name = options.pop(C.MCP_FIELD_NAME, self.name)
        server = FastMCP(name, **options)
        if strict_arguments or descriptions is not None or require_descriptions:
            self.install_contract_policy(server, strict_arguments=strict_arguments,
                descriptions=descriptions, require_descriptions=require_descriptions)
        self.mcp = server
        return server

    def _server(self):
        if self.mcp is None:
            raise RuntimeError(C.MCP_ERR_SERVER_REQUIRED)
        return self.mcp

    def tool(self, *args, **kwargs):
        return self._server().tool(*args, **kwargs)

    def resource(self, *args, **kwargs):
        return self._server().resource(*args, **kwargs)

    def prompt(self, *args, **kwargs):
        return self._server().prompt(*args, **kwargs)

    def http_app(self, *, transport=MCP_STREAMABLE_HTTP):
        server = self._server()
        if transport==MCP_STREAMABLE_HTTP:
            return server.streamable_http_app()
        if transport==MCP_SSE:
            return server.sse_app()
        raise ValueError(C.MCP_ERR_HTTP_TRANSPORT)

    def run(self, *args, **kwargs):
        return self._server().run(*args, **kwargs)

    # Retain the public entry point; execution belongs to Runtime.
    serve_asgi = staticmethod(Runtime.serve_asgi)

    @staticmethod
    def transport_security(*, allowed_hosts, allowed_origins=(), enabled=True):
        return TransportSecuritySettings(enable_dns_rebinding_protection=enabled,
                    allowed_hosts=list(allowed_hosts),allowed_origins=list(allowed_origins))

    @staticmethod
    def validate_endpoint(endpoint, *, allow_insecure_http=False):
        """Require a valid HTTP(S) endpoint, not a particular path or vendor.
        Plain HTTP beyond loopback requires an explicit caller choice.
        """
        if not isinstance(endpoint,str) or any(c.isspace() for c in endpoint):
            raise ValueError(C.MCP_ERR_ENDPOINT_REQUIRED)
        try:
            p=urlsplit(endpoint)
            _=p.port
            if (not p.hostname or p.username is not None or p.password is not None
                or p.fragment or p.scheme not in (C.MCP_HTTP_SCHEME,C.MCP_HTTPS_SCHEME)):
                raise ValueError()
            try:loopback=ipaddress.ip_address(p.hostname).is_loopback
            except ValueError:loopback=p.hostname==RUNTIME_LOCAL_HOSTNAME
            if p.scheme==C.MCP_HTTP_SCHEME and not loopback and not allow_insecure_http:
                raise ValueError(C.MCP_ERR_INSECURE_ENDPOINT)
        except ValueError as exc:
            raise ValueError(C.MCP_ERR_ENDPOINT_INVALID+str(exc)) from exc
        return endpoint

    @staticmethod
    @asynccontextmanager
    async def connect(endpoint, token=None, *, transport=MCP_STREAMABLE_HTTP,
                      allow_insecure_http=False, transport_options=None, session_options=None):
        """Yield an initialized SDK ClientSession. Supports HTTP, SSE and stdio.

        No fixed endpoint path, client name, token requirement or response-size
        limit. Configure headers, authentication, timeouts and client factories
        using transport_options; SDK callbacks and identity via session_options.
        The SDK manages session negotiation, streaming and cleanup.
        """
        opts=dict(transport_options or {})
        if transport==MCP_STDIO:
            if token is not None:
                raise ValueError(C.MCP_ERR_STDIO_CREDENTIALS)
            if not isinstance(endpoint,StdioServerParameters):
                raise TypeError(C.MCP_ERR_STDIO_PARAMETERS)
            connection=stdio_client(endpoint,**opts)
        elif transport in (MCP_STREAMABLE_HTTP,MCP_SSE):
            MCP.validate_endpoint(endpoint,allow_insecure_http=allow_insecure_http)
            headers=dict(opts.pop(C.MCP_OPTION_HEADERS,{}) or {})
            if token is not None:
                if not isinstance(token,str) or not token.strip() or C.MCP_CARRIAGE_RETURN in token or C.MCP_LINE_FEED in token:
                    raise ValueError(C.MCP_ERR_TOKEN)
                if any(k.lower()==C.MCP_HEADER_AUTHORIZATION_LOWER for k in headers) or opts.get(C.MCP_OPTION_AUTH) is not None:
                    raise ValueError(C.MCP_ERR_AUTH_MECHANISM)
                headers[C.MCP_HEADER_AUTHORIZATION]=C.MCP_BEARER_PREFIX+token
            factory=MCP._streamable_connection if transport==MCP_STREAMABLE_HTTP else sse_client
            connection=factory(endpoint,headers=headers or None,**opts)
        else:
            raise ValueError(C.MCP_ERR_TRANSPORT)
        async with connection as streams:
            async with ClientSession(streams[0],streams[1],**dict(session_options or {})) as session:
                await session.initialize()
                yield session

    @staticmethod
    @asynccontextmanager
    async def _streamable_connection(endpoint, *, headers=None,
                                     timeout=MCP_DEFAULT_TIMEOUT,
                                     sse_read_timeout=MCP_DEFAULT_SSE_READ_TIMEOUT,
                                     terminate_on_close=True,
                                     httpx_client_factory=create_mcp_http_client, auth=None):
        """Own the HTTP client's lifetime and preserve the existing transport options."""
        connect_seconds = timeout.total_seconds() if isinstance(timeout, timedelta) else timeout
        read_seconds = sse_read_timeout.total_seconds() if isinstance(sse_read_timeout, timedelta) else sse_read_timeout
        async with httpx_client_factory(headers=headers,
                timeout=httpx.Timeout(connect_seconds, read=read_seconds), auth=auth) as client:
            async with streamable_http_client(endpoint, http_client=client,
                    terminate_on_close=terminate_on_close) as streams:
                yield streams

    @staticmethod
    async def list_tools(session):
        """Collect all advertised pages. Reject a repeated cursor, not a fixed count."""
        found={};cursor=None;seen=set()
        while True:
            result=await session.list_tools(cursor=cursor)
            for tool in result.tools:
                found[tool.name]=tool.model_dump(mode=C.MCP_JSON_MODE,by_alias=True,exclude_none=True)
            cursor=result.nextCursor
            if not cursor:return found
            if cursor in seen:raise ValueError(C.MCP_ERR_REPEATED_CURSOR)
            seen.add(cursor)

    async def contracts(self):
        return await self.advertised_contracts(self._server())

    @staticmethod
    async def advertised_contracts(mcp, *, exclude=()):
        """Return the SDK advertisement, including metadata by default."""
        return {tool.name:{C.MCP_FIELD_BASIS:C.MCP_BASIS_CURRENT_ADVERTISEMENT,
                **tool.model_dump(mode=C.MCP_JSON_MODE,by_alias=True,exclude_none=True,
                                  exclude={C.MCP_FIELD_NAME,*exclude})}
                for tool in await mcp.list_tools()}

    @staticmethod
    def install_contract_policy(mcp, *, strict_arguments=False, descriptions=None,
                                require_descriptions=False, corrections=None):
        """Optional stricter dispatch/metadata policy for applications.

        SDK's nested validation stays authoritative. Correction hints never
        execute an amended call. This hook targets SDK v1 tool-manager behavior.
        """
        manager=mcp._tool_manager
        if getattr(manager,C.MCP_SDK_POLICY_MARKER,False):
            raise RuntimeError(C.MCP_ERR_POLICY_INSTALLED)
        original_call=manager.call_tool
        original_add=manager.add_tool
        descriptions=dict(descriptions or {})
        corrections={} if corrections is None else corrections
        def validate_name(name):
            if require_descriptions and name not in descriptions:
                raise ValueError(C.MCP_ERR_MISSING_DESCRIPTION+name)
        def configure(tool):
            if strict_arguments:
                tool.parameters[C.MCP_FIELD_ADDITIONAL_PROPERTIES]=False
            if tool.name in descriptions:
                tool.description=descriptions[tool.name]
            return tool
        for tool in manager.list_tools():
            validate_name(tool.name)
        for tool in manager.list_tools():
            configure(tool)
        def checked_add(*args,**kwargs):
            fn=args[0] if args else kwargs.get(C.MCP_SDK_FUNCTION_ARGUMENT)
            name=kwargs.get(C.MCP_FIELD_NAME) or (args[1] if len(args)>1 else None) or fn.__name__
            validate_name(name)
            return configure(original_add(*args,**kwargs))
        manager.add_tool=checked_add
        if strict_arguments:
            async def checked_call(name,arguments,**kwargs):
                tool=manager.get_tool(name)
                if tool is not None:
                    allowed=set(tool.parameters.get(C.MCP_FIELD_PROPERTIES,{}))
                    unknown=set(arguments)-allowed
                    if unknown:
                        replacements=corrections.get(name,{})
                        if unknown<=replacements.keys() and not (set(replacements[k] for k in unknown)&set(arguments)):
                            suggested={replacements.get(k,k):v for k,v in arguments.items()}
                            raise ValueError(C.MCP_ERR_UNKNOWN_PARAMETERS+C.MCP_COMMA_SPACE.join(sorted(unknown))+
                                C.MCP_MSG_SUGGESTED_ARGUMENTS+json.dumps(suggested,ensure_ascii=False,separators=(C.MCP_JSON_ITEM_SEPARATOR,C.MCP_JSON_KEY_SEPARATOR))+
                                C.MCP_MSG_RETRY_PARAMETERS)
                        raise ValueError(C.MCP_ERR_UNKNOWN_PARAMETERS+C.MCP_COMMA_SPACE.join(sorted(unknown))+
                            C.MCP_MSG_VALID_PARAMETERS+(C.MCP_COMMA_SPACE.join(sorted(allowed)) or C.MCP_MSG_NO_PARAMETERS)+
                            C.MCP_MSG_NO_OPERATION)
                return await original_call(name,arguments,**kwargs)
            manager.call_tool=checked_call
        setattr(manager,C.MCP_SDK_POLICY_MARKER,True)
        return corrections

    @staticmethod
    def _tool_decorator(node):
        for decorator in node.decorator_list:
            target=decorator.func if isinstance(decorator,ast.Call) else decorator
            if isinstance(target,ast.Attribute) and target.attr==C.MCP_SDK_TOOL_DECORATOR:
                return decorator
        return None

    @staticmethod
    def _annotation(node):
        return ast.unparse(node) if node is not None else C.MCP_ANNOTATION_UNSPECIFIED

    @staticmethod
    def _read_only(decorator,bindings):
        if isinstance(decorator,ast.Call):
            for keyword in decorator.keywords:
                if keyword.arg!=C.MCP_SDK_ANNOTATIONS_ARGUMENT:continue
                annotation=keyword.value
                if isinstance(annotation,ast.Name):annotation=bindings.get(annotation.id)
                if isinstance(annotation,ast.Call):
                    for flag in annotation.keywords:
                        if flag.arg==C.MCP_SDK_READ_ONLY_HINT and isinstance(flag.value,ast.Constant):
                            return flag.value.value is True
        return None

    @staticmethod
    def tools_from_source(path):
        files=Files(readonly=True)
        path=files.select(path)
        tree=ast.parse(files.read_bytes(path),filename=path.name)
        # Resolve annotation constants in the tool's enclosing registration
        # function as well as at module level.
        parents={child:parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
        def bindings_for(node):
            scopes=[]
            parent=parents.get(node)
            while parent is not None:
                if isinstance(parent,(ast.Module,ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                    scopes.append(parent)
                parent=parents.get(parent)
            bindings={}
            for scope in reversed(scopes):
                for statement in scope.body:
                    if isinstance(statement,ast.Assign):
                        for target in statement.targets:
                            if isinstance(target,ast.Name):bindings[target.id]=statement.value
                    elif isinstance(statement,ast.AnnAssign) and isinstance(statement.target,ast.Name):
                        bindings[statement.target.id]=statement.value
            return bindings
        result=[]
        for node in ast.walk(tree):
            if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
            decorator=MCP._tool_decorator(node)
            if decorator is None:continue
            arguments=node.args
            positional=arguments.posonlyargs+arguments.args
            defaults=[None]*(len(positional)-len(arguments.defaults))+list(arguments.defaults)
            params=[]
            for arg,default in zip(positional+arguments.kwonlyargs,defaults+arguments.kw_defaults):
                params.append(dict(name=arg.arg,type=MCP._annotation(arg.annotation),
                                   default=ast.unparse(default) if default is not None else None,
                                   required=default is None))
            name=node.name
            description=ast.get_docstring(node) or C.MCP_EMPTY_TEXT
            if isinstance(decorator, ast.Call):
                if decorator.args and isinstance(decorator.args[0],ast.Constant) and isinstance(decorator.args[0].value,str):
                    name=decorator.args[0].value
                for kw in decorator.keywords:
                    if kw.arg in (C.MCP_FIELD_NAME,C.MCP_FIELD_DESCRIPTION) and isinstance(kw.value,ast.Constant) and isinstance(kw.value.value,str):
                        if kw.arg==C.MCP_FIELD_NAME:name=kw.value.value
                        else:description=kw.value.value
            result.append(dict(name=name,description=description,
                               parameters=params,returns=MCP._annotation(node.returns),
                               read_only=MCP._read_only(decorator,bindings_for(node)),source=path.name))
        return sorted(result,key=lambda item:item[C.MCP_FIELD_NAME])

    @staticmethod
    def source_contracts(sources, *, exclude=(), descriptions=None, require_descriptions=False):
        descriptions=dict(descriptions or {})
        records={}
        for path in sources:
            for tool in MCP.tools_from_source(path):
                name=tool[C.MCP_FIELD_NAME]
                if name in exclude:continue
                if name in records:raise ValueError(C.MCP_ERR_DUPLICATE_TOOL+name)
                if require_descriptions and name not in descriptions:
                    raise ValueError(C.MCP_ERR_MISSING_DESCRIPTION+name)
                if name in descriptions:tool[C.MCP_FIELD_DESCRIPTION]=descriptions[name]
                records[name]=tool
        return dict(sorted(records.items()))

    @staticmethod
    def example_value(param):
        """Produce a simple illustrative value by schema/type, not parameter name.
        Complex schemas need caller-supplied examples; no claim of validity.
        """
        if C.MCP_FIELD_EXAMPLE in param:return param[C.MCP_FIELD_EXAMPLE]
        if param.get(C.MCP_FIELD_EXAMPLES):return param[C.MCP_FIELD_EXAMPLES][0]
        if C.MCP_FIELD_CONST in param:return param[C.MCP_FIELD_CONST]
        if param.get(C.MCP_FIELD_ENUM):return param[C.MCP_FIELD_ENUM][0]
        annotation=param.get(C.MCP_FIELD_TYPE,C.MCP_EMPTY_TEXT)
        try:
            node=ast.parse(annotation,mode=C.MCP_AST_EXPRESSION_MODE).body
            if isinstance(node,ast.Subscript) and ast.unparse(node.value).endswith(C.MCP_ANNOTATED_TYPE):
                node=node.slice.elts[0]
            if isinstance(node,ast.Subscript) and ast.unparse(node.value).endswith(C.MCP_LITERAL_TYPE):
                vals=node.slice.elts if isinstance(node.slice,ast.Tuple) else [node.slice]
                return ast.literal_eval(vals[0])
            annotation=ast.unparse(node)
        except (ValueError,SyntaxError,TypeError):pass
        if annotation in (C.MCP_TYPE_STR,C.MCP_TYPE_STRING):return C.MCP_EXAMPLE_TEXT
        if annotation in (C.MCP_TYPE_INT,C.MCP_TYPE_INTEGER):return 1
        if annotation in (C.MCP_TYPE_FLOAT,C.MCP_TYPE_NUMBER):return 1.0
        if annotation in (C.MCP_TYPE_BOOL,C.MCP_TYPE_BOOLEAN):return False
        if annotation in (C.MCP_TYPE_NONE,C.MCP_TYPE_NULL):return None
        if annotation.startswith((C.MCP_TYPE_LIST,C.MCP_TYPE_LIST_ALIAS,C.MCP_TYPE_SEQUENCE,C.MCP_TYPE_TUPLE,C.MCP_TYPE_ARRAY)):return []
        if annotation.startswith((C.MCP_TYPE_DICT,C.MCP_TYPE_DICT_ALIAS,C.MCP_TYPE_MAPPING,C.MCP_TYPE_OBJECT)):return {}
        return C.MCP_EXAMPLE_PLACEHOLDER

    @staticmethod
    def example_arguments(tool, *, supplied=None):
        if supplied is not None:return supplied
        if C.MCP_FIELD_PARAMETERS in tool:
            return {p[C.MCP_FIELD_NAME]:MCP.example_value(p) for p in tool[C.MCP_FIELD_PARAMETERS] if p[C.MCP_FIELD_REQUIRED]}
        schema=tool.get(C.MCP_FIELD_INPUT_SCHEMA,{})
        return {n:MCP.example_value(schema.get(C.MCP_FIELD_PROPERTIES,{}).get(n,{})) for n in schema.get(C.MCP_FIELD_REQUIRED,[])}

    @staticmethod
    def bind_live_advertisement(mcp, read_overrides):
        """Overlay text only at the SDK advertisement boundary.
        The caller owns persistence and validation. Registration, schemas,
        dispatch, annotations and permissions remain unchanged.
        """
        low=mcp._mcp_server
        originals={C.MCP_FIELD_INSTRUCTIONS:mcp.instructions,
                   C.MCP_FIELD_DESCRIPTIONS:{t.name:t.description for t in mcp._tool_manager.list_tools()}}
        original_list=mcp.list_tools
        original_options=low.create_initialization_options

        def instructions():
            return read_overrides().get(C.MCP_FIELD_INSTRUCTIONS,originals[C.MCP_FIELD_INSTRUCTIONS])

        def latest_options(*args,**kwargs):
            options=original_options(*args,**kwargs)
            # SDK creates options for each new session. Do not mutate another
            # session's initialization result or overwrite its context.
            return options.model_copy(update={C.MCP_FIELD_INSTRUCTIONS:instructions()})

        async def latest_tools():
            overrides=read_overrides().get(C.MCP_FIELD_DESCRIPTIONS,{})
            tools=await original_list()
            return [t.model_copy(update={C.MCP_FIELD_DESCRIPTION:overrides[t.name]})
                    if t.name in overrides else t for t in tools]

        mcp.list_tools=latest_tools
        low.list_tools()(latest_tools)
        low.create_initialization_options=latest_options
        return originals,instructions

    @staticmethod
    def apply_instructions(mcp, instructions):
        """Update the v1 SDK's live initialization source, not a cached UI string."""
        low = getattr(mcp, C.MCP_SDK_SERVER_ATTRIBUTE, None)
        if low is None or not callable(getattr(low, C.MCP_SDK_INIT_OPTIONS_ATTRIBUTE, None)):
            raise RuntimeError(C.MCP_ERR_SDK_INSTRUCTIONS)
        low.instructions = instructions
        if low.create_initialization_options().instructions != instructions or mcp.instructions != instructions:
            raise RuntimeError(C.MCP_ERR_INSTRUCTIONS_ACTIVATION)

    @staticmethod
    def bind_live_instructions(mcp,contract):
        low=mcp._mcp_server
        original=low.create_initialization_options
        def latest_options(*args,**kwargs):
            with contract.core.transaction() as db:
                row=contract._latest(db)
                if row is not None:
                    low.instructions=json.loads(row[C.MCP_COL_ADVERTISEMENT_JSON])[C.MCP_FIELD_INSTRUCTIONS]
                    contract.current_id=row[C.MCP_COL_CONTRACT_ID]
            return original(*args,**kwargs)
        low.create_initialization_options=latest_options

    @staticmethod
    def history(core, *, table=MCP_DEFAULT_CONTRACT_TABLE, normalize=lambda text:text,
                initial_reason=C.MCP_REASON_INITIAL, combine=_combine,
                validate_instructions=None, shared_instructions=None, schema_upgrade=None):
        """Optional history using a Database object.

        The table, normalization, composition and instruction policy are supplied
        by the caller. Servers do not require a history store.
        """
        return _ContractHistory(core,table=table,normalize=normalize,
            initial_reason=initial_reason,combine=combine,
            validate_instructions=validate_instructions,shared_instructions=shared_instructions,
            schema_upgrade=schema_upgrade)

def _contract_schema(table):
    """Contract data model; Database owns the storage implementation."""
    return {
        C.MCP_COL_CONTRACT_ID: {C.MCP_FIELD_TYPE:C.MCP_SQL_INTEGER,C.MCP_SCHEMA_PRIMARY_KEY:True},
        C.MCP_COL_SHA256: {C.MCP_FIELD_TYPE:C.MCP_SQL_TEXT,C.MCP_SCHEMA_NOT_NULL:True},
        C.MCP_COL_FIRST_SEEN_UTC: {C.MCP_FIELD_TYPE:C.MCP_SQL_TEXT,C.MCP_SCHEMA_NOT_NULL:True},
        C.MCP_COL_LAST_SEEN_UTC: {C.MCP_FIELD_TYPE:C.MCP_SQL_TEXT,C.MCP_SCHEMA_NOT_NULL:True},
        C.MCP_COL_ADVERTISEMENT_JSON: {C.MCP_FIELD_TYPE:C.MCP_SQL_TEXT,C.MCP_SCHEMA_NOT_NULL:True,
            C.MCP_SCHEMA_CHECK:{C.MCP_SCHEMA_FUNCTION:C.MCP_SQL_JSON_VALID,C.MCP_SCHEMA_COLUMNS:[C.MCP_COL_ADVERTISEMENT_JSON]}},
        C.MCP_COL_REASON: {C.MCP_FIELD_TYPE:C.MCP_SQL_TEXT,C.MCP_SCHEMA_NOT_NULL:True},
        C.MCP_COL_RESTORED_FROM: {C.MCP_FIELD_TYPE:C.MCP_SQL_INTEGER,C.MCP_SCHEMA_REFERENCES:(table,C.MCP_COL_CONTRACT_ID)},
    }

class _ContractHistory:
    def __init__(self, core, *, table, normalize, initial_reason, combine, validate_instructions, shared_instructions, schema_upgrade):
        Database.identifier(table)
        self.table = table
        self.initial_reason = self._reason(initial_reason)
        self.core = core
        self.normalize = normalize
        self.combine = combine
        self.validate_instructions = validate_instructions
        self.shared_instructions = shared_instructions
        self.schema_upgrade = schema_upgrade
        self.current_id = None

    def _schema(self, db):
        db.create_table(self.table,_contract_schema(self.table))
        return bool(self.schema_upgrade(db,self.table)) if self.schema_upgrade else False

    def _latest(self, db):
        return db.one(self.table,order_by=[(C.MCP_COL_CONTRACT_ID,C.MCP_ORDER_DESC)])

    def _instructions(self,value):
        if value is not None and not isinstance(value,str):
            raise TypeError(C.MCP_ERR_INSTRUCTIONS_TYPE)
        return self.validate_instructions(value) if self.validate_instructions else value

    @staticmethod
    def _reason(value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(C.MCP_ERR_REVISION_NOTE)
        return value.strip()

    def _append(self, db, advertisement, reason, restored_from=None):
        raw = json.dumps(advertisement, ensure_ascii=False, sort_keys=True,
                         separators=(C.MCP_JSON_ITEM_SEPARATOR, C.MCP_JSON_KEY_SEPARATOR), allow_nan=False)
        digest = hashlib.sha256(raw.encode(C.MCP_TEXT_ENCODING)).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        last = self._latest(db)
        if last is not None and last[C.MCP_COL_SHA256] == digest and restored_from is None:
            contract_id = last[C.MCP_COL_CONTRACT_ID]
            db.update(self.table,{C.MCP_COL_LAST_SEEN_UTC:now},where={C.MCP_COL_CONTRACT_ID:contract_id})
        else:
            contract_id = db.insert(self.table,{C.MCP_COL_SHA256:digest,C.MCP_COL_FIRST_SEEN_UTC:now,
                C.MCP_COL_LAST_SEEN_UTC:now,C.MCP_COL_ADVERTISEMENT_JSON:raw,
                C.MCP_COL_REASON:reason,C.MCP_COL_RESTORED_FROM:restored_from})
        return contract_id

    async def capture(self, mcp, instructions):
        """Install the agreed seed once; later startups preserve saved edits."""
        tools = await mcp.list_tools()
        advertisement = {
            C.MCP_FIELD_SERVER_NAME: mcp.name,
            C.MCP_FIELD_TOOLS: [tool.model_dump(mode=C.MCP_JSON_MODE, by_alias=True, exclude_none=True)
                      for tool in tools],
        }
        with self.core.transaction(True) as db:
            upgraded = self._schema(db)
            last = self._latest(db)
            if last is None or upgraded:
                module=self._instructions(self.normalize(instructions))
                reason = self.initial_reason
            else:
                previous=json.loads(last[C.MCP_COL_ADVERTISEMENT_JSON])
                module=self._instructions(self.normalize(previous.get(C.MCP_FIELD_MODULE_INSTRUCTIONS,previous[C.MCP_FIELD_INSTRUCTIONS])))
                reason = C.MCP_REASON_STARTUP
            shared=self.shared_instructions(mcp) if callable(self.shared_instructions) else self.shared_instructions
            if shared:
                advertisement.update({C.MCP_FIELD_SHARED_INSTRUCTIONS:shared,C.MCP_FIELD_MODULE_INSTRUCTIONS:module})
            advertisement[C.MCP_FIELD_INSTRUCTIONS]=self.combine(shared,module)
            revision = self._append(db, advertisement, reason)
        self.current_id = revision
        return revision

    def save(self, advertisement):
        """Internal fixture helper; revision-checked edits use activate."""
        with self.core.transaction(True) as db:
            self._schema(db)
            revision = self._append(db, advertisement, C.MCP_REASON_SNAPSHOT)
        self.current_id = revision
        return revision

    def activate(self, expected_revision, reason, *, instructions=_UNSET, restore_from=None):
        if type(expected_revision) is not int or expected_revision < 1:
            raise ValueError(C.MCP_ERR_EXPECTED_REVISION)
        reason = self._reason(reason)
        if (instructions is _UNSET) == (restore_from is None):
            raise ValueError(C.MCP_ERR_REVISION_CHOICE)
        if restore_from is not None and (type(restore_from) is not int or restore_from < 1):
            raise ValueError(C.MCP_ERR_HISTORICAL_REVISION)
        with self.core.transaction(True) as db:
            last = self._latest(db)
            if last is None or last[C.MCP_COL_CONTRACT_ID] != expected_revision or self.current_id != expected_revision:
                raise ValueError(C.MCP_ERR_REVISION_CONFLICT)
            advertisement = json.loads(last[C.MCP_COL_ADVERTISEMENT_JSON])
            if restore_from is not None:
                old = db.one(self.table,columns=[C.MCP_COL_ADVERTISEMENT_JSON],where={C.MCP_COL_CONTRACT_ID:restore_from})
                if old is None:
                    raise ValueError(C.MCP_ERR_HISTORICAL_NOT_FOUND)
                historical=json.loads(old[C.MCP_COL_ADVERTISEMENT_JSON])
                instructions=historical.get(C.MCP_FIELD_MODULE_INSTRUCTIONS,historical[C.MCP_FIELD_INSTRUCTIONS])
            module=self._instructions(self.normalize(instructions))
            shared=advertisement.get(C.MCP_FIELD_SHARED_INSTRUCTIONS,C.MCP_EMPTY_TEXT)
            if shared:advertisement[C.MCP_FIELD_MODULE_INSTRUCTIONS]=module
            advertisement[C.MCP_FIELD_INSTRUCTIONS]=self.combine(shared,module)
            revision = self._append(db, advertisement, reason, restore_from)
        self.current_id = revision
        return revision, advertisement[C.MCP_FIELD_INSTRUCTIONS]

    def read(self, contract_id=None):
        """Current means this server process's active advertisement."""
        if self.current_id is None:
            raise ValueError(C.MCP_ERR_CONTRACT_NOT_CAPTURED)
        if contract_id is not None and (type(contract_id) is not int or contract_id < 1):
            raise ValueError(C.MCP_ERR_CONTRACT_REVISION)
        selected_id = self.current_id if contract_id is None else contract_id
        with self.core.transaction() as db:
            record = db.one(self.table,where={C.MCP_COL_CONTRACT_ID:selected_id})
            if record is None:
                raise ValueError(C.MCP_ERR_CONTRACT_NOT_FOUND)
            result = dict(record)
            result[C.MCP_FIELD_ADVERTISEMENT] = json.loads(result.pop(C.MCP_COL_ADVERTISEMENT_JSON))
            history = db.select(self.table,columns=[C.MCP_COL_CONTRACT_ID,C.MCP_COL_SHA256,C.MCP_COL_FIRST_SEEN_UTC,
                C.MCP_COL_LAST_SEEN_UTC,C.MCP_COL_REASON,C.MCP_COL_RESTORED_FROM],order_by=[(C.MCP_COL_CONTRACT_ID,C.MCP_ORDER_DESC)])
        return {C.MCP_FIELD_CURRENT_ID: self.current_id, C.MCP_FIELD_SELECTED: result, C.MCP_FIELD_HISTORY: history}

