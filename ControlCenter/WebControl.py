"""Owner-local browser ControlCenter, with browser-window lifetime tracking."""
import asyncio, os, sys, subprocess, shutil, hmac
from contextlib import ExitStack
from pathlib import Path
from threading import Event
from starlette.responses import JSONResponse,PlainTextResponse,StreamingResponse
from ControlCenter.WebAdapter import Adapter
from ControlCenter.WebConstants import (ROOT,HOST,WEB_CONTROL_MODULE,WEB_CONTROL_LOG,WEB_CONTROL_PROFILE,
 BROWSER_APP_ARGUMENT,BROWSER_PROFILE_ARGUMENT,WINDOWS_BROWSER_SIZE_ARGUMENT,WINDOWS_BROWSER_NAMES,MAC_BROWSER_NAMES,LINUX_BROWSER_NAMES,
 WEB_CONTROL_SETTINGS_FILE,WEB_CONTROL_PORT_KEY,WEB_CONTROL_REQUEST_BYTES_KEY,WEB_CONTROL_SESSION_ISSUER,WEB_CONTROL_SESSION_EXPIRY,
  WEB_CONTROL_IDLE_SECONDS_KEY,WEB_CONTROL_IDLE_SECONDS,WEB_CONTROL_PRESENCE_ROUTE,WEB_CONTROL_PRESENCE_PING_SECONDS,
 MAC_SYSTEM_BROWSER_OPEN)
from Composition.Installation import MODULES
from Composition.global_constants import GLB_HEALTH_ROUTE
from ControlCenter.constants import CONTROL_START_SECONDS,CONTROL_STOP_SECONDS,CONTROL_STOP_ROUTE,CONTROL_AUTH_UI,CONTROL_UI_REQUEST_BYTES
from ControlCenter.BrowserAccess import BrowserAccess
from ControlCenter.ProcessState import ProcessState
from ControlCenter.controller import Controller
from ControlCenter.service import origin,host
from Toolbox.Runtime import Runtime
from Toolbox.Authentication import Authentication
from Toolbox.Configuration import Configuration

def browser_access(a,record):
 return BrowserAccess(a.installation.ui_access(CONTROL_AUTH_UI,a.installation.load()),origin(record["port"]),record["instance"],record["port"],session_issuer=WEB_CONTROL_SESSION_ISSUER,session_expiry=WEB_CONTROL_SESSION_EXPIRY)

def web_settings(path):
 defaults={WEB_CONTROL_REQUEST_BYTES_KEY:CONTROL_UI_REQUEST_BYTES,
           WEB_CONTROL_IDLE_SECONDS_KEY:WEB_CONTROL_IDLE_SECONDS}
 try:
  settings=Configuration.load(path,defaults=defaults) if path.exists() else Configuration(defaults)
  return (settings.integer(WEB_CONTROL_REQUEST_BYTES_KEY,minimum=1),
          settings.integer(WEB_CONTROL_IDLE_SECONDS_KEY,minimum=0))
 except (OSError,ValueError) as exc:
  raise ValueError(f"Check the Control Center settings in {path.name}: {exc}") from exc

