"""Standalone read-only Library application using the OO toolbox.
Owner-selected file source; credentials and configuration outside that source.
"""
# Direct script entry; ordinary imports never modify sys.path.
if not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0,str(_Path(__file__).resolve().parents[2]))

from pathlib import Path,PureWindowsPath
import os,time,json,base64
from typing import Any,Literal
from Toolbox.Files.Files import Files
from Toolbox.Configuration.Configuration import Configuration
from Toolbox.MCP.MCP import MCP
from Applications.Instructions import module_instructions
from Toolbox.UI.UI import UI
from Composition.LocalApplication import launch,FileDownloads
from mcp.types import CallToolResult,ImageContent,TextContent,ToolAnnotations
from starlette.concurrency import run_in_threadpool

from Composition.FileResourcePolicy import private_path

from Applications.Library.constants import (LIBRARY_DEFAULTS, LIBRARY_TEXT_TYPES, LIBRARY_IMAGE_TYPES)

from Composition.global_constants import GLB_IGNORED_FILE_NAMES

from Applications.Library import constants as C

DEFAULTS = LIBRARY_DEFAULTS

class Library:
    def __init__(self,root,*,settings=None,initialize=False,state_root=None,index_search=None,text_types=LIBRARY_TEXT_TYPES):
        self.settings=settings or Configuration(LIBRARY_DEFAULTS)
        self.root=Path(root).absolute()
        if initialize:
            if state_root is None or self.root!=Path(state_root)/LIBRARY_DEFAULTS["library"]:
                raise ValueError("Init creates only the default empty experimental library.")
            Files(follow_links=False).mkdir(self.root,parents=True,exist_ok=True)
        self.reader=Files.rooted_reader(self.root,text_types=text_types,deny=private_path,
            skip_names=GLB_IGNORED_FILE_NAMES,page_chars=self.limit("text_page_chars"),
            cursor_chars=self.limit("cursor_chars"))
        self.index_search=index_search or self.windows_search

    def limit(self,key):return self.settings.integer(key,minimum=1)

    def get(self,relative,cursor=None):
        result=self.reader.get(relative,cursor)
        result["project"]=self.project(relative)
        return result

    project=staticmethod(Files.top_level_folder)

    def prepare_download(self,relative,expected_sha,expected_size):
        return self.reader.prepare_download(relative,expected_sha,expected_size)

    def project_names(self,project=None):
        """List top-level safe folders without crawling their contents."""
        if project is not None:
            self.reader.safe_path(project,directory=True)
            return [project]
        names=[]
        root=self.reader.safe_path('',directory=True)
        with os.scandir(root) as entries:
            for entry in entries:
                try:
                    if entry.is_dir(follow_symlinks=False) and not Files._linked(Path(entry.path)):
                        self.reader.safe_path(entry.name,directory=True)
                        names.append(entry.name)
                except (OSError,ValueError):
                    continue
        return sorted(names,key=lambda n:(n.casefold(),n))

    def list(self,project=None,cursor=None,limit=None):
        if limit is not None and (type(limit) is not int or limit<1):
            raise ValueError("Invalid supplied list_page policy.")
        if project is not None and (not isinstance(project,str) or len(PureWindowsPath(project).parts)!=1):
            raise ValueError('Use an exact top-level project folder name.')
        identity=['library-list-v2',project or '']
        after,total,skipped=self.reader.scan_cursor(cursor,identity,directory=project or '')
        deadline=time.monotonic()+self.limit("scan_seconds")
        page=[]
        position=after
        complete=True
        for relative,item,kind in self.reader.scan_entries(project or '',after):
            if (limit is not None and len(page)>=limit) or (position!=after and time.monotonic()>=deadline):
                complete=False
                break
            position=relative
            if kind=='file':
                page.append(dict(item,project=self.project(relative)))
                total+=1
            elif kind=='skipped':
                skipped+=1
        return dict(files=page,projects=self.project_names(project),
            total_files=total if complete else None,files_seen=total,
            skipped_unavailable_or_links=skipped,scan_complete=complete,
            next_cursor=None if complete else self.reader.encode([identity,position,total,skipped]),
            reminder='Live paginated listing. Projects list safe top-level folders without crawling them; total_files is exact only at scan completion. Follow next_cursor even if the page is empty. Files added or moved during a scan may require a new scan.')

    def windows_search(self,query):
        return [], 'Portable library search checks filenames only. No OS content index is used.'

    def search(self,query,project=None,limit=None,cursor=None):
        if not isinstance(query,str) or not query.strip() or len(query)>self.limit("search_query_chars") or '\x00' in query:
            raise ValueError("Invalid supplied query_chars policy.")
        if limit is not None and (type(limit) is not int or limit<1):
            raise ValueError("Invalid supplied search_page policy.")
        if project is not None and (not isinstance(project,str) or len(PureWindowsPath(project).parts)!=1):
            raise ValueError('Use an exact top-level project folder name.')
        identity=['library-search-v2',project or '',query]
        after,total,skipped=self.reader.scan_cursor(cursor,identity,directory=project or '')
        deadline=time.monotonic()+self.limit("scan_seconds")
        indexed,warning=self.index_search(query)
        indexed_paths=set()
        stale=0
        for indexed_path in indexed:
            try:
                relative=Path(indexed_path).relative_to(self.root).as_posix()
                safe=self.reader.safe_path(relative)
                if project is not None and not safe.is_relative_to(self.reader.safe_path(project,directory=True)):
                    stale+=1
                    continue
                indexed_paths.add(relative.casefold())
            except (ValueError,OSError):
                stale+=1
        matches=[]
        position=after
        complete=True
        for relative,item,kind in self.reader.scan_entries(project or '',after):
            if (limit is not None and len(matches)>=limit) or (position!=after and time.monotonic()>=deadline):
                complete=False
                break
            position=relative
            if kind=='skipped':
                skipped+=1
            elif kind=='file':
                total+=1
                matched_on=[]
                if query.casefold() in relative.casefold():
                    matched_on.append('filename_or_path')
                if relative.casefold() in indexed_paths:
                    matched_on.append('windows_indexed_contents')
                if matched_on:
                    matches.append(dict(item,project=self.project(relative),matched_on=matched_on))
        return dict(matches=matches,more_matches=not complete,
            next_cursor=None if complete else self.reader.encode([identity,position,total,skipped]),
            files_seen=total,scan_complete=complete,
            index_warning=warning,
            stale_or_out_of_scope_index_hits_ignored=stale,skipped_unavailable_or_links=skipped,
            reminder='Follow next_cursor for the remaining scan, even if there are no matches on this page. No hit on an incomplete page proves absence.')


    def inspect(self,relative,page=1,mode="auto",sha256=None,offset=0):
        info,data=Files.inspect_document(self.reader,relative,page,mode,sha256,offset,
            max_bytes=self.limit("inspect_bytes"),max_pixels=self.limit("image_pixels"),
            max_edge=self.limit("preview_edge_pixels"),preview_bytes=self.limit("preview_bytes"),
            page_chars=self.limit("text_page_chars"))
        if info["next_read"] is not None:info["next_read"]=dict(tool="library_file_inspect",arguments=info["next_read"])
        info["original_with"]=dict(tool="library_file_read",arguments={"relative_path":relative})
        blocks=[TextContent(type="text",text=json.dumps(info,ensure_ascii=False))]
        if data is not None:blocks.append(ImageContent(type="image",data=base64.b64encode(data).decode("ascii"),mimeType=info["preview"]["mime_type"]))
        return CallToolResult(content=blocks,structuredContent=info)

    def service(self,**options):
        server=MCP("Library")
        server.build_server(strict_arguments=True,instructions=module_instructions(__file__),**options)
        downloads=FileDownloads(server,options,scope=self.reader.scope,prepare_download=self.prepare_download,seconds=self.limit('download_link_seconds'))
        read=ToolAnnotations(readOnlyHint=True)
        @server.tool(description=C.LIBRARY_DESC_LIBRARY_FILES_LIST,annotations=read,structured_output=True)
        async def library_files_list(project:str|None=None,cursor:str|None=None,limit:int|None=None)->dict[str,Any]:
            return await run_in_threadpool(self.list,project,cursor,limit)
        @server.tool(description=C.LIBRARY_DESC_LIBRARY_FILE_SEARCH,annotations=read,structured_output=True)
        async def library_file_search(query:str,project:str|None=None,limit:int|None=None,cursor:str|None=None)->dict[str,Any]:
            return await run_in_threadpool(self.search,query,project,limit,cursor)
        @server.tool(description=C.LIBRARY_DESC_LIBRARY_FILE_READ,annotations=read,structured_output=True)
        async def library_file_read(relative_path:str,cursor:str|None=None)->dict[str,Any]:
            result=await run_in_threadpool(self.get,relative_path,cursor)
            downloads.issue(result,relative_path)
            if Path(result["filename"]).suffix.lower() in LIBRARY_IMAGE_TYPES:
                result["inspect_with"]=dict(tool="library_file_inspect",arguments=dict(relative_path=relative_path,page=1,mode="auto",sha256=result["sha256"]))
            return result
        @server.tool(description=C.LIBRARY_DESC_LIBRARY_FILE_INSPECT,annotations=read,structured_output=False)
        async def library_file_inspect(relative_path:str,page:int=1,mode:Literal["auto","text","image"]="auto",sha256:str|None=None,offset:int=0)->CallToolResult:
            return await run_in_threadpool(self.inspect,relative_path,page,mode,sha256,offset)
        return server

    def page(self,params):
        query=params.get("query",[""])[0];relative=params.get("relative_path",[None])[0]
        cursor=params.get("cursor",[None])[0];project=params.get("project",[None])[0]
        data=self.get(relative,cursor) if relative is not None else self.search(query,project=project,cursor=cursor,limit=self.limit("search_page")) if query else self.list(project=project,cursor=cursor,limit=self.limit("list_page"))
        sections=[dict(title="File" if relative is not None else "Files",data=data,options={"links":["relative_path","next_cursor"],"expand":True}),
                  dict(title="Search",form={"action":"search","submitLabel":"Search","fields":[{"name":"query","value":query}]}),
                  dict(title="Diagnostics",data={"mode":"Read-only","configuration":self.settings.as_dict()})]
        navigation={"links":{"relative_path":{},"next_cursor":{"param":"cursor","keep":["relative_path","query","project"]}},"forms":{"search":{"fields":["query"]}}}
        return UI().document("Library",sections,description="Original files — read-only browser",navigation=navigation)

if __name__=="__main__":
    launch(Library,LIBRARY_DEFAULTS,namespace="Library",resource_key="library",backup=False)
