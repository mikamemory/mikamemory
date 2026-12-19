"""Owner-local diagnostic views over the same Memory Store and engines.

No live MCP console, authentication or second search implementation. The
advanced arguments are internal diagnostics, not the public MCP contract.
"""
import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from Applications.Memory.Memory import MemoryAPI
from Applications.Memory.MemoryWindowSearch import WindowSearch
from Applications.Memory import constants as C

CONTEXT_TAGS_PATH="/memory/context-tags"
API_PATHS=frozenset((C.MEMORY_SEARCH_UI_API_PATH, CONTEXT_TAGS_PATH))

def integer(value,minimum=0):
    if type(value) is not int or value<minimum:raise ValueError("Invalid integer argument.")
    return value


def arguments(fields,allowed):
    if set(fields)-allowed:raise ValueError("Unknown diagnostic parameter.")
    args=json.loads(fields.get("arguments","{}"))
    if not isinstance(args,dict):raise ValueError("Expected JSON object arguments.")
    return args

def keys(args,allowed):
    if set(args)-set(allowed.split()):raise ValueError("Unknown diagnostic argument.")


def search_api(store,q):
    args=arguments(q,C.MEMORY_SEARCH_UI_QUERY_FIELDS)
    action=q.get(C.MEMORY_SEARCH_UI_ACTION_KEY,C.MEMORY_SEARCH_UI_SEARCH)
    api=MemoryAPI(store)
    if action==C.MEMORY_SEARCH_UI_INFO:
        keys(args,C.MEMORY_SEARCH_EMPTY_TEXT)
        return dict(projects=api.project_search()[C.MEMORY_SEARCH_UI_PROJECTS_KEY],
                    default_limit=store.limit(C.MEMORY_PERSISTENT_SEARCH_RESULT_SIZE_KEY))
    engine=WindowSearch(api)
    if action==C.MEMORY_SEARCH_UI_SEARCH:
        keys(args,C.MEMORY_SEARCH_UI_SEARCH_FIELDS)
        return engine.search(**args)
    if action==C.MEMORY_SEARCH_UI_WINDOW:
        keys(args,C.MEMORY_SEARCH_UI_WINDOW_FIELDS)
        return engine.read_window(**args)
    raise ValueError(C.MEMORY_SEARCH_UI_UNKNOWN_ACTION)

CONTEXT_TAG_READY = "ready"
CONTEXT_DATE_FIELDS = {"source": "source_utc", "created": "created_utc"}
CONTEXT_PERIODS = ("week", "month")
CONTEXT_ORDER = ("frequency", "first")
CONTEXT_MEASURES = ("count", "share")
CONTEXT_ERR_MINIMUM = "Timeline minimum is required and must be a positive whole number (minimum)."


def context_words(tag):
    return set((tag or "").casefold().replace(";", " ").split())


def context_bucket(value, period):
    try:
        day = date.fromisoformat((value or "")[:10])
    except ValueError:
        return None
    if period == "month":
        return day.isoformat()[:7]
    return (day - timedelta(days=day.weekday())).isoformat()


def context_timeline(store, q):
    keys(q, "action offset date_basis period minimum order measure")
    offset = integer(int(q.get("offset", "0")))
    try:
        raw_minimum = q["minimum"]
        if type(raw_minimum) not in (int, str):
            raise ValueError
        minimum = integer(int(raw_minimum), minimum=1)
    except (KeyError, ValueError):
        raise ValueError(CONTEXT_ERR_MINIMUM) from None
    field = CONTEXT_DATE_FIELDS.get(q.get("date_basis", "source"))
    period, order, measure = q.get("period", "month"), q.get("order", "frequency"), q.get("measure", "count")
    if not field or period not in CONTEXT_PERIODS or order not in CONTEXT_ORDER or measure not in CONTEXT_MEASURES:
        raise ValueError("Invalid timeline option.")

    totals, index = Counter(), defaultdict(Counter)
    with store.transaction() as db:
        # Only the selected, allow-listed date column and tag text are needed.
        for value, tag in db.execute(f"SELECT {field}, context_tag FROM context_tags_view WHERE status = ?", (CONTEXT_TAG_READY,)):
            bucket = context_bucket(value, period)
            totals[bucket] += 1
            for word in context_words(tag):
                index[word][bucket] += 1

    bins = sorted(totals, key=lambda bucket: (bucket is None, bucket or ""))
    words = [(word, sum(counts.values()), counts) for word, counts in index.items() if sum(counts.values()) >= minimum]
    def order_key(row):
        word, total, counts = row
        first = min((bucket for bucket in counts if bucket is not None), default="")
        return ((not first, first) if order == "first" else (), -total, word)
    words.sort(key=order_key)
    size = store.limit("list_page")
    peak = max((n / totals[b] if measure == "share" else n
                for _, _, counts in words for b, n in counts.items()), default=1)
    return {
        "periods": [{"label": b, "total": totals[b]} for b in bins],
        "items": [{"word": word, "total": total, "counts": [counts[b] for b in bins]}
                  for word, total, counts in words[offset:offset+size]],
        "total": len(words), "records": sum(totals.values()), "offset": offset, "peak": peak,
        "next_offset": offset + size if offset + size < len(words) else None,
    }


def context_records(store, q):
    keys(q, "offset word")
    offset, size = integer(int(q.get("offset", "0"))), store.limit("list_page")
    word = q.get("word", "").strip().casefold()
    query = "SELECT * FROM context_tags_view ORDER BY source_utc DESC,record_id DESC"
    with store.transaction() as db:
        if word:
            items, total = [], 0
            rows = db.execute("SELECT * FROM context_tags_view WHERE status = ? ORDER BY source_utc DESC,record_id DESC", (CONTEXT_TAG_READY,))
            for row in rows:
                if word not in context_words(row["context_tag"]):
                    continue
                if offset <= total < offset + size:
                    items.append(dict(row))
                total += 1
        else:
            items = [dict(r) for r in db.execute(query + " LIMIT ? OFFSET ?", (size, offset))]
            total = db.execute("SELECT count(*) FROM context_tags_view").fetchone()[0]
    return {"items": items, "next_offset": offset + size if offset + size < total else None, "total": total}


def api(store,path,q):
    if path==C.MEMORY_SEARCH_UI_API_PATH:return search_api(store,q)
    if path==CONTEXT_TAGS_PATH:
        if q.get("action")=="timeline":return context_timeline(store,q)
        return context_records(store,q)
    raise ValueError("Unknown diagnostic action.")
