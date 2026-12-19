from Toolbox.Search.Search import Search
"""Deterministic orientation from the maintained record and tag views."""
from contextlib import closing
from itertools import groupby
from collections import defaultdict
import hashlib
import sqlite3

from Applications.Memory import constants as C
from Applications.Memory.MemoryDiscovery import extract_tag_rows
from Toolbox.Files.Files import Files


def inventory(db):
    sql = Files(readonly=True).read_text(C.MEMORY_CONTENT_MAP_INVENTORY)
    return tuple(tuple(row) for row in db.execute(sql))


def project_body(items):
    return C.MEMORY_CONTENT_MAP_SPACE.join(
        C.MEMORY_CONTENT_MAP_SPACE.join((row[1] + C.MEMORY_CONTENT_MAP_SPACE +
            (row[4] or C.MEMORY_CONTENT_MAP_EMPTY)).split()) for row in items)


def extract_projects(bodies, template, *, stop=None):
    """Reuse the original extractor; one synthetic document per changed project."""
    if not bodies:
        return {}
    keys = list(bodies)
    with closing(sqlite3.connect(C.MEMORY_CONTENT_MAP_IN_MEMORY)) as db:
        db.execute(C.MEMORY_CONTENT_MAP_SYNTHETIC_RECORDS)
        db.execute(C.MEMORY_CONTENT_MAP_SYNTHETIC_STATE)
        for ident, key in enumerate(keys, 1):
            db.execute(C.MEMORY_CONTENT_MAP_SYNTHETIC_INSERT,
                       (ident, C.MEMORY_CONTENT_MAP_DOCUMENT, C.MEMORY_CONTENT_MAP_EMPTY,
                        bodies[key], None, None, C.MEMORY_CONTENT_MAP_EMPTY_ATTRIBUTES, None))
            db.execute(C.MEMORY_CONTENT_MAP_SYNTHETIC_TAG_INSERT, (ident, 1, 0, C.MEMORY_CONTENT_MAP_EMPTY))
        if stop is not None:
            db.set_progress_handler(lambda: int(stop.is_set()), C.MEMORY_TAG_PROGRESS_STEPS)
        return {keys[ident - 1]: tag for ident, _, tag, _, _ in
                extract_tag_rows(db, template, list(range(1, len(keys) + 1)))}


def project_snapshot(db):
    return (inventory(db),
            tuple(tuple(row) for row in db.execute(C.MEMORY_PROJECT_TAG_PROJECTS)),
            tuple(tuple(row) for row in db.execute(C.MEMORY_PROJECT_TAG_DESCENDANTS)),
            tuple(tuple(row) for row in db.execute(C.MEMORY_PROJECT_TAG_STORED)))


def project_tags(snapshot, template, *, stop=None):
    """Compare complete subtree input hashes, not the result page or tag output."""
    rows, projects, descendants, stored = snapshot
    direct = defaultdict(list)
    for row in rows:
        direct[row[5]].append(row)
    ancestors = defaultdict(list)
    for ancestor, descendant in descendants:
        ancestors[descendant].append(ancestor)
    whole = defaultdict(list)
    for row in rows:
        for ancestor in ancestors[row[5]]:
            whole[ancestor].append(row)
    old = {ident: (digest, tags) for ident, digest, tags in stored}
    extractor_hash = hashlib.sha256(template.encode(C.MEMORY_PROJECT_TAG_ENCODING)).digest()
    digests = {}
    changed = {}
    tags = {}
    # Use the same deterministic inventory ordering for each subtree.
    for ident, name in projects:
        body = project_body(whole[ident])
        digest = hashlib.sha256(extractor_hash + body.encode(C.MEMORY_PROJECT_TAG_ENCODING)).hexdigest()
        digests[ident] = digest
        if ident in old and old[ident][0] == digest:
            tags[ident] = old[ident][1]
        else:
            changed[ident] = body
    tags.update(extract_projects(changed, template, stop=stop))
    by_name = {name: tags[ident] for ident, name in projects}
    # Unassigned records keep their prior orientation grouping; they are not projects.
    orphan_groups = {name: list(items) for name, items in groupby(direct[None], key=lambda row: row[0])}
    orphan_bodies = {name: project_body(items) for name, items in orphan_groups.items()}
    orphan_tags = extract_projects(orphan_bodies, template, stop=stop)
    updates = [(ident, digests[ident], tags[ident]) for ident in changed]
    removed = [(ident,) for ident in old.keys() - digests.keys()]
    return (by_name, orphan_tags), updates, removed


