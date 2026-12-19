"""Persistent Memory index maintenance. Initial backfill and transactional incremental updates."""
from collections import defaultdict
import hashlib

from Toolbox.Search.Search import Search
from Applications.Memory import constants as C
from Applications.Memory.MemoryDiscovery import refresh_window_tags_once

def execute_schema(db,path):
    execute_schema_text(db,path.read_text(encoding=C.MEMORY_SEARCH_TEXT_ENCODING))

def execute_schema_text(db,text):
    Search.execute_index_schema(db,text)


def install_schema(db):
    execute_schema(db,C.MEMORY_SEARCH_SCHEMA_PATH)
    execute_schema(db,C.MEMORY_SEARCH_MEMBERSHIP_SCHEMA)
    db.execute(C.MEMORY_SEARCH_SQL_CREATE_PARTITION_VIEW)

def install_membership_view(store):
    """Add the view to an already materialized archive without touching index rows."""
    def needed(db):
        return (db.execute(C.MEMORY_SEARCH_MEMBERSHIP_TABLES).fetchone()[0]==2
                and db.execute(C.MEMORY_SEARCH_MEMBERSHIP_VIEWS).fetchone()[0]!=2)
    with store.db.transaction(native=True) as db:
        if not needed(db):return
    # Schema-only transaction: do not flush queued indexing work on open.
    with store.db.transaction(True,native=True) as db:
        if needed(db):execute_schema(db,C.MEMORY_SEARCH_MEMBERSHIP_SCHEMA)

def incremental_installed(db):
    return db.execute(C.MEMORY_SEARCH_SQL_INCREMENTAL_PRESENT).fetchone() is not None

def variants_installed(db):
    return db.execute(C.MEMORY_SEARCH_SQL_VARIANTS_PRESENT).fetchone() is not None

def stem_installed(db):
    return (db.execute(C.MEMORY_SEARCH_SQL_STEM_PRESENT).fetchone() is not None
            and db.execute(C.MEMORY_SEARCH_SQL_STEM_TRIGGERS_PRESENT).fetchone()[0]==C.MEMORY_SEARCH_STEM_TRIGGER_COUNT)

def install_stem_index(db):
    """Add and populate the Porter projection; reuse the exact index's trigger rules."""
    schema=C.MEMORY_SEARCH_SCHEMA_PATH.read_text(encoding=C.MEMORY_SEARCH_TEXT_ENCODING)
    execute_schema_text(db,schema.split(C.MEMORY_SEARCH_STEM_SCHEMA_BEGIN,1)[1].split(C.MEMORY_SEARCH_STEM_SCHEMA_END,1)[0])
    source=C.MEMORY_SEARCH_INCREMENTAL_SCHEMA.read_text(encoding=C.MEMORY_SEARCH_TEXT_ENCODING)
    triggers=source.split(C.MEMORY_SEARCH_INDEX_TRIGGERS_BEGIN,1)[1].split(C.MEMORY_SEARCH_INDEX_TRIGGERS_END,1)[0]
    triggers=triggers.replace(C.MEMORY_SEARCH_EXACT_FTS,C.MEMORY_SEARCH_STEM_FTS)
    for exact,stem in zip(C.MEMORY_SEARCH_EXACT_TRIGGER_PREFIX,C.MEMORY_SEARCH_STEM_TRIGGER_PREFIX):
        triggers=triggers.replace(C.MEMORY_SEARCH_TRIGGER_DECLARATION+exact,C.MEMORY_SEARCH_TRIGGER_DECLARATION+stem)
    execute_schema_text(db,triggers)
    db.execute(C.MEMORY_SEARCH_SQL_STEM_REBUILD)
    db.execute(C.MEMORY_SEARCH_SQL_STEM_CHECK)

