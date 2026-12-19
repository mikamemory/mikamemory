"""Optional, full-payload MCP research trace. Never records transport authentication."""
from __future__ import annotations
from Composition.UsageLog import constants as C

import asyncio
from contextlib import closing
from datetime import datetime, timezone
import json
from itertools import count
from pathlib import Path
import os
import re
import socket
import sqlite3
import sys
import threading
import time

from mcp import types

from Composition.UsageLog.constants import USAGE_LOG_SETTINGS_FILE, USAGE_LOG_DEFAULTS

def usage_options(installation):
    settings=Path(installation)/USAGE_LOG_SETTINGS_FILE
    try:raw=json.loads(settings.read_text(encoding=C.USAGE_LOG_TEXT_ENCODING))
    except FileNotFoundError:raw={}
    return validate_usage_options(raw)

def validate_usage_options(raw):
    if not isinstance(raw,dict):raise ValueError(C.USAGE_LOG_ERR_SETTINGS_TYPE)
    if set(raw)-set(USAGE_LOG_DEFAULTS):raise ValueError(C.USAGE_LOG_ERR_UNKNOWN_SETTING)
    raw={**USAGE_LOG_DEFAULTS,**raw}
    enabled=raw[C.USAGE_LOG_ENABLED_KEY];path=raw[C.USAGE_LOG_DATABASE_KEY];timeout=raw[C.USAGE_LOG_TIMEOUT_KEY]
    if type(enabled) is not bool or not isinstance(path,str) or not path.strip():
        raise ValueError(C.USAGE_LOG_ERR_ENABLED_DATABASE)
    if type(timeout) not in (int,float) or not 0<=timeout<float(C.USAGE_LOG_INFINITE_FLOAT):
        raise ValueError(C.USAGE_LOG_ERR_TIMEOUT)
    journal=raw.get(C.USAGE_LOG_JOURNAL_MODE_KEY,C.USAGE_LOG_JOURNAL_WAL)
    if journal not in (C.USAGE_LOG_JOURNAL_WAL,C.USAGE_LOG_JOURNAL_DELETE):
        raise ValueError(C.USAGE_LOG_ERR_JOURNAL_MODE)
    if type(raw.get(C.USAGE_LOG_TERMINAL_ARGUMENTS_KEY,False)) is not bool:
        raise ValueError(C.USAGE_LOG_ERR_TERMINAL_ARGUMENTS)
    if type(raw[C.USAGE_LOG_PAGE_SIZE_KEY]) is not int or raw[C.USAGE_LOG_PAGE_SIZE_KEY]<1:
        raise ValueError(C.USAGE_LOG_ERR_PAGE_SIZE)
    return raw

def usage_configuration(installation):
    root=Path(installation)
    raw=usage_options(root)
    raw={**USAGE_LOG_DEFAULTS,**raw}
    enabled=raw[C.USAGE_LOG_ENABLED_KEY];path=raw[C.USAGE_LOG_DATABASE_KEY];timeout=raw[C.USAGE_LOG_TIMEOUT_KEY];journal=raw.get(C.USAGE_LOG_JOURNAL_MODE_KEY,C.USAGE_LOG_JOURNAL_WAL)
    # Optional host-specific file avoids multiple machines sharing a WAL or ledger.
    host=re.sub(C.USAGE_LOG_HOST_INVALID_CHARACTERS,C.USAGE_LOG_HOST_REPLACEMENT,socket.gethostname())
    path=path.replace(C.USAGE_LOG_HOST_PLACEHOLDER,host)
    database=Path(os.path.expandvars(path)).expanduser()
    if not database.is_absolute():database=root/database
    return enabled,database.resolve(),timeout,journal

def usage_settings(installation):
    """Retain the existing three-value configuration interface."""
    return usage_configuration(installation)[:3]

def open_usage_database(path,timeout,journal):
    """Use one explicitly configured journal mode for startup and tool traces."""
    path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path,timeout=timeout)
    try:
        deadline=time.monotonic()+timeout
        while True:
            try:
                mode=db.execute(C.USAGE_LOG_SQL_GET_JOURNAL).fetchone()[0]
                if mode!=journal:
                    mode=db.execute(C.USAGE_LOG_SQL_SET_JOURNAL.format(journal.upper())).fetchone()[0]
                if mode!=journal:
                    raise sqlite3.OperationalError(C.USAGE_LOG_ERR_TEMPLATE_JOURNAL_MODE.format(journal))
                return db
            except sqlite3.OperationalError as error:
                code=getattr(error,C.USAGE_LOG_SQLITE_ERRORCODE_ATTR,0)&255
                remaining=deadline-time.monotonic()
                if code not in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED) or remaining<=0:raise
                time.sleep(min(0.02,remaining))
    except BaseException:
        db.close()
        raise


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def protocol_json(value):
    # Preserve the complete protocol model (including structured and text output).
    if hasattr(value, C.USAGE_LOG_MODEL_DUMP_ATTR):
        value = value.model_dump(mode=C.USAGE_LOG_JSON_MODE, by_alias=True, exclude_none=True)
    return json.dumps(value, ensure_ascii=False, separators=(C.USAGE_LOG_COMMA, C.USAGE_LOG_COLON), allow_nan=False)


