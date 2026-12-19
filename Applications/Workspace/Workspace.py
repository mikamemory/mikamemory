"""Standalone Workspace experiment: rooted read/write, SQLite and configurable
synchronous Python scripts. No production authorization or sandbox claim."""
from __future__ import annotations
# Direct script entry; ordinary imports never modify sys.path.
if not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0,str(_Path(__file__).resolve().parents[2]))

from pathlib import Path,PureWindowsPath
from contextlib import contextmanager,ExitStack
from base64 import b64encode
from hashlib import file_digest
from datetime import datetime,timezone
import os,re,stat,sys,time,tempfile
from typing import Any,Literal
from Toolbox.Files.Files import Files
from Toolbox.Files.FilesRead import is_link
from Toolbox.Files.FilesMutate import hold_directories
from Composition.FileResourcePolicy import relative_path as relative_path_fn,private_path,auth_private_path
from Toolbox.Configuration.Configuration import Configuration
from Toolbox.Search.Search import Search
from Toolbox.Database.Database import Database
from Toolbox.Runtime.Runtime import Runtime
from Toolbox.MCP.MCP import MCP
from Applications.Instructions import module_instructions
from Toolbox.UI.UI import UI
from Composition.LocalApplication import launch,FileDownloads
from mcp.types import ToolAnnotations
from starlette.concurrency import run_in_threadpool


from Applications.Workspace.constants import (WORKSPACE_DEFAULTS, WORKSPACE_TEXT_TYPES)

from Applications.Workspace.constants import WORKSPACE_SCRIPT_STATUS_FILE

from Composition.global_constants import GLB_IGNORED_FILE_NAMES, runtime_lock_directory

from Composition.global_constants import GLB_WORKSPACE_LOCK_FILE
from Applications.Workspace.constants import WORKSPACE_SCRIPT_OUTPUT_DIR, WORKSPACE_DATABASE_SUFFIXES

from Applications.Workspace import constants as C

DEFAULTS = WORKSPACE_DEFAULTS

