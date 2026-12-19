"""Owner-selected installation state, service registry and configuration.
This is application policy, not a generic toolbox object.
"""
from Composition.Installation import constants as C
from pathlib import Path
from dataclasses import dataclass
from copy import deepcopy
import os, sqlite3, json

from Toolbox.Files import Files
from Toolbox.Database import Database
from Toolbox.Files.FilesMutate import resource_mutex
from Toolbox.Configuration import Configuration
from Toolbox.Authentication import Authentication
from Composition.OAuth import OAuthSecurity,public_origin
from Composition.Instructions import InstructionCatalog
from Composition.Instructions.InstructionCatalog import INSTRUCTIONS_DATABASE_FILENAME

from Composition.OAuth import oauth_callback_hosts
from Composition.global_constants import runtime_lock_directory

from Applications.Memory.Memory import MemoryAPI

@dataclass(frozen=True)
class Module:
    name: str
    factory: type
    defaults: dict
    resource_key: str = C.INSTALL_DATABASE_KEY

MODULES = {m.name.lower():m for m in (Module(*spec) for spec in C.INSTALL_MODULE_SPECS)}
SOURCE_ROOT=Path(__file__).resolve().parents[2]
# UI policy only. The remaining declared settings are owner-editable in
# the central configuration file, not browser controls or displays.
OPERATIONAL_GROUPS = C.INSTALL_OPERATIONAL_GROUPS
OPERATIONAL_SETTINGS = C.INSTALL_OPERATIONAL_SETTINGS
RESOURCE_SETTINGS = C.INSTALL_RESOURCE_SETTINGS

