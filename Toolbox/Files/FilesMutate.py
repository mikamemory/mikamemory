"""Generic rooted mutation mechanics, using caller-supplied policy and reader.
Cooperative serialization, opened-handle checks and atomic publication.
Stable owner-controlled root required; not an adversarial filesystem sandbox.
"""

from Toolbox.Files import constants as C
from pathlib import Path
from contextlib import contextmanager, ExitStack
from base64 import b64decode
from binascii import Error as Base64Error
from hashlib import file_digest,sha256
import os,stat,ctypes,time,re
from Toolbox.Files.Files import Files
from Toolbox.Files.FilesRead import is_link

from send2trash import send2trash

@contextmanager
def hold_directories(root, parent):
    """Keep Windows workspace directories from being swapped during the final write."""
    if os.name != C.FILES_WINDOWS_OS:
        # POSIX path validation is performed by the rooted reader.
        yield
        return
    from ctypes import wintypes
    kernel=ctypes.WinDLL(C.FILES_WINDOWS_KERNEL_LIBRARY,use_last_error=True)
    open_directory=kernel.CreateFileW
    open_directory.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,wintypes.LPVOID,
                            wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    open_directory.restype=wintypes.HANDLE
    close_handle=kernel.CloseHandle
    close_handle.argtypes=[wintypes.HANDLE]
    attributes=kernel.GetFileAttributesW
    attributes.argtypes=[wintypes.LPCWSTR]
    attributes.restype=wintypes.DWORD
    directory=root
    with ExitStack() as held:
        for part in (C.FILES_EMPTY_TEXT,*parent.relative_to(root).parts):
            directory=directory/part
            # Read attributes; share reads/writes but not deletes; open the directory
            # itself, including when it is a reparse point.
            handle=open_directory(str(directory),0x80,0x3,None,3,0x02200000,None)
            if handle==ctypes.c_void_p(-1).value:
                raise ValueError(C.FILES_ERR_DESTINATION_OPEN)
            held.callback(close_handle,handle)
            flags=attributes(str(directory))
            if flags==0xffffffff or flags & 0x400 or not flags & 0x10:
                raise ValueError(C.FILES_ERR_DESTINATION_NOT_DIRECTORY)
        yield

# POSIX flock is associated with an open file description, so nested calls
# on the same thread (e.g. SQLite ATTACH) reuse the acquired lock.
import threading
_posix_locks=threading.local()

@contextmanager
def _posix_workspace_mutex(root,lock_path,timeout):
    import fcntl
    key=str(Path(lock_path).resolve())
    held=getattr(_posix_locks,C.FILES_LOCK_HELD_FIELD,None)
    if held is None:
        held=_posix_locks.held={}
    if key in held:
        yield
        return
    path=Path(lock_path)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(C.FILES_ERR_LOCK_NOT_REGULAR)
        deadline=time.monotonic()+timeout
        while True:
            try:
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic()>=deadline:
                    raise ValueError(C.FILES_ERR_RESOURCE_BUSY)
                time.sleep(0.05)
        held[key]=fd
        try:
            yield
        finally:
            del held[key]
            fcntl.flock(fd,fcntl.LOCK_UN)
    finally:
        os.close(fd)


@contextmanager
def resource_mutex(root,*,lock_path,timeout):
    """Serialize compare-and-replace writes across the separate memory processes."""
    if os.name!=C.FILES_WINDOWS_OS:
        with _posix_workspace_mutex(root,lock_path,timeout):
            yield
        return
    from ctypes import wintypes

    kernel=ctypes.WinDLL(C.FILES_WINDOWS_KERNEL_LIBRARY,use_last_error=True)
    create=kernel.CreateMutexW
    create.argtypes=[wintypes.LPVOID,wintypes.BOOL,wintypes.LPCWSTR]
    create.restype=wintypes.HANDLE
    wait=kernel.WaitForSingleObject
    wait.argtypes=[wintypes.HANDLE,wintypes.DWORD]
    wait.restype=wintypes.DWORD
    release=kernel.ReleaseMutex
    release.argtypes=[wintypes.HANDLE]
    close=kernel.CloseHandle
    close.argtypes=[wintypes.HANDLE]
    name=C.FILES_WINDOWS_RESOURCE_MUTEX_PREFIX+sha256(os.path.normcase(str(root)).encode()).hexdigest()
    handle=create(None,False,name)
    if not handle:
        raise ValueError(C.FILES_ERR_WRITE_LOCK_OPEN)
    try:
        if wait(handle,int(timeout*1000)) not in (0,0x80):
            raise ValueError(C.FILES_ERR_RESOURCE_BUSY)
        try:
            yield
        finally:
            release(handle)
    finally:
        close(handle)