class Workspace:
    def __init__(self,root,*,settings=None,initialize=False,state_root=None,lock_directory=None):
        self.settings=settings or Configuration(WORKSPACE_DEFAULTS)
        self.root=Path(root).absolute()
        if initialize:
            if state_root is None or self.root!=Path(state_root)/WORKSPACE_DEFAULTS["workfolder"]:raise ValueError("Initialize only the default disposable workfolder.")
            Files(follow_links=False).mkdir(self.root,parents=True,exist_ok=True)
        self.files=Files.rooted_reader(self.root,page_chars=self.limit("text_page_chars"),text_types=WORKSPACE_TEXT_TYPES,
                deny=private_path,skip_names=GLB_IGNORED_FILE_NAMES,cursor_chars=self.limit("cursor_chars"))
        locks=Path(lock_directory) if lock_directory is not None else runtime_lock_directory(state_root or self.root)
        self.mutations=Files.rooted_mutation(self.files,relative=lambda path:relative_path_fn(path,root=self.root),
            lock_path=locks/GLB_WORKSPACE_LOCK_FILE,max_write=self.limit("write_bytes"),timeout=self.limit("lock_seconds"))
    def limit(self,key):return self.settings.integer(key,minimum=1)
    def permission(self,key):
        if self.settings.get(key) is not True:raise PermissionError("Owner disabled "+key)
    project=staticmethod(Files.top_level_folder)
    def list_directory(self,directory="",cursor=None,limit=None):
        """One level only; list regular, nonprivate children without opening file contents."""
        import heapq
        Database.fetch_limit(limit)
        directory=relative_path_fn(directory,root=self.root) if directory else ""
        after=""
        if cursor:
            token=self.files.decode(cursor)
            if (not isinstance(token,list) or len(token)!=3 or token[:2]!=["workspace-directory-v1",directory]
                    or not isinstance(token[2],str) or not token[2] or "/" in token[2] or "\\" in token[2]):
                raise ValueError("Invalid directory cursor; start a new listing.")
            after=token[2]
        order=lambda name:(name.casefold(),name)
        skipped=0
        with ExitStack() as stack:
            folder=self.files.safe_path(directory,directory=True)
            if os.name=="nt":
                stack.enter_context(hold_directories(self.root.parent,folder))
                self.files.safe_path(directory,directory=True)
                entries=stack.enter_context(os.scandir(folder))
            else:
                flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
                fd=os.open(self.root,flags)
                stack.callback(os.close,fd)
                for component in directory.split("/") if directory else ():
                    fd=os.open(component,flags,dir_fd=fd)
                    stack.callback(os.close,fd)
                entries=stack.enter_context(os.scandir(fd))
            def eligible():
                nonlocal skipped
                for entry in entries:
                    name=entry.name
                    if order(name)<=order(after):continue
                    relative=f"{directory}/{name}" if directory else name
                    try:
                        relative_path_fn(relative,root=self.root)
                        info=entry.stat(follow_symlinks=False)
                        if (stat.S_ISLNK(info.st_mode) or
                            getattr(info,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0)):
                            skipped+=1
                            continue
                        if stat.S_ISDIR(info.st_mode):
                            kind="directory"
                        elif stat.S_ISREG(info.st_mode):
                            kind="file"
                        else:
                            skipped+=1
                            continue
                        item={"name":name,"relative_path":relative,"kind":kind,
                              "modified_utc":datetime.fromtimestamp(info.st_mtime,timezone.utc).isoformat()}
                        if kind=="file":item["bytes"]=info.st_size
                        yield item
                    except (OSError,ValueError,OverflowError):
                        skipped+=1
            selected=sorted(eligible(),key=lambda item:order(item["name"])) if limit is None else heapq.nsmallest(limit+1,eligible(),key=lambda item:order(item["name"]))
        page,next_offset=Database.page_rows(selected,limit)
        return dict(directory=directory,entries=page,
                    next_cursor=self.files.encode(["workspace-directory-v1",directory,page[-1]["name"]]) if next_offset is not None else None,
                    skipped_unavailable_or_private=skipped,
                    reminder="Live nonrecursive directory listing; protected paths, links and special files are omitted. Follow next_cursor for more entries.")

    def read(self,relative_path,cursor=None,as_base64=False):
        relative=relative_path_fn(relative_path,root=self.root)
        with hold_directories(self.root.parent,self.root):
            result=self.files.get(relative,cursor)
            if as_base64:
                if cursor:
                    raise ValueError('Read the base64 original without a text cursor.')
                if result['bytes']>self.limit("inline_bytes"):
                    raise ValueError("Invalid supplied inline_bytes policy.")
                staged,_,_=self.files.prepare_download(relative,result['sha256'],result['bytes'])
                with staged:
                    result['content_base64']=b64encode(staged.read()).decode('ascii')
        result['project']=self.project(relative)
        result['reminder']='Workspace files are live. Follow next_cursor for text, or download the hash-pinned original.'
        return result

    def prepare_download(self,relative_path,expected_sha,expected_size):
        relative=relative_path_fn(relative_path,root=self.root)
        with hold_directories(self.root.parent,self.root):
            return self.files.prepare_download(relative,expected_sha,expected_size)

    def search(self,query,limit=None,directory=None,cursor=None):
        if not isinstance(query,str) or not query.strip() or len(query)>self.limit("search_query_chars") or '\x00' in query:
            raise ValueError("Invalid supplied query_chars policy.")
        Database.fetch_limit(limit)
        directory=relative_path_fn(directory,root=self.root) if directory else ''
        identity=['workspace-search-v3',directory,query]
        pending=None
        if cursor:
            value=self.files.decode(cursor)
            if not isinstance(value,list) or len(value)!=5 or value[0]!=identity:
                raise ValueError('Invalid search cursor; start a new search.')
            pending=value[4]
            if value[1]:
                after,total,skipped=self.files.scan_cursor(self.files.encode(value[:4]),identity,directory=directory)
            elif value[1:4]==['',0,0]:
                after,total,skipped='',0,0
            else:
                raise ValueError('Invalid search position.')
            if pending is not None and (not isinstance(pending,list) or len(pending)!=2 or not isinstance(pending[0],str)):
                raise ValueError('Invalid pending file cursor.')
        else:
            after,total,skipped='',0,0
        deadline=time.monotonic()+self.limit("scan_seconds")
        needle=query.strip().casefold()
        matches=[]
        scanned=content_skipped=0
        complete=True
        position=after
        stop_key=None
        with hold_directories(self.root.parent,self.root):
            for relative,item,kind in self.files.scan_entries(directory,after):
                if pending is not None and relative!=pending[0]:
                    raise ValueError('File listing changed during partial scan; restart search.')
                if pending is None and ((limit is not None and len(matches)>=limit) or
                    (position!=after and time.monotonic()>=deadline) or scanned>=self.limit("search_total_bytes")):
                    complete=False
                    stop_key='requested_limit' if limit is not None and len(matches)>=limit else 'search_total_bytes' if scanned>=self.limit("search_total_bytes") else 'scan_seconds'
                    break
                if kind!='file':
                    if pending is not None:raise ValueError('Pending file unavailable; restart search.')
                    position=relative
                    if kind=='skipped':skipped+=1
                    continue
                by_name=needle in relative.casefold()
                excerpt=None
                text_candidate=PureWindowsPath(relative).suffix.lower() in WORKSPACE_TEXT_TYPES
                if text_candidate:
                    try:
                        stream,_=self.files.open_file(relative)
                        with stream:
                            excerpt,used,state=Search.find_text_page(stream,needle,
                                max(1,self.limit("search_total_bytes")-scanned),deadline,
                                pending[1] if pending is not None else None)
                        scanned+=used
                        if state is not None:
                            pending=[relative,state]
                            complete=False
                            stop_key='search_total_bytes' if scanned>=self.limit("search_total_bytes") else 'scan_seconds'
                            break
                    except UnicodeError:
                        content_skipped+=1
                    except (OSError,ValueError):
                        if pending is not None:raise
                        content_skipped+=1
                else:
                    content_skipped+=1
                pending=None
                position=relative
                total+=1
                if by_name or excerpt is not None:
                    matches.append(dict(relative_path=relative,bytes=item['bytes'],
                        matched_on=(['path'] if by_name else [])+(['text'] if excerpt is not None else []),
                        excerpt=excerpt,read_with=dict(tool='workspace_file_read',arguments=dict(relative_path=relative))))
            if complete and pending is not None:
                raise ValueError('Pending file disappeared; restart search.')
        return dict(matches=matches,more_matches=not complete,scan_complete=complete,
                    next_cursor=None if complete else self.files.encode([identity,position,total,skipped,pending]),
                    files_seen=total,skipped_unavailable_or_links=skipped,
                    files_skipped_for_content=content_skipped,content_bytes_scanned=scanned,
                    configured_limit_notices=[stop_key+': follow next_cursor.'] if stop_key else [],
                    reminder='Follow next_cursor even on an empty page. Supported text files are scanned incrementally without a file-size ceiling. Unsupported, binary or unavailable content is reported as skipped.')


    def write(self,relative_path,content,encoding="utf-8",expected_sha=None):
        self.permission("allow_write")
        result=self.mutations.write(relative_path,content,encoding,expected_sha)
        result["read_with"]={"tool":"workspace_file_read","arguments":{"relative_path":result["relative_path"]}}
        return result

    def create_directory(self,relative_path):
        self.permission("allow_write")
        return self.mutations.create_directory(relative_path)

    def delete_empty_directory(self,relative_path):
        self.permission("enable_delete")
        return self.mutations.delete_empty_directory(relative_path)

    @staticmethod
    def _regular_database_file(path):
        info=path.lstat()
        if is_link(path) or not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:
            raise ValueError("Database and sidecars must be regular files without links.")

    @contextmanager
    def database_path(self,relative_path,*,create=False):
        relative=relative_path_fn(relative_path,database=True,root=self.root)
        if Path(relative).suffix.casefold() not in WORKSPACE_DATABASE_SUFFIXES:
            raise ValueError("Choose a work database filename.")
        path=self.root/relative
        if auth_private_path(path.parts):raise ValueError("Protected database.")
        with hold_directories(self.root.parent,path.parent),self.mutations.lock():
            parent=path.parent.relative_to(self.root).as_posix() if path.parent!=self.root else ""
            self.files.safe_path(parent,directory=True)
            for candidate in (path,*(Path(str(path)+suffix) for suffix in ("-wal","-shm","-journal"))):
                if os.path.lexists(candidate):
                    self._regular_database_file(candidate)
                    if create:raise ValueError("Database or sidecar already exists.")
            if not create and not path.is_file():raise FileNotFoundError(path)
            yield relative,path

    def create_database(self,relative_path):
        self.permission("allow_write")
        with self.database_path(relative_path,create=True) as (relative,path):
            Database(path,timeout=self.limit("sqlite_wait_seconds")).create(script="PRAGMA user_version=0;")
        return {"relative_path":relative,"created":True}

    def _inactive(self,path):
        if any(os.path.lexists(str(path)+suffix) for suffix in ("-wal","-shm","-journal")):
            raise ValueError("Close database writers before hashing or deletion.")

    def inspect_database(self,relative_path,offset=0,limit=None):
        if type(offset) is not int or offset<0:raise ValueError("Invalid offset.")
        with self.database_path(relative_path) as (relative,path):
            self._inactive(path)
            fetch_limit=Database.fetch_limit(limit,extra=1)
            with Database(path,readonly=True,timeout=self.limit("sqlite_wait_seconds")).transaction() as tx:
                rows=tx.query("SELECT type,name,tbl_name AS 'table',sql FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*' ORDER BY type,name LIMIT ? OFFSET ?",(fetch_limit,offset))
            self._inactive(path)
            digest=Files(readonly=True,follow_links=False).sha256(path)
            self._regular_database_file(path)
            self._inactive(path)
        page,next_offset=Database.page_rows(rows,limit,offset)
        return dict(relative_path=relative,schema=page,truncated=next_offset is not None,
            next_offset=next_offset,configured_limit_notices=[],
            delete_sha256=digest,delete_with={"tool":"workspace_file_delete","arguments":{"relative_path":relative,"expected_sha256":digest}})

    def database_commands(self,relative_path,statements,write=False,max_rows=None,atomic=None):
        if write:self.permission("allow_write")
        if atomic is False:raise ValueError("This prototype accepts atomic single-database batches only.")
        with self.database_path(relative_path) as (relative,path):
            db=Database(path,readonly=not write,timeout=self.limit("sqlite_wait_seconds"))
            results=db.command_batch(statements,write=write,max_rows=max_rows,
                  max_value_bytes=self.limit("sqlite_value_bytes"),seconds=self.limit("sqlite_seconds"))
        return dict(relative_path=relative,results=results)

    def quarantine_file(self,relative_path,expected_sha):
        self.permission("enable_delete")
        if Path(relative_path.replace("\\","/")).suffix.casefold() in WORKSPACE_DATABASE_SUFFIXES:
            with self.database_path(relative_path) as (relative,path):
                self._inactive(path)
                # Permit deletion of this exact database file.
                reader=Files.rooted_reader(self.root,page_chars=1,deny=lambda parts:private_path(parts[:-1]) if Path(*parts)==path else private_path(parts))
                def check():
                    self._regular_database_file(path);self._inactive(path)
                result=self.mutations.quarantine(relative,expected_sha,reader=reader,before_move=check)
                return result
        return self.mutations.quarantine(relative_path,expected_sha)

    def run_script(self,relative_path,expected_sha,arguments=None,wait=True,keep_logs=False):
        self.permission("enable_execute")
        if wait is not True:raise ValueError("Only synchronous execution is supported in this experiment.")
        relative=relative_path_fn(relative_path,root=self.root)
        if Path(relative).suffix.casefold() not in (".py",".pyw"):raise ValueError("Only Python scripts are supported in this experiment.")
        if not isinstance(expected_sha,str) or not re.fullmatch("[a-fA-F0-9]{64}",expected_sha):raise ValueError("Supply the current SHA-256.")
        arguments=[] if arguments is None else arguments
        if not isinstance(arguments,list) or any(not isinstance(a,str) or "\0" in a for a in arguments):raise ValueError("Invalid script arguments.")
        if type(keep_logs) is not bool:raise ValueError("Invalid keep_logs.")
        with hold_directories(self.root.parent,self.root):
            stream,path=self.files.open_file(relative)
            with stream:
                if file_digest(stream,"sha256").hexdigest()!=expected_sha.lower():raise ValueError("Script changed.")
            logs=self.root/WORKSPACE_SCRIPT_OUTPUT_DIR
            Files(follow_links=False).mkdir(logs,exist_ok=True)
            self.files.safe_path(WORKSPACE_SCRIPT_OUTPUT_DIR,directory=True)
            job=Path(tempfile.mkdtemp(prefix="job-",dir=logs))
            with hold_directories(self.root.parent,job):
                with (job/"stdout.log").open("xb") as out,(job/"stderr.log").open("xb") as err:
                    result=Runtime.run([sys.executable,"-u",str(path),*arguments],cwd=path.parent,
                        env=Runtime.environment(overrides={"PYTHONIOENCODING":"utf-8"}),timeout=self.limit("script_seconds"),stdout=out,stderr=err)
                info=dict(relative_path=relative,sha256=expected_sha.lower(),state="timed_out" if result.timed_out else "finished",
                    exit_code=result.returncode,timed_out=result.timed_out,elapsed_seconds=result.elapsed,
                    working_directory=path.parent.relative_to(self.root).as_posix(),logs_retained=True,
                    status_file=(job/WORKSPACE_SCRIPT_STATUS_FILE).relative_to(self.root).as_posix(),
                    keep_logs=keep_logs)
                truncated=False
                for name in ("stdout","stderr"):
                    log=job/(name+".log")
                    with log.open(encoding="utf-8-sig",errors="replace") as stream:
                        preview=stream.read(self.limit("text_page_chars")+1)
                    cap=self.limit("text_page_chars")
                    info[name]=preview[:cap];info[name+"_truncated"]=len(preview)>cap
                    info[name+"_file"]=log.relative_to(self.root).as_posix()
                    truncated|=info[name+"_truncated"]
                if not keep_logs and not truncated:
                    for name in ("stdout","stderr"):
                        (job/(name+".log")).unlink()
                        info.pop(name+"_file")
                    info.pop("status_file");info["logs_retained"]=False
                else:Files(follow_links=False).write_json(job/WORKSPACE_SCRIPT_STATUS_FILE,info)
            if not info["logs_retained"]:job.rmdir()
        return info

    def service(self,**options):
        server=MCP("Workspace")
        server.build_server(strict_arguments=True,instructions=module_instructions(__file__),**options)
        downloads=FileDownloads(server,options,scope=self.files.scope,prepare_download=self.prepare_download,seconds=self.limit("download_link_seconds"))
        read=ToolAnnotations(readOnlyHint=True)
        write=ToolAnnotations(readOnlyHint=False,destructiveHint=False)
        destructive=ToolAnnotations(readOnlyHint=False,destructiveHint=True)
        @server.tool(description=C.WORKSPACE_DESC_WORKSPACE_DIRECTORY_LIST,annotations=read,structured_output=True)
        async def workspace_directory_list(directory:str="",cursor:str|None=None,limit:int|None=None)->dict[str,Any]:
            result=await run_in_threadpool(self.list_directory,directory,cursor,limit)
            return result
        @server.tool(description=C.WORKSPACE_DESC_WORKSPACE_FILE_READ,annotations=read,structured_output=True)
        async def workspace_file_read(relative_path:str,cursor:str|None=None,as_base64:bool=False)->dict[str,Any]:
            result=await run_in_threadpool(self.read,relative_path,cursor,as_base64)
            return downloads.issue(result,relative_path)
        @server.tool(description=C.WORKSPACE_DESC_WORKSPACE_FILE_SEARCH,annotations=read,structured_output=True)
        async def workspace_file_search(query:str,limit:int|None=None,directory:str|None=None,cursor:str|None=None)->dict[str,Any]:
            return await run_in_threadpool(self.search,query,limit,directory,cursor)
        @server.tool(description=C.WORKSPACE_DESC_WORKSPACE_FILE_WRITE,annotations=write,structured_output=True)
        async def workspace_file_write(relative_path:str,content:str,content_encoding:Literal["utf-8","base64"]="utf-8",expected_sha256:str|None=None)->dict[str,Any]:
            return await run_in_threadpool(self.write,relative_path,content,content_encoding,expected_sha256)
        @server.tool(description=C.WORKSPACE_DESC_WORKSPACE_DIRECTORY_CREATE,annotations=write,structured_output=True)
        async def workspace_directory_create(relative_path:str)->dict[str,Any]:
            return await run_in_threadpool(self.create_directory,relative_path)
        @server.tool(description=C.WORKSPACE_DESC_SQLITE_DATABASE_CREATE,annotations=write,structured_output=True)
        async def sqlite_database_create(relative_path:str)->dict[str,Any]:
            return await run_in_threadpool(self.create_database,relative_path)
        @server.tool(annotations=read,structured_output=True)
        async def sqlite_database_inspect(relative_path:str,offset:int=0,limit:int|None=None)->dict[str,Any]:
            """Inspect all schema objects unless the caller requests a page."""
            return await run_in_threadpool(self.inspect_database,relative_path,offset,limit)
        @server.tool(description=C.WORKSPACE_DESC_SQLITE_COMMANDS_EXECUTE,annotations=destructive,structured_output=True)
        async def sqlite_commands_execute(relative_path:str,statements:list[str],write:bool=False,max_rows:int|None=None,atomic:bool|None=None)->dict[str,Any]:
            return await run_in_threadpool(self.database_commands,relative_path,statements,write,max_rows,atomic)
        if self.settings.get("enable_delete") is True:
            @server.tool(annotations=destructive,structured_output=True)
            async def workspace_file_delete(relative_path:str,expected_sha256:str)->dict[str,Any]:
                """Send the hash-checked file to the operating system trash; report failure if unavailable."""
                return await run_in_threadpool(self.quarantine_file,relative_path,expected_sha256)
            @server.tool(description=C.WORKSPACE_DESC_WORKSPACE_DIRECTORY_DELETE,annotations=destructive,structured_output=True)
            async def workspace_directory_delete(relative_path:str)->dict[str,Any]:
                return await run_in_threadpool(self.delete_empty_directory,relative_path)
        if self.settings.get("enable_execute") is True:
            @server.tool(description=C.WORKSPACE_DESC_WORKSPACE_SCRIPT_RUN,annotations=destructive,structured_output=True)
            async def workspace_script_run(relative_path:str,expected_sha256:str,arguments:list[str]|None=None,wait:bool=True,keep_logs:bool=False)->dict[str,Any]:
                return await run_in_threadpool(self.run_script,relative_path,expected_sha256,arguments,wait,keep_logs)
        return server

    def page(self,params):
        query=params.get("query",[""])[0];relative=params.get("relative_path",[None])[0]
        cursor=params.get("cursor",[None])[0];directory=params.get("directory",[""])[0]
        data=self.read(relative,cursor) if relative is not None else self.search(query,limit=self.limit("search_page"),directory=directory,cursor=cursor) if query else self.list_directory(directory,cursor,limit=self.limit("list_page"))
        sections=[dict(title="File" if relative is not None else "Workspace",data=data,options={"links":["relative_path","next_cursor"],"expand":True}),
                  dict(title="Search",form={"action":"search","submitLabel":"Search","fields":[{"name":"query","value":query}]}),
                  dict(title="Permissions",data={key:self.settings.get(key) for key in ("allow_write","enable_delete","enable_execute")})]
        navigation={"links":{"relative_path":[{"when":{"kind":"directory"},"param":"directory"},{"keep":["directory"]}],"next_cursor":{"param":"cursor","keep":["relative_path","directory","query"]}},"forms":{"search":{"fields":["query"]}}}
        return UI().document("Workspace",sections,description="Read-only browser. Mutations are explicit MCP capabilities.",navigation=navigation)

if __name__=="__main__":
    launch(Workspace,WORKSPACE_DEFAULTS,namespace="Workspace",resource_key="workfolder",backup=False)
