"""Generic read-only file resource implementation used by Files.
Extracted from the established rooted handle and streaming implementation.
Caller supplies exclusion policy, text format selection and continuation limits.
No application or MCP imports. Root must be owner-selected and stable.
"""

from Toolbox.Files import constants as C
import base64, ctypes, codecs, hashlib, json, mimetypes, os, stat, tempfile, re
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath

from Toolbox.Files.constants import (FILES_IO_CHUNK_BYTES)

def is_link(path):
    info=path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info,C.FILES_FILE_ATTRIBUTES_FIELD,0)&getattr(stat,C.FILES_REPARSE_POINT_ATTRIBUTE,0))


def read_text_page(stream, text_candidate, offset, page_chars):
    before = os.fstat(stream.fileno())
    digest = hashlib.sha256()
    total = 0
    pieces = []
    encoding = None
    decoder = None
    valid = text_candidate
    first = True
    while True:
        raw = stream.read(FILES_IO_CHUNK_BYTES)
        if not raw:
            break
        digest.update(raw)
        if first:
            first = False
            if valid:
                encoding = C.FILES_UTF16_ENCODING if raw.startswith((C.FILES_UTF16_LE_BOM, C.FILES_UTF16_BE_BOM)) else C.FILES_UTF8_BOM_ENCODING
                decoder = codecs.getincrementaldecoder(encoding)()
        if valid:
            try:
                text = decoder.decode(raw)
                if C.FILES_NUL in text:
                    raise UnicodeError(C.FILES_ERR_BINARY_DATA)
                start = max(0, offset-total)
                end = min(len(text), offset+page_chars-total)
                if end > start:
                    pieces.append(text[start:end])
                total += len(text)
            except UnicodeError:
                valid = False
                pieces.clear()
    if valid:
        if decoder is None:
            encoding = C.FILES_UTF8_BOM_ENCODING
        else:
            try:
                text = decoder.decode(C.FILES_EMPTY_BYTES, final=True)
                if C.FILES_NUL in text:
                    raise UnicodeError(C.FILES_ERR_BINARY_DATA)
                start = max(0, offset-total)
                end = min(len(text), offset+page_chars-total)
                if end > start:
                    pieces.append(text[start:end])
                total += len(text)
            except UnicodeError:
                valid = False
                pieces.clear()
    after = os.fstat(stream.fileno())
    if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
        raise ValueError(C.FILES_ERR_CHANGED_DURING_READ)
    return before, digest.hexdigest(), C.FILES_EMPTY_TEXT.join(pieces) if valid else None, encoding if valid else None, total if valid else None


