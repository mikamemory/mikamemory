"""Owner-local authentication operations, extracted from the original HTML view."""
import os
from Composition.Installation import MODULES
from Composition.OAuth import mcp_origin
from ControlCenter.ProcessState import ProcessState
from ControlCenter.constants import CONTROL_AUTH_UI
from Composition.global_constants import GLB_MCP_ROUTE

class InstallationAuthentication:
    def __init__(self,installation):self.installation=installation
    def read(self):
        doc=self.installation.load()
        access=self.installation.ui_access(CONTROL_AUTH_UI,doc)
        rows=[]
        for name,module in MODULES.items():
            active=ProcessState(self.installation,name).active()
            endpoint=(active["origin"] if active else mcp_origin(self.installation.settings(name,doc)))+GLB_MCP_ROUTE
            if name=="promptlog" and self.installation.automatic_capture(doc) and not active:endpoint="Automatic import — no MCP"
            rows.append({"key":name,"module":module.name,"endpoint":endpoint})
        return {"configured":access.password.configured(),"modules":rows}
    def update(self,action,**data):
        fields={"setup":{"password"},"change":{"password"},"local-client":set(),"revoke":{"service"}}
        if action not in fields or set(data)!=fields[action]:raise ValueError("Invalid authentication operation.")
        doc=self.installation.load()
        access=self.installation.ui_access(CONTROL_AUTH_UI,doc)
        if action in ("setup","change"):
            if action=="setup" and access.password.configured():raise ValueError("The remote OAuth password is already configured.")
            if action=="setup":access.password.create(data["password"])
            else:
                access.password.change(data["password"])
                local=access.shared_local_client()
                keep=local.get("client_id") if local else None
                for name in MODULES:
                    self.installation.access(name,doc).grants.revoke_authorizations(preserve_client_id=keep)
            if os.name!="nt":access.password.path.chmod(0o600)
            return {"message":"Password updated. Existing connections with previous password will now fail." if action=="change" else "Password updated."}
        if not access.password.configured():raise ValueError("Set the shared owner passphrase first.")
        if action=="local-client":return {"client":access.local_client()}
        name=data["service"]
        if name not in MODULES:raise ValueError("Unknown authentication service.")
        self.installation.access(name,doc).grants.revoke_namespace()
        return {"message":MODULES[name].name+" connections revoked. Other module grants and the shared local client are unchanged."}