def sync_titles(db,unit,titles=None):
    if titles is None:titles=[r[0] for r in db.execute(C.MEMORY_SEARCH_SQL_UNIT_TITLES,(unit,))]
    titles=sorted(set(titles))
    first=titles[0] if titles else C.MEMORY_SEARCH_EMPTY_TEXT
    if not variants_installed(db):
        # Pre-step-5 databases remain writable until explicit upgrade.
        title=C.MEMORY_SEARCH_TITLE_ALIAS_SEPARATOR.join(t for t in titles if t)
        db.execute(C.MEMORY_SEARCH_SQL_UPDATE_TITLE_IF_CHANGED,(title,unit,title))
        return
    db.execute(C.MEMORY_SEARCH_SQL_UPDATE_TITLE_IF_CHANGED,(first,unit,first))
    current={r[0] for r in db.execute(C.MEMORY_SEARCH_SQL_VARIANTS,(unit,))}
    desired=set(titles[1:])
    db.executemany(C.MEMORY_SEARCH_SQL_DELETE_VARIANT,[(unit,t) for t in sorted(current-desired)])
    db.executemany(C.MEMORY_SEARCH_SQL_ADD_VARIANT,[(unit,t) for t in sorted(desired-current)])

def upgrade_title_variants(db):
    # Existing materialized databases already have canonical content and
    # tags. Replace only the FTS projection, not the partition or tag state.
    for name in C.MEMORY_SEARCH_SQL_FTS_TRIGGER_NAMES:
        db.execute(C.MEMORY_SEARCH_SQL_DROP_FTS_TRIGGER.format(name))
    db.execute(C.MEMORY_SEARCH_SQL_DROP_FTS)
    text=C.MEMORY_SEARCH_SCHEMA_PATH.read_text(encoding=C.MEMORY_SEARCH_TEXT_ENCODING)
    execute_schema_text(db,text.split(C.MEMORY_SEARCH_FTS_SCHEMA_BEGIN,1)[1].split(C.MEMORY_SEARCH_FTS_SCHEMA_END,1)[0])
    for (unit,) in db.execute(C.MEMORY_SEARCH_SQL_ALL_WINDOWS).fetchall():
        sync_titles(db,unit)
    db.execute(C.MEMORY_SEARCH_SQL_FTS_REBUILD)
    execute_schema(db,C.MEMORY_SEARCH_INCREMENTAL_SCHEMA)
    db.execute(C.MEMORY_SEARCH_SQL_FTS_CHECK)
    install_stem_index(db)

def materialize_structure(store):
    """Atomically publish initial/repartitioned derived content and FTS.
    Initial build and repartition are explicit maintenance operations.
    A matching stored target is a no-op, not an archive scan.
    """
    target=store.limit(C.MEMORY_SEARCH_WINDOW_SIZE_KEY)
    with store.transaction(True) as db:
        active=incremental_installed(db)
        if not active:
            # Upgrade a step-2 snapshot explicitly once. It may have changed
            # while incremental tracking was not installed.
            install_schema(db)
        previous=db.execute(C.MEMORY_SEARCH_SQL_TARGET).fetchone()
        if active and not variants_installed(db):
            upgrade_title_variants(db)
        if active and not stem_installed(db):
            install_stem_index(db)
        if active and previous is not None and previous[0]==target:
            return False
        # Once installed, row triggers maintain external-content FTS. Before
        # installation only the explicit initial backfill owns the FTS index.
        if not active:
            db.execute(C.MEMORY_SEARCH_SQL_FTS_CLEAR)
        db.execute(C.MEMORY_SEARCH_SQL_DELETE_TAGS)
        db.execute(C.MEMORY_SEARCH_SQL_DELETE_MEMBERS)
        db.execute(C.MEMORY_SEARCH_SQL_DELETE_WINDOWS)
        db.execute(C.MEMORY_SEARCH_SQL_DELETE_UNITS)
        db.execute(C.MEMORY_SEARCH_SQL_SET_TARGET,(target,))
        # Reuse the step-1 views. Both queries share this write transaction's
        # snapshot; no duplicate implementation of window boundaries or text.
        total=db.execute(C.MEMORY_SEARCH_SQL_SOURCE_TURN_COUNT).fetchone()[0]
        windows=db.execute(C.MEMORY_SEARCH_SQL_SOURCE_WINDOWS).fetchall()
        titles=defaultdict(set)
        for cid,revision,title,number,first,last,body in windows:
            unit=canonical_unit(db,body)
            titles[unit].add(title)
            db.execute(C.MEMORY_SEARCH_SQL_INSERT_WINDOW,(cid,revision,number,unit,first,last))
        for unit,values in titles.items():
            sync_titles(db,unit,values)
        db.execute(C.MEMORY_SEARCH_SQL_INSERT_MEMBERS)
        if db.execute(C.MEMORY_SEARCH_SQL_MEMBER_COUNT).fetchone()[0]!=total:
            raise ValueError(C.MEMORY_SEARCH_ERR_MEMBERSHIP)
        db.execute(C.MEMORY_SEARCH_SQL_SEED_TAGS)
        # Preserve ordinary searchable record types, including title-only records.
        db.execute(C.MEMORY_SEARCH_SQL_INSERT_RECORDS)
        if not active:
            db.execute(C.MEMORY_SEARCH_SQL_FTS_REBUILD)
            execute_schema(db,C.MEMORY_SEARCH_INCREMENTAL_SCHEMA)
            install_stem_index(db)
        # External-content FTS consistency, including actual indexed text.
        db.execute(C.MEMORY_SEARCH_SQL_FTS_CHECK)
        db.execute(C.MEMORY_SEARCH_SQL_STEM_CHECK)
        return True

