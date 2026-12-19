"""Create an independent, database-only snapshot for test installations."""

from contextlib import ExitStack
import ctypes
import os
from pathlib import Path
import sys
import tempfile

from Composition.Installation import MODULES
from Composition.Installation.constants import (
    INSTALL_DATABASE_FOLDER_KEY, INSTALL_DATABASE_KEY,
    INSTALL_DATABASE_LAYOUT_FIXED, INSTALL_DATABASE_LAYOUT_KEY, INSTALL_PROMPTLOG_MODULE,
)
from Composition.Instructions.InstructionCatalog import INSTRUCTIONS_DATABASE_FILENAME
from ControlCenter.ProcessState import ProcessState
from ControlCenter.WebConstants import WEB_CONTROL_MODULE
from Toolbox.Configuration import Configuration
from Toolbox.Database.Database import Database


AT_FDCWD = -100
RENAME_NOREPLACE = 1
RENAME_EXCL = 4


def _rename_new_directory(staged, destination):
    """Atomically publish a sibling directory, without replacing an entry."""
    if os.name == "nt":
        # Windows os.rename raises FileExistsError even for an empty target.
        os.rename(staged, destination)
        return
    libc = ctypes.CDLL(None, use_errno=True)
    pointer, flags = ctypes.c_char_p, ctypes.c_uint
    if sys.platform.startswith("linux") and hasattr(libc, "renameat2"):
        rename = libc.renameat2
        rename.argtypes = (ctypes.c_int, pointer, ctypes.c_int, pointer, flags)
        args = (AT_FDCWD, os.fsencode(staged), AT_FDCWD, os.fsencode(destination), RENAME_NOREPLACE)
    elif sys.platform == "darwin" and hasattr(libc, "renamex_np"):
        rename = libc.renamex_np
        rename.argtypes = (pointer, pointer, flags)
        args = (os.fsencode(staged), os.fsencode(destination), RENAME_EXCL)
    else:
        raise OSError("This platform cannot publish a test copy atomically without replacing a destination.")
    rename.restype = ctypes.c_int
    if rename(*args):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), destination)


def _paths_overlap(first, second):
    return first.is_relative_to(second) or second.is_relative_to(first)


def _catalog_only(target):
    if not target.is_dir() or target.is_symlink() or getattr(target,"is_junction",lambda:False)():
        return False
    known={INSTRUCTIONS_DATABASE_FILENAME+suffix for suffix in ("","-wal","-shm","-journal")}
    return (target/INSTRUCTIONS_DATABASE_FILENAME).is_file() and all(p.name in known for p in target.iterdir())


def _publish_into_catalog(staged,target):
    # Publish only unseen module folders; do not touch the shared catalog.
    published=[]
    try:
        for child in sorted(staged.iterdir()):
            _rename_new_directory(child,target/child.name)
            published.append(child)
    except OSError:
        for child in reversed(published):
            _rename_new_directory(target/child.name,child)
        raise


def create_test_copy(installation, destination):
    """Copy the selected archives to a new folder; never initialize the source."""
    # Load the configuration without open_local(), which can initialize and
    # migrate source state. The caller deliberately chose this installation.
    document = installation.load()
    archives = {
        name: Path(installation.resource(name, document)).resolve(strict=True)
        for name in installation.database_owners()
    }

    requested = Path(destination).expanduser().absolute()
    catalog_only=_catalog_only(requested)
    if os.path.lexists(requested) and not catalog_only:
        raise FileExistsError(f"Choose a new test-copy folder: {requested}")
    destination = requested.resolve()
    if not destination.parent.is_dir():
        raise FileNotFoundError(f"Create the parent folder first: {destination.parent}")
    source_roots = (installation.root.resolve(), installation.application_root.resolve(),
                    *(path.parent.parent for path in archives.values()))
    if any(_paths_overlap(destination, root) for root in source_roots):
        raise ValueError(f"Test-copy folder overlaps the source installation or database folders: {destination}")

    files = {}
    with tempfile.TemporaryDirectory(prefix="mm-test-copy-", dir=destination.parent) as temp:
        staged = Path(temp) / "databases"
        staged.mkdir(mode=0o700)
        for name, source in archives.items():
            module = MODULES[name]
            filename = Database.filename(module.defaults[module.resource_key])
            relative = Path(module.name) / filename
            target = staged / relative
            target.parent.mkdir()
            Database(source, readonly=True).copy_to(target)
            module.factory.validate_database(Database(target, readonly=True))
            files[name] = destination / relative
        if catalog_only:_publish_into_catalog(staged,destination)
        else:_rename_new_directory(staged, destination)
    return files

