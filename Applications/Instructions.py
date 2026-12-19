"""Read the SQLite defaults used by standalone module registrations."""
from pathlib import Path

from InstructionRelease import CATALOG_RELATIVE, read_defaults, shipped_defaults


def module_instructions(module_file):
    module=Path(module_file).parent.name.lower()
    root=Path(module_file).resolve().parents[2]
    installed=root/CATALOG_RELATIVE
    rows=read_defaults(installed) if installed.is_file() else shipped_defaults(root)
    for name,kind,_,value in rows:
        if name==module and kind=="instructions":return value
    raise ValueError(f"Missing database instructions for {module}.")
