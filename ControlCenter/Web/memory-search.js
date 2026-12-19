"use strict";

// Bind Memory search controls and render search results.
const memorySearchActions=new WeakMap();
function submitMemorySearch(event,form){
 event.preventDefault();
 return memorySearchActions.get(form)?.();
}
function toggleMemorySearchAid(button) {
 const panel=document.getElementById(button.getAttribute("aria-controls"));
 panel.hidden=!panel.hidden;
 button.setAttribute("aria-expanded",String(!panel.hidden));
}
async function memorySearch(){
 const root=await loadHtml(main,C.ASSET.MEMORY_SEARCH),form=root.querySelector("#memory-search-form"),output=root.querySelector("#memory-search-output"),status=root.querySelector("#memory-search-status");
 const info=await call(C.ROUTE.MEMORY_WINDOW_SEARCH,{action:C.TOKEN.INFO});
 if(!main.contains(root))return;
 populateSelect(form.elements.namedItem("project_id"),[[C.FORMAT.EMPTY,"All projects"],...info.projects.map(p=>[p.project_id,p.name])],C.FORMAT.EMPTY);
 form.elements.namedItem("limit").placeholder=String(info.default_limit);
 let serial=0,history=[],current=null;
 const tools=root.querySelector("#memory-search-tools");
 function searchAid(id,data,rows,summary,withEvidence=false){
  const panel=root.querySelector("#"+id),toggle=tools.querySelector('[aria-controls="'+id+'"]');
  panel.hidden=true;toggle.setAttribute("aria-expanded","false");toggle.hidden=!data;
  const note=unitPart(panel,"summary");
  note.textContent=summary;note.hidden=!summary;
  const table=panel.querySelector("table");
  table.tBodies[0].replaceChildren();
  renderTable(table,rows.map(r=>[r.keyword,r.frequency,...(withEvidence?[r.record_revision_id?button("#"+r.record_revision_id,()=>openMemoryRecord(r.record_revision_id)):C.FORMAT.EMPTY]:[])]));
 }
 async function windowed(args,host){
  const d=await call(C.ROUTE.MEMORY_WINDOW_SEARCH,{action:C.TOKEN.WINDOW,arguments:args});
  if(!main.contains(root)||!root.contains(host))return;
  for(const turn of d.turns||[]){
   const block=renderMessage(turn);
   const actions=unitCopy(root,"window-turn-actions");
   unitPart(actions,"shortened-turn").hidden=turn.body_complete!==false;
   unitPart(actions,"original-revision").dataset.revisionId=turn.record_revision_id;
   block.append(actions);
   host.append(block);
  }
  if(d.next_page){const more=button(C.TEXT.NEXT_PAGE,async()=>{more.remove();await windowed(d.next_page,host);});host.append(more);}
 }
 async function search(args,newSearch=false){
  if(newSearch)history=[];
  current=args;const ticket=++serial;
  renderDocument(status,C.TEXT.LOADING);
  try{
   const d=await call(C.ROUTE.MEMORY_WINDOW_SEARCH,{action:C.TOKEN.SEARCH,arguments:args});
   if(!main.contains(root)||ticket!==serial)return;
   output.replaceChildren();
   const ctx=d.content_overview,ndx=d.nearby_keywords;
   searchAid("memory-search-overview",ctx,ctx?.tags||[],ctx?[ctx.tagged_results+" ready",ctx.pending+" pending",ctx.ready_empty+" empty",ctx.unsupported+" unsupported"].join(C.FORMAT.MIDDLE_DOT):"");
   searchAid("memory-search-keywords",ndx,ndx?.keywords||[],ndx?.reason||"",true);
   tools.hidden=!ctx&&!ndx;
   const pagebar=node(C.TAG.DIV,null,"navigation-bar");
   if(history.length)pagebar.append(button(C.TEXT.PREVIOUS_PAGE,()=>search(history.pop())));
   if(d.next_page)pagebar.append(button(C.TEXT.NEXT_PAGE,()=>{history.push(current);return search(d.next_page);}));
   output.append(pagebar,node(C.TAG.H3,"Search results"));
   if(!d.matches.length)output.append(node(C.TAG.P,C.TEXT.NO_ENTRIES,C.CLASS.MUTED));
   for(const m of d.matches){
    const card=node(C.TAG.SECTION,null,C.CLASS.JSON_RESULT);
    card.append(button(recordTitle(m)||String(m.record_id),()=>openMemoryRecord(m.record_revision_id||m.record_id)));
    const meta=[m.project,m.type,m.date,m.match_kind,(m.matched_forms||[]).join(", ")].filter(Boolean).join(C.FORMAT.MIDDLE_DOT);
    if(meta)card.append(node(C.TAG.SMALL,meta));
    if(m.excerpt)card.append(node(C.TAG.P,m.excerpt));
    if(m.read_window){const host=node(C.TAG.DIV);host.hidden=true;card.append(button("Read window",async()=>{host.hidden=!host.hidden;if(!host.hidden&&!host.hasChildNodes())await windowed(m.read_window,host);}),host);}
    card.append(rowDetails(m));output.append(card);
   }
   if(d.word_bending)output.append(disclosure("Word forms",[present(d.word_bending)]));
   output.append(raw(d));
   renderDocument(status,d.matches.length+" results · Page "+(history.length+1));
  }catch(e){if(ticket===serial&&main.contains(root))renderDocument(status,e.message);}
 }
 memorySearchActions.set(form,()=>{
  const args={};
  for(const [key,value] of new FormData(form)){
   const v=value.trim();
   if(v)args[key]=["project_id","limit"].includes(key)?Number(v):v;
  }
  return search(args,true);
 });
}
