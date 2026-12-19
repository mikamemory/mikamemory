"""Deterministic weekly orientation. Only current Memory text is a source."""
from __future__ import annotations
from Applications.Memory import constants as C
import json,re,time,datetime,hashlib,os
from pathlib import Path
from collections import Counter,defaultdict
from Toolbox.Database import Database
from Toolbox.Files import Files
from Applications.Memory.constants import MEMORY_CONTEXT_HISTORY_HEADING
CONTEXT_HISTORY_INTRO = Path(__file__).with_name("Memory_context_history_intro.md")
VERSION="mika-video-v2"
PROJECT="good-morning-mika"
KEY="orientation"
EXCLUDED={"archive_project","capture_original","capture_snapshot"}
SOURCE_SNAPSHOT_SQL = """SELECT record_id AS id,type,key,title,body,project,
    parent_record_id AS parent_id,position,created_utc,changed_utc,revision,
    identity_attributes,attributes FROM current_record ORDER BY record_id"""
stop=set(re.findall(r"'([^']*)'",C.MEMORY_TAG_STOP_WORDS_SQL))
punct='\r\n\t"“”‘’'+"'"+chr(96)+'[](){}<>,.:;!?=*#|\\/@…—–•→✓✅❌&%$'
trans=str.maketrans({c:' ' for c in punct})
lower=str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz")
letters=re.compile('[a-z]'); hexword=re.compile('[0-9a-f]{12,}'); bad=re.compile(r'turn[0-9]|search[0-9]|utm_|filecite')
def valid(w):return 3<=len(w)<=36 and letters.search(w) and not re.match('[0-9]',w) and w not in stop and not hexword.fullmatch(w) and not bad.search(w)
def tokenize(body):
    cnt=Counter()
    for off in range(0,len(body),4096):
        b=body[off:off+4096].translate(lower).translate(trans)
        if off and not b.startswith(' '):
            _,sep,b=b.partition(' ')
            if not sep:continue
        ws=[w for w in b.split(' ') if w]
        if off+4096<=len(body) and ws and not b.endswith(' '):ws.pop()
        prev=None
        for w in ws:
            if valid(w):
                cnt[w]+=1
                if prev and prev!=w:cnt[prev+' '+w]+=1
                prev=w
            else:prev=None
    return cnt
class Stats:
    def __init__(self):self.n=Counter();self.nt=Counter();self.nu=Counter();self.turns=0;self.chars=0
    def add(self,c,role,n):
        self.n.update(c);self.nt.update(c.keys())
        if role=="user":self.nu.update(c.keys())
        self.turns+=1;self.chars+=n
    def merge(self,s):
        self.n.update(s.n);self.nt.update(s.nt);self.nu.update(s.nu);self.turns+=s.turns;self.chars+=s.chars
    def tag(self,weighted=True,budget=190):
        def score(t):return self.nt[t]+(1.6*self.nu[t] if weighted else 0)+min(self.n[t],self.nt[t]*3)*.12
        a,b=[sorted((t for t in self.n if (' ' in t)==(w==2)),key=lambda t:(-score(t),t))[:lim] for w,lim in [(1,100),(2,85)]]
        order=[t for i in range(max(len(a),len(b))) for l in (b,a) for t in l[i:i+1]]
        tag=[];used=set();length=0
        for t in order:
            ws=set(t.split(' '));extra=len(t)+(2 if tag else 0)
            if not ws<=used and length+extra<=budget:tag.append(t);used.update(ws);length+=extra
        return '; '.join(tag)
    def summary(self):return {"tag":self.tag(),"turns":self.turns,"chars":self.chars,"top_terms":self.nt.most_common(30)}
def roles():return {"user":Stats(),"assistant":Stats()}
def summarize(pair):
    all_=Stats()
    for s in pair.values():all_.merge(s)
    return {"subject":all_.summary(),**{k:s.summary() for k,s in pair.items()},"subject_unweighted":all_.tag(False)}