def render(rows, tags, *, stop=None):
    """Render the project tree from the shared, maintained whole-project tags."""
    tags, orphan_tags = tags
    assigned = [row for row in rows if row[5] is not None]
    unassigned = [row for row in rows if row[5] is None]
    groups = {project: list(items) for project, items in groupby(assigned, key=lambda row: row[0])}
    projects = list(groups)
    separator = C.MEMORY_CONTENT_MAP_LINE_SEPARATOR
    dates = {project: max((row[2] for row in items if row[2]), default=None)
             for project, items in groups.items()}
    tree = {}
    for project in projects:
        node = tree
        for part in project.split(C.MEMORY_CONTENT_MAP_PATH_SEPARATOR):
            node = node.setdefault(part, {})
    lines = [C.MEMORY_CONTENT_MAP_HEADER,
             C.MEMORY_CONTENT_MAP_SCOPE.format(titles=len(assigned), projects=len(projects)),
             C.MEMORY_CONTENT_MAP_EMPTY, C.MEMORY_CONTENT_MAP_GUIDE, C.MEMORY_CONTENT_MAP_EMPTY, C.MEMORY_CONTENT_MAP_SECTION]

    def visit(nodes, path=(), depth=0):
        for name, children in nodes.items():
            project = C.MEMORY_CONTENT_MAP_PATH_SEPARATOR.join((*path, name))
            indent = C.MEMORY_CONTENT_MAP_INDENT * depth
            if project in groups:
                lines.append(C.MEMORY_CONTENT_MAP_NODE.format(
                    indent=indent, name=name, count=len(groups[project]),
                    label=C.MEMORY_CONTENT_MAP_TITLE_SINGULAR if len(groups[project])==1 else C.MEMORY_CONTENT_MAP_TITLE_PLURAL,
                    date=dates[project] or C.MEMORY_CONTENT_MAP_UNKNOWN_DATE, tags=tags[project]))
            else:
                lines.append(C.MEMORY_CONTENT_MAP_NODE.format(
                    indent=indent, name=name, count=0, label=C.MEMORY_CONTENT_MAP_TITLE_PLURAL,
                    date=C.MEMORY_CONTENT_MAP_UNKNOWN_DATE, tags=tags.get(project,C.MEMORY_CONTENT_MAP_EMPTY)))
            visit(children, (*path, name), depth + 1)
    visit(tree)
    if unassigned:
        lines.extend((C.MEMORY_CONTENT_MAP_EMPTY, C.MEMORY_CONTENT_MAP_UNASSIGNED,
                      C.MEMORY_CONTENT_MAP_UNASSIGNED_SCOPE.format(titles=len(unassigned))))
        for name, items in groupby(unassigned, key=lambda row: row[0]):
            items = list(items)
            date = max((row[2] for row in items if row[2]), default=C.MEMORY_CONTENT_MAP_UNKNOWN_DATE)
            count = len(items)
            lines.append(C.MEMORY_CONTENT_MAP_NODE.format(
                indent=C.MEMORY_CONTENT_MAP_EMPTY, name=name, count=count,
                label=C.MEMORY_CONTENT_MAP_TITLE_SINGULAR if count==1 else C.MEMORY_CONTENT_MAP_TITLE_PLURAL,
                date=date, tags=orphan_tags[name]))
    return separator.join(lines) + separator


def refresh_content_map(store, *, stop=None):
    """Persist only changed generated text without adding an archive record."""
    if stop is not None and stop.is_set():
        return False
    with store.transaction() as db:
        row = db.execute(C.MEMORY_CONTENT_MAP_ROW_SQL, (C.MEMORY_CONTENT_MAP_KEY,)).fetchone()
        if row is None or row[C.MEMORY_CONTENT_MAP_STATUS] == C.MEMORY_CONTENT_MAP_AMBIGUOUS:
            raise ValueError(C.MEMORY_CONTENT_MAP_ERROR)
        snapshot = project_snapshot(db)
        prior_body = row[C.MEMORY_CONTENT_MAP_GENERATED_COLUMN]
    if getattr(store, C.MEMORY_CONTENT_MAP_CACHE_ATTRIBUTE, None) == (prior_body, snapshot):
        return False
    template = Search.tag_sql(Files(readonly=True).read_text(C.MEMORY_DISCOVERY_EXTRACT),stop_words_sql=C.MEMORY_TAG_STOP_WORDS_SQL,user_weight=C.MEMORY_TAG_USER_WEIGHT)
    tags, updates, removed = project_tags(snapshot, template, stop=stop)
    body = render(snapshot[0], tags=tags, stop=stop)
    if stop is not None and stop.is_set():
        return False
    if body == prior_body and not updates and not removed:
        setattr(store, C.MEMORY_CONTENT_MAP_CACHE_ATTRIBUTE, (body, snapshot))
        return False
    with store.transaction(True) as db:
        current = db.execute(C.MEMORY_CONTENT_MAP_ROW_SQL, (C.MEMORY_CONTENT_MAP_KEY,)).fetchone()
        if (current is None or current[C.MEMORY_CONTENT_MAP_STATUS] == C.MEMORY_CONTENT_MAP_AMBIGUOUS
                or current[C.MEMORY_CONTENT_MAP_GENERATED_COLUMN] != prior_body
                or project_snapshot(db) != snapshot):
            return False
        db.executemany(C.MEMORY_PROJECT_TAG_UPSERT, updates)
        db.executemany(C.MEMORY_PROJECT_TAG_DELETE, removed)
        if body != prior_body:
            db.execute(C.MEMORY_CONTENT_MAP_UPDATE, (body, C.MEMORY_CONTENT_MAP_KEY))
        stored = tuple(tuple(row) for row in db.execute(C.MEMORY_PROJECT_TAG_STORED))
    setattr(store, C.MEMORY_CONTENT_MAP_CACHE_ATTRIBUTE, (body, (*snapshot[:3], stored)))
    return True


class ContentMapMonitor:
    """Observe commits on one autocommit read connection; no idle read transaction."""
    def __init__(self, store):
        self.store = store
        self.db = sqlite3.connect(store.path.resolve().as_uri() + C.MEMORY_CONTENT_MAP_READ_URI,
                                  uri=True, isolation_level=None, timeout=store.db.timeout)
        self.version = None

    def close(self):
        self.db.close()

    def refresh(self, *, stop=None):
        version = self.db.execute(C.MEMORY_CONTENT_MAP_DATA_VERSION).fetchone()[0]
        if version == self.version:
            return False
        changed = refresh_content_map(self.store, stop=stop)
        # Mark the version seen before reading. A concurrent commit or our
        # own publication will be observed on the following maintenance pass.
        self.version = version
        return changed
