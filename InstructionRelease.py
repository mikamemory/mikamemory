"""Build-time transfer of shipped instruction defaults, never owner overrides."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import tempfile

CATALOG_RELATIVE = Path("Databases", "Instructions.sqlite3")
RELEASE_RELATIVE = Path("Composition", "Instructions", "defaults.sqlite3")
SCHEMA_RELATIVE = Path("Composition", "Instructions", "instructions_schema.sql")
READ_DEFAULTS = """SELECT module, kind, name, default_value FROM instruction_text
WHERE active=1 ORDER BY module, kind, name"""
MERGE_DEFAULT = """INSERT INTO instruction_text(module, kind, name, default_value, active)
VALUES (?, ?, ?, ?, 1)
ON CONFLICT(module, kind, name) DO UPDATE SET default_value=excluded.default_value, active=1
WHERE instruction_text.default_value IS NOT excluded.default_value OR instruction_text.active<>1"""


def read_defaults(path):
    path=Path(path).resolve(strict=True)
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
        return db.execute(READ_DEFAULTS).fetchall()


def shipped_defaults(root):
    root=Path(root)
    release=root/RELEASE_RELATIVE
    selected=release if release.is_file() else root/CATALOG_RELATIVE
    rows=read_defaults(selected)
    if not any(kind=="instructions" for _,kind,_,_ in rows):
        raise ValueError(f"No shipped module instructions in {selected}.")
    return rows


def needs_defaults(path, rows):
    if not path.is_file():return True
    existing={row[:3]:row[3] for row in read_defaults(path)}
    return any(row[:3] not in existing or existing[row[:3]]!=row[3] for row in rows)


def _merge(path, rows):
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=rw",uri=True)) as db,db:
        db.executemany(MERGE_DEFAULT,rows)


def publish_defaults(path, schema_path, rows):
    """Create a clean catalog or merge only default columns into an installed one."""
    path=Path(path)
    if path.is_file():
        _merge(path,rows)
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix="instruction-seed-",dir=path.parent)
    os.close(fd)
    staged=Path(name)
    try:
        with closing(sqlite3.connect(staged)) as db:
            db.executescript(Path(schema_path).read_text(encoding="utf-8"))
        _merge(staged,rows)
        try:
            if os.name=="nt":staged.rename(path)
            else:os.link(staged,path)
        except FileExistsError:
            _merge(path,rows)
    finally:
        staged.unlink(missing_ok=True)