class Installation:
    """Installation configuration; databases are grouped by their owning module."""
    def __init__(self, directory=None, *, module_root=None):
        self.files=Files(follow_links=False)
        self.module_root=Path(module_root or SOURCE_ROOT/C.INSTALL_APPLICATIONS_DIRECTORY).resolve()
        self.application_root=self.module_root.parent
        # An explicitly selected legacy state root is retained for resource paths.
        self.root=self.files.select(directory if directory is not None else self.application_root).resolve()
        self.runtime=self.application_root/C.INSTALL_RUNTIME_DIRECTORY
        self.process_dir=self.runtime/C.INSTALL_PROCESS_DIRECTORY
        self.private=self.root/C.INSTALL_LEGACY_PRIVATE_DIRECTORY  # migration only; never created by normal startup
        self.auth_root=self.module_root.parent/C.INSTALL_TOOLBOX_DIRECTORY/C.INSTALL_AUTHENTICATION_DIRECTORY
        self.resources=self.root/C.INSTALL_RESOURCE_DIRECTORY
        self.config_path=self.module_root.parent/C.INSTALL_SETTINGS_FILE
        self.legacy_config_path=self.private/C.INSTALL_SETTINGS_FILE
        self.owner=Authentication.password_file(self.auth_root/C.INSTALL_OWNER_FILE,files=self.files)
        self.log_dir=self.application_root/C.INSTALL_LOG_DIRECTORY

    def ensure_runtime(self):
        """Recreate disposable operational directories, not permanent data."""
        self.process_dir.mkdir(parents=True,exist_ok=True)
        self.log_dir.mkdir(parents=True,exist_ok=True)
        self.lock_directory().mkdir(parents=True,exist_ok=True)

    @staticmethod
    def defaults():
        # One settings document with explicit per-module override slots. Source defaults
        # remain owned by the module. Shared settings may be overridden by a module.
        document={C.INSTALL_DATABASE_LAYOUT_KEY:C.INSTALL_DATABASE_LAYOUT_FIXED,C.INSTALL_VERSION_KEY:C.INSTALL_CONFIG_VERSION,C.INSTALL_LOCK_DIRECTORY_KEY:C.INSTALL_LOCK_DIRECTORY,C.INSTALL_CALLBACK_HOSTS_KEY:list(C.INSTALL_DEFAULT_CALLBACK_HOSTS),C.INSTALL_SHARED_KEY:{},C.INSTALL_MODULES_KEY:{
            k:{C.INSTALL_ENABLED_KEY:True,C.INSTALL_SETTINGS_KEY:{},
               **({C.INSTALL_ROOT_KEY:str(Path(C.INSTALL_RESOURCE_DIRECTORY)/m.defaults[m.resource_key])} if m.resource_key!=C.INSTALL_DATABASE_KEY else {})}
            for k,m in MODULES.items()}}
        return Installation.populate_advanced_defaults(document)

    @staticmethod
    def populate_advanced_defaults(document):
        """Make advanced defaults discoverable in the real settings file.
        Preserve explicit module values and inherited shared overrides.
        """
        shared=document[C.INSTALL_SHARED_KEY]
        advanced={n:set(m.defaults)-set(OPERATIONAL_SETTINGS)-RESOURCE_SETTINGS for n,m in MODULES.items()}
        common=set.intersection(*advanced.values())
        for key in sorted(common):
            values=[m.defaults[key] for m in MODULES.values()]
            if all(value==values[0] for value in values):
                shared.setdefault(key,deepcopy(values[0]))
        for name,m in MODULES.items():
            settings=document[C.INSTALL_MODULES_KEY][name][C.INSTALL_SETTINGS_KEY]
            for key in sorted(advanced[name]-set(shared)):
                settings.setdefault(key,deepcopy(m.defaults[key]))
        return document

    def configured_settings(self, name, document):
        m=MODULES[name]
        entry=document[C.INSTALL_MODULES_KEY][name]
        common={k:v for k,v in document[C.INSTALL_SHARED_KEY].items() if k in m.defaults}
        return Configuration(m.defaults,common,entry[C.INSTALL_SETTINGS_KEY])

    def connection_mode(self, name, document):
        entry=document[C.INSTALL_MODULES_KEY][name]
        configured=self.configured_settings(name,document)
        return entry.get(C.INSTALL_CONNECTION_MODE_KEY,
            C.INSTALL_CONNECTION_PUBLIC if public_origin(configured.get(C.INSTALL_PUBLIC_ORIGIN_KEY)) else C.INSTALL_CONNECTION_LOCAL)

    def settings(self, name, document):
        configured=self.configured_settings(name,document)
        if self.connection_mode(name,document)==C.INSTALL_CONNECTION_LOCAL:
            return Configuration(configured.as_dict(),{C.INSTALL_PUBLIC_ORIGIN_KEY:C.INSTALL_EMPTY_ORIGIN})
        return configured

    def lock_directory(self,document=None):
        return runtime_lock_directory(self.module_root.parent,document)

    def gmm_cache_directory(self,document):
        configured=self.settings(C.INSTALL_MEMORY_MODULE,document).get(C.INSTALL_GMM_CACHE_KEY)
        if not configured.strip():raise ValueError(C.INSTALL_ERR_GMM_CACHE)
        path=Path(configured).expanduser()
        return (path if path.is_absolute() else self.module_root.parent/path).resolve()

    @staticmethod
    def database_owners():
        return tuple(name for name,module in MODULES.items()
                     if module.resource_key==C.INSTALL_DATABASE_KEY and name!=C.INSTALL_PROMPTLOG_MODULE)

    def fixed_database_root(self):
        return self.files.select(self.application_root/C.INSTALL_DATABASE_DIRECTORY)

    def database_root(self,document):
        if C.INSTALL_DATABASE_LAYOUT_KEY in document:
            if (type(document[C.INSTALL_DATABASE_LAYOUT_KEY]) is not int
                    or document[C.INSTALL_DATABASE_LAYOUT_KEY]!=C.INSTALL_DATABASE_LAYOUT_FIXED
                    or C.INSTALL_DATABASE_FOLDER_KEY in document):
                raise ValueError(C.INSTALL_ERR_DATABASE_LAYOUT)
            return self.fixed_database_root()
        return self.legacy_database_root(document)

    def legacy_database_root(self,document):
        """Read the pre-Databases layout until the owner copies it explicitly."""
        raw=document.get(C.INSTALL_DATABASE_FOLDER_KEY,"")
        if not isinstance(raw,str):raise ValueError(C.INSTALL_ERR_DATABASE_LAYOUT)
        if not raw.strip():return self.module_root
        path=Path(raw.strip()).expanduser()
        return self.files.select(path if path.is_absolute() else self.application_root/path).resolve()

    def database_folder(self,name,document=None):
        if document is None:
            document=self.load() if self.config_path.is_file() else self.defaults()
        return self.database_root(document)/MODULES[name].name

    def database_path(self,name,filename,document=None):
        return self.files.select(self.database_folder(name,document)/Database.filename(filename))

    def databases(self,name,document=None):
        if name==C.INSTALL_PROMPTLOG_MODULE:return []
        return Database.discover(self.database_folder(name,document),MODULES[name].factory.validate_database)

    def validate_database(self,name,filename,document=None):
        if name==C.INSTALL_PROMPTLOG_MODULE:raise ValueError(C.INSTALL_ERR_PROMPTLOG_DATABASE)
        path=self.database_path(name,filename,document)
        if not path.is_file():raise ValueError(C.INSTALL_ERR_TEMPLATE_MISSING_DATABASE.format(MODULES[name].name,path))
        try:MODULES[name].factory.validate_database(Database(path,readonly=True))
        except (ValueError,OSError,sqlite3.Error) as exc:raise ValueError(C.INSTALL_ERR_TEMPLATE_INCOMPATIBLE_DATABASE.format(MODULES[name].name, filename, exc)) from exc
        return path

    def resource(self, name, document):
        m=MODULES[name];settings=self.settings(name,document)
        if m.resource_key==C.INSTALL_DATABASE_KEY:
            if name==C.INSTALL_PROMPTLOG_MODULE:
                return self.resource(C.INSTALL_MEMORY_MODULE,document)
            filename=settings.get(C.INSTALL_DATABASE_KEY)
            return self.database_path(name,filename,document)
        raw=document[C.INSTALL_MODULES_KEY][name][C.INSTALL_ROOT_KEY]
        if not isinstance(raw,str) or not raw.strip():raise ValueError(C.INSTALL_ERR_FILE_SOURCE)
        path=Path(raw).expanduser()
        path=self.files.select(path if path.is_absolute() else self.root/path).resolve()
        return path

    def automatic_capture(self,document):
        return document[C.INSTALL_MODULES_KEY][C.INSTALL_PROMPTLOG_MODULE][C.INSTALL_ENABLED_KEY] and self.settings(C.INSTALL_PROMPTLOG_MODULE,document).get(C.INSTALL_CAPTURE_MODE_KEY)==C.INSTALL_CAPTURE_UNSLOTH

    def mcp_enabled(self,name,document):
        return document[C.INSTALL_MODULES_KEY][name][C.INSTALL_ENABLED_KEY] and not (name==C.INSTALL_PROMPTLOG_MODULE and self.automatic_capture(document))

    def unsloth_source(self,document):
        raw=self.settings(C.INSTALL_PROMPTLOG_MODULE,document).get(C.INSTALL_UNSLOTH_DATABASE_KEY).strip()
        if not raw:return None
        source=Path(raw).expanduser()
        source=(source if source.is_absolute() else self.module_root.parent/source).resolve()
        if source==self.resource(C.INSTALL_MEMORY_MODULE,document).resolve():
            raise ValueError(C.INSTALL_ERR_UNSLOTH_SOURCE)
        return source

    def validate(self, document, *, require_resources=False, only=None):
        from Applications.Workspace.constants import WORKSPACE_RETIRED_SETTINGS
        workspace=document.get(C.INSTALL_MODULES_KEY,{}).get(C.INSTALL_WORKSPACE_MODULE,{}).get(C.INSTALL_SETTINGS_KEY,{})
        if isinstance(workspace,dict):
            for key in WORKSPACE_RETIRED_SETTINGS:workspace.pop(key,None)
        Configuration.check_keys(document,allowed={C.INSTALL_VERSION_KEY,C.INSTALL_SHARED_KEY,C.INSTALL_MODULES_KEY,C.INSTALL_LOCK_DIRECTORY_KEY,C.INSTALL_CALLBACK_HOSTS_KEY,C.INSTALL_DATABASE_FOLDER_KEY,C.INSTALL_DATABASE_LAYOUT_KEY},required={C.INSTALL_VERSION_KEY,C.INSTALL_SHARED_KEY,C.INSTALL_MODULES_KEY})
        if type(document[C.INSTALL_VERSION_KEY]) is not int or document[C.INSTALL_VERSION_KEY]!=C.INSTALL_CONFIG_VERSION:
            raise ValueError(C.INSTALL_ERR_CONFIGURATION_VERSION)
        self.lock_directory(document)
        oauth_callback_hosts(document.get(C.INSTALL_CALLBACK_HOSTS_KEY))
        modules=document[C.INSTALL_MODULES_KEY]
        Configuration.check_keys(modules,allowed=MODULES,required=MODULES)
        shared=document[C.INSTALL_SHARED_KEY]
        shared_keys=set.intersection(*(set(m.defaults) for m in MODULES.values()))
        # Only semantically shared adjustable values. Addresses and resource paths
        # must be explicit per application, never inherited by accidental key match.
        shared_keys={k for k in shared_keys if k not in {C.INSTALL_PORT_KEY,C.INSTALL_PUBLIC_ORIGIN_KEY,C.INSTALL_DATABASE_KEY,C.INSTALL_WORKFOLDER_KEY,C.INSTALL_LIBRARY_KEY}}
        Configuration.check_keys(shared,allowed=shared_keys)
        ports={}
        for name,m in MODULES.items():
            entry=modules[name]
            keys={C.INSTALL_ENABLED_KEY,C.INSTALL_SETTINGS_KEY}|({C.INSTALL_ROOT_KEY} if m.resource_key!=C.INSTALL_DATABASE_KEY else set())
            Configuration.check_keys(entry,allowed=keys|{C.INSTALL_ADVERTISEMENT_KEY,C.INSTALL_CONNECTION_MODE_KEY}|({C.INSTALL_BOOTSTRAP_KEY} if name==C.INSTALL_MEMORY_MODULE else set()),required=keys)
            self.validate_advertisement(entry.get(C.INSTALL_ADVERTISEMENT_KEY,{}))
            if name==C.INSTALL_MEMORY_MODULE and C.INSTALL_BOOTSTRAP_KEY in entry and not isinstance(entry[C.INSTALL_BOOTSTRAP_KEY],str):
                raise ValueError(C.INSTALL_ERR_BOOTSTRAP_TEXT)
            if type(entry[C.INSTALL_ENABLED_KEY]) is not bool:raise ValueError(C.INSTALL_ERR_ENABLED_TYPE)
            Configuration.check_keys(entry[C.INSTALL_SETTINGS_KEY],allowed=set(m.defaults)-({C.INSTALL_LIBRARY_KEY,C.INSTALL_WORKFOLDER_KEY} if m.resource_key!=C.INSTALL_DATABASE_KEY else set()))
            settings=self.configured_settings(name,document)
            for k,default in m.defaults.items():
                value=settings.get(k)
                if type(value) is not type(default):raise ValueError(C.INSTALL_ERR_TEMPLATE_WRONG_TYPE.format(m.name, k))
                if type(default) is int and value<1:raise ValueError(C.INSTALL_ERR_TEMPLATE_POSITIVE_VALUE.format(m.name, k))
            configured_origin=public_origin(settings.get(C.INSTALL_PUBLIC_ORIGIN_KEY))
            mode=self.connection_mode(name,document)
            if mode not in C.INSTALL_CONNECTION_MODES:raise ValueError(C.INSTALL_ERR_CONNECTION_MODE)
            if mode==C.INSTALL_CONNECTION_PUBLIC and not configured_origin:raise ValueError(C.INSTALL_ERR_PUBLIC_ORIGIN_REQUIRED)
            port=settings.integer(C.INSTALL_PORT_KEY,minimum=C.INSTALL_PORT_MINIMUM,maximum=C.INSTALL_PORT_MAXIMUM)
            if port in ports:raise ValueError(C.INSTALL_ERR_TEMPLATE_PORT_CONFLICT.format(port, ports[port], name))
            ports[port]=name
            resource=self.resource(name,document)
            if name==C.INSTALL_PROMPTLOG_MODULE:
                if settings.get(C.INSTALL_CAPTURE_MODE_KEY) not in (C.INSTALL_CAPTURE_MCP,C.INSTALL_CAPTURE_UNSLOTH):raise ValueError(C.INSTALL_ERR_CAPTURE_MODE)
                if settings.get(C.INSTALL_CAPTURE_MODE_KEY)==C.INSTALL_CAPTURE_UNSLOTH:self.unsloth_source(document)
            check_resource=require_resources and (only is None or name in only)
            if m.resource_key!=C.INSTALL_DATABASE_KEY:
                if check_resource and not resource.is_dir() and entry[C.INSTALL_ENABLED_KEY]:raise ValueError(C.INSTALL_ERR_TEMPLATE_MISSING_SOURCE.format(m.name))
            elif check_resource and entry[C.INSTALL_ENABLED_KEY] and not resource.is_file():
                raise ValueError(C.INSTALL_ERR_TEMPLATE_UNINITIALIZED_DATABASE.format(m.name))
        return document

    @staticmethod
    def validate_advertisement(value):
        Configuration.check_keys(value,allowed={C.INSTALL_INSTRUCTIONS_KEY,C.INSTALL_DESCRIPTIONS_KEY})
        if C.INSTALL_INSTRUCTIONS_KEY in value and not isinstance(value[C.INSTALL_INSTRUCTIONS_KEY],str):
            raise ValueError(C.INSTALL_ERR_INSTRUCTIONS_TYPE)
        descriptions=value.get(C.INSTALL_DESCRIPTIONS_KEY,{})
        if not isinstance(descriptions,dict) or any(not isinstance(k,str) or not k or not isinstance(v,str) for k,v in descriptions.items()):
            raise ValueError(C.INSTALL_ERR_DESCRIPTIONS_TYPE)
        return value

    def instruction_catalog(self):
        return InstructionCatalog(self.fixed_database_root()/INSTRUCTIONS_DATABASE_FILENAME)

    def migrate_instruction_edits(self,catalog):
        """Transfer old editable text before removing it from settings.json."""
        if not any(C.INSTALL_ADVERTISEMENT_KEY in entry for entry in self.load()[C.INSTALL_MODULES_KEY].values()):
            return
        with resource_mutex(self.config_path.parent,lock_path=self.lock_directory()/C.INSTALL_SETTINGS_LOCK_FILE,timeout=C.INSTALL_SETTINGS_LOCK_SECONDS):
            snapshot=Configuration().snapshot(self.config_path)
            document=self.validate(json.loads(snapshot.data))
            entries=document[C.INSTALL_MODULES_KEY]
            legacy={name:entry[C.INSTALL_ADVERTISEMENT_KEY] for name,entry in entries.items()
                    if C.INSTALL_ADVERTISEMENT_KEY in entry}
            if not legacy:return
            catalog.import_settings(legacy)
            for name in legacy:entries[name].pop(C.INSTALL_ADVERTISEMENT_KEY)
            Configuration(document).save(self.config_path,expected=snapshot.revision)

    def migrate_bootstrap_override(self,core):
        """Move a dev.27/28 settings override into the selected database once.

        The database commit precedes the configuration save. If interrupted,
        identical text makes the retry a no-op. Conflicting edits are not lost.
        """
        with resource_mutex(self.config_path.parent,lock_path=self.lock_directory()/C.INSTALL_SETTINGS_LOCK_FILE,timeout=C.INSTALL_SETTINGS_LOCK_SECONDS):
            snapshot=Configuration().snapshot(self.config_path)
            document=json.loads(snapshot.data)
            entry=document[C.INSTALL_MODULES_KEY][C.INSTALL_MEMORY_MODULE]
            if C.INSTALL_BOOTSTRAP_KEY not in entry:return
            if self.resource(C.INSTALL_MEMORY_MODULE,document)!=core.path:
                raise ValueError(C.INSTALL_ERR_BOOTSTRAP_SELECTION_CHANGED)
            MemoryAPI(core).import_bootstrap_override(entry[C.INSTALL_BOOTSTRAP_KEY])
            backup=self.config_path.with_name(self.config_path.name+C.INSTALL_ORIENTATION_BACKUP_SUFFIX)
            index=1
            while backup.exists():
                backup=self.config_path.with_name(C.INSTALL_TEMPLATE_ORIENTATION_BACKUP.format(self.config_path.name, index));index+=1
            entry.pop(C.INSTALL_BOOTSTRAP_KEY)
            Configuration(document).save(self.config_path,expected=snapshot.revision,backup=backup)

    def load(self, *, require_resources=False, only=None):
        doc=Configuration.load(self.config_path).as_dict()
        return self.validate(doc,require_resources=require_resources,only=only)

    def save(self, document, *, expected):
        with resource_mutex(self.config_path.parent,lock_path=self.lock_directory()/C.INSTALL_SETTINGS_LOCK_FILE,timeout=C.INSTALL_SETTINGS_LOCK_SECONDS):
            self.validate(document)
            return Configuration(document).save(self.config_path,expected=expected)

    def can_resume_initialization(self):
        """Recognize the incomplete first run before OAuth setup.
        Never mistake a missing settings file in an initialized installation
        for a first run. The local operator must explicitly approve retry.
        """
        return (self.root.is_dir() and self.process_dir.is_dir() and self.log_dir.is_dir()
            and self.resources.is_dir()
            and not self.config_path.exists() and not self.legacy_config_path.exists()
            and not list(self.private.glob(C.INSTALL_SETTINGS_FILE+C.INSTALL_MIGRATED_GLOB_SUFFIX))
            and not (self.auth_root/C.INSTALL_GRANTS_FILE).exists()
            and not self.owner.configured())

    def initialize(self,password=None,*,resume=False):
        """Initialize missing default resources; publish configuration last."""
        if resume:
            if not self.can_resume_initialization() or password is not None:
                raise ValueError(C.INSTALL_ERR_RESUME_INSTALLATION)
        elif self.config_path.exists() or self.legacy_config_path.exists() or self.owner.configured() or (self.auth_root/C.INSTALL_GRANTS_FILE).exists():
            raise FileExistsError(C.INSTALL_ERR_EXISTING_INSTALLATION)
        # Validate before making the first file.
        if password is not None:Authentication.password_document(password)
        config_snapshot=Configuration().snapshot(self.config_path)
        document=Configuration.load(self.config_path).as_dict() if config_snapshot.data is not None else self.defaults()
        self.validate(document)
        # Keep the layout consistent during an interrupted initialization.
        init_doc=self.defaults()
        init_doc.pop(C.INSTALL_DATABASE_LAYOUT_KEY,None)
        for key in (C.INSTALL_DATABASE_LAYOUT_KEY,C.INSTALL_DATABASE_FOLDER_KEY):
            if key in document:init_doc[key]=document[key]
        for name in self.database_owners():
            filename=self.settings(name,init_doc).get(C.INSTALL_DATABASE_KEY)
            if self.database_path(name,filename,init_doc).exists():
                self.validate_database(name,filename,init_doc)
        self.config_path.parent.mkdir(parents=True,exist_ok=True)
        self.root.mkdir(parents=True,exist_ok=True)
        self.ensure_runtime()
        self.resources.mkdir(parents=True,exist_ok=True)
        if password is not None:self.owner.create(password)
        # Initialize only owning modules. PromptLog has no independent archive.
        # Initialize default resources, never a missing user-selected alternate.
        for name,m in MODULES.items():
            if name==C.INSTALL_PROMPTLOG_MODULE:continue
            path=self.resource(name,init_doc)
            settings=self.settings(name,init_doc)
            if m.resource_key==C.INSTALL_DATABASE_KEY:
                existing=path.exists()
                if not existing:
                    path.parent.mkdir(parents=True,exist_ok=True)
                    core=m.factory(path,settings=settings,initialize=True)
            else:
                self.files.mkdir(path,parents=True,exist_ok=True)
                m.factory(path,settings=settings,state_root=self.runtime)
        for name in MODULES:self.access(name,document)
        from Composition.UsageLog import initialize_usage_log
        initialize_usage_log(self.module_root.parent)
        self.validate(document,require_resources=config_snapshot.data is None)
        with resource_mutex(self.config_path.parent,lock_path=self.lock_directory()/C.INSTALL_SETTINGS_LOCK_FILE,timeout=C.INSTALL_SETTINGS_LOCK_SECONDS):
            if config_snapshot.data is None:Configuration(document).save(self.config_path,expected=None)
            elif Configuration().snapshot(self.config_path)!=config_snapshot:raise ValueError(C.INSTALL_ERR_ROOT_CONFIGURATION_CHANGED)
        return document

    def migrate_configuration(self):
        """One-time configuration upgrades. Preserve originals and selected data.

        No runtime fallback to the old hidden database paths. If a name is
        occupied in the module folder, copy the old selected archive under a
        distinct name rather than replace it or silently switch archives.
        """
        with resource_mutex(self.config_path.parent,lock_path=self.lock_directory()/C.INSTALL_SETTINGS_LOCK_FILE,timeout=C.INSTALL_SETTINGS_LOCK_SECONDS):
            snapshot=Configuration().snapshot(self.config_path)
            relocating=snapshot.data is None
            source=self.legacy_config_path if relocating else self.config_path
            if not source.is_file():raise ValueError(C.INSTALL_ERR_TEMPLATE_MISSING_CONFIGURATION.format(self.config_path))
            original=Configuration().snapshot(source)
            document=Configuration.load(source).as_dict()
            version=document[C.INSTALL_VERSION_KEY]
            if version==C.INSTALL_CONFIG_VERSION:
                self.validate(document)
                if document!=json.loads(original.data):
                    Configuration(document).save(self.config_path,expected=snapshot.revision)
                elif relocating:Configuration().save_bytes(self.config_path,original.data,expected=None)
                self.retire_legacy_configuration(original if relocating else Configuration().snapshot(self.legacy_config_path))
                return
            if version not in C.INSTALL_LEGACY_CONFIG_VERSIONS:raise ValueError(C.INSTALL_ERR_CONFIGURATION_VERSION)
            # This setting now controls local browser/draft sessions only.
            # OAuth lifetimes come from the single shared OAuth policy.
            for settings in (document[C.INSTALL_SHARED_KEY],*(m[C.INSTALL_SETTINGS_KEY] for m in document[C.INSTALL_MODULES_KEY].values())):
                settings.pop(C.INSTALL_LEGACY_UI_PORT_KEY,None)  # UI ports are runtime-only since v4.
                if C.INSTALL_LEGACY_TOKEN_SECONDS_KEY in settings:
                    value=settings.pop(C.INSTALL_LEGACY_TOKEN_SECONDS_KEY)
                    settings.setdefault(C.INSTALL_SESSION_SECONDS_KEY,value)
            # Keep the pre-consolidation configuration as an inactive backup;
            # never delete or silently merge a previously selected standalone archive.
            previous_promptlog=document[C.INSTALL_MODULES_KEY][C.INSTALL_PROMPTLOG_MODULE][C.INSTALL_SETTINGS_KEY]
            if C.INSTALL_DATABASE_KEY in previous_promptlog or C.INSTALL_LEGACY_INTEGRATED_MEMORY_KEY in previous_promptlog:
                backup=source.with_name(source.name+C.INSTALL_CAPTURE_BACKUP_SUFFIX)
                i=1
                while backup.exists():
                    backup=source.with_name(C.INSTALL_TEMPLATE_CAPTURE_BACKUP.format(source.name, i));i+=1
                Configuration().save_bytes(backup,original.data,expected=None)
                previous_promptlog.pop(C.INSTALL_DATABASE_KEY,None)
                previous_promptlog.pop(C.INSTALL_LEGACY_INTEGRATED_MEMORY_KEY,None)
            document[C.INSTALL_VERSION_KEY]=C.INSTALL_CONFIG_VERSION
            if version==1:
                # Treat standalone PromptLog independently of integrated operation.
                for name,m in MODULES.items():
                    if m.resource_key!=C.INSTALL_DATABASE_KEY or name==C.INSTALL_PROMPTLOG_MODULE:continue
                    filename=Database.filename(self.settings(name,document).get(C.INSTALL_DATABASE_KEY))
                    old=self.files.select(self.private/m.name/filename)
                    target=self.database_path(name,filename,document)
                    if old.is_file():
                        self.database_folder(name,document).mkdir(parents=True,exist_ok=True)
                        m.factory.validate_database(Database(old,readonly=True))
                        original_target=target
                        i=1
                        while target.exists():
                            target=original_target.with_name(C.INSTALL_TEMPLATE_PREVIOUS_DATABASE.format(original_target.stem, i, original_target.suffix));i+=1
                        Database(old,readonly=True).copy_to(target)
                        self.validate_database(name,target.name,document)
                        document[C.INSTALL_MODULES_KEY][name][C.INSTALL_SETTINGS_KEY][C.INSTALL_DATABASE_KEY]=target.name
                    # A missing old selected file is not grounds to create a fresh database.
                    else:self.validate_database(name,filename,document)
            self.populate_advanced_defaults(document)
            self.validate(document)
            Configuration(document).save(self.config_path,expected=snapshot.revision)
            self.retire_legacy_configuration(original if relocating else Configuration().snapshot(self.legacy_config_path))

    def retire_legacy_configuration(self,original):
        """Keep the original as an inactive backup, not a second live config."""
        if original.data is None:return
        if Configuration().snapshot(self.legacy_config_path)!=original:
            raise ValueError(C.INSTALL_ERR_LEGACY_CONFIGURATION_CHANGED)
        backup=self.legacy_config_path.with_name(C.INSTALL_SETTINGS_FILE+C.INSTALL_MIGRATED_SUFFIX)
        i=1
        while backup.exists():
            backup=self.legacy_config_path.with_name(C.INSTALL_TEMPLATE_MIGRATED_BACKUP.format(C.INSTALL_SETTINGS_FILE, i));i+=1
        self.legacy_config_path.rename(backup)

    def open_local(self):
        """Open local configuration; runtime files may be recreated at any time.
        A missing established configuration is not permission to reset data.
        """
        if not self.config_path.exists() and not self.legacy_config_path.exists():
            if self.owner.configured() or (self.auth_root/C.INSTALL_GRANTS_FILE).exists() or list(self.private.glob(C.INSTALL_SETTINGS_FILE+C.INSTALL_MIGRATED_GLOB_SUFFIX)):
                raise ValueError(C.INSTALL_ERR_TEMPLATE_MISSING_CONFIGURATION.format(self.config_path))
            self.initialize(resume=self.can_resume_initialization())
        self.ensure_runtime()
        self.migrate_configuration()
        return self.load()

    def app(self, name, document):
        m=MODULES[name]
        settings=self.settings(name,document)
        path=self.resource(name,document)
        if m.resource_key==C.INSTALL_DATABASE_KEY and not path.is_file():raise ValueError(C.INSTALL_ERR_TEMPLATE_MISSING_DATABASE.format(m.name,path))
        if m.resource_key!=C.INSTALL_DATABASE_KEY:
            return m.factory(path,settings=settings,state_root=self.runtime,**({C.INSTALL_LOCK_DIRECTORY_KEY:self.lock_directory(document)} if name==C.INSTALL_WORKSPACE_MODULE else {}))
        if name==C.INSTALL_PROMPTLOG_MODULE:
            return m.factory(path,settings=settings,runtime=self.app(C.INSTALL_MEMORY_MODULE,document))
        if name==C.INSTALL_SKILLS_MODULE:
            # Resolve the selected source on use: an absent unrelated folder must not stop Skills search.
            def import_reader(source):
                attribute=C.INSTALL_SKILLS_SOURCE_READERS[source]
                return getattr(self.app(source,self.load()),attribute)
            return m.factory(path,settings=settings,**{C.INSTALL_SKILLS_IMPORT_READER_KEY:import_reader})
        core=m.factory(path,settings=settings)
        if name==C.INSTALL_MEMORY_MODULE and C.INSTALL_BOOTSTRAP_KEY in document[C.INSTALL_MODULES_KEY][C.INSTALL_MEMORY_MODULE]:
            self.migrate_bootstrap_override(core)
        return core

    def access(self,name,document):
        return OAuthSecurity(self.auth_root,self.settings(name,document).integer(C.INSTALL_SESSION_SECONDS_KEY,minimum=1),namespace=name,lock_directory=self.lock_directory(document),callback_hosts=document.get(C.INSTALL_CALLBACK_HOSTS_KEY))

    def ui_access(self,name,document):
        if name!=C.INSTALL_AUTH_UI:return self.access(name,document)
        # This pane must remain usable when any individual module's grants are revoked.
        defaults=self.defaults()[C.INSTALL_SHARED_KEY]
        settings=Configuration(defaults,document[C.INSTALL_SHARED_KEY])
        return OAuthSecurity(self.auth_root,settings.integer(C.INSTALL_SESSION_SECONDS_KEY,minimum=1),namespace=C.INSTALL_AUTH_NAMESPACE,lock_directory=self.lock_directory(document),callback_hosts=document.get(C.INSTALL_CALLBACK_HOSTS_KEY))

    def authenticate(self,password):
        if not self.owner.check(password):raise PermissionError(C.INSTALL_ERR_OWNER_CREDENTIAL)

    def revoke(self,name,password,document):
        self.authenticate(password)
        self.access(name,document).grants.revoke_namespace()

