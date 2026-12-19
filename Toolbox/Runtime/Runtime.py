"""Reusable execution, lifecycle and diagnostics mechanisms.

No installation, tunnel vendor, application, or process-discovery policy.
Only processes launched by the caller are controlled here. No PID-based
termination, shell interpolation, implicit network exposure or sandbox claim.
"""
from __future__ import annotations

from Toolbox.Runtime import constants as C

from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
import math
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from Toolbox.Files.Files import Files


from Toolbox.Runtime.constants import (
    RUNTIME_DEFAULT_ASGI_PORT, RUNTIME_LOCAL_HOST, RUNTIME_POLL_INTERVAL_SECONDS,
)

@dataclass(frozen=True)
class Result:
    returncode: int
    stdout: bytes | None
    stderr: bytes | None
    elapsed: float
    timed_out: bool


class Runtime:
    @staticmethod
    def environment(*, inherit=True, overrides=None, remove=()):
        env=dict(os.environ) if inherit else {}
        for key in remove:env.pop(key,None)
        env.update(overrides or {})
        return env

    @staticmethod
    def executable(name, *, candidates=(), path=None):
        found=shutil.which(name,path=path)
        if found:return found
        for candidate in candidates:
            selected=Files(readonly=True).select(candidate)
            if selected.is_file() and os.access(selected,os.X_OK):return str(selected)
        raise FileNotFoundError(name)

    @staticmethod
    def _argv(argv):
        if isinstance(argv,(str,bytes,os.PathLike)):
            raise TypeError(C.RUNTIME_ERR_ARGUMENT_SEQUENCE)
        args=[os.fspath(a) for a in argv]
        if not args or any(not isinstance(a,str) or C.RUNTIME_NUL in a for a in args):
            raise ValueError(C.RUNTIME_ERR_INVALID_PROCESS_ARGUMENTS)
        return args

    @staticmethod
    def _timeout(value):
        if value is not None and (type(value) not in (int,float) or not math.isfinite(value) or value<0):
            raise ValueError(C.RUNTIME_ERR_INVALID_TIMEOUT)
        return value

    @classmethod
    def start(cls, argv, *, cwd=None, env=None, stdin=subprocess.DEVNULL,
              stdout=None, stderr=None, **options):
        """Start an explicitly chosen executable. No shell expansion.
        Native batch shell grammar requires a separate trusted adapter.
        """
        args=cls._argv(argv)
        if os.name==C.RUNTIME_WINDOWS_OS and args[0].lower().endswith((C.RUNTIME_BATCH_SUFFIX,C.RUNTIME_COMMAND_SUFFIX)):
            raise ValueError(C.RUNTIME_ERR_BATCH_ADAPTER_REQUIRED)
        if C.RUNTIME_OPTION_SHELL in options:raise ValueError(C.RUNTIME_ERR_IMPLICIT_SHELL)
        return subprocess.Popen(args,cwd=cwd,env=env,stdin=stdin,
                                stdout=stdout,stderr=stderr,shell=False,**options)

    @classmethod
    def stop(cls, process, *, timeout=None, force=False, signal=None):
        """Stop an owned Popen handle, not an arbitrary PID.
        Force is opt-in. No process-tree or detached-child termination claim.
        """
        cls._timeout(timeout)
        if not isinstance(process,subprocess.Popen):raise TypeError(C.RUNTIME_ERR_PROCESS_HANDLE)
        if process.poll() is None:
            if signal is None:process.terminate()
            else:process.send_signal(signal)
            try:process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                if not force:raise
                process.kill()
                process.wait()
        return process.returncode

    @classmethod
    def run(cls,argv,*,cwd=None,env=None,timeout=None,input=None,
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False):
        """Run synchronously, with optional deadline and capture/redirection.
        A timeout kills only the direct process. Captured output is spooled and returned as bytes;
        use file streams for large output. Caller owns execution authorization.
        """
        cls._timeout(timeout)
        started=time.monotonic()
        timed_out=False
        # Anonymous file streams avoid a descendant retaining a pipe and
        # preventing timeout completion after the direct child has exited.
        with ExitStack() as stack:
            captured={}
            def output(name,stream):
                if stream!=subprocess.PIPE:return stream
                captured[name]=stack.enter_context(tempfile.TemporaryFile())
                return captured[name]
            stdin=subprocess.DEVNULL
            if input is not None:
                if not isinstance(input,bytes):raise TypeError(C.RUNTIME_ERR_INPUT_TYPE)
                stdin=stack.enter_context(tempfile.TemporaryFile())
                stdin.write(input);stdin.seek(0)
            process=stack.enter_context(cls.start(argv,cwd=cwd,env=env,stdin=stdin,
                stdout=output(C.RUNTIME_FIELD_STDOUT,stdout),stderr=output(C.RUNTIME_FIELD_STDERR,stderr)))
            try:process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out=True
                process.kill()
                process.wait()
            except BaseException:
                if process.poll() is None:process.kill()
                process.wait()
                raise
            def collect(name):
                stream=captured.get(name)
                if stream is None:return None
                size=stream.seek(0,os.SEEK_END);stream.seek(0)
                return stream.read(size)
            out,err=collect(C.RUNTIME_FIELD_STDOUT),collect(C.RUNTIME_FIELD_STDERR)
            result=Result(process.returncode,out,err,time.monotonic()-started,timed_out)
            if check:
                if timed_out:raise subprocess.TimeoutExpired(argv,timeout,output=out,stderr=err)
                if result.returncode:raise subprocess.CalledProcessError(result.returncode,argv,output=out,stderr=err)
            return result

    @classmethod
    @contextmanager
    def managed(cls,argv,*,stop_timeout=None,force=False,**options):
        """Own a process for the duration of a context. Use file/console output,
        or actively drain any pipes. A stop timeout without force is reported.
        """
        cls._timeout(stop_timeout)
        process=cls.start(argv,**options)
        try:yield process
        finally:
            try:cls.stop(process,timeout=stop_timeout,force=force)
            finally:
                for stream in (process.stdin,process.stdout,process.stderr):
                    if stream is not None:stream.close()

    @classmethod
    def wait_until(cls,predicate,*,timeout=None,interval=RUNTIME_POLL_INTERVAL_SECONDS,process=None):
        cls._timeout(timeout)
        if type(interval) not in (int,float) or not math.isfinite(interval) or interval<=0:
            raise ValueError(C.RUNTIME_ERR_POLL_INTERVAL)
        deadline=None if timeout is None else time.monotonic()+timeout
        while True:
            if process is not None and process.poll() is not None:
                raise RuntimeError(C.RUNTIME_ERR_EXIT_BEFORE_READY)
            value=predicate()
            if value:return value
            remaining=None if deadline is None else deadline-time.monotonic()
            if remaining is not None and remaining<=0:raise TimeoutError(C.RUNTIME_ERR_READINESS_NOT_CONFIRMED)
            time.sleep(interval if remaining is None else min(interval,remaining))

    @staticmethod
    def bind_socket(port=0,*,host=RUNTIME_LOCAL_HOST,fallback=False,
                    family=socket.AF_INET,backlog=socket.SOMAXCONN):
        """Reserve a listening TCP socket; caller owns its lifetime."""
        if type(port) is not int or not 0<=port<=65535:raise ValueError(C.RUNTIME_ERR_INVALID_PORT)
        listener=socket.socket(family,socket.SOCK_STREAM)
        try:
            if hasattr(socket,C.RUNTIME_EXCLUSIVE_ADDRESS_OPTION):
                listener.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            else:listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            try:listener.bind((host,port))
            except OSError:
                if not fallback or port==0:raise
                listener.bind((host,0))
            listener.listen(backlog)
            return listener
        except BaseException:
            listener.close()
            raise

    @classmethod
    def bind_available(cls,*,host=RUNTIME_LOCAL_HOST,exclude=()):
        """OS-assigned listening socket, excluding caller-reserved port numbers."""
        excluded=set(exclude)
        with ExitStack() as held:
            while True:
                listener=cls.bind_socket(host=host)
                if listener.getsockname()[1] not in excluded:return listener
                held.enter_context(listener)

    @classmethod
    def port_busy(cls,port,*,host=RUNTIME_LOCAL_HOST,timeout=None):
        cls._timeout(timeout)
        # TCP probe, not proof of service identity.
        try:
            with socket.create_connection((host,port),timeout=timeout):return True
        except ConnectionRefusedError:return False

    @staticmethod
    def snapshot(*,details=None,paths=None,live_paths=None,hash_paths=()):
        """Only explicitly supplied paths and fields. No environment dump."""
        files=Files(readonly=True)
        selected={**(paths or {}),**{k:f() for k,f in (live_paths or {}).items()}}
        selected={k:files.select(v).resolve() for k,v in selected.items()}
        result=dict(details or {})
        result.update({k:str(p) for k,p in selected.items()})
        result[C.RUNTIME_FIELD_PATHS_EXIST]={k:p.exists() for k,p in selected.items()}
        if hash_paths:result[C.RUNTIME_FIELD_HASHES]={k:files.sha256(selected[k]) for k in hash_paths}
        return result

    @staticmethod
    def system_info():
        return dict(pid=os.getpid(),python_version=platform.python_version(),
                    platform=sys.platform)

    @staticmethod
    def terminal_title(title,*,stream=None):
        """Best effort; never emit console escapes into redirected output."""
        stream=sys.stderr if stream is None else stream
        title=C.RUNTIME_EMPTY_TEXT.join(ch for ch in title if ch.isprintable())
        try:
            if not stream.isatty():return False
            if sys.platform==C.RUNTIME_WINDOWS_PLATFORM:
                import ctypes
                return bool(ctypes.windll.kernel32.SetConsoleTitleW(title))
            if sys.platform==C.RUNTIME_MACOS_PLATFORM or sys.platform.startswith(C.RUNTIME_LINUX_PLATFORM):
                stream.write(C.RUNTIME_TERMINAL_TITLE_PREFIX+title+C.RUNTIME_BELL);stream.flush();return True
        except (OSError,ValueError,AttributeError):pass
        return False

    @staticmethod
    def observe_startup(app,callback):
        """ASGI lifecycle observer; no startup claim before completion."""
        async def application(scope,receive,send):
            if scope[C.RUNTIME_ASGI_TYPE]!=C.RUNTIME_ASGI_LIFESPAN:return await app(scope,receive,send)
            async def observed(message):
                if message[C.RUNTIME_ASGI_TYPE]==C.RUNTIME_ASGI_STARTUP_COMPLETE:callback()
                await send(message)
            return await app(scope,receive,observed)
        return application

    @staticmethod
    def serve_asgi(app,*,host=RUNTIME_LOCAL_HOST,port=RUNTIME_DEFAULT_ASGI_PORT,sockets=None,stop_event=None,**options):
        """Optional Uvicorn runner; an explicit event requests graceful shutdown."""
        import uvicorn
        from threading import Event, Thread
        done=Event()
        watcher=None
        try:
            if sockets is None and stop_event is None:return uvicorn.run(app,host=host,port=port,**options)
            server=uvicorn.Server(uvicorn.Config(app,host=host,port=port,**options))
            if stop_event is not None:
                def watch():
                    while not done.is_set():
                        if stop_event.wait(RUNTIME_POLL_INTERVAL_SECONDS):
                            server.should_exit=True
                            return
                watcher=Thread(target=watch,daemon=True)
                watcher.start()
            return server.run(sockets=sockets)
        except KeyboardInterrupt:return None
        finally:
            done.set()
            if watcher is not None:watcher.join()
