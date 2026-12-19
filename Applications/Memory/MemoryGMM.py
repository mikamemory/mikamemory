"""Publish the generated orientation through the existing Memory Store."""
from Applications.Memory.Memory import Changes
from Applications.Memory.constants import GMM_REFRESH_LOCK_FILE,MEMORY_CONTEXT_HISTORY_RECORD_TITLE
import json
from pathlib import Path
from Applications.Memory.GMMVideo import PROJECT,KEY,VERSION

def publish_video(store,result):
    store.check_scope(result["scope"])
    attrs={"generated_by":"GMM","algorithm_version":VERSION,"source_scope":result["scope"],
           "fingerprint":result["fingerprint"],"generated_utc":result["created_utc"],"coverage":result["manifest"]["summary"]}
    body=result["body"]
    with store.transaction() as db:
        rows=db.execute("SELECT record_id,revision,body,attributes FROM current_record WHERE type='document' AND key=? AND project=?",(KEY,PROJECT)).fetchall()
        if len(rows)>1:raise ValueError("Multiple orientation records; resolve ambiguity before publication.")
        row=rows[0] if rows else None
    if row:
        old=json.loads(row["attributes"] or "{}")
        if old.get("generated_by")!="GMM":raise ValueError("Refusing to overwrite manually maintained orientation")
        if row["body"]==body and old==attrs:return {"status":"unchanged","record_id":row["record_id"]}
        updated=store.update(row["record_id"],row["revision"],Changes(title=MEMORY_CONTEXT_HISTORY_RECORD_TITLE,body=body,attributes=attrs),"GMM generated weekly video","gmm-local-worker",store.scope)
        return {"status":"updated","record_id":row["record_id"],"revision":updated.get("revision")}
    new=store.insert("document",KEY,PROJECT,MEMORY_CONTEXT_HISTORY_RECORD_TITLE,body,attrs,None,None,[],[],"GMM generated weekly video","gmm-local-worker")
    return {"status":"created","record_id":new["record_id"],"revision":new.get("revision")}

# Original Memory-owned daily worker. Shared OO Files/Database/Memory perform
# persistence; no dependency on original application or a local language model.
import time,logging,sqlite3
from Toolbox.Files import Files
from Toolbox.Files.FilesMutate import resource_mutex
from Applications.Memory.GMMVideo import refresh,cache_dir,orientation_filters

LOG=logging.getLogger(__name__)

def settings(config):
    values={k:config.get("gmm_"+k) for k in (
        "enabled","publish_memory","orientation_interval_seconds","poll_seconds",
        "private_terms","extra_stop_terms","project_aliases")}
    if type(values["enabled"]) is not bool or type(values["publish_memory"]) is not bool:
        raise ValueError("Invalid GMM switches.")
    for key,minimum in (("orientation_interval_seconds",60),("poll_seconds",10)):
        if type(values[key]) is not int or values[key]<minimum:raise ValueError("Invalid GMM interval: "+key)
    values["filters"]=orientation_filters(values)
    return values

def refresh_and_publish(core,base,*,config=None,publish=None,stop=None,lock_directory=None):
    c=settings(config or core.settings)
    if publish is None:publish=c["publish_memory"]
    directory=cache_dir(core.path,base)
    Files(follow_links=False).mkdir(directory,parents=True,exist_ok=True)
    from Composition.global_constants import runtime_lock_directory
    locks=Path(lock_directory) if lock_directory is not None else runtime_lock_directory(Path(base).parent)
    with resource_mutex(directory,lock_path=locks/(directory.name+'-'+GMM_REFRESH_LOCK_FILE),timeout=15):
        result,changed=refresh(core.path,base,c["filters"],stop_event=stop)
        if publish and not (stop and stop.is_set()):publication=publish_video(core,result)
        else:publication={"status":"disabled" if not publish else "stopping"}
    return {"changed":changed,"created_utc":result["created_utc"],
        "summary":result["manifest"]["summary"],"elapsed_seconds":result["elapsed_seconds"],
        "publication":publication}

def maintain(core,base,stop,report,*,configuration=None,lock_directory=None):
    last=None
    while not stop.is_set():
        try:
            config=configuration() if configuration else core.settings
            c=settings(config)
            if c["enabled"]:
                now=time.monotonic()
                if last is None or now-last>=c["orientation_interval_seconds"]:
                    report["status"]="generating"
                    result=refresh_and_publish(core,base,config=config,stop=stop,lock_directory=lock_directory)
                    report.update(status="idle",**result)
                    report.pop("error",None)
                    last=now
                    LOG.info("GMM: %s (%s)","refreshed" if result["changed"] else "unchanged",result["publication"]["status"])
            else:
                last=None
                report["status"]="disabled"
            stop.wait(c["poll_seconds"])
        except (OSError,ValueError,KeyError,sqlite3.Error,RuntimeError) as error:
            if stop.is_set():break
            report.update(status="error",error=str(error))
            LOG.exception("GMM maintenance failed")
            stop.wait(60)
    report["status"]="stopped"
