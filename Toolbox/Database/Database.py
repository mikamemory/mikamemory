"""Reusable SQLite database object using the generic Files toolbox.

Paths and SQL are supplied by trusted application code. This is not a
filesystem sandbox or an authorization layer. No application configuration,
tables, data model, paging cap or automatic file creation is imposed.
"""
from __future__ import annotations

from Toolbox.Database import constants as C

import math
import sqlite3
from collections.abc import Mapping
from pathlib import Path, PureWindowsPath
from contextlib import closing, contextmanager
from Toolbox.Files.Files import Files


from Toolbox.Database.constants import (DATABASE_FUNCTIONS)

from Toolbox.Database.constants import DATABASE_DEFAULT_TIMEOUT_SECONDS, DATABASE_FILE_SUFFIXES

class Database:
    """Select a file, explicitly create/copy it, or use an existing transaction provider."""

    def __init__(self, path, *, readonly=False, timeout=DATABASE_DEFAULT_TIMEOUT_SECONDS, foreign_keys=True,
                 configure=None, path_policy=None):
        self.files=Files(readonly=readonly)
        path=self.files.select(path)
        self.path=self.files.select(path_policy(path) if path_policy else path)
        self.readonly=readonly
        self.timeout=timeout
        self.foreign_keys=foreign_keys
        self.configure=configure
        self._transactions=None

    @staticmethod
    def filename(name):
        """A database filename, not a path; portable across supported systems."""
        if (not isinstance(name,str) or not name or Path(name).name!=name
                or PureWindowsPath(name).name!=name or PureWindowsPath(name).is_reserved()
                or any(c in name for c in C.DATABASE_INVALID_FILENAME_CHARACTERS) or any(ord(c)<32 for c in name)
                or name.endswith((C.DATABASE_SPACE, C.DATABASE_DOT)) or Path(name).suffix.casefold() not in DATABASE_FILE_SUFFIXES):
            raise ValueError(C.DATABASE_ERR_DATABASE_FILENAME)
        return name

    @classmethod
    def discover(cls, directory, validate):
        """Nonrecursive, read-only discovery using a supplied schema validator.

        Returns filenames only. A validator accepts a read-only Database and
        raises on an incompatible schema. Invalid, locked and linked files
        are not selectable; no database or application is initialized here.
        """
        files=Files(directory,readonly=True,follow_links=False)
        found=[]
        for path in files.list():
            try:
                cls.filename(path.name)
                validate(cls(files.select(path),readonly=True))
            except (ValueError,OSError,sqlite3.Error):
                continue
            found.append(path.name)
        return found

    @classmethod
    def from_transactions(cls, transaction):
        """Adapt an existing trusted transaction context manager (write=False).
        The provider owns connection setup, permissions, commit and rollback.
        File lifecycle operations are unavailable on this adapter.
        """
        obj=cls.__new__(cls)
        obj.path=None
        obj.readonly=False
        obj.foreign_keys=True
        obj._transactions=transaction
        return obj

    @staticmethod
    def identifier(name):
        """Quote a single SQLite identifier; values must instead be bound."""
        if not isinstance(name,str) or not name or C.DATABASE_NUL in name:
            raise ValueError(C.DATABASE_ERR_INVALID_SQLITE_IDENTIFIER)
        return C.DATABASE_DOUBLE_QUOTE+name.replace(C.DATABASE_DOUBLE_QUOTE,C.DATABASE_ESCAPED_DOUBLE_QUOTE)+C.DATABASE_DOUBLE_QUOTE

    def _file(self):
        if self.path is None:
            raise ValueError(C.DATABASE_ERR_EXTERNAL_TRANSACTION_PROVIDER)
        return self.path

    def _connect(self, write, *, temporary=False):
        path=self._file()
        if write and self.readonly:
            raise PermissionError(C.DATABASE_ERR_READ_ONLY)
        # URI mode rw/ro prevents silently creating a missing file.
        db=sqlite3.connect(path.resolve().as_uri()+(C.DATABASE_URI_READ_WRITE if write else C.DATABASE_URI_READ_ONLY),
                           uri=True,timeout=self.timeout,isolation_level=None)
        try:
            db.row_factory=sqlite3.Row
            db.execute(C.DATABASE_SQL_FOREIGN_KEYS_PREFIX+(C.DATABASE_SQL_ON if self.foreign_keys else C.DATABASE_SQL_OFF))
            if self.configure:self.configure(db,write)
            if not write and not temporary:db.execute(C.DATABASE_SQL_QUERY_ONLY)
            return db
        except BaseException:
            db.close()
            raise

    @contextmanager
    def transaction(self, write=False, *, immediate=True, native=False, temporary=False):
        """One atomic unit. Read transactions open read-only; writes reserve a
        writer by default. Session methods must be used inside this context.
        Native is an explicit trusted SQL escape hatch for cursor/FTS features.
        Temporary permits scratch tables on a read-only main database; never
        expose native connections to untrusted SQL.
        """
        if temporary and (write or not native or self._transactions is not None):
            raise ValueError(C.DATABASE_ERR_SCRATCH_REQUIRES_NATIVE_READ)
        if self._transactions is not None:
            with self._transactions(write) as connection:
                yield connection if native else _Session(connection,write)
            return
        with closing(self._connect(write,temporary=temporary)) as db:
            if temporary:db.execute(C.DATABASE_SQL_TEMP_MEMORY)
            db.execute(C.DATABASE_SQL_BEGIN_WRITE if write and immediate else C.DATABASE_SQL_BEGIN_READ)
            try:
                yield db if native else _Session(db,write)
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def create(self, *, schema=None, script=None, initialize=None,
               validate=None, parents=False):
        """Create a new file without overwriting. Schema is a mapping of table
        names to column definitions. Optional trusted SQLite DDL script and
        initializer/validator allow existing schemas to be used unchanged.
        """
        return self._publish(source=None,schema=schema,script=script,
            initialize=initialize,validate=validate,parents=parents)

    def copy_to(self, destination, *, initialize=None, validate=None, parents=False):
        """Copy a consistent SQLite snapshot, including committed WAL content."""
        target=destination if isinstance(destination,Database) else Database(
            destination,timeout=self.timeout,foreign_keys=self.foreign_keys)
        return target._publish(source=self,schema=None,script=None,
            initialize=initialize,validate=validate,parents=parents)

    def _publish(self, *, source, schema, script, initialize, validate, parents):
        target=self._file()
        if self.readonly:raise PermissionError(C.DATABASE_ERR_READ_ONLY)
        with self.files.stage(target,parents=parents,
                              cleanup_suffixes=(C.DATABASE_WAL_SUFFIX,C.DATABASE_SHM_SUFFIX,C.DATABASE_JOURNAL_SUFFIX)) as stage:
            # Staging is private; scripts can contain DDL/transaction boundaries.
            # Only the complete checked file is published.
            with closing(sqlite3.connect(stage,timeout=self.timeout)) as dst:
                if source is not None:
                    with closing(source._connect(False)) as src:
                        src.backup(dst)
                dst.execute(C.DATABASE_SQL_FOREIGN_KEYS_PREFIX+(C.DATABASE_SQL_ON if self.foreign_keys else C.DATABASE_SQL_OFF))
                if script is not None:dst.executescript(script)
                with dst:
                    session=_Session(dst,True)
                    for table,columns in (schema or {}).items():
                        session.create_table(table,columns)
                    if initialize:initialize(session)
                    if validate:validate(session)
                    session.verify(foreign_keys=self.foreign_keys)
                # A single-file publication cannot depend on sidecar content.
                mode=dst.execute(C.DATABASE_SQL_JOURNAL_DELETE).fetchone()[0]
                if mode.lower()!=C.DATABASE_JOURNAL_DELETE_RESULT:raise RuntimeError(C.DATABASE_ERR_CANNOT_FINALIZE_STAGED_DATABASE)
            self.files.publish(stage,target)
            return self

    def command_batch(self,statements,**policy):
        """Bounded single-database batch; caller authorizes file and write access."""
        from Toolbox.Database.DatabaseCommands import command_batch
        return command_batch(self,statements,**policy)

    @staticmethod
    def fetch_limit(limit=None, *, extra=0):
        """SQLite row count: None means all matches. Extra rows detect continuation."""
        if limit is None:return -1
        if type(limit) is not int or limit<1:raise ValueError(C.DATABASE_ERR_INVALID_PAGE_SIZE)
        return limit+extra

    @staticmethod
    def next_offset(offset,limit,total):
        """Continuation within a known sequence; omitted limit means no next page."""
        end=None if limit is None else offset+limit
        return end if end is not None and end<total else None

    @staticmethod
    def page_rows(rows,limit=None,offset=0):
        """Page rows already fetched from offset, optionally including lookahead."""
        next_offset=Database.next_offset(offset,limit,offset+len(rows))
        return (rows if limit is None else rows[:limit]),next_offset

    @staticmethod
    def view_page(connection,view,*,allowed,where=C.DATABASE_SQL_TRUE_EXPRESSION,params=(),order=C.DATABASE_SQL_TRUE_EXPRESSION,limit=None,offset=0):
        """Page an approved view with trusted SQL clauses and bound values."""
        if view not in allowed or not connection.execute(C.DATABASE_SQL_EXPOSED_VIEW_CHECK,(view,)).fetchone():
            raise ValueError(C.DATABASE_ERR_VIEW_IS_NOT_EXPOSED)
        if type(offset) is not int or offset<0:raise ValueError(C.DATABASE_ERR_INVALID_OFFSET)
        rows=_Session(connection,False).query(C.DATABASE_SQL_VIEW_PAGE.format(value=Database.identifier(view), where=where, order=order),(*params,Database.fetch_limit(limit,extra=1),offset))
        items,next_offset=Database.page_rows(rows,limit,offset)
        return {C.DATABASE_FIELD_ITEMS:items,C.DATABASE_FIELD_MORE:next_offset is not None}

    @classmethod
    def view_one(cls,connection,view,**policy):
        page=cls.view_page(connection,view,limit=1,**policy)
        if page[C.DATABASE_FIELD_MORE]:raise ValueError(C.DATABASE_ERR_VIEW_LOOKUP_WAS_NOT_UNIQUE)
        return page[C.DATABASE_FIELD_ITEMS][0] if page[C.DATABASE_FIELD_ITEMS] else None

    def verify(self, *, foreign_keys=None):
        with self.transaction() as tx:
            return tx.verify(foreign_keys=self.foreign_keys if foreign_keys is None else foreign_keys)

    def inspect(self):
        with self.transaction() as tx:
            return tx.inspect()


