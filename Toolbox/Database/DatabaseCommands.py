"""Bounded SQLite command batches for a caller-authorized single database.
No ATTACH, DETACH, external file operations, extension loading or user-controlled
transaction boundaries. Trusted caller owns path/sidecar locking and authorization.
Not a general SQL sandbox or defense against hostile SQLite engine extensions.
"""

from Toolbox.Database import constants as C
from contextlib import closing
import base64,json,sqlite3,time

def command_batch(database,statements,*,write=False,max_rows=None,max_result_bytes=None,
                  max_value_bytes=None,seconds):
    if not isinstance(statements,list) or not statements or any(not isinstance(s,str) or not s.strip() or C.DATABASE_NUL in s for s in statements):
        raise ValueError(C.DATABASE_ERR_EMPTY_SQL_BATCH)
    if any(n is not None and (type(n) is not int or n<1) for n in (max_rows,max_result_bytes,max_value_bytes)) or type(seconds) is not int or seconds<1:
        raise ValueError(C.DATABASE_ERR_INVALID_EXECUTION_POLICY)
    remaining=max_result_bytes
    results=[]
    deadline=time.monotonic()+seconds
    with closing(database._connect(write)) as db:
        db.execute(C.DATABASE_SQL_UNTRUSTED_SCHEMA)
        db.execute(C.DATABASE_SQL_TEMP_MEMORY)
        if max_value_bytes is not None:db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,max_value_bytes)
        db.set_progress_handler(lambda:int(time.monotonic()>=deadline),1000)
        db.execute(C.DATABASE_SQL_BEGIN_WRITE if write else C.DATABASE_SQL_BEGIN_READ)
        def authorize(action,first,second,dbname,trigger):
            if action in (sqlite3.SQLITE_ATTACH,sqlite3.SQLITE_DETACH,sqlite3.SQLITE_TRANSACTION,sqlite3.SQLITE_SAVEPOINT):
                return sqlite3.SQLITE_DENY
            if action==sqlite3.SQLITE_PRAGMA:
                # Introspection only, including the argument to table_info.
                allowed={C.DATABASE_PRAGMA_TABLE_INFO,C.DATABASE_PRAGMA_TABLE_XINFO,C.DATABASE_PRAGMA_INDEX_LIST,C.DATABASE_PRAGMA_INDEX_INFO,C.DATABASE_PRAGMA_INDEX_XINFO,C.DATABASE_PRAGMA_FOREIGN_KEY_LIST,
                         C.DATABASE_PRAGMA_DATABASE_LIST,C.DATABASE_PRAGMA_COMPILE_OPTIONS,C.DATABASE_PRAGMA_INTEGRITY_CHECK,C.DATABASE_PRAGMA_QUICK_CHECK,C.DATABASE_PRAGMA_FOREIGN_KEY_CHECK,
                         C.DATABASE_PRAGMA_USER_VERSION,C.DATABASE_PRAGMA_SCHEMA_VERSION,C.DATABASE_PRAGMA_PAGE_COUNT,C.DATABASE_PRAGMA_FREELIST_COUNT}
                if (first or C.DATABASE_EMPTY_TEXT).casefold() not in allowed or (second is not None and (first or C.DATABASE_EMPTY_TEXT).casefold() in
                    {C.DATABASE_PRAGMA_USER_VERSION,C.DATABASE_PRAGMA_SCHEMA_VERSION,C.DATABASE_PRAGMA_PAGE_COUNT,C.DATABASE_PRAGMA_FREELIST_COUNT,C.DATABASE_PRAGMA_DATABASE_LIST,C.DATABASE_PRAGMA_COMPILE_OPTIONS}):
                    return sqlite3.SQLITE_DENY
            if action==sqlite3.SQLITE_FUNCTION and (second or C.DATABASE_EMPTY_TEXT).casefold() in {C.DATABASE_SQL_LOAD_EXTENSION_FUNCTION,C.DATABASE_SQL_READFILE_FUNCTION,C.DATABASE_SQL_WRITEFILE_FUNCTION,C.DATABASE_SQL_FTS3_TOKENIZER_FUNCTION}:
                return sqlite3.SQLITE_DENY
            if action in (sqlite3.SQLITE_CREATE_VTABLE,sqlite3.SQLITE_DROP_VTABLE):
                if (second or C.DATABASE_EMPTY_TEXT).casefold() not in {C.DATABASE_VTABLE_FTS3,C.DATABASE_VTABLE_FTS4,C.DATABASE_VTABLE_FTS5,C.DATABASE_VTABLE_RTREE,C.DATABASE_VTABLE_RTREE_I32}:
                    return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK
        db.set_authorizer(authorize)
        try:
            for sql in statements:
                if time.monotonic()>=deadline:raise TimeoutError(C.DATABASE_ERR_SQL_DEADLINE_REACHED)
                before=db.total_changes
                with closing(db.execute(sql)) as cursor:
                    if cursor.description is None:
                        results.append({C.DATABASE_FIELD_CHANGES:db.total_changes-before})
                        continue
                    columns=[c[0] for c in cursor.description];rows=[];truncated=False
                    for row in cursor:
                        if max_rows is not None and len(rows)>=max_rows:
                            truncated=True
                            break
                        values=[{C.DATABASE_BASE64_ENCODING:base64.b64encode(v).decode(C.DATABASE_ASCII_ENCODING)} if isinstance(v,bytes) else v for v in row]
                        if remaining is not None:
                            size=len(json.dumps(values,ensure_ascii=True))
                            if size>remaining:
                                truncated=True
                                break
                            remaining-=size
                        rows.append(values)
                    results.append({C.DATABASE_FIELD_COLUMNS:columns,C.DATABASE_FIELD_ROWS:rows,C.DATABASE_FIELD_TRUNCATED:truncated,
                                    C.DATABASE_FIELD_LIMIT_NOTICE:C.DATABASE_RESULT_BOUND_NOTICE if truncated else None})
            db.set_authorizer(None)
            db.commit()
        except BaseException:
            db.set_authorizer(None)
            db.rollback()
            raise
    return results
