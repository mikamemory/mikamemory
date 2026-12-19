"""Application-independent credentials, authorization and opaque grant lifecycle.

Uses standard-library crypto plus the generic Database and Files objects.
Protocol adapters own redirect validation, PKCE, client authentication, HTTP,
consent UI and deployment-specific policy. No credentials or files at import.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import secrets
import time

from Toolbox.Authentication import constants as C
from Toolbox.Database.Database import Database
from Toolbox.Files.Files import Files


from Toolbox.Authentication.constants import (
    AUTHENTICATION_PBKDF2_ITERATIONS, AUTHENTICATION_MIN_PASSWORD_CHARS, AUTHENTICATION_SECRET_BYTES,
    AUTHENTICATION_GRANT_TABLE, AUTHENTICATION_SALT_BYTES,
)

class Authentication:
    """Reusable credential and grant mechanisms; application supplies policy."""

    @staticmethod
    def password_document(password, *, iterations=AUTHENTICATION_PBKDF2_ITERATIONS, min_chars=AUTHENTICATION_MIN_PASSWORD_CHARS, max_chars=None):
        """PBKDF2-HMAC-SHA256 with a fresh random salt and stored work factor."""
        if not isinstance(password,str) or len(password)<min_chars or (
                max_chars is not None and len(password)>max_chars):
            raise ValueError(C.AUTHENTICATION_ERR_PASSWORD_LENGTH)
        if type(iterations) is not int or iterations<1:
            raise ValueError(C.AUTHENTICATION_ERR_WORK_FACTOR)
        salt=secrets.token_bytes(AUTHENTICATION_SALT_BYTES)
        return {C.AUTHENTICATION_FIELD_SALT:base64.b64encode(salt).decode(C.AUTHENTICATION_ASCII_ENCODING),
                C.AUTHENTICATION_FIELD_ITERATIONS:iterations,
                C.AUTHENTICATION_FIELD_DIGEST:hashlib.pbkdf2_hmac(C.AUTHENTICATION_HASH_ALGORITHM,password.encode(),salt,iterations).hex()}

    @staticmethod
    def verify_password(password, document, *, max_chars=None):
        if not isinstance(password,str) or (max_chars is not None and len(password)>max_chars):
            return False
        try:
            salt=base64.b64decode(document[C.AUTHENTICATION_FIELD_SALT],validate=True)
            iterations=document[C.AUTHENTICATION_FIELD_ITERATIONS]
            digest=bytes.fromhex(document[C.AUTHENTICATION_FIELD_DIGEST])
            if type(iterations) is not int or iterations<1 or not salt or len(digest)!=C.AUTHENTICATION_DIGEST_BYTES:
                return False
            calculated=hashlib.pbkdf2_hmac(C.AUTHENTICATION_HASH_ALGORITHM,password.encode(),salt,iterations)
            return hmac.compare_digest(calculated,digest)
        except (KeyError,TypeError,ValueError,OverflowError):
            return False

    @staticmethod
    def password_file(path, *, files=None, iterations=AUTHENTICATION_PBKDF2_ITERATIONS, min_chars=AUTHENTICATION_MIN_PASSWORD_CHARS,
                      max_chars=None, prepare=None, after_publish=None):
        """Single credential document; permissions/ACLs and setup policy supplied
        by the caller. Atomic create never overwrites an existing credential.
        """
        return _PasswordFile(path,files=files or Files(),iterations=iterations,
            min_chars=min_chars,max_chars=max_chars,prepare=prepare,after_publish=after_publish)

    @staticmethod
    def require_scopes(granted, required):
        if granted is None or not set(required).issubset(granted):
            raise PermissionError(C.AUTHENTICATION_ERR_INSUFFICIENT_PERMISSION)

    @staticmethod
    def secret(nbytes=AUTHENTICATION_SECRET_BYTES):
        return secrets.token_urlsafe(nbytes)

    @staticmethod
    def grants(database, *, namespace, table=AUTHENTICATION_GRANT_TABLE, clock=time.time,
               prepare=True, exclusive_table=False, purge_on_write=False):
        """Isolate grants by namespace, issuer and kind. Existing compatible
        tables can be used without migrating credentials.
        """
        return _GrantStore(database,namespace=namespace,table=table,clock=clock,prepare=prepare,
                           exclusive_table=exclusive_table,purge_on_write=purge_on_write)


class _PasswordFile:
    def __init__(self,path,*,files,iterations,min_chars,max_chars,prepare,after_publish):
        self.files=files
        self.path=files.select(path)
        # Keep the caller's path for rooted Files instances.
        self._name=path
        self.iterations=iterations
        self.min_chars=min_chars
        self.max_chars=max_chars
        self.prepare=prepare
        self.after_publish=after_publish

    def configured(self):
        return self.files.exists(self._name)

    def create(self,password):
        document=Authentication.password_document(password,iterations=self.iterations,
            min_chars=self.min_chars,max_chars=self.max_chars)
        if self.prepare:self.prepare()
        self.files.write_json(self._name,document,parents=True)
        if self.after_publish:self.after_publish(self.path)

    def change(self,password):
        """Replace an existing password verifier; caller authorizes the operation."""
        if not self.configured():raise ValueError(C.AUTHENTICATION_ERR_PASSWORD_NOT_CONFIGURED)
        document=Authentication.password_document(password,iterations=self.iterations,
            min_chars=self.min_chars,max_chars=self.max_chars)
        if self.prepare:self.prepare()
        self.files.write_json(self._name,document,replace=True)
        if self.after_publish:self.after_publish(self.path)

    def check(self,password):
        try:
            if not self.configured():return False
            document=self.files.read_json(self._name)
            return Authentication.verify_password(password,document,max_chars=self.max_chars)
        except (OSError,ValueError,TypeError):
            return False


class _GrantStore:
    """Persistent opaque credentials. Bearer secrets are hashed, not stored.

    Payloads are caller data: never include bearer tokens or passwords in them.
    Confidential client-registration data may require plaintext at rest; protect
    the database and backups with caller-owned filesystem permissions.
    """
    def __init__(self,database,*,namespace,table,clock,prepare,exclusive_table,purge_on_write):
        if not isinstance(namespace,str) or not namespace:raise ValueError(C.AUTHENTICATION_ERR_NAMESPACE_REQUIRED)
        Database.identifier(table)
        self.db=database;self.namespace=namespace;self.table=table;self.clock=clock
        self.exclusive_table=exclusive_table
        self.purge_on_write=purge_on_write
        if prepare:self.prepare()

    def prepare(self):
        schema=C.AUTHENTICATION_SCHEMA
        def ensure(tx):
            entries=tx.inspect()
            tables={r[C.AUTHENTICATION_FIELD_NAME] for r in entries if r[C.AUTHENTICATION_FIELD_TYPE]==C.AUTHENTICATION_SCHEMA_TABLE}
            if self.exclusive_table and tables and tables!={self.table}:
                raise ValueError(C.AUTHENTICATION_ERR_UNEXPECTED_TABLES)
            if tables and self.table not in tables:
                raise ValueError(C.AUTHENTICATION_ERR_GRANT_TABLE_MISSING)
            if self.table in tables:
                cols=tx.columns(self.table)
                if [r[C.AUTHENTICATION_FIELD_NAME] for r in cols]!=list(schema) or [r[C.AUTHENTICATION_FIELD_PRIMARY_KEY] for r in cols]!=C.AUTHENTICATION_PRIMARY_KEY_POSITIONS:
                    raise ValueError(C.AUTHENTICATION_ERR_INCOMPATIBLE_GRANT_TABLE)
                if any(r[C.AUTHENTICATION_FIELD_TYPE]==C.AUTHENTICATION_SCHEMA_TRIGGER and (self.exclusive_table or r[C.AUTHENTICATION_FIELD_TABLE_NAME]==self.table) for r in entries):
                    raise ValueError(C.AUTHENTICATION_ERR_UNEXPECTED_TRIGGER)
            tx.create_table(self.table,schema,primary_key=C.AUTHENTICATION_PRIMARY_KEY)
        if self.db.path is not None and not self.db.files.exists(self.db.path):
            try:self.db.create(initialize=ensure,parents=True)
            except FileExistsError:pass
        with self.db.transaction(True) as tx:ensure(tx)

    @staticmethod
    def auth_key(issuer,token):
        if not isinstance(issuer,str) or not isinstance(token,str) or C.AUTHENTICATION_GRANT_ID_SEPARATOR in issuer or C.AUTHENTICATION_GRANT_ID_SEPARATOR in token:
            raise ValueError(C.AUTHENTICATION_ERR_GRANT_IDENTITY)
        return hashlib.sha256((issuer+C.AUTHENTICATION_GRANT_ID_SEPARATOR+token).encode()).hexdigest()

    def _where(self,kind,handle,namespace=None):
        return {C.AUTHENTICATION_COL_SERVICE:self.namespace if namespace is None else namespace,
                C.AUTHENTICATION_COL_KIND:kind,C.AUTHENTICATION_COL_HANDLE:handle}

    def _put(self,tx,kind,handle,payload,expires):
        if not isinstance(expires,(int,float)) or math.isnan(expires):
            raise ValueError(C.AUTHENTICATION_ERR_EXPIRY)
        where=self._where(kind,handle)
        values={C.AUTHENTICATION_COL_PAYLOAD:json.dumps(payload,ensure_ascii=False,allow_nan=False),C.AUTHENTICATION_COL_EXPIRES:expires}
        if tx.update(self.table,values,where=where)==0:
            tx.insert(self.table,{**where,**values})

    def _get(self,tx,kind,handle,*,consume=False,now=None):
        where=self._where(kind,handle)
        row=tx.one(self.table,where=where)
        if row is None:return None
        if consume:tx.delete(self.table,where=where)
        return json.loads(row[C.AUTHENTICATION_COL_PAYLOAD]) if row[C.AUTHENTICATION_COL_EXPIRES]>(self.clock() if now is None else now) else None

    def auth_put(self,kind,issuer,token,payload,expires):
        with self.db.transaction(True) as tx:
            if self.purge_on_write:self._purge(tx)
            self._put(tx,kind,self.auth_key(issuer,token),payload,expires)

    def auth_get(self,kind,issuer,token,consume=False):
        with self.db.transaction(consume) as tx:
            return self._get(tx,kind,self.auth_key(issuer,token),consume=consume)

    def auth_delete(self,kind,issuer,token):
        with self.db.transaction(True) as tx:
            return tx.delete(self.table,where=self._where(kind,self.auth_key(issuer,token)))

    def delete_pair(self,kind,handle):
        with self.db.transaction(True) as tx:
            return self._delete_pair(tx,kind,handle)

    def _delete_pair(self,tx,kind,handle):
        count=tx.delete(self.table,where=self._where(kind,handle))
        return count+tx.delete(self.table,where=self._where(C.AUTHENTICATION_PAIR_PREFIX+kind,handle))

    def _revoke(self,tx,kind,handle):
        # Read pair even if access token has expired. Pair links last through
        # the refresh lifetime, so a revoked expired access token can revoke
        # its still-valid refresh token when the adapter permits that request.
        pair=self._get(tx,C.AUTHENTICATION_PAIR_PREFIX+kind,handle)
        count=self._delete_pair(tx,kind,handle)
        if pair:
            other=C.AUTHENTICATION_KIND_ACCESS if kind==C.AUTHENTICATION_KIND_REFRESH else C.AUTHENTICATION_KIND_REFRESH
            count+=self._delete_pair(tx,other,pair[C.AUTHENTICATION_FIELD_OTHER_HASH])
        return count

    def auth_revoke_pair(self,kind,issuer,token):
        if kind not in (C.AUTHENTICATION_KIND_ACCESS,C.AUTHENTICATION_KIND_REFRESH):raise ValueError(C.AUTHENTICATION_ERR_TOKEN_KIND)
        with self.db.transaction(True) as tx:return self._revoke(tx,kind,self.auth_key(issuer,token))

    def _issue(self,tx,issuer,claims,access_seconds,refresh_seconds,now):
        if not all(type(v) in (int,float) and math.isfinite(v) and v>0
                   for v in (access_seconds,refresh_seconds)):
            raise ValueError(C.AUTHENTICATION_ERR_TOKEN_LIFETIME)
        if self.purge_on_write:self._purge(tx)
        access,refresh=Authentication.secret(),Authentication.secret()
        ah,rh=self.auth_key(issuer,access),self.auth_key(issuer,refresh)
        ae,re=now+access_seconds,now+refresh_seconds
        self._put(tx,C.AUTHENTICATION_KIND_ACCESS,ah,{**claims,C.AUTHENTICATION_FIELD_EXPIRES_AT:ae},ae)
        self._put(tx,C.AUTHENTICATION_KIND_REFRESH,rh,{**claims,C.AUTHENTICATION_FIELD_EXPIRES_AT:re},re)
        pair_expiry=max(ae,re)
        self._put(tx,C.AUTHENTICATION_KIND_PAIR_ACCESS,ah,{C.AUTHENTICATION_FIELD_OTHER_HASH:rh},pair_expiry)
        self._put(tx,C.AUTHENTICATION_KIND_PAIR_REFRESH,rh,{C.AUTHENTICATION_FIELD_OTHER_HASH:ah},pair_expiry)
        return {C.AUTHENTICATION_FIELD_ACCESS_TOKEN:access,C.AUTHENTICATION_FIELD_REFRESH_TOKEN:refresh,C.AUTHENTICATION_FIELD_EXPIRES_IN:access_seconds}

    def issue_pair(self,issuer,claims,*,access_seconds,refresh_seconds):
        with self.db.transaction(True) as tx:
            return self._issue(tx,issuer,claims,access_seconds,refresh_seconds,int(self.clock()))

    def exchange_code(self,issuer,code,*,client_id,access_seconds,refresh_seconds):
        """Consume once and issue atomically. Adapter validates PKCE, redirect
        URI and client authentication before invoking this operation.
        """
        key=self.auth_key(issuer,code)
        with self.db.transaction(True) as tx:
            now=int(self.clock())
            data=self._get(tx,C.AUTHENTICATION_KIND_CODE,key)
            if not data or data.get(C.AUTHENTICATION_FIELD_CLIENT_ID)!=client_id:return None
            self._get(tx,C.AUTHENTICATION_KIND_CODE,key,consume=True)
            claims={k:data[k] for k in C.AUTHENTICATION_CODE_CLAIMS if k in data}
            return self._issue(tx,issuer,claims,access_seconds,refresh_seconds,now)

    def rotate_pair(self,issuer,refresh,*,client_id,scopes,access_seconds,refresh_seconds):
        """Validate binding and narrowing, revoke old pair and issue in one
        transaction. Concurrent replay cannot issue two successors.
        """
        handle=self.auth_key(issuer,refresh)
        scopes=list(scopes)
        with self.db.transaction(True) as tx:
            data=self._get(tx,C.AUTHENTICATION_KIND_REFRESH,handle)
            if not data or data.get(C.AUTHENTICATION_FIELD_CLIENT_ID)!=client_id or not set(scopes).issubset(data.get(C.AUTHENTICATION_FIELD_SCOPES,())):
                return None
            claims={k:v for k,v in data.items() if k!=C.AUTHENTICATION_FIELD_EXPIRES_AT}
            claims[C.AUTHENTICATION_FIELD_SCOPES]=scopes
            self._revoke(tx,C.AUTHENTICATION_KIND_REFRESH,handle)
            return self._issue(tx,issuer,claims,access_seconds,refresh_seconds,int(self.clock()))

    def lookup_handle(self,namespace,kind,handle):
        """Explicit cross-namespace lookup for caller-approved shared metadata."""
        with self.db.transaction() as tx:
            row=tx.one(self.table,where=self._where(kind,handle,namespace))
            return json.loads(row[C.AUTHENTICATION_COL_PAYLOAD]) if row and row[C.AUTHENTICATION_COL_EXPIRES]>self.clock() else None

    def purge_expired(self):
        """Optional maintenance, not a hidden per-write full-table scan."""
        with self.db.transaction(True) as tx:return self._purge(tx)

    def _purge(self,tx):
        return tx.delete(self.table,where={C.AUTHENTICATION_COL_SERVICE:self.namespace},
                         comparisons=[(C.AUTHENTICATION_COL_EXPIRES,C.AUTHENTICATION_OP_LESS_OR_EQUAL,self.clock())])

    def revoke_authorizations(self,*,preserve_client_id=None):
        """Revoke authorization state, not client registrations. Optionally keep one preauthorized client."""
        with self.db.transaction(True) as tx:
            count=0
            for row in tx.select(self.table,where={C.AUTHENTICATION_COL_SERVICE:self.namespace}):
                kind=row[C.AUTHENTICATION_COL_KIND]
                if kind not in (C.AUTHENTICATION_KIND_PENDING,C.AUTHENTICATION_KIND_CODE,C.AUTHENTICATION_KIND_ACCESS,C.AUTHENTICATION_KIND_REFRESH):continue
                payload=json.loads(row[C.AUTHENTICATION_COL_PAYLOAD])
                if preserve_client_id is not None and payload.get(C.AUTHENTICATION_FIELD_CLIENT_ID)==preserve_client_id:continue
                if kind in (C.AUTHENTICATION_KIND_ACCESS,C.AUTHENTICATION_KIND_REFRESH):count+=self._revoke(tx,kind,row[C.AUTHENTICATION_COL_HANDLE])
                else:count+=tx.delete(self.table,where=self._where(kind,row[C.AUTHENTICATION_COL_HANDLE]))
            return count

    def revoke_namespace(self):
        with self.db.transaction(True) as tx:
            return tx.delete(self.table,where={C.AUTHENTICATION_COL_SERVICE:self.namespace})
