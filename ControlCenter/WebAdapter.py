"""Laboratory HTTP transport: explicit routes, existing application calls, no SQL."""
from pathlib import Path
import json,hmac,sqlite3,inspect
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.routing import Route
from starlette.responses import JSONResponse,FileResponse,PlainTextResponse
from ControlCenter.WebConstants import ROOT,WEB,API,MEDIA,ASSETS,FRONTEND_HEADERS,BROWSE_PREFIX,BROWSE_ACTIONS,DIAGNOSTIC_PATHS,EXTRA_ROUTES,ADMIN_MODULES_ROUTE,ADMIN_READ_ROUTE,ADMIN_UPDATE_ROUTE,ADMIN_GENERAL_ROUTE,OFFLINE_CATALOG_STATUS,BACKGROUND_ROUTES,ADMIN_SELECT_FOLDER_ROUTE,ADMIN_SELECT_UNSLOTH_FILE_ROUTE,SKILLS_IMPORT_PREVIEW_ROUTE,SKILLS_IMPORT_COMMIT_ROUTE,SKILLS_IMPORT_PAGE_ROUTE,SKILLS_IMPORT_DISCARD_ROUTE,MODULE_DIAGNOSTICS_ROUTE
from Composition.Installation import Installation,MODULES
from Composition.UsageLog import read_calls,read_call,usage_options,save_options
from Composition.UsageLog.constants import USAGE_LOG_STATUS_PENDING,USAGE_LOG_STATUS_SUCCESS,USAGE_LOG_STATUS_ERROR,USAGE_LOG_STATUS_CANCELLED
from ControlCenter.controller import Controller
from ControlCenter.Diagnostics import snapshot as module_diagnostics
from ControlCenter.constants import CONTROL_UI_HEADERS,CONTROL_UI_REQUEST_BYTES
from ControlCenter.service import shared_tools
from Composition.Administration import Administration
from ControlCenter.ProcessState import ProcessState
from Applications.Memory.Memory import MemoryAPI
from Applications.Memory.MemoryBrowser import MemoryBrowser
from Applications.Memory import MemoryDiagnostics
from Applications.Skills.DocumentPage import DocumentPage
from Applications.Skills.constants import SKILLS_IMPORT_INPUT_LIMIT,SKILLS_IMPORT_ERR_INPUT,SKILLS_CONTENT_MAP_TAG_COUNT,SKILLS_DEFAULTS
from Applications.PromptLog.ConversationBrowser import ConversationBrowser
from Applications.PromptLog.RecallPreview import preview_settings,preview_recall
from ControlCenter.WebConstants import PROMPTLOG_TEST_ROUTE
from ControlCenter.InstallationAuthentication import InstallationAuthentication
from ControlCenter.FolderPicker import select_folder,select_unsloth_file
from ControlCenter.Manual import module_manual
from ControlCenter.constants import CONTROL_VERSION,CONTROL_RELEASE_NAME,CONTROL_DESKTOP_REFRESH_MS

MEMORY_ORIENTATION_ROUTE = "/memory/orientation"
MEMORY_DIRECT_WRITE_LIMIT = "direct_write_bytes"
# A one-byte character may require six bytes as a JSON Unicode escape.
JSON_MAX_ESCAPE_RATIO = len(r"\u0000")


class PayloadTooLarge(ValueError):
    pass


async def read_bounded(request, limit, message):
    raw=bytearray()
    async for chunk in request.stream():
        if len(chunk)>limit-len(raw):
            raise PayloadTooLarge(message)
        raw.extend(chunk)
    return raw


