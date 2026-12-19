"""Read-only Unsloth attachment, SQL format adapter and lazy incremental archive ingest."""
from contextlib import closing
from pathlib import Path
from threading import RLock
import logging
import sqlite3

from Applications.Memory.Memory import utc as now

LOG = logging.getLogger(__name__)

# Keep upstream schema knowledge here, rather than spread throughout Memory.
# This is an adapter view, not an installed view or modification of studio.db.
THREAD_VIEW = """
CREATE TEMP VIEW unsloth_threads AS
SELECT id AS external_id, title, model_id, model_type, project_id,
       forked_from_thread_id, forked_from_message_id, fork_boundary_message_id,
       strftime('%Y-%m-%dT%H:%M:%fZ',created_at/1000.0,'unixepoch') AS created,
       strftime('%Y-%m-%dT%H:%M:%fZ',updated_at/1000.0,'unixepoch') AS updated
FROM studio.chat_threads
"""
MESSAGE_VIEW = """
CREATE TEMP VIEW unsloth_messages AS
SELECT m.id AS external_id,m.thread_id,m.parent_id,m.role,
       strftime('%Y-%m-%dT%H:%M:%fZ',m.created_at/1000.0,'unixepoch') AS created,
       m.content_json,m.metadata_json,
       (SELECT coalesce(group_concat(text,char(10)),'') FROM
         (SELECT json_extract(p.value,'$.text') AS text
          FROM json_each(m.content_json) p
          WHERE json_extract(p.value,'$.type')='text'
          ORDER BY CAST(p.key AS INTEGER))) AS body
FROM studio.chat_messages m
"""
class LazyUnsloth:
    """Check SQLite data_version on a long-lived read-only connection.
    No background thread, timer, source writes, or revision-counter assumptions.
    A restart reconciles once, then unchanged calls do not scan the history.
    """
    def __init__(self,store,source,*,ingest_function,source_label="Unsloth"):
        self.store=store
        self._source_label=source_label
        self._ingest=ingest_function
        self.source=Path(source).expanduser().resolve() if source else None
        self._lock=RLock()
        self._monitor=None
        self._identity=None
        self._version=None
        self.status={"state":"disabled" if self.source is None else "pending"}

    def close(self):
        with self._lock:
            if self._monitor is not None:self._monitor.close()
            self._monitor=None
            self._identity=None
            self._version=None

    def refresh(self):
        if self.source is None:return self.status
        with self._lock:
            try:
                stat=self.source.stat()
                identity=(stat.st_dev,stat.st_ino)
                if self._monitor is None or identity!=self._identity:
                    self.close()
                    self._monitor=sqlite3.connect(self.source.as_uri()+"?mode=ro",uri=True,check_same_thread=False)
                    self._identity=identity
                version=self._monitor.execute("PRAGMA data_version").fetchone()[0]
                if version==self._version:
                    return self.status
                counts=self._ingest(self.store,self.source)
                # Record the observed version only after successful commit.
                # If the source changed during ingestion, the next call checks again.
                self._version=version
                self.status=dict(state="ready",**counts,last_checked=now())
                if any(counts.values()):LOG.info("%s archive synchronized: %s",self._source_label,counts)
            except (OSError,sqlite3.Error,ValueError) as error:
                message=str(error)
                if self.status.get("error")!=message:LOG.warning("%s archive not synchronized: %s",self._source_label,message)
                self.close()
                self.status=dict(state="unavailable",error=message)
            return self.status

def validate_source(source):
    """Check the upstream schema without opening any write connection."""
    source=Path(source).expanduser().resolve(strict=True)
    with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True,timeout=2)) as src:
        src.execute(THREAD_VIEW.replace("studio.","main."))
        src.execute(MESSAGE_VIEW.replace("studio.","main."))
        src.execute("PRAGMA query_only=ON")
        src.execute("SELECT * FROM unsloth_threads LIMIT 0")
        src.execute("SELECT * FROM unsloth_messages LIMIT 0")
    return source
