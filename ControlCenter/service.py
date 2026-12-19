"""Independent MCP background service; local authenticated shutdown."""
from pathlib import Path
from threading import Event, Thread
import argparse, logging, hmac
from typing import Any

from mcp.types import ToolAnnotations
from starlette.responses import JSONResponse, PlainTextResponse
from Toolbox.Runtime import Runtime
from Toolbox.MCP import MCP
from Composition.Installation import Installation, MODULES, SOURCE_ROOT
from Composition.OAuth import mcp_origin
from Composition.global_constants import GLB_LOCAL_HOST, GLB_HEALTH_ROUTE
from ControlCenter.constants import CONTROL_VERSION, CONTROL_REFRESH_SECONDS
from ControlCenter import constants as C
from ControlCenter.ProcessState import ProcessState
from ControlCenter.Manual import module_manual
from ControlCenter.constants import CONTROL_STOP_ROUTE
from Composition.UsageLog import install_usage_log

LOG=logging.getLogger(__name__)

def origin(port):
    return f"http://{GLB_LOCAL_HOST}:{port}"

def host(port):
    return f"{GLB_LOCAL_HOST}:{port}"

def shared_tools(server, installation, name, maintenance):
    """Owner tools are registered once, not repeated in each application."""
    readonly=ToolAnnotations(readOnlyHint=True)
    @server.tool(annotations=readonly,structured_output=True)
    async def tool_guide() -> dict[str, Any]:
        """What can I do with this module, and how? Returns the complete guide to all available tools, their purposes, arguments, constraints and operational instructions in one Markdown document. No arguments needed."""
        return {C.CONTROL_MANUAL_RESULT:await module_manual(server,MODULES[name].name)}

    @server.tool(annotations=readonly,structured_output=True)
    def get_runtime_info() -> dict[str, Any]:
        """Report service identity, version and current maintenance status."""
        return {"module":MODULES[name].name,"version":CONTROL_VERSION,**Runtime.system_info(),"maintenance":dict(maintenance)}

    catalog=installation.instruction_catalog()
    catalog.ensure(SOURCE_ROOT)
    installation.migrate_instruction_edits(catalog)
    registered,server.effective_instructions=MCP.bind_live_advertisement(
        server.mcp,lambda:catalog.read(name).text_for_client())
    catalog.register(name,registered['descriptions'])
    stored=catalog.read(name)
    server.advertisement_defaults={'instructions':stored.instructions.default_value,
        'descriptions':{tool:text.default_value for tool,text in stored.tools.items()}}

def maintain_memory(core,stop,report,installation=None):
    from Applications.Memory.MemoryDiscovery import refresh_once
    from Applications.Memory.UnslothCapture import synchronization
    from Applications.Memory.MemoryContentMap import ContentMapMonitor
    sync=None;source=None;content_map_monitor=None
    report[C.CONTROL_MAINTENANCE_STATUS]=C.CONTROL_MAINTENANCE_STARTING
    try:
        content_map_monitor=ContentMapMonitor(core)
        while not stop.is_set():
            if installation is not None:
                try:
                    doc=installation.load()
                    desired=installation.unsloth_source(doc) if installation.automatic_capture(doc) else None
                    if desired!=source:
                        if sync:sync.close()
                        source=desired;sync=synchronization(core,source) if source else None
                    if not installation.automatic_capture(doc):
                        report[C.CONTROL_MAINTENANCE_CAPTURE]={C.CONTROL_MAINTENANCE_STATE:C.CONTROL_MAINTENANCE_DISABLED}
                    elif desired is None:
                        report[C.CONTROL_MAINTENANCE_CAPTURE]={C.CONTROL_MAINTENANCE_STATE:C.CONTROL_MAINTENANCE_UNAVAILABLE,C.CONTROL_MAINTENANCE_ERROR:C.CONTROL_MAINTENANCE_NO_SOURCE}
                    elif installation.resource(C.CONTROL_MEMORY_MODULE,doc).resolve()!=core.path.resolve():
                        report[C.CONTROL_MAINTENANCE_CAPTURE]={C.CONTROL_MAINTENANCE_STATE:C.CONTROL_MAINTENANCE_RESTART}
                    else:
                        report[C.CONTROL_MAINTENANCE_CAPTURE]=dict(sync.refresh())
                except (ValueError,OSError) as exc:
                    report[C.CONTROL_MAINTENANCE_CAPTURE]={C.CONTROL_MAINTENANCE_STATE:C.CONTROL_MAINTENANCE_UNAVAILABLE,C.CONTROL_MAINTENANCE_ERROR:str(exc)}
            try:
                processed,updated=refresh_once(core,limit=core.limit(C.CONTROL_MEMORY_CONTEXT_BATCH_KEY),
                    target_chars=core.limit(C.CONTROL_MEMORY_CONTEXT_TARGET_CHARS_KEY),stop=stop,report=report,content_map_monitor=content_map_monitor)
                report.update({C.CONTROL_MAINTENANCE_STATUS:C.CONTROL_MAINTENANCE_INDEXING if processed else C.CONTROL_MAINTENANCE_IDLE,C.CONTROL_MAINTENANCE_UPDATED:report.get(C.CONTROL_MAINTENANCE_UPDATED,0)+updated})
                if not processed:stop.wait(CONTROL_REFRESH_SECONDS)
                elif not updated:stop.wait(CONTROL_REFRESH_SECONDS)
            except Exception as exc:
                if stop.is_set():break
                report.update({C.CONTROL_MAINTENANCE_STATUS:C.CONTROL_MAINTENANCE_FAILED,C.CONTROL_MAINTENANCE_ERROR:type(exc).__name__})
                LOG.exception(C.CONTROL_MAINTENANCE_LOG_ERROR)
                stop.wait(CONTROL_REFRESH_SECONDS)
            else:report.pop(C.CONTROL_MAINTENANCE_ERROR,None)
    finally:
        if sync:sync.close()
        if content_map_monitor:content_map_monitor.close()
        report[C.CONTROL_MAINTENANCE_STATUS]=C.CONTROL_MAINTENANCE_STOPPED

