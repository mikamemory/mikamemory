"""Read-only, owner-local Control Center diagnostics from current runtime state."""
from datetime import datetime, timezone
import platform
import shutil

from Composition.Installation import MODULES
from Composition.OAuth import mcp_origin
from Composition.global_constants import GLB_MCP_ROUTE
from ControlCenter.constants import CONTROL_VERSION
from ControlCenter.ProcessState import ProcessState

RUNNING = "Running"
CLOUDFLARED = "cloudflared"


def snapshot(controller, module):
    """Project named fields only; process records also hold private control tokens."""
    if module not in MODULES:
        raise ValueError("Unknown Diagnostics module.")
    installation=controller.installation
    document=installation.load()
    settings=installation.settings(module,document)
    resource=installation.resource(module,document)
    row=next(item for item in controller.status() if item["key"]==module)
    record=ProcessState(installation,module).read()
    confirmed=(row["status"]==RUNNING and record is not None
               and row["pid"]==record.get("pid") and row["port"]==record.get("port"))
    running=None
    if confirmed:
        running={"port":row["port"],"endpoint":row["mcp"],"resource":record.get("resource"),"pid":row["pid"]}
    automatic=row["automatic"]
    configured_port=settings.get("port")
    # Use the same loopback availability check as the lifecycle controller.
    port_available=(not controller.busy(configured_port)
                    if not (automatic or confirmed or row["status"]=="Disabled") else None)
    requested_at=record.get("created") if record else None
    return {
        "module":row["module"],
        "status":row["status"],
        "automatic":automatic,
        "configured_port_available":port_available,
        "module_log":str(installation.log_dir/(module+".log")),
        "confirmed":bool(confirmed),
        "has_process_record":record is not None,
        "configured":{
            "port":configured_port,
            "endpoint":mcp_origin(settings)+GLB_MCP_ROUTE,
            "resource":str(resource),
            "resource_exists":resource.exists(),
        },
        "running":running,
        "launch_requested_utc":datetime.fromtimestamp(requested_at,timezone.utc).isoformat() if requested_at is not None else None,
        "installation":{
            "build":CONTROL_VERSION,
            "platform":platform.platform(),
            "python":platform.python_version(),
            "root":str(installation.root),
            "cloudflared_on_path":bool(shutil.which(CLOUDFLARED)),
        },
        "checked_utc":datetime.now(timezone.utc).isoformat(),
    }
