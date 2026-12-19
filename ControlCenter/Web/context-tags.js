"use strict";

let contextTagsPage;

function renderContextTagRows(ctx) {
  const root=ctx.root,items=ctx.data.items;
  const end=Math.min(items.length,ctx.offset+C.NUMBER.RENDER_PAGE_SIZE);
  const rows=items.slice(ctx.offset,end);
  const cols=columnsFor(rows);
  unitPart(root,"empty").hidden=Boolean(items.length);
  unitPart(root,"table-wrap").hidden=!rows.length;
  unitPart(root,"page-controls").hidden=items.length<=C.NUMBER.RENDER_PAGE_SIZE;
  unitPart(root,"previous-display").hidden=ctx.offset===0;
  unitPart(root,"next-display").hidden=end>=items.length;
  unitPart(root,"page-info").textContent=(ctx.offset+1)+C.FORMAT.RANGE_DASH+end+C.FORMAT.OF+items.length;
  const heading=unitPart(root,"head");
  heading.replaceChildren(...cols.map(key=>{
    const col=unitCopy(root,"column");
    col.textContent=displayKey(key);
    return col;
  }));
  const body=unitPart(root,"rows");
  body.replaceChildren(...rows.map(data=>{
    const row=unitCopy(root,"row");
    for(const key of cols){
      const cell=unitCopy(root,"cell");
      cell.firstElementChild.textContent=scalarValue(data[key]);
      row.append(cell);
    }
    return row;
  }));
  expandableTableRows(body.closest(C.TAG.TABLE),index=>present(rows[index]),{
    detailTemplate:unitPart(root,"detail"),
    inline:true
  });
}

async function loadContextTags(ctx,params={}) {
  const request=++ctx.request;
  const data=await call(C.ROUTE.MEMORY_CONTEXT_TAGS,{...params,word:ctx.word||undefined});
  if(!main.contains(ctx.root)||request!==ctx.request)return;
  ctx.data=data;ctx.offset=0;
  const root=ctx.root;
  unitPart(root,"item-count").textContent=displayKey(C.FIELD.ITEMS)+C.FORMAT.OPEN_COUNT+data.items.length+C.FORMAT.CLOSE_COUNT;
  const wordFilter=unitPart(root,"word-filter");
  wordFilter.hidden=!ctx.word;
  wordFilter.querySelector("strong").textContent=ctx.word;
  const {items,...metadata}=data;
  unitPart(root,"metadata").open=false;
  unitPart(root,"metadata-body").replaceChildren(renderRecord(metadata));
  unitPart(root,"next").hidden=data.next_offset==null;
  setUnitRaw(unitPart(root,"raw"),data);
  renderContextTagRows(ctx);
}

function refreshContextTags() {
  const ctx=contextTagsPage;
  if(ctx&&main.contains(ctx.root))return perform(()=>loadContextTags(ctx));
}

function nextContextTags() {
  const ctx=contextTagsPage;
  if(ctx?.data.next_offset!=null&&main.contains(ctx.root))return perform(()=>loadContextTags(ctx,{offset:ctx.data.next_offset}));
}

function pageContextTags(button) {
  const ctx=contextTagsPage;
  if(!ctx||!ctx.root.contains(button))return;
  ctx.offset=Math.max(0,ctx.offset+Number(button.dataset.page)*C.NUMBER.RENDER_PAGE_SIZE);
  renderContextTagRows(ctx);
}

async function contextTags() {
  const root=await loadHtml(main,C.ASSET.MEMORY_CONTEXT_TAGS);
  const ctx={root,request:0,offset:0,word:"",view:"records",timeline:{request:0,offset:0,history:[]}};
  contextTagsPage=ctx;
  await loadContextTags(ctx);
}

function currentContextTags() {
  const ctx=contextTagsPage;
  return ctx&&main.contains(ctx.root)?ctx:null;
}

function showContextTagsView(view) {
  const ctx=currentContextTags();
  if(!ctx)return;
  ctx.view=view;
  const timeline=view==="timeline",root=ctx.root;
  unitPart(root,"context-results").hidden=timeline;
  unitPart(root,"context-timeline").hidden=!timeline;
  unitPart(root,"records-nav").setAttribute("aria-pressed",String(!timeline));
  unitPart(root,"timeline-nav").setAttribute("aria-pressed",String(timeline));
  if(timeline&&!ctx.timeline.args)return changeContextTimeline();
}

function showContextTagWord(button) {
  const ctx=currentContextTags();
  if(!ctx||!ctx.root.contains(button))return;
  ctx.word=button.textContent;
  showContextTagsView("records");
  return refreshContextTags();
}

function clearContextTagWord() {
  const ctx=currentContextTags();
  if(!ctx)return;
  ctx.word="";
  return refreshContextTags();
}

function changeContextTimeline(event) {
  event?.preventDefault();
  const ctx=currentContextTags();
  if(!ctx)return;
  const form=unitPart(ctx.root,"context-timeline").querySelector("form");
  if(!form.reportValidity())return;
  const args=Object.fromEntries(new FormData(form));
  return perform(()=>loadContextTimeline(ctx,args,0,[]));
}

function pageContextTimeline(direction) {
  const ctx=currentContextTags();
  if(!ctx)return;
  const {args,offset,next,history}=ctx.timeline;
  const to=direction<0?history.at(-1):next;
  if(to==null)return;
  const pages=direction<0?history.slice(0,-1):[...history,offset];
  return perform(()=>loadContextTimeline(ctx,args,to,pages));
}

async function loadContextTimeline(ctx,args,offset,history) {
  const ticket=++ctx.timeline.request,root=ctx.root;
  const data=await call(C.ROUTE.MEMORY_CONTEXT_TAGS,{action:"timeline",...args,offset});
  if(!main.contains(root)||ticket!==ctx.timeline.request)return;
  Object.assign(ctx.timeline,{args,offset,next:data.next_offset,history});
  const header=unitPart(root,"timeline-head");
  while(header.cells.length>2)header.deleteCell(-1);
  header.append(...data.periods.map(p=>{
    const col=unitCopy(root,"timeline-period");
    col.firstElementChild.textContent=p.label??"Unknown";
    col.lastElementChild.textContent=p.total.toLocaleString()+" records";
    return col;
  }));
  const share=args.measure==="share";
  unitPart(root,"timeline-rows").replaceChildren(...data.items.map(item=>{
    const row=unitCopy(root,"timeline-row");
    row.querySelector("button").textContent=item.word;
    row.cells[1].textContent=item.total.toLocaleString();
    item.counts.forEach((count,i)=>{
      const p=data.periods[i],cell=unitCopy(root,"timeline-cell"),fraction=count/p.total;
      const pct=(100*fraction).toFixed(1)+"%";
      cell.textContent=count?(share?pct:count.toLocaleString()):"·";
      cell.title=count+" / "+p.total+" records ("+pct+")";
      if(count)cell.dataset.intensity=String(Math.ceil((share?fraction:count)/data.peak*5));
      row.append(cell);
    });
    return row;
  }));
  const range=data.items.length?(offset+1)+"–"+(offset+data.items.length)+" of "+data.total+" words":"No words match";
  unitPart(root,"timeline-status").textContent=range+" · "+data.periods.length+" periods · "+data.records.toLocaleString()+" tagged records";
  unitPart(root,"timeline-table").hidden=!data.items.length;
  unitPart(root,"timeline-pages").hidden=!history.length&&data.next_offset==null;
  unitPart(root,"timeline-prev").disabled=!history.length;
  unitPart(root,"timeline-next").disabled=data.next_offset==null;
}