class UsageLog:
    """One local database shared by all modules in an installation.

    Settings are read for each call so the owner can stop collection without a
    restart. Recording is enabled by default; the owner can disable it.
    A pending row survives a process exit, rather than inventing a response.
    """
    def __init__(self, installation, module):
        self.installation = Path(installation).resolve()
        self.module = module
        self.settings_path = self.installation / USAGE_LOG_SETTINGS_FILE
        self.host = socket.gethostname()
        self._initialized = set()
        self._lock = threading.Lock()
        self.last_error = None
        self.logging_failures = 0

    def settings(self):
        return usage_settings(self.installation)

    def diagnostics(self):
        try:
            enabled, path, timeout, journal = usage_configuration(self.installation)
            return {C.USAGE_LOG_ENABLED_KEY: enabled, C.USAGE_LOG_DATABASE_KEY: str(path),
                    C.USAGE_LOG_DIAGNOSTIC_DATABASE_EXISTS: path.is_file(), C.USAGE_LOG_JOURNAL_MODE_KEY: journal, C.USAGE_LOG_DIAGNOSTIC_SETTINGS: str(self.settings_path),
                    C.USAGE_LOG_DIAGNOSTIC_LAST_ERROR: self.last_error, C.USAGE_LOG_DIAGNOSTIC_LOGGING_FAILURES: self.logging_failures}
        except Exception as error:
            return {C.USAGE_LOG_ENABLED_KEY: False, C.USAGE_LOG_DIAGNOSTIC_SETTINGS: str(self.settings_path),
                    C.USAGE_LOG_DIAGNOSTIC_LAST_ERROR: str(error)}

    def fault(self, error):
        message = C.USAGE_LOG_TEMPLATE_EXCEPTION.format(type(error).__name__, error)
        if message != self.last_error:
            print(C.USAGE_LOG_TEMPLATE_FAULT.format(self.module, message), file=sys.stderr, flush=True)
        self.last_error = message
        self.logging_failures += 1

    def connect(self, path, timeout, journal=None):
        if journal is None:
            journal=usage_configuration(self.installation)[3]
        existed=path.is_file()
        db=open_usage_database(path,timeout,journal)
        try:
            with self._lock:
                if path not in self._initialized or not existed:
                    schema=Path(__file__).with_name(C.USAGE_LOG_SCHEMA_FILE)
                    db.executescript(schema.read_text(encoding=C.USAGE_LOG_TEXT_ENCODING))
                    self._initialized.add(path)
            return db
        except BaseException:
            db.close()
            raise

    def start(self, req, request_id=None, session_id=None):
        try:
            enabled, path, timeout, journal = usage_configuration(self.installation)
            if not enabled:
                return None
            started = utc_now()
            request_json = protocol_json(req)
            with closing(self.connect(path, timeout, journal)) as db, db:
                cursor = db.execute(
                    C.USAGE_LOG_SQL_INSERT_CALL,
                    (started, self.module, req.params.name, self.host, os.getpid(),
                     protocol_json(request_id) if request_id is not None else None,
                     session_id, request_json, C.USAGE_LOG_STATUS_PENDING))
                row_id = cursor.lastrowid
            return path, timeout, journal, row_id
        except Exception as error:
            self.fault(error)
            return None

    def finish(self, ticket, result, duration_ms, status):
        if ticket is None:
            return
        try:
            path, timeout, journal, row_id = ticket
            response_json = protocol_json(result) if result is not None else None
            with closing(self.connect(path, timeout, journal)) as db, db:
                db.execute(C.USAGE_LOG_SQL_FINISH_CALL,
                           (utc_now(), response_json, duration_ms, status, row_id))
        except Exception as error:
            self.fault(error)


def terminal_line(message):
    """Stderr only: never corrupt the MCP stdio protocol or fail a tool call."""
    try:
        print(message, file=sys.stderr, flush=True)
    except Exception:
        pass