class RootedMutation:
    def __init__(self,reader,*,relative,lock_path,max_write,timeout):
        self.files=reader
        self.root=reader.root
        self.relative=relative
        self.lock_path=self.root/lock_path
        self.max_write=max_write
        self.timeout=timeout

    def lock(self):
        return resource_mutex(self.root,lock_path=self.lock_path,timeout=self.timeout)

    def quarantine(self,relative,expected_sha,*,reader=None,before_move=None):
        relative=self.relative(relative) if reader is None else relative
        return self._quarantine_file(relative,expected_sha,reader or self.files,before_move)

    def write(self,relative_path,content,encoding,expected_sha):
        relative=self.relative(relative_path)
        if expected_sha is not None and not re.fullmatch(C.FILES_SHA256_PATTERN,expected_sha):
            raise ValueError(C.FILES_ERR_UPDATE_SHA_REQUIRED)
        if encoding not in (C.FILES_BASE64_ENCODING,C.FILES_UTF8_ENCODING):raise ValueError(C.FILES_ERR_UNSUPPORTED_ENCODING)
        if len(content) > (4*((self.max_write+2)//3) if encoding==C.FILES_BASE64_ENCODING else self.max_write):
            raise ValueError(C.FILES_ERR_WRITE_BYTE_LIMIT)
        try:
            data=b64decode(content,validate=True) if encoding==C.FILES_BASE64_ENCODING else content.encode(C.FILES_UTF8_ENCODING)
        except (Base64Error,UnicodeError,ValueError) as error:
            raise ValueError(C.FILES_ERR_INVALID_ENCODED_CONTENT) from error
        if len(data)>self.max_write:
            raise ValueError(C.FILES_ERR_WRITE_BYTE_LIMIT)

        path=self.root.joinpath(*relative.split(C.FILES_SLASH))
        with hold_directories(self.root.parent,path.parent), self.lock():
            parent_path=path.parent.relative_to(self.root).as_posix() if path.parent!=self.root else C.FILES_EMPTY_TEXT
            self.files.safe_path(parent_path,directory=True)
            existed=os.path.lexists(path)
            if existed:
                if expected_sha is None:
                    raise ValueError(C.FILES_ERR_EXISTING_FILE_SHA_REQUIRED)
                original,_=self.files.open_file(relative)
                with original:
                    if file_digest(original,C.FILES_FIELD_SHA256).hexdigest()!=expected_sha.lower():
                        raise ValueError(C.FILES_ERR_STALE_REPLACEMENT)
            elif expected_sha is not None:
                raise ValueError(C.FILES_ERR_REPLACEMENT_FILE_MISSING)
            Files(follow_links=False).write_bytes(path,data,replace=existed)
        return dict(relative_path=relative,bytes=len(data),sha256=sha256(data).hexdigest(),created=not existed,
                    )

    def create_directory(self,relative_path):
        """Create one directory; parent must exist."""
        relative=self.relative(relative_path)
        path=self.root.joinpath(*relative.split(C.FILES_SLASH))
        with hold_directories(self.root.parent,path.parent), self.lock():
            parent=path.parent.relative_to(self.root).as_posix() if path.parent!=self.root else C.FILES_EMPTY_TEXT
            self.files.safe_path(parent,directory=True)
            if os.path.lexists(path):
                raise ValueError(C.FILES_ERR_DESTINATION_ALREADY_EXISTS)
            path.mkdir()
        return dict(relative_path=relative,created=True,kind=C.FILES_KIND_DIRECTORY)

    def delete_empty_directory(self,relative_path):
        """Remove one existing empty directory, never recursively."""
        relative=self.relative(relative_path)
        path=self.root.joinpath(*relative.split(C.FILES_SLASH))
        with hold_directories(self.root.parent,path.parent), self.lock():
            self.files.safe_path(relative,directory=True)
            if is_link(path):
                raise ValueError(C.FILES_ERR_REMOVE_LINKED_DIRECTORY)
            try:
                path.rmdir()
            except OSError as error:
                raise ValueError(C.FILES_ERR_REMOVE_DIRECTORY) from error
        return dict(relative_path=relative,deleted=True,kind=C.FILES_KIND_DIRECTORY)

    def _quarantine_file(self,relative,expected_sha,files,before_move=None):
        """Move a checked file to the operating system's trash."""
        if not isinstance(expected_sha,str) or not re.fullmatch(C.FILES_SHA256_PATTERN,expected_sha):
            raise ValueError(C.FILES_ERR_DELETE_SHA_REQUIRED)
        expected_sha=expected_sha.lower()
        path=self.root.joinpath(*relative.split(C.FILES_SLASH))
        with hold_directories(self.root.parent,path.parent), self.lock():
            files.safe_path(relative)
            stream,_=files.open_file(relative)
            with stream:
                info=os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:
                    raise ValueError(C.FILES_ERR_DELETE_NOT_ORDINARY_FILE)
                if file_digest(stream,C.FILES_FIELD_SHA256).hexdigest()!=expected_sha:
                    raise ValueError(C.FILES_ERR_STALE_DELETION)
            current=path.lstat()
            if (is_link(path) or not stat.S_ISREG(current.st_mode) or
                (current.st_dev,current.st_ino,current.st_size,current.st_mtime_ns,current.st_nlink)!=
                (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_nlink)):
                raise ValueError(C.FILES_ERR_CHANGED_BEFORE_TRASH)
            if before_move is not None:before_move()
            send2trash(str(path))
        return dict(relative_path=relative,deleted=True,permanent=False,
                    sha256=expected_sha,reminder=C.FILES_TRASH_RECOVERY_NOTICE)
