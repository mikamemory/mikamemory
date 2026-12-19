"""MCP lifecycle record and loopback control protocol.

The record belongs to the installation, not the desktop. No arbitrary PID
termination. UI workers are separately parent-owned, as in the original UI.
"""
import http.client,json,os
from contextlib import contextmanager
from Toolbox.Configuration import Configuration
from Toolbox.Files.FilesMutate import resource_mutex
from Composition.global_constants import GLB_LOCAL_HOST,GLB_HEALTH_ROUTE
from ControlCenter.constants import CONTROL_HEALTH_SECONDS,CONTROL_SETTINGS_LOCK_SECONDS,CONTROL_STOP_ROUTE

class ProcessState:
    def __init__(self,installation,name):
        self.installation=installation;self.name=name
        self.path=installation.process_dir/(name+"-mcp-process.json")

    @contextmanager
    def locked(self):
        with resource_mutex(self.installation.process_dir,lock_path=self.installation.lock_directory()/self.path.with_suffix(".lock").name,timeout=CONTROL_SETTINGS_LOCK_SECONDS):
            yield

    def read(self):
        if not self.path.exists():return None
        return Configuration.load(self.path).as_dict()

    def write(self,record):
        Configuration(record).save(self.path,expected=Configuration().snapshot(self.path).revision)
        if os.name!="nt":self.path.chmod(0o600)

    def clear(self,record):
        current=self.read()
        if current and current['instance']==record['instance']:self.path.unlink(missing_ok=True)

    def mark_started(self,ticket):
        snapshot=Configuration().snapshot(self.path)
        record=json.loads(snapshot.data)
        if record['instance']!=ticket:raise ValueError('MCP lifecycle record changed.')
        record['pid']=os.getpid()
        Configuration(record).save(self.path,expected=snapshot.revision)

    def mark_stopped(self,ticket):
        # Publish only after the worker finishes; never replace a new instance.
        snapshot=Configuration().snapshot(self.path)
        if snapshot.data is None:return
        record=json.loads(snapshot.data)
        if record['instance']!=ticket:return
        record['stopped']=True
        Configuration(record).save(self.path,expected=snapshot.revision)

    def stopped(self,record):
        current=self.read()
        return current is not None and current['instance']==record['instance'] and current.get('stopped') is True

    @staticmethod
    def wait_windows_exit(record,timeout):
        # The worker has acknowledged shutdown, closed its listener and
        # completed maintenance. Windows additionally retains inherited log
        # handles until process exit. Wait only; never signal a saved PID.
        if os.name!='nt' or not record.get('pid'):return
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
        kernel.OpenProcess.restype=wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
        kernel.WaitForSingleObject.restype=wintypes.DWORD
        kernel.CloseHandle.argtypes=[wintypes.HANDLE]
        handle=kernel.OpenProcess(0x00100000,False,record['pid'])  # SYNCHRONIZE
        if not handle:
            if ctypes.get_last_error()==87:return  # process already gone
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            result=kernel.WaitForSingleObject(handle,int(timeout*1000))
            if result!=0:raise RuntimeError('MCP exited listener but process exit was not confirmed.')
        finally:kernel.CloseHandle(handle)

    @staticmethod
    def request(port,path=GLB_HEALTH_ROUTE,*,method="GET",headers=None):
        conn=http.client.HTTPConnection(GLB_LOCAL_HOST,port,timeout=CONTROL_HEALTH_SECONDS)
        try:
            conn.request(method,path,headers=headers or {})
            response=conn.getresponse();data=response.read()
            return response.status,json.loads(data)
        except (OSError,ValueError,http.client.HTTPException):return None,None
        finally:conn.close()

    def ready(self,record):
        if not record or record.get('stopped'):return False
        status,data=self.request(record["port"])
        return status==200 and data=={"ready":True,"module":self.name,"instance":record["instance"]}

    def active(self):
        record=self.read()
        return record if self.ready(record) else None

    def stop(self,record):
        if not self.ready(record):raise RuntimeError("MCP identity not confirmed; no shutdown request sent.")
        status,data=self.request(record["port"],CONTROL_STOP_ROUTE,method="POST",
            headers={"X-MM-Control":record["control"],"X-MM-Instance":record["instance"]})
        if status!=200 or data!={"stopping":True}:raise RuntimeError("MCP did not acknowledge shutdown.")
