"""Application-owned TDX settings and vocabulary."""
from pathlib import Path


def _workflow_source(filename):
    return Path(__file__).with_name(filename).read_text(encoding="utf-8").removesuffix("\n")

PENDING = "pending"

COMPLETED = "completed"

RETIRED = "retired"

PROVENANCE = ("tool", "owner", "document", "inference", "other")

ERR_TASK = "Task not found."

ERR_ITEM = "Item does not belong to this task."

ERR_RETIRED = "This item or an ancestor is retired. Restore the branch before working on it."

ERR_REVISION = "Revision conflict: current revision {revision}. Read the task and reconcile."

ERR_BLANK = "{field} must be nonblank text."

ERR_OUTSTANDING = "Required child items remain unresolved: {items}."

ERR_DONE = "Already completed. Reopen explicitly if new work or evidence is needed."

ERR_ROOT = "Do not retire the undertaking through a subtask operation."

ERR_PROVENANCE = "Unknown evidence provenance."

ERR_NO_CHANGE = "Supply a changed objective or acceptance criterion, or choose reopen."

PROMPT_REVIEW = _workflow_source("TDX_review.md")

PROMPT_DONE = _workflow_source("TDX_completion.md")

DESC_RECORD = "Record actual findings with source and provenance without marking an item complete. Returns relevant parent context and the next obligation. Findings may justify revising the current plan."

TDX_DEFAULTS = {"database":"tdx-tasks.sqlite3","port":9013,"public_origin":"","local_session_seconds":3600,"direct_write_bytes":8388608,"text_page_chars":12000,"list_page":100,"search_page":50,"search_query_chars":500,"identifier_chars":200,"sqlite_wait_seconds":10}
TDX_REASONS = {"direct_write_bytes":"Maximum decoded direct write payload. Allow room for base64 and JSON in request_bytes.","text_page_chars":"Text per read response; follow continuation for remaining text.","list_page":"Browser page size; MCP callers may request any positive result count or omit it.","search_page":"Browser search page size; MCP callers may request any positive result count or omit it.","search_query_chars":"Shared search-input budget for parsing and query planning.","identifier_chars":"Maximum internal record identifier, not title or narrative.","sqlite_wait_seconds":"Maximum wait for a SQLite lock, independent of SQL execution deadline."}

SCHEMA_VERSION="2"
SCHEMA_FILE="TDX_schema.sql"
INSTRUCTION = _workflow_source("TDX_workflow.md")
CREATE_DESCRIPTION="Create a substantial undertaking and make it the single current task. Automatically archive the previous current task without losing data. Establish objective and acceptance; investigate before adding obligations."
ADD_DESCRIPTION="Append one or more newly understood obligations to an existing current-task item. Preserve existing children; no decomposition or leaf declaration is needed."
CURRENT_KEY="current_task_id"
ERR_NOT_CURRENT="This task is not current. Read task_content_map or select it through task_archive."
ARCHIVE_WARNING="Selecting an archived task replaces the current task; the previous current task will appear in the archive. All task data is preserved."
OPEN_STATES=("open","investigate","investigate_and_add_suggested","awaiting_decision")
ROUTES=("investigate","investigate_and_add_suggested")
RESOLVE_STATES=("resolved","superseded")
ERR_QUESTION="Question does not belong to this task."
ERR_KIND="An owner decision requires an explicit owner answer."
ERR_OPTIONS="Suggested answers must be distinct and nonblank."
ERR_ROUTE="Question needs an explicit reopen before changing a resolved or superseded question."
ERR_ACTION="Question action has missing or incompatible fields."
ERR_RESOLVE="Supply an answer, source reference and provenance."
ERR_DECISION="Do not record an investigation as an owner decision."
ERR_DUPLICATE="This exact question already exists; link it to additional items instead."