def prepare_search_service(store):
    """Prepare a selected archive before advertising the search tool.
    Reuse the explicit maintenance operation; a current index needs only
    a read-only readiness check. Pending tags remain with existing maintenance.
    """
    target=store.limit(C.MEMORY_SEARCH_WINDOW_SIZE_KEY)
    with store.transaction() as db:
        ready=incremental_installed(db) and variants_installed(db) and stem_installed(db)
        if ready:
            previous=db.execute(C.MEMORY_SEARCH_SQL_TARGET).fetchone()
            ready=previous is not None and previous[0]==target
        if ready and not db.execute(C.MEMORY_PERSISTENT_SEARCH_DIRTY).fetchone()[0]:
            return False
    return materialize_structure(store)

def index_status(store):
    with store.transaction() as db:
        return {
            C.MEMORY_SEARCH_STATUS_TARGET:db.execute(C.MEMORY_SEARCH_SQL_STATUS_TARGET).fetchone()[0],
            C.MEMORY_SEARCH_STATUS_WINDOWS:db.execute(C.MEMORY_SEARCH_SQL_STATUS_WINDOWS).fetchone()[0],
            C.MEMORY_SEARCH_STATUS_WINDOW_UNITS:db.execute(C.MEMORY_SEARCH_SQL_STATUS_WINDOW_UNITS).fetchone()[0],
            C.MEMORY_SEARCH_STATUS_ORDINARY_UNITS:db.execute(C.MEMORY_SEARCH_SQL_STATUS_ORDINARY_UNITS).fetchone()[0],
            C.MEMORY_SEARCH_STATUS_MEMBERS:db.execute(C.MEMORY_SEARCH_SQL_MEMBER_COUNT).fetchone()[0],
            C.MEMORY_SEARCH_STATUS_PENDING_TAGS:db.execute(C.MEMORY_SEARCH_SQL_STATUS_PENDING_TAGS,(C.MEMORY_DISCOVERY_VERSION,)).fetchone()[0],
            C.MEMORY_SEARCH_STATUS_NONEMPTY_TAGS:db.execute(C.MEMORY_SEARCH_SQL_STATUS_NONEMPTY_TAGS).fetchone()[0],
        }

