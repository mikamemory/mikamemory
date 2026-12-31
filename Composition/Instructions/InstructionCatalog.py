"""Installation-wide default and owner-edited MCP advertisement text."""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

from InstructionRelease import CATALOG_RELATIVE, SCHEMA_RELATIVE, publish_defaults, shipped_defaults, MERGE_DEFAULT
from Toolbox.Database import Database
from Toolbox.MCP.constants import MCP_FIELD_DESCRIPTIONS, MCP_FIELD_INSTRUCTIONS


INSTRUCTIONS_DATABASE_FILENAME = CATALOG_RELATIVE.name
INSTRUCTIONS_SCHEMA_FILENAME = "instructions_schema.sql"
LEGACY_SETTINGS_MIGRATION = "settings-advertisement"
MODULE_INSTRUCTIONS = (MCP_FIELD_INSTRUCTIONS, "")
TOOL_DESCRIPTION = "tool"
SELECT_ACTIVE = """SELECT kind, name, default_value, override_value FROM instruction_text
WHERE module=? AND active=1 ORDER BY kind, name"""
REGISTER_DEFAULT = """INSERT INTO instruction_text(module, kind, name, default_value, active)
VALUES (?, ?, ?, ?, 1)
ON CONFLICT(module, kind, name) DO UPDATE SET
default_value=CASE WHEN instruction_text.active=0 AND instruction_text.default_value IS NULL
                   THEN excluded.default_value ELSE instruction_text.default_value END, active=1"""
DEACTIVATE_TOOL = "UPDATE instruction_text SET active=0 WHERE module=? AND kind='tool' AND name=? AND active=1"
IMPORT_OVERRIDE = """INSERT INTO instruction_text(module, kind, name, override_value, active)
VALUES (?, ?, ?, ?, 0)
ON CONFLICT(module, kind, name) DO UPDATE SET override_value=excluded.override_value
WHERE instruction_text.override_value IS NULL"""
UPDATE_OVERRIDE = """UPDATE instruction_text SET override_value=?
WHERE module=? AND kind=? AND name=? AND active=1"""
STALE_TEXT = "Settings changed; reload before saving."
UNKNOWN_TEXT = "Unknown tool."


@dataclass(frozen=True)
class InstructionText:
    default_value: str | None
    override_value: str | None

    @property
    def current(self):
        return self.default_value if self.override_value is None else self.override_value


@dataclass(frozen=True)
class InstructionSnapshot:
    revision: str
    instructions: InstructionText
    tools: dict[str, InstructionText]

    def text_for_client(self):
        return {MCP_FIELD_INSTRUCTIONS:self.instructions.current,
                MCP_FIELD_DESCRIPTIONS:{name:text.current for name,text in self.tools.items()}}


class InstructionCatalog:
    def __init__(self, path):
        self.database=Database(path)

    def ensure(self,source_root=None):
        if self.database.path.is_file():
            if source_root is not None:self._upgrade_associative_recall_defaults(source_root)
            return
        if source_root is not None:
            publish_defaults(self.database.path,source_root/SCHEMA_RELATIVE,shipped_defaults(source_root))
            return
        schema=Path(__file__).with_name(INSTRUCTIONS_SCHEMA_FILENAME).read_text(encoding="utf-8")
        try:self.database.create(script=schema,parents=True)
        except FileExistsError:
            if not self.database.path.is_file():raise

    def _upgrade_associative_recall_defaults(self,source_root):
        """Refresh only the two shipped PromptLog texts; preserve overrides."""
        migration="promptlog-associative-recall-1.1"
        with self.database.transaction() as db:
            if db.select("instruction_migrations",where={"name":migration}):return
        keys={("promptlog","instructions",""),("promptlog","tool","prompt_save")}
        rows=[row for row in shipped_defaults(source_root) if row[:3] in keys]
        if {row[:3] for row in rows}!=keys:raise ValueError("Missing PromptLog defaults.")
        with self.database.transaction(write=True) as db:
            if db.select("instruction_migrations",where={"name":migration}):return
            db.execute_many(MERGE_DEFAULT,rows)
            db.insert("instruction_migrations",{"name":migration})

    @staticmethod
    def _active(db,module):
        return db.query(SELECT_ACTIVE,(module,))

    @staticmethod
    def _snapshot(rows):
        revision=sha256(json.dumps(rows,ensure_ascii=True,separators=(",",":")).encode("utf-8")).hexdigest()
        texts={(row["kind"],row["name"]):InstructionText(row["default_value"],row["override_value"])
               for row in rows}
        instructions=texts.pop(MODULE_INSTRUCTIONS)
        return InstructionSnapshot(revision,instructions,{key[1]:value for key,value in texts.items()})

    def register(self,module,tool_descriptions):
        """Reconcile the current tool names, without refreshing any stored text."""
        with self.database.transaction() as db:
            rows=self._active(db,module)
        names={row["name"] for row in rows if row["kind"]==TOOL_DESCRIPTION}
        if not any(row["kind"]==MCP_FIELD_INSTRUCTIONS for row in rows):
            raise ValueError(f"Missing database instructions for {module}.")
        if names==set(tool_descriptions):return
        with self.database.transaction(write=True) as db:
            db.execute_many(DEACTIVATE_TOOL,((module,name) for name in names-set(tool_descriptions)))
            db.execute_many(REGISTER_DEFAULT,((module,TOOL_DESCRIPTION,name,tool_descriptions[name])
                                            for name in set(tool_descriptions)-names))

    def read(self,module):
        with self.database.transaction() as db:
            return self._snapshot(self._active(db,module))

    def apply(self,module,changes,expected_revision):
        """Apply one batch, with stale-check and reset in the same transaction."""
        with self.database.transaction(write=True) as db:
            old=self._snapshot(self._active(db,module))
            if old.revision!=expected_revision:raise ValueError(STALE_TEXT)
            reset=True
            for key,text in changes.items():
                current=old.instructions if key==MODULE_INSTRUCTIONS else old.tools.get(key[1])
                if current is None:raise ValueError(UNKNOWN_TEXT)
                value=None if text is None or text==(current.default_value or "") else text
                if value is not None:reset=False
                db.execute(UPDATE_OVERRIDE,(value,module,*key))
            return reset

    def import_settings(self,legacy):
        """Migrate once even if the caller was interrupted before cleaning JSON."""
        with self.database.transaction(write=True) as db:
            if db.select("instruction_migrations",where={"name":LEGACY_SETTINGS_MIGRATION}):
                return
            for module,source in legacy.items():
                if MCP_FIELD_INSTRUCTIONS in source:
                    db.execute(IMPORT_OVERRIDE,(module,*MODULE_INSTRUCTIONS,source[MCP_FIELD_INSTRUCTIONS]))
                db.execute_many(IMPORT_OVERRIDE,
                    ((module,TOOL_DESCRIPTION,name,value)
                     for name,value in source.get(MCP_FIELD_DESCRIPTIONS,{}).items()))
            db.insert("instruction_migrations",{"name":LEGACY_SETTINGS_MIGRATION})