class BrowserLifetime:
 """All counters and deadlines belong to the server's ASGI event loop."""
 def __init__(self,idle_seconds,stop):
  self.idle_seconds=idle_seconds
  self.stop=stop
  self.draining=asyncio.Event()
  self.clients=0
  self.requests=0
  self.timer=None

 def cancel_timer(self):
  if self.timer is not None:
   self.timer.cancel()
   self.timer=None

 def arm_if_idle(self):
  self.cancel_timer()
  if self.idle_seconds and not (self.clients or self.requests or self.stop.is_set()):
   self.timer=asyncio.get_running_loop().call_later(self.idle_seconds,self.shutdown)

 def shutdown(self):
  self.cancel_timer()
  self.draining.set()
  self.stop.set()

 async def presence(self):
  # Stream comments keep proxies and browsers from treating a quiet tab as idle.
  yield b"data: ready\n\n"
  while not self.draining.is_set():
   try:await asyncio.wait_for(self.draining.wait(),WEB_CONTROL_PRESENCE_PING_SECONDS)
   except TimeoutError:yield b": keepalive\n\n"

 async def dispatch(self,scope,receive,send,ui_app):
  if scope["path"]==WEB_CONTROL_PRESENCE_ROUTE and scope["method"] in ("GET","HEAD"):
   # Keep the existing browser-session gate and accept the stream only from this UI.
   headers=dict(scope.get("headers",[]))
   site=headers.get(b"sec-fetch-site")
   same_origin=origin(scope["server"][1]).encode("ascii")
   if site!=b"same-origin" and not (site is None and
        (headers.get(b"origin")==same_origin or headers.get(b"referer",b"").startswith(same_origin+b"/"))):
    return await PlainTextResponse("Same-origin browser request required",403)(scope,receive,send)
   if self.draining.is_set():
    return await PlainTextResponse("Control Center is stopping",503)(scope,receive,send)
   if scope["method"]=="HEAD":
    return await PlainTextResponse("",204,headers={"Cache-Control":"no-store"})(scope,receive,send)
   self.clients+=1
   self.cancel_timer()
   try:
    return await StreamingResponse(self.presence(),media_type="text/event-stream",
      headers={"Cache-Control":"no-store"})(scope,receive,send)
   finally:
    self.clients-=1
    self.arm_if_idle()
  self.requests+=1
  self.cancel_timer()
  try:return await ui_app(scope,receive,send)
  finally:
   self.requests-=1
   self.arm_if_idle()

def serve(a,state,record):
 a.json_request_bytes,idle_seconds=web_settings(a.installation.root/WEB_CONTROL_SETTINGS_FILE)
 stop=Event()
 lifetime=BrowserLifetime(idle_seconds,stop)
 port=record["port"]
 with Runtime.bind_socket(port,host=HOST) as sock:
  browser=browser_access(a,record)
  async def ui(scope,receive,send):
   return await lifetime.dispatch(scope,receive,send,a.app)
  async def dispatch(scope,receive,send):
   if scope["type"]=="lifespan":
    lifetime.arm_if_idle()
    try:return await a.app(scope,receive,send)
    finally:lifetime.cancel_timer()
   if scope["type"]!="http":return
   headers=dict(scope.get("headers",[]))
   if headers.get(b"host",b"").lower()!=host(port).encode("ascii"):
    return await PlainTextResponse("Forbidden host",403)(scope,receive,send)
   if scope["path"]==GLB_HEALTH_ROUTE and scope["method"]=="GET":
    return await JSONResponse({"ready":True,"module":WEB_CONTROL_MODULE,"instance":record["instance"]})(scope,receive,send)
   if scope["path"]==CONTROL_STOP_ROUTE and scope["method"]=="POST":
    if not hmac.compare_digest(headers.get(b"x-mm-control",b""),record["control"].encode("ascii")) or not hmac.compare_digest(headers.get(b"x-mm-instance",b""),record["instance"].encode("ascii")):
     return await PlainTextResponse("Forbidden",403)(scope,receive,send)
    await JSONResponse({"stopping":True})(scope,receive,send);lifetime.shutdown();return
   return await browser.dispatch(scope,receive,send,ui)
  state.mark_started(record["instance"])
  try:Runtime.serve_asgi(dispatch,host=HOST,port=port,sockets=[sock],stop_event=stop,proxy_headers=False,access_log=False,log_level="warning")
  finally:state.mark_stopped(record["instance"])

def configured_port(path,reserved):
 snapshot=Configuration().snapshot(path)
 if snapshot.data is None:
  # Ask the OS for a free port, holding any reserved selections until we
  # choose one that does not collide with a stopped MCP's configured port.
  with ExitStack() as held:
   while True:
    port=held.enter_context(Runtime.bind_socket(host=HOST)).getsockname()[1]
    if port not in reserved:return port,snapshot
 try:
  port=Configuration.load(path).integer(WEB_CONTROL_PORT_KEY,minimum=1,maximum=65535)
 except (OSError,ValueError) as exc:
  raise ValueError(f"Check the Control Center port in {path.name}: {exc}") from exc
 if port in reserved:
  raise ValueError(f"Control Center port {port} is assigned to an MCP. Choose a different port in {path.name}.")
 try:
  with Runtime.bind_socket(port,host=HOST):pass
 except OSError as exc:
  raise ValueError(f"Control Center port {port} is unavailable. Stop its other user or choose a different port in {path.name}.") from exc
 return port,snapshot

