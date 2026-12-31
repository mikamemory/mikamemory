"use strict";

const promptTestActions=new WeakMap();
function submitPromptTest(event,form){
 event.preventDefault();
 return promptTestActions.get(form)?.();
}
async function promptLogTest(){
 const root=await loadHtml(main,C.ASSET.PROMPTLOG_TEST),form=unitPart(root,"form");
 const status=unitPart(root,"status"),results=unitPart(root,"results"),policy=C.PROMPT_TEST;
 const info=await call(C.ROUTE.PROMPTLOG_TEST);
 if(!main.contains(root))return;
 form.elements.limit.value=info.default_limit;
 unitPart(root,"default-limit").textContent=policy.DEFAULT_PREFIX+info.default_limit;
 let serial=0;
 const display=v=>v||policy.NO_TAGS;
 promptTestActions.set(form,async()=>{
  const ticket=++serial;
  results.hidden=true;status.textContent=policy.QUERY_STATUS;
  try{
   const d=await call(C.ROUTE.PROMPTLOG_TEST,{prompt:form.elements.prompt.value,limit:Number(form.elements.limit.value)});
   if(ticket!==serial||!main.contains(root))return;
   if(!d.enabled){status.textContent=policy.DISABLED;return;}
   const trace=d.trace,leads=d.associations,bodyReason=policy.NO_BODY[trace.body_search_reason]||policy.NO_FTS;
   const set=(name,value)=>unitPart(root,name).textContent=value;
   set("tags",display(trace.prompt_tags));set("cues",display(trace.effective_cues)+(trace.raw_fallback&&trace.effective_cues?" (raw full-text fallback)":""));
   set("title-count",trace.title_candidates);
   set("tag-count",trace.body_search_run?trace.tag_candidates:bodyReason);
   set("fts-note",trace.full_text_queries.length?"Only selective full-text matches enter the ranking.":trace.body_search_run?policy.NO_FTS:bodyReason);
   unitPart(root,"fts-wrap").hidden=!trace.full_text_queries.length;
   renderTable(unitPart(root,"fts-table"),trace.full_text_queries.map(q=>[q.query,q.matches,q.admitted]));
   set("heading",policy.RESULTS_LABEL+" ("+leads.length+")");
   const counts=Object.entries(policy.METHODS).map(([key,label])=>label+": "+leads.filter(row=>row.via===key).length);
   set("summary",leads.length?counts.join(C.FORMAT.MIDDLE_DOT):policy.NO_MATCHES);
   const table=unitPart(root,"rank-table");
   unitPart(root,"rank-wrap").hidden=!leads.length;
   renderTable(table,leads.map((lead,index)=>{
    const evidence=trace.evidence[lead.record_id]||{};
    const source=[lead.title,lead.project,"#"+lead.record_id,lead.window_no!=null?"Window "+lead.window_no:null].filter(Boolean).join(C.FORMAT.MIDDLE_DOT);
    return [String(index+1)+(index>=d.default_limit?" *":""),policy.METHODS[lead.via]||lead.via,source,
      (evidence.tag_cues||[]).join(", "),(evidence.full_text_cues||[]).join(", "),
      lead.via==="title"?lead.cues.join(", "):"",lead.date];
   }));
   expandableTableRows(table,index=>present(leads[index]),{detailTemplate:unitPart(root,"rank-detail")});
   if(leads.length>d.default_limit)set("summary",unitPart(root,"summary").textContent+" · * Beyond normal PromptLog limit");
   status.textContent=leads.length+" of up to "+d.limit+" results. Nothing saved.";
   results.hidden=false;
  }catch(error){if(ticket===serial&&main.contains(root))status.textContent=error.message;}
 });
}