def migrate_databases(installation, *, use_existing=False):
    """Copy compatible archives once while stopped, then publish the new layout."""
    installation.ensure_runtime()
    names=installation.database_owners()
    # Serialize with the normal launcher. Never stop a process from here.
    with ExitStack() as locks:
        states=tuple(ProcessState(installation,name) for name in (*names, INSTALL_PROMPTLOG_MODULE, WEB_CONTROL_MODULE))
        for state in states:locks.enter_context(state.locked())
        for state in states:
            record=state.read()
            if state.ready(record):
                if state.name==WEB_CONTROL_MODULE:
                    raise ValueError("The Control Center web server is still running. Run StopPrototype.cmd in Lab, or run python -m ControlCenter web-stop in this installation, then retry. No services were stopped.")
                raise ValueError(f"Stop the {MODULES[state.name].name} service before migrating databases. No services were stopped.")
        snapshot=Configuration().snapshot(installation.config_path)
        document=installation.load()
        target=installation.fixed_database_root()
        if INSTALL_DATABASE_LAYOUT_KEY in document:
            return f"Already using {target}."
        original=installation.database_root(document).resolve()
        target_exists=os.path.lexists(target)
        contents={p.name for p in target.iterdir()} if target_exists and target.is_dir() and not target.is_symlink() else None
        empty_target=contents==set()
        catalog_only=_catalog_only(target)
        if use_existing or original==target.resolve():
            staged=None
        elif target_exists and not empty_target and not catalog_only:
            raise FileExistsError(f"{target} already exists. Nothing was replaced. Use --use-existing only after checking the copied files.")
        else:
            if _paths_overlap(original,target.resolve()):
                raise ValueError("The previous database folder overlaps the Databases folder.")
            staged=Path(locks.enter_context(tempfile.TemporaryDirectory(prefix="mm-archive-migration-",dir=target.parent)))/target.name
            staged.mkdir(mode=0o700)
        selected={}
        for name in names:
            module=MODULES[name]
            filename=installation.settings(name,document).get(INSTALL_DATABASE_KEY)
            if staged is None:
                selected[name]=filename
                continue
            installation.validate_database(name,filename,document)
            for candidate in set(installation.databases(name,document))|{filename}:
                dest=staged/module.name/candidate
                dest.parent.mkdir(parents=True,exist_ok=True)
                Database(installation.database_path(name,candidate,document),readonly=True).copy_to(dest)
                module.factory.validate_database(Database(dest,readonly=True))
            selected[name]=filename
        document.pop(INSTALL_DATABASE_FOLDER_KEY,None)
        document[INSTALL_DATABASE_LAYOUT_KEY]=INSTALL_DATABASE_LAYOUT_FIXED
        if staged is None:
            for name,filename in selected.items():
                installation.validate_database(name,filename,document)
        else:
            # rmdir will refuse to remove anything if files appeared while copying.
            if catalog_only:_publish_into_catalog(staged,target)
            else:
                if empty_target:target.rmdir()
                _rename_new_directory(staged,target)
        installation.save(document,expected=snapshot.revision)
        return f"Using {target}. The previous database files were left in place."
