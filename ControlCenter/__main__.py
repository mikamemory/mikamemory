"""Browser and headless owner entry points for the local MikaMemory application."""
from pathlib import Path
import argparse, getpass, json, time, sys
from Composition.Installation import Installation, MODULES
from Composition.Installation.constants import INSTALL_APPLICATIONS_DIRECTORY
from ControlCenter.controller import Controller
from ControlCenter.constants import CONTROL_VERSION,CONTROL_RELEASE_NAME

def confirmed_password():
    password=getpass.getpass("New owner passphrase: ")
    if password!=getpass.getpass("Confirm owner passphrase: "):raise ValueError("Passphrases differ.")
    return password

def shutdown(installation):
    """Stop only locally recorded processes owned by the selected installation."""
    from ControlCenter.WebControl import stop_server
    controller=Controller(installation)
    errors=[]
    try:
        if any(controller.lifecycle(name).path.exists() for name in MODULES):
            controller.stop_all()
    except (OSError,ValueError,RuntimeError) as error:
        errors.append(str(error))
    try:
        stop_server(installation)
    except (OSError,ValueError,RuntimeError) as error:
        errors.append(str(error))
    if errors:
        raise RuntimeError("; ".join(errors))
    print("MikaMemory services stopped. Close this copy's browser window before moving or deleting its folder.")


def main():
    parser=argparse.ArgumentParser(description=f"{CONTROL_RELEASE_NAME} {CONTROL_VERSION} (local development candidate)")
    parser.add_argument("--state",type=Path,help="Explicit resource root for an existing installation; default is the application folder.")
    parser.add_argument("--gui-errors",action="store_true",help=argparse.SUPPRESS)
    sub=parser.add_subparsers(dest="action")
    # "desktop" remains a launcher compatibility alias, not a Qt path.
    for name in ("desktop","web","web-url","web-stop","web-status"):
        q=sub.add_parser(name);q.add_argument("--browser")
    q=sub.add_parser("web-serve");q.add_argument("--instance",required=True)
    sub.add_parser("shutdown",help="Stop this installation’s MCP services and Control Center server.")
    sub.add_parser("init")
    migrate=sub.add_parser("migrate-databases",help="Copy existing module archives into this installation's Databases folder.")
    migrate.add_argument("--use-existing",action="store_true",help="Use the already copied files in Databases after validating the selected filenames.")
    copy=sub.add_parser("test-copy",help="Back up the selected application databases into a new test folder.")
    copy.add_argument("destination",type=Path)
    copy.add_argument("--from-installation",type=Path,help="Read another installed copy without initializing or updating it.")
    sub.add_parser("owner-password")
    sub.add_parser("run")
    sub.add_parser("settings")
    p=sub.add_parser("gmm");p.add_argument("--no-publish",action="store_true")
    p=sub.add_parser("revoke");p.add_argument("module",choices=MODULES)
    args=parser.parse_args()
    state=Installation(args.state)
    action=args.action or "desktop"
    if action in ("desktop","web","web-url","web-stop","web-status","web-serve"):
        from ControlCenter.WebControl import main as web_main
        operation={"desktop":"open","web":"open","web-url":"url","web-stop":"stop","web-status":"status","web-serve":"serve"}[action]
        return web_main(state,operation,browser=getattr(args,"browser",None),instance=getattr(args,"instance",None))
    if action=="shutdown":
        return shutdown(state)
    if action=="init":
        state.initialize();print("Initialized:",state.root);return
    if action=="migrate-databases":
        from ControlCenter.DatabaseTestCopy import migrate_databases
        print(migrate_databases(state,use_existing=args.use_existing));return
    if action=="test-copy":
        from ControlCenter.DatabaseTestCopy import create_test_copy
        if args.from_installation is not None:
            source=args.from_installation.expanduser().resolve(strict=True)
            if not source.is_dir():raise ValueError("Choose the source installation folder.")
            state=Installation(source,module_root=source/INSTALL_APPLICATIONS_DIRECTORY)
        for name,path in create_test_copy(state,args.destination).items():print(f"{name}: {path}")
        return
    document=state.open_local()
    if action=="owner-password":
        if state.owner.configured():raise ValueError("An owner credential already exists; it was not replaced.")
        state.owner.create(confirmed_password());print("Owner credential configured.");return
    if action=="revoke":
        state.access(args.module,document).grants.revoke_namespace();print("Revoked module grants.");return
    if action=="gmm":
        from Applications.Memory.MemoryGMM import refresh_and_publish
        print(json.dumps(refresh_and_publish(state.app("memory",document),state.gmm_cache_directory(document),lock_directory=state.lock_directory(document),publish=False if args.no_publish else None),indent=2));return
    if action=="settings":
        print(json.dumps({n:state.settings(n,document).as_dict() for n in MODULES},indent=2));return
    controller=Controller(state)
    try:
        for row in controller.start():print(row["module"],row["status"],row["mcp"],row["browser"],flush=True)
        print("Ctrl+C stops only MCPs started by this run command.",flush=True)
        while True:
            time.sleep(1)
            if any(row["status"]=="Failed" for row in controller.status()):
                raise RuntimeError("A service exited or failed its health check; see private logs.")
    except KeyboardInterrupt:pass
    finally:
        for name in tuple(controller.children):controller.stop(name)

if __name__=="__main__":
    try:raise SystemExit(main())
    except (OSError,ValueError,RuntimeError,ImportError) as error:
        if sys.platform=="win32" and "--gui-errors" in sys.argv:
            from ctypes import windll
            windll.user32.MessageBoxW(None,str(error),CONTROL_RELEASE_NAME,0x10)
        else:
            print(CONTROL_RELEASE_NAME+":",error,file=sys.stderr)
        raise SystemExit(1)