def serve(installation,name,ticket,stop):
    doc=installation.load(require_resources=True,only={name})
    if not installation.mcp_enabled(name,doc):raise ValueError("Module MCP is disabled or in automatic import mode.")
    record=ProcessState(installation,name).read()
    if not record or record["instance"]!=ticket:raise ValueError("Missing or changed MCP lifecycle record.")
    core=installation.app(name,doc)
    access=installation.access(name,doc)
    settings=installation.settings(name,doc)
    port=settings.get("port")
    issuer=mcp_origin(settings)
    if (port,issuer,str(installation.resource(name,doc)))!=(record["port"],record["origin"],record["resource"]):
        raise ValueError("Configuration changed during MCP startup. Start again.")
    report={"status":"not applicable"}
    provider=access.provider(issuer)
    options=access.options(provider)
    service=core.service(**options)
    shared_tools(service,installation,name,report)
    # Record actual SDK-dispatched calls (including shared tools), not UI actions.
    install_usage_log(service.mcp, installation.module_root.parent, MODULES[name].name)
    access.register_approval_route(service.mcp,provider)
    mcp_app=access.guard_http(service.http_app(),provider.issuer)
    ready=Event()
    async def dispatch(scope,receive,send):
        if scope["type"]=="lifespan":
            async def observed(message):
                if message["type"]=="lifespan.startup.complete":ready.set()
                if message["type"]=="lifespan.shutdown.complete":ready.clear()
                await send(message)
            return await mcp_app(scope,receive,observed)
        if scope["type"]!="http":return
        path=scope["path"]
        if path in (GLB_HEALTH_ROUTE,CONTROL_STOP_ROUTE):
            headers=scope.get("headers",[])
            actual=[v.lower() for k,v in headers if k.lower()==b"host"]
            if actual!=[host(port).encode("ascii")]:
                return await PlainTextResponse("Forbidden host",403)(scope,receive,send)
            if path==CONTROL_STOP_ROUTE:
                if scope["method"]!="POST":return await PlainTextResponse("Method not allowed",405)(scope,receive,send)
                def one(key):
                    values=[v for k,v in headers if k.lower()==key]
                    return values[0] if len(values)==1 else b""
                if not (hmac.compare_digest(one(b"x-mm-control"),record["control"].encode("ascii")) and
                        hmac.compare_digest(one(b"x-mm-instance"),ticket.encode("ascii"))):
                    return await PlainTextResponse("Forbidden",403)(scope,receive,send)
                await JSONResponse({"stopping":True},headers={"Cache-Control":"no-store"})(scope,receive,send)
                stop.set();return
            if scope["method"]!="GET":return await PlainTextResponse("Method not allowed",405)(scope,receive,send)
            return await JSONResponse({"ready":ready.is_set(),"module":name,"instance":ticket},
                status_code=200 if ready.is_set() else 503,headers={"Cache-Control":"no-store"})(scope,receive,send)
        return await mcp_app(scope,receive,send)
    workers=[]
    with Runtime.bind_socket(port,host=GLB_LOCAL_HOST) as listener:
        if name=="memory":
            from Applications.Memory.MemoryGMM import maintain
            gmm_report={"status":"starting"}
            report["gmm"]=gmm_report
            workers=[Thread(target=maintain_memory,args=(core,stop,report,installation),name="Memory-maintenance",daemon=True),
                Thread(target=maintain,args=(core,installation.gmm_cache_directory(doc),stop,gmm_report),
                    kwargs={"configuration":lambda:installation.settings(name,installation.load()),"lock_directory":installation.lock_directory(doc)},
                    name="Memory-GMM",daemon=True)]
            for worker in workers:worker.start()
        try:
            Runtime.serve_asgi(dispatch,host=GLB_LOCAL_HOST,port=port,sockets=[listener],
                stop_event=stop,proxy_headers=False,access_log=False,log_level="info")
        finally:
            stop.set()
            for worker in workers:worker.join(timeout=10)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--state",required=True,type=Path)
    parser.add_argument("--module",required=True,choices=MODULES)
    parser.add_argument("--module-root",type=Path)
    parser.add_argument("--instance",required=True)
    args=parser.parse_args()
    installation=Installation(args.state,module_root=args.module_root)
    ProcessState(installation,args.module).mark_started(args.instance)
    try:serve(installation,args.module,args.instance,Event())
    finally:ProcessState(installation,args.module).mark_stopped(args.instance)
if __name__=="__main__":main()