def terminal_call(logger, req, ident):
    # JSON escapes terminal control characters, newlines and invisible Unicode.
    # When detailed output is disabled, show argument names only.
    try:
        args = req.params.arguments or {}
        try:
            detailed = usage_options(logger.installation)[C.USAGE_LOG_TERMINAL_ARGUMENTS_KEY]
        except Exception:
            detailed = False
        payload = json.dumps(args if detailed else sorted(args), ensure_ascii=True, separators=(C.USAGE_LOG_COMMA, C.USAGE_LOG_COLON), default=str)
        label = C.USAGE_LOG_TERMINAL_ARGS_LABEL if detailed else C.USAGE_LOG_TERMINAL_ARGUMENT_NAMES_LABEL
        name = json.dumps(req.params.name, ensure_ascii=True)
        module = json.dumps(logger.module, ensure_ascii=True)
        terminal_line(C.USAGE_LOG_TEMPLATE_TERMINAL_CALL.format(module, ident, name, label, payload))
    except Exception:
        terminal_line(C.USAGE_LOG_TEMPLATE_TERMINAL_UNAVAILABLE.format(ident))

def terminal_result(logger, ident, status, elapsed):
    terminal_line(C.USAGE_LOG_TEMPLATE_TERMINAL_RESULT.format(json.dumps(logger.module, ensure_ascii=True), ident, status.upper(), elapsed))

def install_usage_log(mcp, installation, module):
    """Wrap SDK's normalized CallToolRequest handler, not individual tools.

    This sees the returned CallToolResult including content, structuredContent
    and isError, after SDK conversion/validation. It does not see transport
    authentication, tool results suppressed before dispatch, or private reasoning.
    """
    logger = UsageLog(installation, module)
    server = mcp._mcp_server
    handler = server.request_handlers[types.CallToolRequest]
    sequence = count(1)

    async def logged(req):
        ident = next(sequence)
        terminal_call(logger, req, ident)
        request_id = session_id = None
        try:
            context = server.request_context
            request_id = context.request_id
            request = context.request
            if request is not None and hasattr(request, C.USAGE_LOG_REQUEST_HEADERS_ATTR):
                session_id = request.headers.get(C.USAGE_LOG_SESSION_HEADER)
        except Exception:
            pass  # stdio/stateless transports may not expose these identifiers.
        ticket = logger.start(req, request_id, session_id)
        started = time.perf_counter()
        try:
            result = await handler(req)
        except BaseException as error:
            elapsed = (time.perf_counter() - started) * 1000
            status = C.USAGE_LOG_STATUS_CANCELLED if isinstance(error, asyncio.CancelledError) else C.USAGE_LOG_STATUS_ERROR
            # For SDK protocol exceptions preserve their ErrorData; for cancellation
            # no fabricated tool response is recorded.
            payload = getattr(error, C.USAGE_LOG_EXCEPTION_ERROR_ATTR, None)
            if payload is None and status != C.USAGE_LOG_STATUS_CANCELLED:
                payload = {C.USAGE_LOG_EXCEPTION_TYPE_FIELD: type(error).__name__, C.USAGE_LOG_EXCEPTION_MESSAGE_FIELD: str(error)}
            logger.finish(ticket, payload, elapsed, status)
            terminal_result(logger, ident, status, elapsed)
            raise
        elapsed = (time.perf_counter() - started) * 1000
        status = C.USAGE_LOG_STATUS_ERROR if getattr(getattr(result, C.USAGE_LOG_RESULT_ROOT_ATTR, result), C.USAGE_LOG_RESULT_IS_ERROR_ATTR, False) else C.USAGE_LOG_STATUS_SUCCESS
        logger.finish(ticket, result, elapsed, status)
        terminal_result(logger, ident, status, elapsed)
        return result

    server.request_handlers[types.CallToolRequest] = logged
    return logger

def open_usage_reader(path,timeout):
    db=sqlite3.connect(path.as_uri()+C.USAGE_LOG_SQLITE_READ_ONLY_QUERY,uri=True,timeout=timeout)
    try:
        db.execute(C.USAGE_LOG_SQL_QUERY_ONLY)
        db.row_factory=sqlite3.Row
        return db
    except BaseException:
        db.close()
        raise