def materialize_search(store):
    """Existing CLI maintenance interface: initial offline materialization.
    Reopening or re-running at the same target resumes pending tags only.
    No search or startup path invokes this action.
    """
    rebuilt=materialize_structure(store)
    tagged=0
    while n:=refresh_window_tags_once(store):
        tagged+=n
    return {C.MEMORY_SEARCH_STATUS_REBUILT:rebuilt,C.MEMORY_SEARCH_STATUS_TAGGED:tagged,**index_status(store)}

def canonical_unit(db,body):
    digest=hashlib.sha256(body.encode(C.MEMORY_SEARCH_TEXT_ENCODING)).digest()
    existing=db.execute(C.MEMORY_SEARCH_SQL_FIND_CONTENT,(digest,)).fetchone() if body else None
    if existing is not None:
        if existing[1]!=body:
            raise ValueError(C.MEMORY_SEARCH_ERR_DIGEST_COLLISION)
        return existing[0]
    return db.execute(C.MEMORY_SEARCH_SQL_INSERT_UNIT,(body,digest)).lastrowid

def sync_record(db,ident):
    source=db.execute(C.MEMORY_SEARCH_SQL_SOURCE_RECORD,(ident,)).fetchone()
    old=db.execute(C.MEMORY_SEARCH_SQL_RECORD_UNIT,(ident,)).fetchone()
    if source is None:
        if old is not None:db.execute(C.MEMORY_SEARCH_SQL_REMOVE_UNIT,(old[0],))
    elif old is None:
        db.execute(C.MEMORY_SEARCH_SQL_INSERT_RECORD,tuple(source))
    elif tuple(old[1:])!=tuple(source[1:]):
        db.execute(C.MEMORY_SEARCH_SQL_UPDATE_RECORD,(*source[1:],old[0]))

def conversation_plan(db,ident,full,changed_turns):
    source=db.execute(C.MEMORY_SEARCH_SQL_CONVERSATION,(ident,)).fetchone()
    first=1
    partition=C.MEMORY_SEARCH_SQL_LOCAL_PARTITION
    args=(ident,)
    if source is not None and not full:
        tail=db.execute(C.MEMORY_SEARCH_SQL_LAST_WINDOW,(ident,)).fetchone()
        last=db.execute(C.MEMORY_SEARCH_SQL_LAST_MEMBER,(ident,)).fetchone()
        if tail is not None and last is not None and tail[2] is not None and last[0] is not None:
            if not db.execute(C.MEMORY_SEARCH_SQL_UNSAFE_APPEND,(ident,last[0],last[0],last[1])).fetchone():
                first=tail[1]
                partition=C.MEMORY_SEARCH_SQL_TAIL_PARTITION
                # Selection parameters occur before the starting window number.
                args=(ident,tail[2],tail[2],tail[3],first)
    existing={r[1]:r for r in db.execute(C.MEMORY_SEARCH_SQL_WINDOWS_FROM,(ident,first))}
    groups=defaultdict(list)
    if source is not None:
        for row in db.execute(C.MEMORY_SEARCH_SQL_TURN_BODIES.format(partition=partition),args):
            groups[row[C.MEMORY_SEARCH_FIELD_WINDOW_NO]].append(row)
        if not groups and first==1:
            groups[1]=[]
    separator=db.execute(C.MEMORY_SEARCH_SQL_SEPARATOR).fetchone()[0]
    plans=[]
    for number in sorted(existing.keys()|groups.keys()):
        old=existing.get(number)
        if number not in groups:
            plans.append((old,None))
            continue
        rows=groups[number]
        members=[(r[C.MEMORY_SEARCH_FIELD_RECORD_ID],r[C.MEMORY_SEARCH_FIELD_REVISION],r[C.MEMORY_SEARCH_FIELD_POSITION]) for r in rows]
        dates=[r[C.MEMORY_SEARCH_FIELD_DATE] for r in rows if r[C.MEMORY_SEARCH_FIELD_DATE] is not None]
        body=separator.join(r[C.MEMORY_SEARCH_FIELD_BODY] for r in rows)
        first_date=min(dates) if dates else (source[3] if not rows else None)
        last_date=max(dates) if dates else (source[4] if not rows else None)
        prior=[tuple(r) for r in db.execute(C.MEMORY_SEARCH_SQL_WINDOW_MEMBERS,(old[0],))] if old is not None else []
        changed=old is None or prior!=members or old[6]!=body or any(m[0] in changed_turns for m in members)
        metadata=old is None or tuple(old[3:6])!=(source[1],first_date,last_date)
        if old is not None and full:
            # A title may have been corrected in its original revision.
            db.execute(C.MEMORY_SEARCH_SQL_DIRTY_UNIT_ADD,(old[2],))
        if changed or metadata:
            plans.append((old,(ident,source[1],number,first_date,last_date,body,members,changed)))
    return plans

