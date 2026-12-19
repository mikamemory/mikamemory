"use strict";

// Bind Usage Log filters, pages, expandable rows and options.
let usageContext=null;
function usageElement(id){return document.getElementById(id);}
function usageLive(ctx){return usageContext===ctx&&main.contains(ctx.root);}
async function usage(){
 const root=await loadHtml(main,C.ASSET.USAGE);
 const ctx={root,page:0,anchor:null,params:{},request:0,closeDetails:null};
 usageContext=ctx;
 await loadUsagePage(ctx,0,null);
}
function applyUsageFilters(){
 return perform(()=>{
  const ctx=usageContext;
  if(!ctx||!usageLive(ctx))return;
  ctx.params=Object.fromEntries(formFields(usageElement(C.USAGE.FILTERS)).map(field=>[field.name,field.value]));
  return loadUsagePage(ctx,0,null);
 });
}
function moveUsagePage(direction){
 return perform(()=>loadUsagePage(usageContext,usageContext.page+direction,usageContext.anchor));
}
function closeUsageOptions(){
 const ctx=usageContext;
 if(!ctx||!usageLive(ctx))return;
 ++ctx.request;
 usageElement(C.USAGE.OPTIONS_PANEL).hidden=true;
 usageElement(C.USAGE.OPTIONS_CONTENT).replaceChildren();
 usageElement(C.USAGE.RESULTS).hidden=false;
}
async function loadUsagePage(ctx,page,anchor){
 if(!ctx||!usageLive(ctx))return;
 ctx.closeDetails?.();
 const request=++ctx.request;
 const d=await call(C.ROUTE.USAGE_PAGE,{...ctx.params,page,anchor});
 if(!usageLive(ctx)||request!==ctx.request)return;
 ctx.page=page;ctx.anchor=d.anchor;
 const fields=usageElement(C.USAGE.FILTERS).elements;
 for(const [key,values] of [[C.FIELD.MODULE,d.modules],[C.FIELD.TOOL,d.tools],[C.FIELD.STATUS,d.statuses]]){
  const options=[[C.FORMAT.EMPTY,C.TEXT.ALL_FILTER_VALUES],...(values||[]).map(value=>[value,key===C.FIELD.TOOL?value:displayKey(value)])];
  populateSelect(fields.namedItem(key),options,ctx.params[key]??C.FORMAT.EMPTY);
 }
 const notice=usageElement(C.USAGE.NOTICE);
 renderDocument(notice,d.notice);notice.hidden=!d.notice;
 const table=usageElement(C.USAGE.TABLE),rows=d.rows||[];
 ctx.closeDetails?.();
 renderTable(table,rows.map(row=>[
  row.started_utc,row.module,row.tool,row.status,row.duration_ms==null?null:row.duration_ms.toFixed(1),row.host
 ]));
 ctx.closeDetails=expandableTableRows(table,async index=>present(await call(C.ROUTE.USAGE_DETAIL,{record_id:rows[index].id})));
 usageElement(C.USAGE.PREVIOUS).hidden=page===0;
 usageElement(C.USAGE.NEXT).hidden=!d.more;
 usageElement(C.USAGE.RAW).replaceChildren(raw(d));
 closeUsageOptions();
}
function showUsageOptions(){
 return perform(async()=>{
  const ctx=usageContext;
  if(!ctx||!usageLive(ctx))return;
  const request=++ctx.request;
  ctx.closeDetails?.();
  const data=await call(C.ROUTE.USAGE_OPTIONS);
  if(!usageLive(ctx)||request!==ctx.request)return;
  usageElement(C.USAGE.OPTIONS_CONTENT).replaceChildren(present(data));
  usageElement(C.USAGE.RESULTS).hidden=true;
  usageElement(C.USAGE.OPTIONS_PANEL).hidden=false;
 });
}