class _Session:
    """Transaction-scoped operations. Trusted SQL is available for advanced queries."""

    def __init__(self, connection, write):
        self._db=connection
        self.write=write

    @property
    def native_writer(self):
        """Explicit trusted writer seam for an integrated domain engine.
        Ordinary readers use query/stream/select, not this escape hatch.
        """
        self._writable()
        return self._db

    def _writable(self):
        if not self.write:raise PermissionError(C.DATABASE_ERR_WRITE_TRANSACTION_REQUIRED)

    def query(self, sql, parameters=()):
        """Advanced trusted SQL; materialize all returned rows as dictionaries."""
        return list(self.stream(sql,parameters))

    def stream(self,sql,parameters=()):
        """Yield dictionaries from trusted SQL while the transaction is open."""
        with closing(self._db.execute(sql,parameters)) as cursor:
            if cursor.description is None:raise ValueError(C.DATABASE_ERR_NO_QUERY_COLUMNS)
            names=[c[0] for c in cursor.description]
            if len(set(names))!=len(names):raise ValueError(C.DATABASE_ERR_DUPLICATE_RESULT_COLUMNS)
            for row in cursor:yield dict(zip(names,row))

    def execute_many(self,sql,parameters):
        """Apply a trusted parameter stream without materializing it."""
        self._writable()
        with closing(self._db.executemany(sql,parameters)) as cursor:return cursor.rowcount

    def filter_page(self, *, projection, fields, where=C.DATABASE_EMPTY_TEXT, order, select=C.DATABASE_WILDCARD,
                    base_params=(), limit=None, offset=0):
        """Untrusted WHERE expression over a trusted application projection.
        The projection must expose ONLY the supplied fields.
        """
        if self.write:raise PermissionError(C.DATABASE_ERR_FILTER_REQUIRES_READ)
        fetch_limit=Database.fetch_limit(limit,extra=1)
        if type(offset) is not int or offset<0:raise ValueError(C.DATABASE_ERR_INVALID_OFFSET)
        expression=_validate_where(where,fields)
        self._db.create_function(C.DATABASE_SQL_CASEFOLD_FUNCTION,1,casefold,deterministic=True)
        try:
            rows=self.query(C.DATABASE_SQL_FILTER_PAGE.format(select=select, projection=projection, expression=expression, order=order),(*base_params,fetch_limit,offset))
        except (sqlite3.Error,OverflowError) as error:
            raise ValueError(C.DATABASE_ERR_WHERE_EVALUATION_FAILED+str(error)) from error
        items,next_offset=Database.page_rows(rows,limit,offset)
        return {C.DATABASE_FIELD_MATCHES:items,**continuation(next_offset,limit)}

    def execute(self, sql, parameters=()):
        """Advanced trusted write SQL. Do not issue transaction-control statements;
        the transaction context owns commit/rollback. Returns row count and ID.
        """
        self._writable()
        with closing(self._db.execute(sql,parameters)) as cursor:
            return {C.DATABASE_FIELD_ROWCOUNT:cursor.rowcount,C.DATABASE_FIELD_LASTROWID:cursor.lastrowid}

    @staticmethod
    def _where(where, comparisons=()):
        q=Database.identifier
        if where is None:where={}
        if not isinstance(where,Mapping):raise TypeError(C.DATABASE_ERR_WHERE_MUST_BE_A_MAPPING)
        clauses=[];values=[]
        for name,value in where.items():
            clauses.append(q(name)+(C.DATABASE_SQL_IS_NULL if value is None else C.DATABASE_SQL_EQUALS_PARAMETER))
            if value is not None:values.append(value)
        for name,operator,value in comparisons:
            if operator not in (C.DATABASE_OP_LESS,C.DATABASE_OP_LESS_OR_EQUAL,C.DATABASE_OP_GREATER,C.DATABASE_OP_GREATER_OR_EQUAL,C.DATABASE_OP_NOT_EQUAL,C.DATABASE_EQUALS):
                raise ValueError(C.DATABASE_ERR_INVALID_COMPARISON_OPERATOR)
            clauses.append(q(name)+C.DATABASE_SPACE+operator+C.DATABASE_SQL_PARAMETER_SUFFIX)
            values.append(value)
        return (C.DATABASE_SQL_WHERE_PREFIX+C.DATABASE_SQL_AND_SEPARATOR.join(clauses) if clauses else C.DATABASE_EMPTY_TEXT),values

    def select(self, table, *, where=None, columns=None, order_by=(), limit=None, offset=0):
        """Equality/NULL selection; order_by is [(column, 'asc'/'desc')].
        No default row cap. Complex joins/filters use query().
        """
        q=Database.identifier
        projection=C.DATABASE_WILDCARD if columns is None else C.DATABASE_COMMA_SPACE.join(q(c) for c in columns)
        if not projection:raise ValueError(C.DATABASE_ERR_EMPTY_PROJECTION)
        suffix,params=self._where(where)
        sql=C.DATABASE_SQL_SELECT_PREFIX+projection+C.DATABASE_SQL_FROM_SEPARATOR+q(table)+suffix
        order=[]
        for col,direction in order_by:
            direction=direction.upper()
            if direction not in (C.DATABASE_SQL_ASC,C.DATABASE_SQL_DESC):raise ValueError(C.DATABASE_ERR_INVALID_SORT_DIRECTION)
            order.append(q(col)+C.DATABASE_SPACE+direction)
        if order:sql+=C.DATABASE_SQL_ORDER_BY_PREFIX+C.DATABASE_COMMA_SPACE.join(order)
        for value in (offset,) if limit is None else (offset,limit):
            if type(value) is not int or value<0:raise ValueError(C.DATABASE_ERR_INVALID_LIMIT_OR_OFFSET)
        if limit is not None or offset:
            sql+=C.DATABASE_SQL_LIMIT_OFFSET;params.extend([-1 if limit is None else limit,offset])
        return self.query(sql,params)

    def count(self, table, *, where=None):
        suffix,params=self._where(where)
        return self.query(C.DATABASE_SQL_COUNT_PREFIX+Database.identifier(table)+suffix,params)[0][C.DATABASE_FIELD_COUNT]

    def one(self, table, **options):
        """First matching row or None; specify order when first has meaning."""
        options[C.DATABASE_ARG_LIMIT]=1
        rows=self.select(table,**options)
        return rows[0] if rows else None

    def insert(self, table, values):
        self._writable()
        q=Database.identifier
        if not values:return self.execute(C.DATABASE_SQL_INSERT_PREFIX+q(table)+C.DATABASE_SQL_DEFAULT_VALUES)[C.DATABASE_FIELD_LASTROWID]
        names=list(values)
        sql=C.DATABASE_SQL_INSERT_PREFIX+q(table)+C.DATABASE_SPACE_OPEN_PAREN+C.DATABASE_COMMA_SPACE.join(map(q,names))+C.DATABASE_SQL_INSERT_VALUES_SEPARATOR+C.DATABASE_COMMA_SPACE.join(C.DATABASE_QUESTION_MARK for _ in names)+C.DATABASE_CLOSE_PAREN
        return self.execute(sql,[values[n] for n in names])[C.DATABASE_FIELD_LASTROWID]

    def update(self, table, values, *, where=None, all_rows=False):
        self._writable()
        if not values:raise ValueError(C.DATABASE_ERR_EMPTY_UPDATE)
        suffix,params=self._where(where)
        if not suffix and not all_rows:raise ValueError(C.DATABASE_ERR_UNFILTERED_MUTATION)
        q=Database.identifier
        sql=C.DATABASE_SQL_UPDATE_PREFIX+q(table)+C.DATABASE_SQL_SET_SEPARATOR+C.DATABASE_COMMA_SPACE.join(q(n)+C.DATABASE_SQL_EQUALS_PARAMETER for n in values)+suffix
        return self.execute(sql,list(values.values())+params)[C.DATABASE_FIELD_ROWCOUNT]

    def delete(self, table, *, where=None, comparisons=(), all_rows=False):
        self._writable()
        suffix,params=self._where(where,comparisons)
        if not suffix and not all_rows:raise ValueError(C.DATABASE_ERR_UNFILTERED_MUTATION)
        return self.execute(C.DATABASE_SQL_DELETE_PREFIX+Database.identifier(table)+suffix,params)[C.DATABASE_FIELD_ROWCOUNT]

    @staticmethod
    def _literal(value):
        if value is None:return C.DATABASE_SQL_NULL
        if isinstance(value,bool):return str(int(value))
        if isinstance(value,int):return str(value)
        if isinstance(value,float) and math.isfinite(value):return repr(value)
        if isinstance(value,bytes):return C.DATABASE_SQL_BLOB_PREFIX+value.hex()+C.DATABASE_SINGLE_QUOTE
        if isinstance(value,str) and C.DATABASE_NUL not in value:return C.DATABASE_SINGLE_QUOTE+value.replace(C.DATABASE_SINGLE_QUOTE,C.DATABASE_ESCAPED_SINGLE_QUOTE)+C.DATABASE_SINGLE_QUOTE
        raise ValueError(C.DATABASE_ERR_UNSUPPORTED_DEFAULT_LITERAL)

    @classmethod
    def _column(cls, name, spec):
        """Structured schema. type/check/default_sql/constraints are trusted
        SQLite declarations, not untrusted input. Identifiers are quoted.
        """
        if isinstance(spec,str):spec={C.DATABASE_FIELD_TYPE:spec}
        q=Database.identifier
        parts=[q(name)]
        if spec.get(C.DATABASE_FIELD_TYPE):parts.append(spec[C.DATABASE_FIELD_TYPE])
        if spec.get(C.DATABASE_FIELD_PRIMARY_KEY):parts.append(C.DATABASE_SQL_PRIMARY_KEY)
        if spec.get(C.DATABASE_FIELD_NOT_NULL):parts.append(C.DATABASE_SQL_NOT_NULL)
        if spec.get(C.DATABASE_FIELD_UNIQUE):parts.append(C.DATABASE_SQL_UNIQUE)
        if C.DATABASE_FIELD_DEFAULT in spec and C.DATABASE_FIELD_DEFAULT_SQL in spec:raise ValueError(C.DATABASE_ERR_CONFLICTING_DEFAULTS)
        if C.DATABASE_FIELD_DEFAULT in spec:parts.extend((C.DATABASE_SQL_DEFAULT,cls._literal(spec[C.DATABASE_FIELD_DEFAULT])))
        if C.DATABASE_FIELD_DEFAULT_SQL in spec:parts.extend((C.DATABASE_SQL_DEFAULT,spec[C.DATABASE_FIELD_DEFAULT_SQL]))
        if C.DATABASE_FIELD_REFERENCES in spec:
            table,column=spec[C.DATABASE_FIELD_REFERENCES]
            parts.append(C.DATABASE_SQL_REFERENCES_PREFIX+q(table)+C.DATABASE_OPEN_PAREN+q(column)+C.DATABASE_CLOSE_PAREN)
        if C.DATABASE_FIELD_CHECK in spec:
            check=spec[C.DATABASE_FIELD_CHECK]
            if isinstance(check,Mapping):
                check=q(check[C.DATABASE_FIELD_FUNCTION])+C.DATABASE_OPEN_PAREN+C.DATABASE_COMMA_SPACE.join(q(c) for c in check[C.DATABASE_FIELD_COLUMNS])+C.DATABASE_CLOSE_PAREN
            parts.append(C.DATABASE_SQL_CHECK_PREFIX+check+C.DATABASE_CLOSE_PAREN)
        return C.DATABASE_SPACE.join(parts)

    def create_table(self, table, columns, *, constraints=(), primary_key=(), if_not_exists=True):
        self._writable()
        definitions=[self._column(n,s) for n,s in columns.items()]+list(constraints)
        if primary_key:definitions.append(C.DATABASE_SQL_COMPOSITE_KEY_PREFIX+C.DATABASE_COMMA_SPACE.join(map(Database.identifier,primary_key))+C.DATABASE_CLOSE_PAREN)
        self.execute(C.DATABASE_SQL_CREATE_TABLE_PREFIX+(C.DATABASE_SQL_IF_NOT_EXISTS if if_not_exists else C.DATABASE_EMPTY_TEXT)+
            Database.identifier(table)+C.DATABASE_SPACE_OPEN_PAREN+C.DATABASE_COMMA_SPACE.join(definitions)+C.DATABASE_CLOSE_PAREN)

    def add_column(self, table, name, spec):
        self._writable()
        self.execute(C.DATABASE_SQL_ALTER_TABLE_PREFIX+Database.identifier(table)+C.DATABASE_SQL_ADD_COLUMN_SEPARATOR+self._column(name,spec))

    def columns(self, table):
        return self.query(C.DATABASE_SQL_TABLE_XINFO,(table,))

    def inspect(self):
        entries=self.query(C.DATABASE_SQL_SCHEMA_LIST)
        for entry in entries:
            if entry[C.DATABASE_FIELD_TYPE] in (C.DATABASE_SCHEMA_TABLE,C.DATABASE_SCHEMA_VIEW):
                entry[C.DATABASE_FIELD_COLUMNS]=self.columns(entry[C.DATABASE_FIELD_NAME])
        return entries

    def verify(self, *, foreign_keys=True):
        integrity=self.query(C.DATABASE_SQL_INTEGRITY_CHECK)
        if len(integrity)!=1 or next(iter(integrity[0].values()))!=C.DATABASE_INTEGRITY_OK:
            raise ValueError(C.DATABASE_ERR_INTEGRITY_CHECK)
        if foreign_keys and self.query(C.DATABASE_SQL_FOREIGN_KEY_CHECK):
            raise ValueError(C.DATABASE_ERR_FOREIGN_KEY_CHECK)
        return True


