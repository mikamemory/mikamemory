"""Independent filesystem toolbox. Standard library only.

Paths and callbacks are trusted application inputs. Optional root/link and
read-only checks are useful policy guards, not a race-proof filesystem sandbox.
For hostile filesystem trees, supply an appropriate handle-checked reader and
use an OS-enforced write boundary. No application-specific exclusions or limits.
"""
from __future__ import annotations

from Toolbox.Files import constants as C

import errno
import fnmatch
import hashlib
import json
import mimetypes
import os
import shutil
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path,PureWindowsPath


from Toolbox.Files.constants import FILES_IO_CHUNK_BYTES

from Toolbox.Files.constants import FILES_STAGE_PREFIX

class FileLimitError(ValueError):
    """The caller's explicit read limit was exceeded."""


class Files:
    """Select paths, read/write/stream, discover files and publish atomically."""

    def __init__(self, root=None, *, readonly=False, follow_links=None,
                 path_policy=None, reader=None):
        self.root=Path(root).expanduser().absolute() if root is not None else None
        self.readonly=readonly
        self.follow_links=(root is None) if follow_links is None else follow_links
        self.path_policy=path_policy
        self.reader=reader
        if self.root is not None:
            if not self.root.is_dir():raise NotADirectoryError(self.root)
            if not self.follow_links and self._linked(self.root):
                raise ValueError(C.FILES_ERR_LINKED_ROOT)

    @staticmethod
    def top_level_folder(relative):
        parts=PureWindowsPath(relative).parts
        return parts[0] if len(parts)>1 else None

    @staticmethod
    def _linked(path):
        try:
            info=path.lstat()
        except FileNotFoundError:
            return False
        return stat.S_ISLNK(info.st_mode) or bool(
            getattr(info,C.FILES_FILE_ATTRIBUTES_FIELD,0)&getattr(stat,C.FILES_REPARSE_POINT_ATTRIBUTE,0))

    def select(self, path, *, write=False):
        if write and self.readonly:raise PermissionError(C.FILES_ERR_READ_ONLY)
        p=Path(path).expanduser()
        if self.root is not None:
            if p.is_absolute() or p.anchor or C.FILES_PARENT_DIRECTORY in p.parts:
                raise ValueError(C.FILES_ERR_RELATIVE_PATH_REQUIRED)
            p=self.root/p
        p=p.absolute()
        if not self.follow_links:
            for part in (*reversed(p.parents),p):
                if self._linked(part):raise ValueError(C.FILES_ERR_LINKED_PATH)
        if self.root is not None and not p.resolve().is_relative_to(self.root.resolve()):
            raise ValueError(C.FILES_ERR_OUTSIDE_ROOT)
        if self.path_policy is not None:
            # Policy is a validator, not a path rewrite.
            self.path_policy(p,write)
        return p

    def open(self, path, mode=C.FILES_BINARY_READ_MODE, *, encoding=None, errors=None):
        write=any(c in mode for c in C.FILES_WRITE_MODE_CHARACTERS)
        p=self.select(path,write=write)
        if self.reader is not None and not write:
            if mode!=C.FILES_BINARY_READ_MODE:
                raise ValueError(C.FILES_ERR_CUSTOM_READER_BINARY_ONLY)
            return self.reader(path)
        if not write and not p.is_file():raise ValueError(C.FILES_ERR_NOT_REGULAR_FILE)
        return p.open(mode,encoding=encoding,errors=errors)

    def exists(self,path):
        return self.select(path).exists()

    def metadata(self,path):
        p=self.select(path)
        info=p.stat()
        return {C.FILES_FIELD_PATH:p,C.FILES_FIELD_NAME:p.name,C.FILES_FIELD_SIZE:info.st_size,
                C.FILES_FIELD_MODIFIED_NS:info.st_mtime_ns,C.FILES_FIELD_DIRECTORY:p.is_dir(),
                C.FILES_FIELD_MIME_TYPE:mimetypes.guess_type(p.name)[0] or C.FILES_BINARY_MIME_TYPE}

    def read_bytes(self,path,*,max_bytes=None):
        with self.open(path) as f:
            if max_bytes is None:return f.read()
            if type(max_bytes) is not int or max_bytes<0:raise ValueError(C.FILES_ERR_INVALID_BYTE_LIMIT)
            data=f.read(max_bytes+1)
            if len(data)>max_bytes:raise FileLimitError(C.FILES_ERR_READ_BYTE_LIMIT)
            return data

    def read_text(self,path,*,encoding=C.FILES_UTF8_ENCODING,errors=C.FILES_STRICT_DECODING,max_bytes=None,normalize_newlines=False):
        text=self.read_bytes(path,max_bytes=max_bytes).decode(encoding,errors)
        return text.replace(C.FILES_CRLF,C.FILES_LINE_FEED).replace(C.FILES_CARRIAGE_RETURN,C.FILES_LINE_FEED) if normalize_newlines else text

    def read_json(self,path,*,encoding=C.FILES_UTF8_ENCODING,max_bytes=None):
        return json.loads(self.read_text(path,encoding=encoding,max_bytes=max_bytes))

    def read_format(self,path,decoder,*,max_bytes=None):
        """Delegate a selected format to a supplied bytes decoder."""
        return decoder(self.read_bytes(path,max_bytes=max_bytes))

    def chunks(self,path,*,chunk_size=FILES_IO_CHUNK_BYTES):
        if type(chunk_size) is not int or chunk_size<1:raise ValueError(C.FILES_ERR_INVALID_CHUNK_SIZE)
        with self.open(path) as f:
            while chunk:=f.read(chunk_size):yield chunk

    def sha256(self,path,*,chunk_size=FILES_IO_CHUNK_BYTES):
        digest=hashlib.sha256()
        for chunk in self.chunks(path,chunk_size=chunk_size):digest.update(chunk)
        return digest.hexdigest()

    def list(self,directory=C.FILES_DOT,*,recursive=False,pattern=C.FILES_WILDCARD,include_directories=False):
        """Yield paths, relative to root when rooted. No hidden file exclusions.
        Linked directories are never traversed, even when direct linked reads
        are allowed, to avoid cycles and ambiguous recursion.
        """
        start=self.select(directory)
        def external(p):return p.relative_to(self.root) if self.root is not None else p
        pending=[start]
        while pending:
            folder=pending.pop()
            with os.scandir(folder) as entries:
                children=sorted(entries,key=lambda e:(e.name.casefold(),e.name))
            dirs=[]
            for e in children:
                p=Path(e.path);name=external(p)
                try:self.select(name)
                except (ValueError,PermissionError):continue
                linked=self._linked(p)
                if e.is_dir(follow_symlinks=self.follow_links):
                    if include_directories and fnmatch.fnmatchcase(e.name,pattern):yield name
                    if recursive and not linked:dirs.append(p)
                elif e.is_file(follow_symlinks=self.follow_links) and fnmatch.fnmatchcase(e.name,pattern):
                    yield name
            pending.extend(reversed(dirs))

    def search(self,query,*,directory=C.FILES_DOT,recursive=True,case_sensitive=False,predicate=None):
        """Name/path discovery; caller may provide a content predicate.
        Ranking and semantic text search belong to a separate Search object.
        """
        needle=query if case_sensitive else query.casefold()
        for p in self.list(directory,recursive=recursive):
            value=str(p) if case_sensitive else str(p).casefold()
            if needle in value and (predicate is None or predicate(p)):yield p

    def mkdir(self,path,*,parents=False,exist_ok=False):
        p=self.select(path,write=True);p.mkdir(parents=parents,exist_ok=exist_ok);return p

    def delete(self,path,*,recursive=False,missing_ok=False):
        """Explicit deletion; no implicit recursive removal or trash policy."""
        p=self.select(path,write=True)
        if self.root is not None and p==self.root:raise ValueError(C.FILES_ERR_REMOVE_ROOT)
        if self._linked(p):
            # Windows junctions are directory reparse points, not files.
            if p.is_symlink():p.unlink()
            elif p.is_dir():p.rmdir()
            else:p.unlink()
        elif p.is_dir():
            if recursive:
                # A path policy must also approve descendants, not just the parent.
                # This preflight is not a defence against concurrent tree mutation.
                if self.path_policy is not None:
                    for folder,dirs,files in os.walk(p,followlinks=False):
                        for name in (*dirs,*files):
                            child=Path(folder)/name
                            self.select(child.relative_to(self.root) if self.root is not None else child,write=True)
                shutil.rmtree(p)
            else:p.rmdir()
        else:p.unlink(missing_ok=missing_ok)

    @contextmanager
    def stage(self,destination,*,parents=False,replace=False,cleanup_suffixes=()):
        """Create a private temporary file beside destination; always clean up.
        Caller writes and validates the stage before publish(). Sidecar suffixes
        are supplied by the caller, not known by Files.
        """
        target=self.select(destination,write=True)
        if not replace and (target.exists() or target.is_symlink()):raise FileExistsError(target)
        if parents:target.parent.mkdir(parents=True,exist_ok=True)
        cleanup_suffixes=tuple(cleanup_suffixes)
        if any(not isinstance(s,str) or not s or C.FILES_SLASH in s or C.FILES_BACKSLASH in s for s in cleanup_suffixes):
            raise ValueError(C.FILES_ERR_INVALID_CLEANUP_SUFFIX)
        fd,name=tempfile.mkstemp(prefix=FILES_STAGE_PREFIX,dir=target.parent)
        os.close(fd);p=Path(name)
        try:yield p
        finally:
            p.unlink(missing_ok=True)
            for suffix in cleanup_suffixes:Path(str(p)+suffix).unlink(missing_ok=True)

    @staticmethod
    def _publish_reserved(stage,target):
        """Compatibility path for filesystems without hard links.
        Exclusive creation arbitrates the name between cooperating writers.
        Only replace our own empty reservation, never a pre-existing file.
        On abrupt interruption the empty reservation can remain; do not
        silently overwrite it on a later attempt. Like other Files operations,
        this is not a sandbox against hostile concurrent path changes.
        """
        with target.open(C.FILES_BINARY_CREATE_MODE) as reservation:
            identity=os.fstat(reservation.fileno())
        def ours():
            try:current=target.lstat()
            except FileNotFoundError:return False
            return (stat.S_ISREG(current.st_mode) and not Files._linked(target)
                and current.st_size==0 and os.path.samestat(identity,current))
        try:
            if not ours():raise FileExistsError(C.FILES_ERR_PUBLICATION_RESERVATION_CHANGED+str(target))
            os.replace(stage,target)
        except BaseException:
            if ours():target.unlink()
            raise

    @staticmethod
    def _publish_new(stage,target):
        try:os.link(stage,target)
        except OSError as error:
            if (error.errno not in {errno.ENOTSUP,errno.EOPNOTSUPP,errno.ENOSYS}
                    and getattr(error,C.FILES_WINDOWS_ERROR_FIELD,None) not in {1,50}):raise
            if os.name==C.FILES_WINDOWS_OS:
                # Windows rename already fails if the destination exists.
                os.rename(stage,target)
            else:Files._publish_reserved(stage,target)

    def publish(self,stage,destination,*,replace=False,sync=True):
        """Publish a complete same-filesystem stage; never overwrite an
        existing target unless explicitly requested. Prefer a hard link;
        unsupported volumes use exclusive reservation and replacement.
        A reservation can be briefly visible, or remain empty after a crash.
        The stage is caller-owned and may be consumed by publication.
        """
        target=self.select(destination,write=True)
        stage=Path(stage).absolute()
        if self.root is not None and not stage.resolve().is_relative_to(self.root.resolve()):
            raise ValueError(C.FILES_ERR_STAGE_OUTSIDE_SELECTED_ROOT)
        if stage==target:raise ValueError(C.FILES_ERR_STAGE_EQUALS_DESTINATION)
        if self._linked(stage) or not stage.is_file():raise ValueError(C.FILES_ERR_STAGE_NOT_REGULAR)
        if sync:
            with stage.open(C.FILES_BINARY_UPDATE_MODE) as f:os.fsync(f.fileno())
        if replace:os.replace(stage,target)
        else:self._publish_new(stage,target)
        return target

    def write_bytes(self,path,data,*,replace=False,parents=False):
        with self.stage(path,parents=parents,replace=replace) as stage:
            stage.write_bytes(data)
            return self.publish(stage,path,replace=replace)

    def write_text(self,path,text,*,encoding=C.FILES_UTF8_ENCODING,replace=False,parents=False):
        return self.write_bytes(path,text.encode(encoding),replace=replace,parents=parents)

    def write_json(self,path,value,*,encoding=C.FILES_UTF8_ENCODING,replace=False,parents=False,**options):
        return self.write_text(path,json.dumps(value,**options),encoding=encoding,
                               replace=replace,parents=parents)

    def copy(self,source,destination,*,replace=False,parents=False):
        """Copy original bytes from the selected reader to an atomic stage."""
        with self.open(source) as src,self.stage(destination,parents=parents,replace=replace) as stage:
            with stage.open(C.FILES_BINARY_WRITE_MODE) as dst:shutil.copyfileobj(src,dst)
            return self.publish(stage,destination,replace=replace)

    def move(self,source,destination,*,replace=False):
        """Move a regular file on the same filesystem, using the same
        no-overwrite publication policy as staged files."""
        src=self.select(source,write=True);dst=self.select(destination,write=True)
        if src==dst:raise ValueError(C.FILES_ERR_SOURCE_EQUALS_DESTINATION)
        if not src.is_file() or self._linked(src):raise ValueError(C.FILES_ERR_MOVE_NOT_REGULAR)
        if replace:os.replace(src,dst)
        else:
            self._publish_new(src,dst)
            src.unlink(missing_ok=True)
        return dst

    @staticmethod
    def rooted_reader(root,**options):
        """Read-only handle-checked resource with streaming text and cursors."""
        from Toolbox.Files.FilesRead import RootedReader
        return RootedReader(root,**options)

    @staticmethod
    def inspect_document(reader,relative,page,mode,expected_sha,offset,**policy):
        """Optional PDF/raster decoder for an authorized file resource."""
        from Toolbox.Files.FilesPreview import inspect_document
        return inspect_document(reader,relative,page,mode,expected_sha,offset,**policy)

    @staticmethod
    def rooted_mutation(reader,**policy):
        """Guarded rooted mutation with explicit path, lock and recovery policy."""
        from Toolbox.Files.FilesMutate import RootedMutation
        return RootedMutation(reader,**policy)

    def extract_pdf(self,path,*,input_bytes=None,**policy):
        """Extract page-marked UTF-8 text with an optional PDF decoder."""
        from Toolbox.Files.FilesPDF import extract_pdf
        return extract_pdf(self.read_bytes(path,max_bytes=input_bytes),**policy)