class Adapter:
    json_request_bytes=CONTROL_UI_REQUEST_BYTES

    def __init__(self,installation=None):
        self.installation=installation or Installation()
        self.installation.open_local()
        self.controller=Controller(self.installation)
        self.document_page=None
        self.document_key=None
        def core(name):
            return self.installation.app(name,self.installation.load())
        self.core=core
        def memory():return MemoryAPI(core("memory"))
        def skills_page():
            doc=self.installation.load()
            key=(self.installation.resource("skills",doc),self.installation.settings("skills",doc).as_dict())
            if key!=self.document_key:
                self.document_page=DocumentPage(core("skills"));self.document_key=key
            return self.document_page
        self.skills_page=skills_page
        def recall_options():
            return preview_settings(self.installation.settings("promptlog",self.installation.load()))
        def recall_preview(prompt,limit=None):
            document=self.installation.load()
            return preview_recall(self.installation.resource("promptlog",document),
                self.installation.settings("promptlog",document),prompt,limit)
        # These are explicit HTTP contracts, not public Python method dispatch.
        self.gets={
            PROMPTLOG_TEST_ROUTE:recall_options,
            "/status":lambda:self.controller.status(),
            "/tdx/current":lambda:core("tdx").content_map(),
            "/tdx/archive":lambda:core("tdx").archive(),
            MEMORY_ORIENTATION_ROUTE:lambda:memory().orientation_documents(include_original=True),
            "/memory/browse":lambda:MemoryBrowser(core("memory")).api("list",{}),
            "/skills/content-map":lambda:core("skills").content_map(),
            EXTRA_ROUTES["skills_books"]:self.skills_books,
            "/workspace/list":lambda:core("workspace").list_directory(),
            "/library/list":lambda:core("library").list(),
            "/usage":lambda:read_calls(ROOT,page_size=usage_options(ROOT)["page_size"]),
        }
        self.posts={
            PROMPTLOG_TEST_ROUTE:recall_preview,
            "/tdx/read":lambda task_id:core("tdx").read(task_id,history=True),
            "/tdx/preview":lambda task_id:core("tdx").archive(task_id),
            "/tdx/select":lambda task_id,expected_current_task_id:core("tdx").archive(task_id,confirm=True,expected_current_task_id=expected_current_task_id),
            "/memory/read":lambda **data:memory().read(**data),
            MEMORY_ORIENTATION_ROUTE:lambda key,body,expected_revision,reset=False:memory().update_orientation(key,body,expected_revision,actor="local-owner",actor_kind="user",reset=reset),
            "/skills/search":lambda **data:skills_page().search(data),
            "/skills/read":lambda **data:skills_page().read(data),
            "/promptlog/read":lambda conversation_id,pageNumber=1:core("promptlog").read_prompts(conversation_id,pageNumber),
            "/workspace/read":lambda relative_path,cursor=None:core("workspace").read(relative_path,cursor),
            "/library/read":lambda relative,cursor=None:core("library").get(relative,cursor),
            "/service/start":lambda name:self.controller.start([name]),
            "/service/stop":lambda name:(self.controller.stop(name),self.controller.status())[1],
        }
        # Translate browser arguments into the existing provider's request format.
        def browse(action,**params):
            return MemoryBrowser(core("memory")).api(action,{k:[str(v)] for k,v in params.items() if v is not None})
        def diagnostic(path,**params):
            return MemoryDiagnostics.api(core("memory"),path,
                {k:json.dumps(v) if isinstance(v,dict) else str(v) for k,v in params.items() if v is not None})
        self.posts.update({BROWSE_PREFIX+action:(lambda action=action,**params:browse(action,**params))
                           for action in BROWSE_ACTIONS})
        self.posts.update({route:(lambda path=path,**params:diagnostic(path,**params))
                           for route,path in DIAGNOSTIC_PATHS.items()})
        self.gets[EXTRA_ROUTES["usage_options"]]=lambda:usage_options(ROOT)
        self.posts.update({
            EXTRA_ROUTES["workspace_list"]:lambda **params:core("workspace").list_directory(**params),
            EXTRA_ROUTES["workspace_search"]:lambda **params:core("workspace").search(**params),
            EXTRA_ROUTES["library_list"]:lambda **params:core("library").list(**params),
            EXTRA_ROUTES["library_search"]:lambda **params:core("library").search(**params),
            EXTRA_ROUTES["skills_import"]:lambda source,relative_path,title=None:core("skills").import_from(source,relative_path,title),
            EXTRA_ROUTES["usage_page"]:self.usage_page,
            EXTRA_ROUTES["usage_detail"]:lambda record_id:read_call(ROOT,record_id),
            EXTRA_ROUTES["service_start_all"]:lambda:self.controller.start(),
            EXTRA_ROUTES["service_stop_all"]:lambda:(self.controller.stop_all(),self.controller.status())[1],
        })
        self.authentication=InstallationAuthentication(self.installation)
        self.gets.update({"/authentication":self.authentication.read,"/ui/info":lambda:{"version":CONTROL_VERSION,"name":CONTROL_RELEASE_NAME,"refresh_ms":CONTROL_DESKTOP_REFRESH_MS}})
        self.posts.update({"/authentication":self.authentication.update,"/promptlog/conversations":lambda **params:ConversationBrowser(core("promptlog")).read(params),"/usage/settings":lambda **params:save_options(ROOT,**params),"/service/restart":self.restart,"/admin/manual":self.manual,"/memory/content-map":lambda:memory().content_map(),"/memory/projects":lambda **params:memory().project_search(**params)})
        self.gets[ADMIN_MODULES_ROUTE]=lambda:[{"key":key,"name":module.name} for key,module in MODULES.items()]
        self.administration=Administration(self.installation,self.prepare_server,lambda name:ProcessState(self.installation,name).active())
        self.posts[MODULE_DIAGNOSTICS_ROUTE]=lambda module:module_diagnostics(self.controller,module)
        self.posts[ADMIN_READ_ROUTE]=self.administration.read
        self.posts[ADMIN_UPDATE_ROUTE]=self.administration.update
        self.gets[ADMIN_GENERAL_ROUTE]=self.administration.read_general
        self.posts[ADMIN_SELECT_FOLDER_ROUTE]=self.choose_root_folder
        self.posts[ADMIN_SELECT_UNSLOTH_FILE_ROUTE]=self.choose_unsloth_database
        self.app=Starlette(routes=[
            Route("/",self.index),
            *[Route(path,self.asset) for path in ASSETS],
            Route(API+"/session",self.session),
            Route(API+"/{route:path}",self.call,methods=["GET","POST"]),
        ])
    def choose_root_folder(self,module,current=None,setting="root"):
        if setting!="root" or module not in MODULES:
            raise ValueError("Unknown folder setting.")
        document=self.installation.load()
        initial=Path(current).expanduser() if current else self.installation.resource(module,document)
        if not initial.is_absolute():initial=self.installation.root/initial
        return {"path":select_folder(initial)}

    def choose_unsloth_database(self,current=None):
        initial=Path(current).expanduser() if current else Path.home()
        if not initial.is_absolute():initial=self.installation.root/initial
        return {"path":select_unsloth_file(initial)}

    def restart(self,name=None):
        names=tuple(r["key"] for r in self.controller.status() if r["status"]=="Running") if name is None else (name,)
        for n in names:self.controller.stop(n)
        if names:self.controller.start(names)
        return self.controller.status()

    async def manual(self,module):
        return {"manual":await module_manual(self.prepare_server(module),MODULES[module].name)}

    def prepare_server(self,name):
        server=self.core(name).service()
        shared_tools(server,self.installation,name,OFFLINE_CATALOG_STATUS)
        return server

    async def index(self,request):return FileResponse(WEB/"index.html",media_type=MEDIA[".html"],headers=FRONTEND_HEADERS)
    async def asset(self,request):
        name=ASSETS[request.url.path]
        return FileResponse(WEB/name,media_type=MEDIA[Path(name).suffix],headers=FRONTEND_HEADERS)
    async def session(self,request):return JSONResponse({"csrf":request.scope["mm_session"]["csrf"]},headers=CONTROL_UI_HEADERS)
    def usage_page(self,**params):
        result=read_calls(ROOT,page_size=usage_options(ROOT)["page_size"],**params)
        result["statuses"]=[USAGE_LOG_STATUS_PENDING,USAGE_LOG_STATUS_SUCCESS,USAGE_LOG_STATUS_ERROR,USAGE_LOG_STATUS_CANCELLED]
        return result

    def skills_books(self):
        skills=self.core("skills")
        count=skills.settings.get(SKILLS_CONTENT_MAP_TAG_COUNT,default=SKILLS_DEFAULTS[SKILLS_CONTENT_MAP_TAG_COUNT])
        return skills.book_content_map(count)

    def json_budgets(self,route):
        if route==MEMORY_ORIENTATION_ROUTE:
            doc=self.installation.load()
            limit=self.installation.settings("memory",doc).integer(MEMORY_DIRECT_WRITE_LIMIT,minimum=1)
            return self.json_request_bytes+limit*JSON_MAX_ESCAPE_RATIO,limit
        return self.json_request_bytes,None

    async def preview_skills_file(self,request,session):
        page=self.skills_page()
        limit=page.core.limit(SKILLS_IMPORT_INPUT_LIMIT)
        name=request.query_params["name"]
        raw=await read_bounded(request,limit,SKILLS_IMPORT_ERR_INPUT)
        return await run_in_threadpool(page.preview,name,bytes(raw),session)

    async def call(self,request):
        route="/"+request.path_params["route"]
        try:
            if request.method=="GET":
                f=self.gets.get(route)
                if f is None:return PlainTextResponse("Unknown endpoint",404)
                result=await run_in_threadpool(f) if route in BACKGROUND_ROUTES else f()
                return JSONResponse(result,headers=CONTROL_UI_HEADERS)
            session=request.scope["mm_session"]["csrf"]
            if not hmac.compare_digest(request.headers.get("x-mm-csrf",""),session):
                return PlainTextResponse("Invalid session",403)
            if route==SKILLS_IMPORT_PREVIEW_ROUTE:
                return JSONResponse(await self.preview_skills_file(request,session),headers=CONTROL_UI_HEADERS)
            skill_actions={
                SKILLS_IMPORT_COMMIT_ROUTE:"commit",
                SKILLS_IMPORT_PAGE_ROUTE:"preview_page",
                SKILLS_IMPORT_DISCARD_ROUTE:"discard",
            }
            skill_action=skill_actions.get(route)
            f=self.posts.get(route)
            if f is None and not skill_action:return PlainTextResponse("Unknown endpoint",404)
            wire_limit,text_limit=self.json_budgets(route)
            raw=await read_bounded(request,wire_limit,f"JSON request exceeds the {wire_limit:,}-byte Control Center transport budget.")
            data=json.loads(raw)
            if not isinstance(data,dict):raise ValueError("Expected object")
            if text_limit is not None and isinstance(data.get("body"),str) and len(data["body"].encode("utf-8"))>text_limit:
                raise PayloadTooLarge(f"Orientation text exceeds Memory's {text_limit:,}-byte {MEMORY_DIRECT_WRITE_LIMIT} setting.")
            if skill_action:
                result=await run_in_threadpool(getattr(self.skills_page(),skill_action),data,session)
                return JSONResponse(result,headers=CONTROL_UI_HEADERS)
            result=await run_in_threadpool(f,**data) if route in BACKGROUND_ROUTES else f(**data)
            if inspect.isawaitable(result):result=await result
            return JSONResponse(result,headers=CONTROL_UI_HEADERS)
        except PayloadTooLarge as exc:
            return JSONResponse({"error":str(exc)},413,headers=CONTROL_UI_HEADERS)
        except (ValueError,TypeError,KeyError,OSError,RuntimeError,sqlite3.Error) as exc:
            return JSONResponse({"error":str(exc)},400,headers=CONTROL_UI_HEADERS)
