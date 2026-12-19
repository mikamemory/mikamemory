"""Presentation-independent owner administration over the existing installation."""
import json
from pathlib import Path
from Composition.Administration import constants as C
from Composition.Installation import MODULES
from Composition.Instructions.InstructionCatalog import MODULE_INSTRUCTIONS, TOOL_DESCRIPTION
from Composition.Installation.constants import INSTALL_DATABASE_LAYOUT_KEY
from Composition.OAuth import mcp_origin,public_origin
from Toolbox.Configuration import Configuration
from Toolbox.MCP import MCP

class Administration:
    def __init__(self,installation,prepare_server,active):
        self.installation=installation
        self.prepare_server=prepare_server
        self.active=active

    def _state(self):
        snapshot=Configuration().snapshot(self.installation.config_path)
        document=self.installation.validate(json.loads(snapshot.data))
        return document,snapshot.revision

    def read_general(self):
        document,_=self._state()
        return {"database_folder":str(self.installation.fixed_database_root()),
                "database_folders":{MODULES[name].name:str(self.installation.database_folder(name,document))
                                    for name in self.installation.database_owners()},
                "legacy_layout":INSTALL_DATABASE_LAYOUT_KEY not in document}

    def _configuration(self,name,document,revision):
        module=MODULES[name]
        entry=document[C.ADMIN_MODULES_FIELD][name]
        settings=self.installation.configured_settings(name,document).as_dict()
        values={key:settings[key] for key in C.ADMIN_OPERATIONAL_SETTINGS if key in settings}
        if C.ADMIN_ROOT_KEY in entry:values[C.ADMIN_ROOT_KEY]=entry[C.ADMIN_ROOT_KEY]
        mode=self.installation.connection_mode(name,document)
        values[C.ADMIN_CONNECTION_MODE_KEY]=mode
        endpoint=mcp_origin(self.installation.settings(name,document))
        resource=self.installation.resource(name,document)
        running=self.active(name)
        notices=[]
        active_database=None
        if module.resource_key==C.ADMIN_DATABASE_KEY and running:
            opened=Path(running[C.ADMIN_RESOURCE_FIELD])
            active_database=opened.name
            if opened.resolve()!=resource.resolve():
                detail=C.ADMIN_TEMPLATE_RESTART_DATABASE.format(module.name,resource.name)
                if name==C.ADMIN_MODULE_MEMORY and self.installation.mcp_enabled(C.ADMIN_MODULE_PROMPTLOG,document):
                    detail+=C.ADMIN_RESTART_PROMPTLOG_SUFFIX
                notices.append(C.ADMIN_TEMPLATE_CURRENT_DATABASE.format(opened.name,detail))
        if running and running[C.ADMIN_ORIGIN_FIELD]!=endpoint:
            notices.append(C.ADMIN_TEMPLATE_RESTART_ENDPOINT.format(running[C.ADMIN_ORIGIN_FIELD],endpoint))
        return dict(module=module.name,revision=revision,settings=values,groups=C.ADMIN_OPERATIONAL_GROUPS,
                    connection_mode=mode,connection_options=C.ADMIN_CONNECTION_OPTIONS,
                    resource=str(resource),endpoint=endpoint+C.ADMIN_MCP_ROUTE,
                    database_options=self.installation.databases(name,document) if C.ADMIN_DATABASE_KEY in settings else [],
                    database_folder=str(self.installation.database_folder(name,document)) if C.ADMIN_DATABASE_KEY in settings else None,
                    active_database=active_database,
                    capture_options=C.ADMIN_CAPTURE_OPTIONS,automatic_capture=name==C.ADMIN_MODULE_PROMPTLOG and self.installation.automatic_capture(document),
                    notices=notices)

    async def read(self,module,section):
        name=module
        definition=MODULES[name]
        document,revision=self._state()
        if section==C.ADMIN_TAB_CONFIGURATION:return self._configuration(name,document,revision)
        if section==C.ADMIN_TAB_DIAGNOSTICS:
            running=self.active(name)
            return dict(module=definition.name,revision=revision,resource=str(self.installation.resource(name,document)),
                        port=self.installation.settings(name,document).get(C.ADMIN_PORT_KEY),
                        endpoint=(running[C.ADMIN_ORIGIN_FIELD] if running else mcp_origin(self.installation.settings(name,document)))+C.ADMIN_MCP_ROUTE)
        if section not in (C.ADMIN_TAB_INSTRUCTIONS,C.ADMIN_TAB_TOOLS):raise ValueError(C.ADMIN_ERR_UNKNOWN_TAB)
        server=self.prepare_server(name)
        snapshot=self.installation.instruction_catalog().read(name)
        if section==C.ADMIN_TAB_INSTRUCTIONS:
            return dict(module=definition.name,revision=snapshot.revision,
                        **self._text_editor(snapshot.instructions),notice=C.ADMIN_EDITOR_INSTRUCTIONS_TIMING)
        contracts=await MCP.advertised_contracts(server.mcp)
        editors={tool:self._text_editor(text) for tool,text in snapshot.tools.items()}
        return dict(module=definition.name,revision=snapshot.revision,
                    tools=contracts,editors=editors,notice=C.ADMIN_EDITOR_DESCRIPTION_TIMING)

    @staticmethod
    def _text_editor(text):
        return dict(original=text.default_value or C.ADMIN_EMPTY_TEXT,
                    current=text.current or C.ADMIN_EMPTY_TEXT,modified=text.override_value is not None)

    async def update(self,module,section,changes,expected_revision):
        name=module
        definition=MODULES[name]
        if not isinstance(changes,dict):raise ValueError(C.ADMIN_ERR_UNKNOWN_FIELD)
        if section==C.ADMIN_TAB_CONFIGURATION:
            document,revision=self._state()
            if expected_revision!=revision:raise ValueError(C.ADMIN_ERR_STALE_SETTINGS)
            message=self._update_configuration(name,definition,document,revision,changes)
        elif section in (C.ADMIN_TAB_INSTRUCTIONS,C.ADMIN_TAB_TOOLS):
            message=self._update_advertisement(name,section,changes,expected_revision)
        else:raise ValueError(C.ADMIN_ERR_UNKNOWN_OPERATION)
        return {"message":message,"data":await self.read(module,section)}

    def _update_configuration(self,name,module,doc,revision,changes):
        entry=doc[C.ADMIN_MODULES_FIELD][name]
        database_changed=(C.ADMIN_DATABASE_KEY in changes and
            changes[C.ADMIN_DATABASE_KEY]!=self.installation.settings(name,doc).get(C.ADMIN_DATABASE_KEY))
        allowed=set(C.ADMIN_OPERATIONAL_SETTINGS)
        if set(changes)-allowed-{C.ADMIN_ROOT_KEY,C.ADMIN_CONNECTION_MODE_KEY}:
            raise ValueError(C.ADMIN_ERR_UNKNOWN_FIELD)
        if C.ADMIN_CONNECTION_MODE_KEY in changes:
            entry[C.ADMIN_CONNECTION_MODE_KEY]=changes[C.ADMIN_CONNECTION_MODE_KEY]
        for key in allowed & set(changes):
            if key not in module.defaults:raise ValueError(C.ADMIN_ERR_UNKNOWN_SETTING)
            value=changes[key];kind=type(module.defaults[key])
            if kind is bool:
                if type(value) is not bool:raise ValueError(C.ADMIN_ERR_INVALID_BOOLEAN)
            elif kind is int:
                if type(value) is not int:raise ValueError(C.ADMIN_ERR_UNKNOWN_SETTING)
            if key==C.ADMIN_DATABASE_KEY and database_changed:
                self.installation.validate_database(name,value,doc)
            if key==C.ADMIN_PUBLIC_ORIGIN_KEY:value=public_origin(value)
            if key==C.ADMIN_UNSLOTH_DATABASE_KEY:value=value.strip()
            entry[C.ADMIN_SETTINGS_FIELD][key]=value
        if C.ADMIN_ROOT_KEY in changes:
            if C.ADMIN_ROOT_KEY not in entry:raise ValueError(C.ADMIN_ERR_NO_FOLDER)
            entry[C.ADMIN_ROOT_KEY]=changes[C.ADMIN_ROOT_KEY]
        if name==C.ADMIN_MODULE_PROMPTLOG and changes.get(C.ADMIN_CAPTURE_MODE_KEY)==C.ADMIN_CAPTURE_UNSLOTH:
            from ControlCenter.ProcessState import ProcessState
            lifecycle=ProcessState(self.installation,name)
            with lifecycle.locked():
                if lifecycle.active():raise ValueError(C.ADMIN_ERR_STOP_PROMPTLOG)
                self.installation.save(doc,expected=revision)
        else:self.installation.save(doc,expected=revision)
        message=C.ADMIN_NOTICE_SAVED_RESTART
        if name==C.ADMIN_MODULE_PROMPTLOG and changes.get(C.ADMIN_CAPTURE_MODE_KEY)==C.ADMIN_CAPTURE_UNSLOTH:
            message=C.ADMIN_NOTICE_SAVED_UNSLOTH
        elif name==C.ADMIN_MODULE_PROMPTLOG and changes.get(C.ADMIN_CAPTURE_MODE_KEY)==C.ADMIN_CAPTURE_MCP and not self.active(name):
            message=C.ADMIN_NOTICE_SAVED_PROMPTLOG
        if name==C.ADMIN_MODULE_MEMORY and database_changed and self.installation.mcp_enabled(C.ADMIN_MODULE_PROMPTLOG,doc):
            message=C.ADMIN_NOTICE_SAVED_MEMORY_DATABASE
        return message

    def _update_advertisement(self,name,section,changes,revision):
        self.prepare_server(name)
        edits={}
        if section==C.ADMIN_TAB_INSTRUCTIONS:
            edits[MODULE_INSTRUCTIONS]=self._editor_value(changes,C.ADMIN_TEXT_FIELD)
        else:
            for tool,change in changes.items():
                edits[(TOOL_DESCRIPTION,tool)]=self._editor_value(change,C.ADMIN_DESCRIPTION_FIELD)
        reset=self.installation.instruction_catalog().apply(name,edits,revision)
        return C.ADMIN_NOTICE_RESTORED if reset else C.ADMIN_NOTICE_SAVED_LIVE

    @staticmethod
    def _editor_value(change,field):
        if not isinstance(change,dict) or set(change)!={field}:
            raise ValueError(C.ADMIN_ERR_INVALID_ADVERTISEMENT_EDIT)
        text=change[field]
        if text is not None and not isinstance(text,str):
            raise ValueError(C.ADMIN_ERR_INVALID_ADVERTISEMENT_EDIT)
        return text