def ensure(a,state):
 with state.locked():
  previous=state.read()
  if state.ready(previous):return previous
  if previous:
   if a.controller.busy(previous["port"]):raise RuntimeError("Previous ControlCenter identity not confirmed; port occupied.")
   state.clear(previous)
  doc=a.installation.load()
  reserved={a.installation.settings(n,doc).get("port") for n in MODULES}
  config=a.installation.root/WEB_CONTROL_SETTINGS_FILE
  web_settings(config)
  port,snapshot=configured_port(config,reserved)
  record={"instance":Authentication.secret(),"control":Authentication.secret(),"port":port}
  state.write(record)
  flags={"creationflags":subprocess.CREATE_NO_WINDOW|subprocess.CREATE_NEW_PROCESS_GROUP} if os.name=="nt" else {"start_new_session":True}
  process=None
  try:
   with (a.installation.log_dir/WEB_CONTROL_LOG).open("ab") as log:
    process=Runtime.start([sys.executable,"-m","ControlCenter","--state",str(a.installation.root),"web-serve","--instance="+record["instance"]],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,**flags)
   Runtime.wait_until(lambda:state.ready(record),timeout=CONTROL_START_SECONDS,process=process)
   if snapshot.data is None:
    Configuration({WEB_CONTROL_PORT_KEY:port}).save(config,expected=snapshot.revision)
   return state.read()
  except BaseException:
   if process is not None:Runtime.stop(process,timeout=CONTROL_STOP_SECONDS,force=True)
   state.clear(record);raise

def browser_executable(override=None):
 if override:return override
 candidates=[]
 if os.name=="nt":
  for base in (os.environ.get("ProgramFiles(x86)"),os.environ.get("ProgramFiles"),os.environ.get("LOCALAPPDATA")):
   if base:candidates.extend(Path(base)/name for name in WINDOWS_BROWSER_NAMES)
 elif sys.platform=="darwin":
  candidates.extend(Path(base)/name for base in ("/Applications",str(Path.home()/"Applications")) for name in MAC_BROWSER_NAMES)
 else:
  candidates.extend(Path(p) for name in LINUX_BROWSER_NAMES if (p:=shutil.which(name)))
 for p in candidates:
  if p.is_file():return str(p)
 raise RuntimeError("No compatible app-mode browser found; specify --browser.")

def launch_app(a,url,browser=None):
 # Separate app profile avoids altering the user's normal browser session.
 try:
  executable=browser_executable(browser)
 except RuntimeError:
  if sys.platform=="darwin" and browser is None:
   return subprocess.Popen([MAC_SYSTEM_BROWSER_OPEN,url])
  raise
 profile=a.installation.runtime/WEB_CONTROL_PROFILE
 profile.mkdir(parents=True,exist_ok=True)
 args=[executable,BROWSER_PROFILE_ARGUMENT+str(profile),BROWSER_APP_ARGUMENT+url]
 if os.name=="nt":args.append(WINDOWS_BROWSER_SIZE_ARGUMENT)
 return subprocess.Popen(args,
                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**({"start_new_session":True} if os.name!="nt" else {}))

def stop_server(installation):
 state=ProcessState(installation,WEB_CONTROL_MODULE)
 if not state.path.exists():return
 controller=Controller(installation)
 with state.locked():
  record=state.read()
  if record and state.ready(record):
   state.stop(record)
   Runtime.wait_until(lambda:state.stopped(record) and not controller.busy(record["port"]),timeout=CONTROL_STOP_SECONDS)
   state.wait_windows_exit(record,CONTROL_STOP_SECONDS)
  elif record and controller.busy(record["port"]):raise RuntimeError("ControlCenter identity not confirmed.")
  if record:state.clear(record)

def main(installation,action="open",browser=None,instance=None):
 if action=="stop":
  stop_server(installation)
  print("ControlCenter server stopped; MCPs unchanged.")
  return
 a=Adapter(installation);state=ProcessState(a.installation,WEB_CONTROL_MODULE)
 if action=="serve":
  record=state.read()
  if not record or record["instance"]!=instance:raise ValueError("ControlCenter launch record changed.")
  return serve(a,state,record)
 if action=="status":
  record=state.active()
  print("Running on",origin(record["port"])) if record else print("Stopped")
  return
 record=ensure(a,state)
 url=browser_access(a,record).launch_url()
 if action=="url":print(url,flush=True)
 else:launch_app(a,url,browser)

