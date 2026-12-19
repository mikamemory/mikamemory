"""Independent MCP lifecycle for the web Control Center."""
import os,sys,subprocess,time
from Toolbox.Runtime import Runtime
from Toolbox.Authentication import Authentication
from Composition.Installation import MODULES,SOURCE_ROOT
from Composition.global_constants import GLB_LOCAL_HOST,GLB_MCP_ROUTE
from Composition.OAuth import mcp_origin
from ControlCenter.constants import CONTROL_STATUS_PORT_KEY
from ControlCenter.constants import CONTROL_START_SECONDS,CONTROL_STOP_SECONDS
from ControlCenter.ProcessState import ProcessState

class Controller:
    def __init__(self,installation):
        self.installation=installation
        self.children={}       # local Popen handles, not authoritative MCP state

    def lifecycle(self,name):return ProcessState(self.installation,name)

    def command(self,name,kind,ticket):
        return [sys.executable,"-m","ControlCenter."+kind,"--state",str(self.installation.root),
                "--module",name,"--instance="+ticket,"--module-root",str(self.installation.module_root)]

    def busy(self,port):
        # A bind probe establishes actual local availability; a TCP connection
        # timeout on an unused Windows port is not a service identity check.
        try:
            with Runtime.bind_socket(port,host=GLB_LOCAL_HOST):return False
        except OSError:return True

    def launch(self,name,doc):
        self.installation.ensure_runtime()
        lifecycle=self.lifecycle(name)
        with lifecycle.locked():
            doc=self.installation.load()
            if not self.installation.mcp_enabled(name,doc):raise ValueError("Module MCP is disabled or in automatic import mode.")
            old=lifecycle.read()
            if lifecycle.ready(old):return old
            if old:
                if self.busy(old["port"]):raise RuntimeError("Previous MCP identity not confirmed; its port is occupied.")
                if not old.get("stopped") and time.time()-old.get("created",0)<CONTROL_START_SECONDS:
                    raise RuntimeError("Previous MCP may still be starting. Check its log before retrying.")
                lifecycle.clear(old)
            if not doc["modules"][name]["enabled"]:raise ValueError("Module is disabled.")
            self.installation.validate(doc,require_resources=True,only={name})
            settings=self.installation.settings(name,doc)
            port=settings.get("port")
            with Runtime.bind_socket(port,host=GLB_LOCAL_HOST):pass
            record={"instance":Authentication.secret(),"control":Authentication.secret(),"created":time.time(),
                    "port":port,"origin":mcp_origin(settings),"resource":str(self.installation.resource(name,doc))}
            lifecycle.write(record)
            process=None
            try:
                # The MCP is intentionally detached from the desktop's lifetime.
                flags={"creationflags":subprocess.CREATE_NO_WINDOW|subprocess.CREATE_NEW_PROCESS_GROUP} if os.name=="nt" else {"start_new_session":True}
                with (self.installation.log_dir/(name+".log")).open("ab") as stream:
                    process=Runtime.start(self.command(name,"service",record["instance"]),cwd=SOURCE_ROOT,
                        stdout=stream,stderr=subprocess.STDOUT,**flags)
                self.children[name]=process
                Runtime.wait_until(lambda:lifecycle.ready(record),timeout=CONTROL_START_SECONDS,process=process)
                return lifecycle.read()
            except BaseException:
                if process is not None:Runtime.stop(process,timeout=CONTROL_STOP_SECONDS,force=True)
                self.children.pop(name,None);lifecycle.clear(record);raise

    def start(self,names=None):
        doc=self.installation.load()
        names=tuple(names) if names is not None else tuple(n for n in MODULES if self.installation.mcp_enabled(n,doc))
        errors=[]
        for name in names:
            try:self.launch(name,doc)
            except Exception as exc:errors.append(f"{MODULES[name].name}: {exc}")
        if errors:raise RuntimeError("; ".join(errors))
        return self.status()

    def stop(self,name):
        lifecycle=self.lifecycle(name)
        with lifecycle.locked():
            record=lifecycle.read()
            if record:
                if lifecycle.ready(record):
                    lifecycle.stop(record)
                    Runtime.wait_until(lambda:lifecycle.stopped(record) and not self.busy(record["port"]),timeout=CONTROL_STOP_SECONDS)
                elif self.busy(record["port"]):raise RuntimeError("MCP identity not confirmed; no shutdown request sent.")
                process=self.children.pop(name,None)
                if process is not None:process.wait(timeout=CONTROL_STOP_SECONDS)
                else:lifecycle.wait_windows_exit(record,CONTROL_STOP_SECONDS)
                lifecycle.clear(record)

    def stop_all(self):
        errors=[]
        for name in MODULES:
            try:self.stop(name)
            except Exception as exc:errors.append(f"{name}: {exc}")
        if errors:raise RuntimeError("; ".join(errors))

    def status(self):
        doc=self.installation.load()
        rows=[]
        for n,m in MODULES.items():
            settings=self.installation.settings(n,doc)
            lifecycle=self.lifecycle(n);record=lifecycle.read()
            active=record if lifecycle.ready(record) else None
            state="Running" if active else ("Disabled" if not doc["modules"][n]["enabled"] else "Stopped")
            automatic=n=="promptlog" and self.installation.automatic_capture(doc) and not active
            if automatic:
                try:
                    from Applications.Memory.UnslothSource import validate_source
                    source=self.installation.unsloth_source(doc)
                    if source is None or not source.is_file() or not self.installation.resource("memory",doc).is_file():
                        state="Not configured"
                    else:
                        validate_source(source)
                        memory=ProcessState(self.installation,"memory").active()
                        state="Automatic import" if memory else "Automatic import (Memory stopped)"
                        if memory and memory["resource"]!=str(self.installation.resource("memory",doc)):
                            state="Automatic import (restart Memory)"
                except (ValueError,OSError,__import__("sqlite3").Error):state="Failed"
            elif not active and state!="Disabled":
                if self.busy(settings.get("port")) or (record and self.busy(record["port"])):state="Failed"
                elif not self.installation.resource(n,doc).exists():state="Not configured"
                elif record:state="Failed"
            rows.append({"module":m.name,"key":n,"status":state,
                "automatic":automatic,
                CONTROL_STATUS_PORT_KEY:active[CONTROL_STATUS_PORT_KEY] if active else None,
                "mcp":None if automatic else (active["origin"] if active else mcp_origin(settings))+GLB_MCP_ROUTE,
                "browser":None,"pid":active.get("pid") if active else None})
        return rows