def apply_conversations(db,plans):
    # Remove obsolete memberships from all affected conversations first:
    # historical moves between conversations must not violate unique membership.
    for old,new in plans:
        if old is None:continue
        if new is None:
            db.execute(C.MEMORY_SEARCH_SQL_REMOVE_WINDOW,(old[0],))
        elif new[-1]:
            db.execute(C.MEMORY_SEARCH_SQL_REMOVE_MEMBERS,(old[0],))
    for old,new in plans:
        if new is None:continue
        cid,revision,number,first,last,body,members,changed=new
        unit=old[2] if old is not None and old[6]==body else canonical_unit(db,body)
        if old is None:
            wid=db.execute(C.MEMORY_SEARCH_SQL_INSERT_WINDOW,(cid,revision,number,unit,first,last)).lastrowid
            db.execute(C.MEMORY_SEARCH_SQL_SEED_ONE_TAG,(wid,))
        else:
            wid=old[0]
            db.execute(C.MEMORY_SEARCH_SQL_UPDATE_WINDOW,(unit,revision,first,last,wid))
            if changed:
                db.execute(C.MEMORY_SEARCH_SQL_INVALIDATE_TAG,(wid,))
        if changed:
            db.executemany(C.MEMORY_SEARCH_SQL_INSERT_WINDOW_MEMBER,
                           [(wid,i,*m) for i,m in enumerate(members,1)])

def flush_dirty(db):
    """Update only changed source owners inside the caller's write transaction.
    No index exists until explicit initial materialization.
    """
    if not incremental_installed(db):return
    dirty=db.execute(C.MEMORY_SEARCH_SQL_DIRTY).fetchall()
    if not dirty and not db.execute(C.MEMORY_SEARCH_SQL_DIRTY_UNITS_PRESENT).fetchone() and not db.execute(C.MEMORY_SEARCH_SQL_TURN_DIRTY_PRESENT).fetchone():return
    changed_turns={r[0] for r in db.execute(C.MEMORY_SEARCH_SQL_DIRTY_TURNS)}
    plans=[]
    for ident,kind,full in dirty:
        if kind==C.MEMORY_SEARCH_KIND_CONVERSATION:
            plans.extend(conversation_plan(db,ident,full,changed_turns))
        else:
            sync_record(db,ident)
    apply_conversations(db,plans)
    for (unit,) in db.execute(C.MEMORY_SEARCH_SQL_DIRTY_UNITS).fetchall():
        if not db.execute(C.MEMORY_SEARCH_SQL_UNIT_EXISTS,(unit,)).fetchone():continue
        if not db.execute(C.MEMORY_SEARCH_SQL_WINDOW_ORPHAN_CHECK,(unit,)).fetchone():
            db.execute(C.MEMORY_SEARCH_SQL_REMOVE_UNIT,(unit,))
        else:
            sync_titles(db,unit)
    db.executemany(C.MEMORY_SEARCH_SQL_DIRTY_CLEAR,[(r[0],r[1]) for r in dirty])
    db.execute(C.MEMORY_SEARCH_SQL_CLEAR_DIRTY_TURNS)
    db.execute(C.MEMORY_SEARCH_SQL_CLEAR_DIRTY_UNITS)