# Reused, application-independent WHERE validation from the established shared implementation.


def casefold(value):
    return value.casefold() if isinstance(value, str) else value


def check_expression(where, fields):
    """Check statement boundaries before SQLite parses the expression."""
    if not isinstance(where, str):
        raise ValueError(C.DATABASE_ERR_WHERE_EXPRESSION_TYPE)
    s = where.strip() or C.DATABASE_SQL_TRUE_EXPRESSION
    depth = 0
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == C.DATABASE_SINGLE_QUOTE:
            i += 1
            while i < len(s):
                if s[i] == C.DATABASE_SINGLE_QUOTE:
                    if i + 1 < len(s) and s[i+1] == C.DATABASE_SINGLE_QUOTE:
                        i += 2
                        continue
                    break
                i += 1
            if i == len(s):
                raise ValueError(C.DATABASE_ERR_UNCLOSED_SQL_STRING_LITERAL)
        elif ch == C.DATABASE_DOUBLE_QUOTE:
            end = s.find(C.DATABASE_DOUBLE_QUOTE, i+1)
            if end < 0 or s[i+1:end].lower() not in fields:
                raise ValueError(C.DATABASE_ERR_WHERE_IDENTIFIER_QUOTING)
            i = end
        elif ch in C.DATABASE_FORBIDDEN_EXPRESSION_CHARACTERS or s[i:i+2] in (C.DATABASE_SQL_LINE_COMMENT, C.DATABASE_SQL_BLOCK_COMMENT):
            raise ValueError(C.DATABASE_ERR_WHERE_FORBIDDEN_SYNTAX)
        elif ch in C.DATABASE_SQL_PARAMETER_PREFIXES:
            raise ValueError(C.DATABASE_ERR_WHERE_PLACEHOLDERS)
        elif ch.isalpha() or ch == C.DATABASE_UNDERSCORE:
            end = i+1
            while end < len(s) and (s[end].isalnum() or s[end]==C.DATABASE_UNDERSCORE):
                end += 1
            word=s[i:end].upper()
            # SQLite may eliminate dead branches before invoking the authorizer.
            # Reject subquery syntax even when it would be optimized away.
            if word in (C.DATABASE_SQL_SELECT_KEYWORD,C.DATABASE_SQL_WITH_KEYWORD,C.DATABASE_SQL_VALUES_KEYWORD,C.DATABASE_SQL_EXISTS_KEYWORD):
                raise ValueError(C.DATABASE_ERR_WHERE_SUBQUERY)
            if word==C.DATABASE_SQL_IN_KEYWORD and not s[end:].lstrip().startswith(C.DATABASE_OPEN_PAREN):
                raise ValueError(C.DATABASE_ERR_IN_LITERAL_LIST)
            i=end-1
        elif ch == C.DATABASE_OPEN_PAREN:
            depth += 1
        elif ch == C.DATABASE_CLOSE_PAREN:
            depth -= 1
            if depth < 0:
                raise ValueError(C.DATABASE_ERR_UNBALANCED_WHERE_PARENTHESES)
        i += 1
    if depth:
        raise ValueError(C.DATABASE_ERR_UNBALANCED_WHERE_PARENTHESES)
    return s