def parse(s):
    if not s:return None
    try:return datetime.datetime.fromisoformat(s.replace("Z","+00:00")).date()
    except ValueError:return None
epoch=datetime.date(1970,1,1)
def bucket(s,days):
    d=parse(s)
    if d is None:return "unknown"
    if days==7:return (d-datetime.timedelta(days=d.weekday())).isoformat()
    return (epoch+datetime.timedelta(days=((d-epoch).days//30)*30)).isoformat()
def project(p,filters):
    if not p or p.lower() in ("general","promptlog","logger-inbox"):return "General"
    return filters["project_aliases"].get(p,p)

presentation_stop=set("same again part bit add back keep open run lot docs documents app net base turn record source tool calls call verified changes pasted markdown weight medium workspace appdata div fill currentcolor svg viewbox textanchor middle attachment-only captured".split())
def orientation_filters(cfg=None):
    """Owner-local presentation settings; public defaults contain no owner identifiers."""
    cfg=cfg or {}
    private=cfg.get("private_terms",[])
    stop_terms=cfg.get("extra_stop_terms",[])
    aliases=cfg.get("project_aliases",{})
    if (not isinstance(private,list) or not isinstance(stop_terms,list) or
        any(not isinstance(w,str) or not w.strip() or any(ch.isspace() for ch in w) for w in private+stop_terms)
        or not isinstance(aliases,dict) or any(not isinstance(k,str) or not isinstance(v,str) or not k.strip() or not v.strip() for k,v in aliases.items())):
        raise ValueError("Invalid GMM presentation filters.")
    return {"private_terms":sorted(set(w.lower() for w in private)),
            "extra_stop_terms":sorted(set(w.lower() for w in stop_terms)),
            "project_aliases":aliases}

def clean_terms(tag,filters):
    excluded=presentation_stop|set(filters["extra_stop_terms"])
    private=set(filters["private_terms"])
    return {t.strip() for t in tag.split(";") if t.strip() and not all(w in excluded for w in t.split()) and not any(w in private for w in t.split())}
def choose(rows,score,n):
    used=set();result=[]
    for t,x,y in sorted(rows,key=lambda r:(-score(*r),r[0])):
        w=set(t.split())
        if w&used:continue
        result.append(t);used|=w
        if len(result)>=n:break
    return ", ".join(result) or "—"
def lanes(group):
    u=Counter();a=Counter()
    for pair in group["threads"].values():
        u.update(pair["user"]);a.update(pair["assistant"])
    m=Counter(t for rec in group["memory"].values() for t in rec["terms"]);m.update(t for terms in group["unattributed"].values() for t in terms)
    threshold=2 if len(group["threads"])>=6 else 1
    common=[];user=[];agent=[]
    for t in u.keys()|a.keys():
        x,y=u[t],a[t]
        if x>=threshold and y>=threshold:common.append((t,x,y))
        elif x>=threshold:user.append((t,x,y))
        elif y>=threshold:agent.append((t,x,y))
    return (choose(common,lambda t,x,y:min(x,y)*2+max(x,y)*.15,8),
            choose(user,lambda t,x,y:x,7),choose(agent,lambda t,x,y:y,7),
            choose([(t,n,0) for t,n in m.items()],lambda t,x,y:x,9))
def group():return {"threads":defaultdict(lambda:{"user":set(),"assistant":set()}),"memory":{},"turn_count":0,"conversation_records":set(),"turn_refs":defaultdict(list),"unattributed":{}}
def add_conversation(g,family,cid,stats,refs,filters):
    g["conversation_records"].add(cid)
    for role,st in stats.items():
        g["threads"][family][role].update(clean_terms(st.tag(),filters))
        g["turn_count"]+=st.turns
    g["turn_refs"][cid].extend(refs)
def merge(g,h):
    for k,pair in h["threads"].items():
        for r,v in pair.items():g["threads"][k][r].update(v)
    g["memory"].update(h["memory"]);g["unattributed"].update(h["unattributed"]);g["turn_count"]+=h["turn_count"]
    g["conversation_records"].update(h["conversation_records"])
    for cid,refs in h["turn_refs"].items():g["turn_refs"][cid].extend(refs)
def family(m):
    ext=str(m.get("external_id") or "").split(":")[0].lower()
    return ext if re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",ext) else "record:"+str(m["id"])

def parse_utc(s):
    if not isinstance(s,str) or not s:return None
    try:
        dt=datetime.datetime.fromisoformat(s.replace("Z","+00:00"))
        return dt.astimezone(datetime.timezone.utc) if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)
    except (ValueError,TypeError):return None
def dated(*choices):
    for value,basis in choices:
        dt=parse_utc(value)
        if dt:return dt.isoformat(),basis
    return None,"unknown"
def snapshot(database,filters=None,*,stop_event=None):
    """Read one consistent snapshot, including recovered dates if present.
    Generated orientation documents are never source material.
    """
    filters=orientation_filters() if filters is None else filters
    with Database(database,readonly=True).transaction(native=True) as db:
        scope=db.execute("SELECT reference_scope FROM database_identity WHERE database_identity_id=1").fetchone()[0]
        records=[];types=Counter();excluded=Counter()
        h=hashlib.sha256((VERSION+scope+hashlib.sha256(SOURCE_SNAPSHOT_SQL.encode()).hexdigest()+json.dumps(filters,sort_keys=True,ensure_ascii=False)).encode())
        for row in db.execute(SOURCE_SNAPSHOT_SQL):
            if stop_event and stop_event.is_set():raise InterruptedError("GMM stopping")
            r=dict(row);k=r["type"]
            if k=="project" or k in EXCLUDED or (k=="document" and r["project"]==PROJECT and r["key"]==KEY):
                excluded[k]+=1;continue
            identity=json.loads(r.pop("identity_attributes") or "{}")
            attrs=json.loads(r.pop("attributes") or "{}")
            if k=="document" and str(attrs.get("generated_by","")).lower().startswith("gmm"):
                excluded[k]+=1;continue
            r["role"]=str(identity.get("Role","")).lower()
            r["external_id"]=identity.get("ExternalId")
            if k=="turn":
                source=(identity.get("date_recovery") or {}).get("source")
                basis={"chatgpt_export":"export_recovered","capture":"capture_recovered"}.get(source,"turn_created")
                r["date"],r["date_basis"]=dated((r["created_utc"],basis),(r["changed_utc"],"turn_changed"))
            else:
                r["date"],r["date_basis"]=dated(*([(identity.get("EndUTC"),"episode_end"),(identity.get("StartUTC"),"episode_start")] if k=="document" else []),(r["changed_utc"],"record_changed"),(r["created_utc"],"record_created"),(identity.get("ImportedAt"),"imported"))
            types[k]+=1
            h.update(json.dumps(r,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode("utf-8"));h.update(b"\n")
            records.append(r)
        return scope,h.hexdigest(),records,dict(types),dict(excluded),filters
def generate(snap,*,stop_event=None):
    scope,fingerprint,records,types,excluded,filters=snap
    t0=time.perf_counter()
    meta={r["id"]:r for r in records if r["type"]=="conversation"}
    global_bins=defaultdict(group);project_bins=defaultdict(group)
    processed_turns=Counter();source_chars=Counter();empty=Counter();date_basis=Counter();source_meta={}
    turn_groups=defaultdict(list);non_dialogue=Counter()
    for r in records:
        if r["type"]=="turn":turn_groups[r["parent_id"]].append(r)
    undated=0;unattributed=0
    # Keep any orphaned turns visible as separate synthetic source buckets.
    for cid in turn_groups:
        if cid not in meta:meta[cid]={"id":cid,"title":"Unassigned conversation turns","project":None,"external_id":None}
    for cid,m in sorted(meta.items(),key=lambda x:str(x[0])):
        if stop_event and stop_event.is_set():raise InterruptedError("GMM stopping")
        per_week=defaultdict(roles);refs=defaultdict(list);unassigned=defaultdict(list)
        for r in turn_groups.get(cid,[]):
            if stop_event and stop_event.is_set():raise InterruptedError("GMM stopping")
            role=r["role"];b=bucket(r["date"],7);body=r["body"] or ""
            processed_turns[role or "unknown"]+=1;source_chars["turn"]+=len(body)
            if b=="unknown":undated+=1
            if not body:empty["turn"]+=1
            refs[b].append(r["id"])
            if role in ("user","assistant"):
                per_week[b][role].add(tokenize(body),role,len(body))
            else:
                unattributed+=1;per_week[b];unassigned[b].append(r)
        f=family(m);p=project(m["project"],filters)
        if cid is not None:source_meta[str(cid)]={"type":"conversation","title":m["title"],"project":p,"thread":f,"revision":m.get("revision")}
        for b,stats in per_week.items():
            for g in (global_bins[b],project_bins[(p,b)]):
                add_conversation(g,f,cid,stats,refs[b],filters)
                for r in unassigned[b]:
                    s=Stats();s.add(tokenize(r["body"] or ""),"",len(r["body"] or ""))
                    g["unattributed"][r["id"]]=clean_terms(s.tag(),filters);g["turn_count"]+=1
        if not per_week:
            for g in (global_bins["unknown"],project_bins[(p,"unknown")]):add_conversation(g,f,cid,roles(),[],filters)
            empty["conversation"]+=1
    for r in records:
        if stop_event and stop_event.is_set():raise InterruptedError("GMM stopping")
        k=r["type"]
        if k in ("turn","conversation"):continue
        body=r["body"] or "";title=r["title"] or "";p=project(r["project"],filters)
        non_dialogue[k]+=1;source_chars[k]+=len(body)
        if not body:empty[k]+=1
        dt=r["date"];basis=r["date_basis"];date_basis[basis]+=1;b=bucket(dt,7)
        s=Stats()
        for i in range(0,len(body),4096):s.add(tokenize(body[i:i+4096]),"",len(body[i:i+4096]))
        if title:s.add(tokenize(title),"",len(title))
        item={"type":k,"terms":clean_terms(s.tag(),filters),"title":title,"date":dt,"date_basis":basis,"project":p,"has_body":bool(body),"revision":r["revision"]}
        source_meta[str(r["id"])]=dict(item,terms=sorted(item["terms"]))
        for g in (global_bins[b],project_bins[(p,b)]):g["memory"][r["id"]]=item
    assert sum(processed_turns.values())==types.get("turn",0)
    assert sum(non_dialogue.values())==sum(n for k,n in types.items() if k not in ("turn","conversation"))
    assert sum(g["turn_count"] for g in global_bins.values())==types.get("turn",0)
    assert sum(len(g["memory"]) for g in global_bins.values())==sum(non_dialogue.values())
    def ordered_keys(keys):return sorted(keys,key=lambda x:(x=="unknown",x))
    def line(label,g):
        c,u,a,m=lanes(g);n=len(g["threads"]);nr=len(g["memory"])
        return f"### {label} | {n} active threads · {nr} memory records\n\nC: {c}  \n   Records: {m}  \nU: {u}  \nA: {a}"
    all_history=group()
    for g in global_bins.values():merge(all_history,g)
    by_project=defaultdict(group)
    for (p,b),g in project_bins.items():merge(by_project[p],g)
    summary={"record_types":types,"conversation_records":types.get("conversation",0),"distinct_threads":len(all_history["threads"]),"turns":dict(processed_turns),"non_dialogue":dict(non_dialogue),"source_chars":dict(source_chars),"empty_bodies":dict(empty),"undated_turns":undated,"unattributed_turns":unattributed,"record_date_bases":dict(date_basis),"dated_weeks":sum(b!="unknown" for b in global_bins),"projects":len(by_project),"excluded_metadata":excluded}
    count=sum(non_dialogue.values())
    now=datetime.datetime.now(datetime.timezone.utc).isoformat()
    intro=[MEMORY_CONTEXT_HISTORY_HEADING,f"Snapshot: {now[:10]} UTC | {types.get('conversation',0)} stored conversations / {len(all_history['threads'])} thread groups | {sum(processed_turns.values()):,} stored turns | {count} other current records.",
    *CONTEXT_HISTORY_INTRO.read_text(encoding="utf-8").removesuffix("\n").split("\n\n"),""]
    lines=intro+["## History"]
    for b in ordered_keys(global_bins):lines.extend([line(b,global_bins[b]),""])
    lines.append("## Projects — accumulated orientation")
    for p,g in sorted(by_project.items(),key=lambda x:x[0].lower()):lines.extend([f"## Project: {p}",line("All recorded weeks",g),""])
    detail=intro+["## Project timelines"]
    for p,g in sorted(by_project.items(),key=lambda x:x[0].lower()):
        detail.append("## Project: "+p)
        for b in ordered_keys(b for pp,b in project_bins if pp==p):detail.extend([line(b,project_bins[(p,b)]),""])
    def source_ids(g):
        return {"conversation_record_ids":sorted(i for i in g["conversation_records"] if i is not None),"turn_ids_by_record":dict(g["turn_refs"]),"memory_record_ids":sorted(g["memory"]),"distinct_threads":len(g["threads"]),"stored_turn_count":g["turn_count"],"lanes":lanes(g)}
    manifest={"summary":summary,"records":source_meta,"weeks":{b:source_ids(g) for b,g in global_bins.items()},"project_weeks":{p:{b:source_ids(g) for (pp,b),g in project_bins.items() if pp==p} for p in by_project}}
    # Map every turn to its exact revision, role, date and date basis for retrieval.
    manifest["turns"]={str(r["id"]):{k:r[k] for k in ("parent_id","revision","role","date","date_basis")} for r in records if r["type"]=="turn"}
    return {"version":VERSION,"scope":scope,"fingerprint":fingerprint,"created_utc":now,"body":"\n".join(lines),"projects":"\n".join(detail),"manifest":manifest,"elapsed_seconds":round(time.perf_counter()-t0,2)}
def cache_dir(database,base):
    # Different selected DB paths must never display each other's cache.
    path=Path(database).resolve()
    return Path(base)/"video"/hashlib.sha256(os.path.normcase(str(path)).encode()).hexdigest()[:24]
def atomic_write(path,text):
    Files(follow_links=False).write_text(path,text,replace=True,parents=True)
def load_cached(database,base):
    path=cache_dir(database,base)/"snapshot.json"
    if not path.exists():return None
    return Files(readonly=True,follow_links=False).read_json(path)
def save_cached(database,result,base):
    d=cache_dir(database,base)
    atomic_write(d/"mika-video.md",result["body"])
    atomic_write(d/"mika-video-projects-weekly.md",result["projects"])
    atomic_write(d/"mika-video-sources.json",json.dumps(result["manifest"],ensure_ascii=False,indent=2))
    atomic_write(d/"snapshot.json",json.dumps(result,ensure_ascii=False,separators=(",",":")))
def refresh(database,base,filters=None,*,stop_event=None):
    snap=snapshot(database,filters,stop_event=stop_event);old=load_cached(database,base)
    if old and old.get("fingerprint")==snap[1] and old.get("scope")==snap[0] and old.get("version")==VERSION:
        return old,False
    result=generate(snap,stop_event=stop_event)
    if stop_event and stop_event.is_set():raise InterruptedError("GMM stopping")
    save_cached(database,result,base);return result,True