class RootedReader:
    def __init__(self,root,*,page_chars,text_types=None,deny=lambda parts:False,
                 skip_names=(),cursor_chars=None):
        self.root=Path(root).absolute()
        self.text_types=text_types
        self.deny=deny
        self.skip_names=frozenset(skip_names)
        self.page_chars=page_chars
        self.cursor_chars=cursor_chars
        if type(page_chars) is not int or page_chars<1:raise ValueError(C.FILES_ERR_INVALID_TEXT_PAGE_SIZE)
        if self.root.resolve()!=self.root or any(is_link(p) for p in (*self.root.parents,self.root)):
            raise ValueError(C.FILES_ERR_LINKED_RESOURCE_ROOT)
        self.safe_path(C.FILES_EMPTY_TEXT,directory=True)

    def decode(self,cursor):
        if not isinstance(cursor,str) or (self.cursor_chars is not None and len(cursor)>self.cursor_chars):
            raise ValueError(C.FILES_ERR_INVALID_CONTINUATION_SIZE)
        try:
            value=json.loads(base64.b64decode(cursor+C.FILES_EQUALS*(-len(cursor)%4),altchars=C.FILES_URLSAFE_BASE64_ALPHABET,validate=True))
            if not isinstance(value,list) or len(value)!=3 or value[:2]!=[C.FILES_RESOURCE_CURSOR_VERSION,self.scope]:
                raise ValueError(C.FILES_ERR_RESOURCE_CHANGED)
            return value[2]
        except (ValueError,TypeError,UnicodeError,RecursionError) as error:
            raise ValueError(C.FILES_ERR_INVALID_OR_STALE_CONTINUATION) from error

    @property
    def scope(self):
        return hashlib.sha256(os.path.normcase(str(self.root.resolve())).encode(C.FILES_UTF8_ENCODING)).hexdigest()

    def encode(self,value):
        result=base64.urlsafe_b64encode(json.dumps([C.FILES_RESOURCE_CURSOR_VERSION,self.scope,value],ensure_ascii=True).encode()).decode().rstrip(C.FILES_EQUALS)
        if self.cursor_chars is not None and len(result)>self.cursor_chars:raise ValueError(C.FILES_ERR_CONTINUATION_SIZE_LIMIT)
        return result

    def safe_path(self,relative=C.FILES_EMPTY_TEXT,directory=False):
        if not isinstance(relative,str) or any(c in relative for c in C.FILES_FORBIDDEN_RESOURCE_PATH_CHARACTERS):
            raise ValueError(C.FILES_ERR_RELATIVE_RESOURCE_PATH)
        win=PureWindowsPath(relative)
        if win.is_absolute() or win.drive or win.root or any(p in {C.FILES_DOT,C.FILES_PARENT_DIRECTORY} for p in relative.replace(C.FILES_BACKSLASH,C.FILES_SLASH).split(C.FILES_SLASH)):
            raise ValueError(C.FILES_ERR_RESOURCE_TRAVERSAL)
        if self.deny((*self.root.parts,*win.parts)):raise ValueError(C.FILES_ERR_PATH_POLICY)
        if not self.root.is_dir() or is_link(self.root):raise ValueError(C.FILES_ERR_RESOURCE_UNAVAILABLE)
        candidate=self.root
        try:
            for part in win.parts:
                candidate=candidate/part
                if is_link(candidate):raise ValueError(C.FILES_ERR_RESOURCE_LINK)
            if not candidate.resolve().is_relative_to(self.root.resolve()):raise ValueError(C.FILES_ERR_OUTSIDE_RESOURCE)
            if directory and not candidate.is_dir():raise ValueError(C.FILES_ERR_RESOURCE_DIRECTORY_NOT_FOUND)
            if not directory and not candidate.is_file():raise ValueError(C.FILES_ERR_RESOURCE_FILE_NOT_FOUND)
        except (OSError,RuntimeError) as error:raise ValueError(C.FILES_ERR_RESOURCE_ITEM_UNAVAILABLE) from error
        return candidate


    def open_file(self,relative):
        path=self.safe_path(relative)
        try:
            if os.name == C.FILES_WINDOWS_OS:
                stream=path.open(C.FILES_BINARY_READ_MODE)
            else:
                stream=open_posix(self.root, relative)
            # Validate the actual opened handle, not just a raceable path check.
            if os.name==C.FILES_WINDOWS_OS:
                import msvcrt
                kernel=ctypes.WinDLL(C.FILES_WINDOWS_KERNEL_LIBRARY,use_last_error=True)
                final=kernel.GetFinalPathNameByHandleW
                final.argtypes=[ctypes.c_void_p,ctypes.c_wchar_p,ctypes.c_uint32,ctypes.c_uint32];final.restype=ctypes.c_uint32
                buf=ctypes.create_unicode_buffer(32768)
                size=final(msvcrt.get_osfhandle(stream.fileno()),buf,len(buf),0)
                if not size or size>=len(buf):raise ValueError(C.FILES_ERR_RESOURCE_HANDLE)
                resolved=buf.value
                if resolved.startswith(C.FILES_WINDOWS_EXTENDED_UNC_PREFIX):resolved=C.FILES_UNC_PREFIX+resolved[8:]
                elif resolved.startswith(C.FILES_WINDOWS_EXTENDED_PATH_PREFIX):resolved=resolved[4:]
                actual=Path(resolved).resolve()
                if not actual.is_relative_to(self.root) or self.deny(actual.parts) or actual!=path:
                    raise ValueError(C.FILES_ERR_RESOURCE_HANDLE_POLICY)
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):raise ValueError(C.FILES_ERR_NOT_REGULAR_FILE)
            return stream,path
        except (OSError,ValueError) as error:
            if C.FILES_LOCAL_STREAM_NAME in locals():stream.close()
            raise ValueError(C.FILES_ERR_RESOURCE_FILE_OPEN) from error


    @staticmethod
    def metadata(path,root):
        info=path.stat();relative=path.relative_to(root).as_posix();parts=relative.split(C.FILES_SLASH)
        return dict(relative_path=relative,filename=path.name,
            bytes=info.st_size,modified_utc=datetime.fromtimestamp(info.st_mtime,timezone.utc).isoformat(),
            mime_type=mimetypes.guess_type(path.name)[0] or C.FILES_BINARY_MIME_TYPE,download_supported=True)


    def scan_entries(self, directory=C.FILES_EMPTY_TEXT, after=C.FILES_EMPTY_TEXT):
        """Yield bounded-scan positions in deterministic component order.

        A directory is itself a position, so continuation can resume even
        through large trees containing no matching files. No directory is
        excluded for performance reasons.
        """
        start=self.safe_path(directory,directory=True)
        def order(relative):
            return tuple((part.casefold(),part) for part in PureWindowsPath(relative).parts)
        boundary=order(after)
        def walk(folder):
            try:
                self.safe_path(folder.relative_to(self.root).as_posix()
                               if folder!=self.root else C.FILES_EMPTY_TEXT,directory=True)
                with os.scandir(folder) as stream:
                    entries=sorted(stream,key=lambda e:(e.name.casefold(),e.name))
            except (OSError,ValueError):
                return
            for entry in entries:
                path=Path(entry.path)
                relative=path.relative_to(self.root).as_posix()
                key=order(relative)
                before=bool(after) and key<=boundary
                ancestor=before and boundary[:len(key)]==key
                if before and not ancestor:
                    continue
                try:
                    if self.deny(path.parts):
                        # Denied paths are never exposed
                        # as a continuation position or searched for content.
                        continue
                    if is_link(path):
                        if not before:
                            yield relative,None,C.FILES_KIND_SKIPPED
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if not before:
                            yield relative,None,C.FILES_KIND_DIRECTORY
                        yield from walk(path)
                    elif not before:
                        if not entry.is_file(follow_symlinks=False) or entry.name in self.skip_names:
                            yield relative,None,C.FILES_KIND_SKIPPED
                        else:
                            try:
                                safe=self.safe_path(relative)
                                yield relative,self.metadata(safe,self.root),C.FILES_KIND_FILE
                            except (OSError,ValueError):
                                yield relative,None,C.FILES_KIND_SKIPPED
                except (OSError,ValueError):
                    if not before:
                        yield relative,None,C.FILES_KIND_SKIPPED
        yield from walk(start)


    def scan_cursor(self,cursor,identity,*,directory=C.FILES_EMPTY_TEXT):
        if not cursor:
            return C.FILES_EMPTY_TEXT,0,0
        value=self.decode(cursor)
        if (not isinstance(value,list) or len(value)!=4 or value[0]!=identity
            or not isinstance(value[1],str)
            or type(value[2]) is not int or value[2]<0
            or type(value[3]) is not int or value[3]<0):
            raise ValueError(C.FILES_ERR_INVALID_SCAN_CURSOR)
        position=value[1]
        parts=PureWindowsPath(position).parts
        if not parts or PureWindowsPath(position).is_absolute() or any(
            x in {C.FILES_DOT,C.FILES_PARENT_DIRECTORY} or C.FILES_COLON in x or C.FILES_NUL in x for x in parts):
            raise ValueError(C.FILES_ERR_INVALID_SCAN_POSITION)
        if directory and tuple(parts[:len(PureWindowsPath(directory).parts)])!=PureWindowsPath(directory).parts:
            raise ValueError(C.FILES_ERR_SCAN_POSITION_OUTSIDE_DIRECTORY)
        return position,value[2],value[3]


    def get(self,relative,cursor=None):
        offset=0;expected=None
        if cursor:
            value=self.decode(cursor)
            if not isinstance(value,list) or len(value)!=4 or value[:2]!=[C.FILES_TEXT_CURSOR_KIND,relative] or not isinstance(value[2],str) or not re.fullmatch(C.FILES_LOWER_SHA256_PATTERN,value[2]) or type(value[3]) is not int or value[3]<0:raise ValueError(C.FILES_ERR_INVALID_RESOURCE_TEXT_CURSOR)
            expected,offset=value[2:]
        stream,path=self.open_file(relative)
        with stream:
            before,sha,text,encoding,total=read_text_page(stream,
                self.text_types is None or path.suffix.lower() in self.text_types,
                offset,self.page_chars)
        if expected and expected!=sha:raise ValueError(C.FILES_ERR_STALE_RESOURCE_READ)
        if offset and (text is None or offset>=total):raise ValueError(C.FILES_ERR_INVALID_RESOURCE_TEXT_OFFSET)
        end=offset+len(text) if text is not None else 0
        meta=self.metadata(path,self.root);meta.update(bytes=before.st_size,modified_utc=datetime.fromtimestamp(before.st_mtime,timezone.utc).isoformat())
        return dict(**meta,sha256=sha,text=text,text_encoding=encoding,
            total_characters=total,character_start=offset,character_end=end,
            next_cursor=self.encode([C.FILES_TEXT_CURSOR_KIND,relative,sha,end]) if text is not None and end<total else None,
            reminder=C.FILES_TEXT_REFERENCE_NOTICE)


    def prepare_download(self,relative,expected_sha,expected_size):
        stream,path=self.open_file(relative);staged=tempfile.TemporaryFile();digest=hashlib.sha256();size=0
        try:
            with stream:
                for chunk in iter(lambda:stream.read(1024*1024),C.FILES_EMPTY_BYTES):
                    size+=len(chunk)
                    digest.update(chunk);staged.write(chunk)
            if size!=expected_size or digest.hexdigest()!=expected_sha:raise ValueError(C.FILES_ERR_STALE_DOWNLOAD)
            staged.seek(0)
            return staged,path.name,mimetypes.guess_type(path.name)[0] or C.FILES_BINARY_MIME_TYPE
        except BaseException:staged.close();stream.close();raise


def open_posix(root, relative):
    parts = PureWindowsPath(relative).parts
    if not parts or any(x in (C.FILES_EMPTY_TEXT, C.FILES_DOT, C.FILES_PARENT_DIRECTORY) for x in parts):
        raise ValueError(C.FILES_ERR_INVALID_RELATIVE_FILE_PATH)
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root, flags)
    try:
        for part in parts[:-1]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        # NONBLOCK avoids blocking on a substituted FIFO; regular files ignore it.
        file_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            if not stat.S_ISREG(os.fstat(file_fd).st_mode):
                raise ValueError(C.FILES_ERR_RESOURCE_NOT_REGULAR)
            stream = os.fdopen(file_fd, C.FILES_BINARY_READ_MODE)
        except BaseException:
            os.close(file_fd)
            raise
        return stream
    finally:
        os.close(fd)