def _validate_where(where, fields):
    """Validate using SQLite itself, against only the documented logical columns."""
    fields = tuple(fields)
    if any(not isinstance(f,str) or not f.isidentifier() for f in fields):raise ValueError(C.DATABASE_ERR_INVALID_EXPOSED_FIELD_NAME)
    expr = check_expression(where, {f.lower() for f in fields})
    with closing(sqlite3.connect(C.DATABASE_IN_MEMORY_DATABASE)) as db:
        db.create_function(C.DATABASE_SQL_CASEFOLD_FUNCTION, 1, casefold, deterministic=True)
        db.execute(C.DATABASE_SQL_FILTER_TABLE_PREFIX + C.DATABASE_COMMA.join(C.DATABASE_DOUBLE_QUOTE + f + C.DATABASE_DOUBLE_QUOTE for f in fields) + C.DATABASE_CLOSE_PAREN)
        selects = 0
        def authorize(action, a, b, database, source):
            nonlocal selects
            if action == sqlite3.SQLITE_SELECT:
                selects += 1
                return sqlite3.SQLITE_OK if selects == 1 else sqlite3.SQLITE_DENY
            if action == sqlite3.SQLITE_READ:
                return sqlite3.SQLITE_OK if a == C.DATABASE_FILTER_TABLE and (not b or b in fields) else sqlite3.SQLITE_DENY
            if action == sqlite3.SQLITE_FUNCTION:
                return sqlite3.SQLITE_OK if (b or a or C.DATABASE_EMPTY_TEXT).lower() in DATABASE_FUNCTIONS else sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_DENY
        db.set_authorizer(authorize)
        try:
            db.execute(C.DATABASE_SQL_VALIDATE_FILTER_PREFIX+expr+C.DATABASE_CLOSE_PAREN).fetchall()
        except (sqlite3.Error, OverflowError) as error:
            raise ValueError(C.DATABASE_ERR_INVALID_WHERE_EXPRESSION+str(error)) from error
    return expr


def continuation(next_offset,limit):
    more=next_offset is not None
    return {C.DATABASE_FIELD_NEXT_OFFSET:next_offset,C.DATABASE_FIELD_MORE_AVAILABLE:more,
            C.DATABASE_FIELD_PAGE_NOTICE: (C.DATABASE_PAGE_MORE_NOTICE.format(next_offset=next_offset)
                            if more else C.DATABASE_PAGE_END_NOTICE)}