def read_calls(installation, *, module=C.USAGE_LOG_EMPTY_TEXT, tool=C.USAGE_LOG_EMPTY_TEXT, status=C.USAGE_LOG_EMPTY_TEXT, start=C.USAGE_LOG_EMPTY_TEXT, end=C.USAGE_LOG_EMPTY_TEXT, page=0, anchor=None, page_size=None):
    """Read all matching ledger rows unless the caller requests a display page."""
    from Toolbox.Database.Database import Database
    fetch_limit=Database.fetch_limit(page_size,extra=1)
    _,path,timeout,_=usage_configuration(installation)
    result={C.USAGE_LOG_RESULT_PATH:str(path),C.USAGE_LOG_RESULT_ROWS:[],C.USAGE_LOG_RESULT_MODULES:[],C.USAGE_LOG_RESULT_TOOLS:[],C.USAGE_LOG_RESULT_ANCHOR:0,C.USAGE_LOG_RESULT_MORE:False,C.USAGE_LOG_RESULT_NOTICE:C.USAGE_LOG_EMPTY_TEXT}
    if not path.is_file():
        result[C.USAGE_LOG_RESULT_NOTICE]=C.USAGE_LOG_NOTICE_DATABASE_MISSING
        return result
    with closing(open_usage_reader(path,timeout)) as db:
        if not db.execute(C.USAGE_LOG_SQL_TABLE_EXISTS).fetchone():
            result[C.USAGE_LOG_RESULT_NOTICE]=C.USAGE_LOG_NOTICE_NO_CALLS
            return result
        result[C.USAGE_LOG_RESULT_MODULES]=[r[0] for r in db.execute(C.USAGE_LOG_SQL_MODULES)]
        result[C.USAGE_LOG_RESULT_TOOLS]=[r[0] for r in db.execute(C.USAGE_LOG_SQL_TOOLS)]
        anchor=db.execute(C.USAGE_LOG_SQL_ANCHOR).fetchone()[0] if anchor is None else anchor
        result[C.USAGE_LOG_RESULT_ANCHOR]=anchor
        clauses=[C.USAGE_LOG_SQL_ANCHOR_FILTER];args=[anchor]
        for key,value in ((C.USAGE_LOG_FILTER_MODULE,module),(C.USAGE_LOG_FILTER_TOOL,tool),(C.USAGE_LOG_FILTER_STATUS,status)):
            if value:clauses.append(C.USAGE_LOG_SQL_EQUAL_FILTER.format(key));args.append(value)
        if start:clauses.append(C.USAGE_LOG_SQL_START_FILTER);args.append(start)
        if end:clauses.append(C.USAGE_LOG_SQL_END_FILTER);args.append(end)
        rows=db.execute(C.USAGE_LOG_SQL_FILTERED_CALLS.format(C.USAGE_LOG_SQL_AND.join(clauses)),(*args,fetch_limit,0 if page_size is None else page*page_size)).fetchall()
        result[C.USAGE_LOG_RESULT_ROWS]=[dict(r) for r in rows[:page_size]]
        result[C.USAGE_LOG_RESULT_MORE]=page_size is not None and len(rows)>page_size
        if not rows:result[C.USAGE_LOG_RESULT_NOTICE]=C.USAGE_LOG_NOTICE_NO_MATCHES
    return result

def read_call(installation,record_id):
    _,path,timeout,_=usage_configuration(installation)
    with closing(open_usage_reader(path,timeout)) as db:
        row=db.execute(C.USAGE_LOG_SQL_GET_CALL,(record_id,)).fetchone()
        return dict(row) if row else None

def save_options(installation, *, enabled, terminal_arguments, database):
    """Use the existing configuration publisher; preserve all other old options."""
    from Toolbox.Configuration import Configuration
    from Toolbox.Files.FilesMutate import resource_mutex
    path=Path(installation)/USAGE_LOG_SETTINGS_FILE
    cfg=Configuration()
    from Composition.global_constants import runtime_lock_path
    with resource_mutex(Path(installation),lock_path=runtime_lock_path(installation,C.USAGE_LOG_SETTINGS_LOCK_FILE),timeout=5):
        snap=cfg.snapshot(path)
        doc=validate_usage_options(json.loads(snap.data.decode(C.USAGE_LOG_TEXT_ENCODING)) if snap.data else {})
        doc={**doc,C.USAGE_LOG_ENABLED_KEY:enabled,C.USAGE_LOG_TERMINAL_ARGUMENTS_KEY:terminal_arguments,C.USAGE_LOG_DATABASE_KEY:database}
        validate_usage_options(doc)
        cfg.save_bytes(path,(json.dumps(doc,ensure_ascii=False,indent=2)+C.USAGE_LOG_NEWLINE).encode(),expected=snap.revision)

def initialize_usage_log(installation):
    """Create missing configuration and the selected ledger when enabled."""
    root=Path(installation)
    options=usage_options(root)
    if not (root/USAGE_LOG_SETTINGS_FILE).exists():
        save_options(root,enabled=options[C.USAGE_LOG_ENABLED_KEY],
                     terminal_arguments=options[C.USAGE_LOG_TERMINAL_ARGUMENTS_KEY],
                     database=options[C.USAGE_LOG_DATABASE_KEY])
    enabled,path,timeout,journal=usage_configuration(root)
    if enabled:
        with closing(UsageLog(root,C.USAGE_LOG_INITIALIZATION_MODULE).connect(path,timeout,journal)):
            pass
