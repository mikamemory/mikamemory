"use strict";

let tdxArchive;

function tdxMeta(task) {
  return C.FORMAT.TASK_PREFIX+task.task_id+C.FORMAT.REVISION_PREFIX+task.revision+C.FORMAT.MIDDLE_DOT+(task.accepted?C.TEXT.COMPLETED:C.TEXT.UNFINISHED);
}

function tdxField(root,key,value) {
  const visible=value!==undefined&&value!==null&&value!==C.FORMAT.EMPTY;
  unitPart(root,key+"-label").hidden=!visible;
  const target=unitPart(root,key);
  target.hidden=!visible;
  target.textContent=visible?String(value):C.FORMAT.EMPTY;
}

async function renderTaskDetail(host,data,intro=null) {
  const detail=await loadHtml(host,C.ASSET.TDX_TASK_DETAIL);
  const head=unitPart(detail,"intro");
  unitPart(head,"task-meta").textContent=tdxMeta(data);
  unitPart(head,"objective").textContent=data.objective;
  if(intro)intro.replaceChildren(head);
  tdxField(detail,"acceptance",data.acceptance);
  tdxField(detail,"scope",data.scope);
  const counts=data.counts;
  const progress=detail.querySelector(C.TAG.PROGRESS);
  progress.max=Math.max(1,counts.total-counts.retired);
  progress.value=counts.completed;
  unitPart(detail,"progress-text").textContent=counts.completed+C.FORMAT.COMPLETED_COUNT+counts.pending+C.FORMAT.PENDING_COUNT+counts.retired+C.FORMAT.RETIRED_COUNT;
  const items=data.items||[],questions=data.questions||[];
  function questionView(q){
    const view=unitCopy(detail,"question");
    view.open=q.status!==C.STATUS.RESOLVED;
    view.querySelector(C.TAG.SUMMARY).textContent=q.question+C.FORMAT.MIDDLE_DOT+q.status;
    for(const field of ["answer","finding","recommendation","rationale"])tdxField(view,field,q[field]);
    tdxField(view,"options",q.options?.join(C.FORMAT.NEWLINE));
    return view;
  }
  function itemView(item){
    const view=unitCopy(detail,"item");
    view.open=item.parent_id===null;
    view.querySelector(C.TAG.SUMMARY).textContent=(item.effective_status===C.STATUS.COMPLETED?C.FORMAT.CHECK_PREFIX:C.FORMAT.PENDING_PREFIX)+item.objective;
    for(const field of ["acceptance","findings","evidence"])tdxField(view,field,item[field]);
    unitPart(view,"item-questions").before(...questions.filter(q=>q.item_ids.includes(item.item_id)).map(questionView));
    unitPart(view,"children").before(...items.filter(child=>child.parent_id===item.item_id).map(itemView));
    return view;
  }
  unitPart(detail,"items").before(...items.filter(item=>item.parent_id===null).map(itemView));
  unitPart(detail,"questions-label").hidden=!questions.length;
  unitPart(detail,"questions").before(...questions.map(questionView));
  unitPart(detail,"history").hidden=!data.history;
  if(data.history)unitPart(detail,"history-body").append(present(data.history));
  setUnitRaw(unitPart(detail,"raw"),data);
}

async function currentTask() {
  const root=await loadHtml(main,C.ASSET.TDX_CURRENT_TASK);
  const data=await call(C.ROUTE.TDX_CURRENT);
  if(!main.contains(root))return;
  const empty=data.task_id===undefined;
  unitPart(root,"empty").hidden=!empty;
  if(!empty)await renderTaskDetail(unitPart(root,"task-detail"),data);
}

async function archive() {
  const root=await loadHtml(main,C.ASSET.TDX_TASK_ARCHIVE);
  const ctx={root,task:null,confirmation:null,request:0};
  tdxArchive=ctx;
  const data=await call(C.ROUTE.TDX_ARCHIVE);
  if(!main.contains(root))return;
  unitPart(root,"archive-empty").hidden=Boolean(data.archived.length);
  for(const task of data.archived){
    const row=unitCopy(root,"archive-row");
    const button=row.querySelector(C.TAG.BUTTON);
    button.textContent=task.objective;
    button.dataset.key=task.task_id;
    row.querySelector(C.TAG.P).textContent=tdxMeta(task);
    unitPart(root,"archive-rows").before(row);
  }
  setUnitRaw(unitPart(root,"archive-raw"),data);
}

function openArchivedTask(button) {
  const ctx=tdxArchive;
  if(!ctx||!ctx.root.contains(button))return;
  return perform(async()=>{
    const request=++ctx.request;
    const task=await call(C.ROUTE.TDX_READ,{task_id:Number(button.dataset.key)});
    if(!main.contains(ctx.root)||request!==ctx.request)return;
    const detail=unitPart(ctx.root,"archive-detail");
    await renderTaskDetail(unitPart(detail,"task-detail"),task,unitPart(detail,"task-intro"));
    if(!main.contains(ctx.root)||request!==ctx.request)return;
    ctx.task=task;
    cancelArchivedTask();
    unitPart(ctx.root,"archive-list").hidden=true;
    detail.hidden=false;
  });
}

function previewArchivedTask() {
  const ctx=tdxArchive;
  if(!ctx?.task||!main.contains(ctx.root))return;
  return perform(async()=>{
    const task=ctx.task;
    const p=await call(C.ROUTE.TDX_PREVIEW,{task_id:task.task_id});
    if(!main.contains(ctx.root)||ctx.task!==task)return;
    ctx.confirmation=p.confirm_with;
    unitPart(ctx.root,"restore-warning").textContent=p.warning;
    unitPart(ctx.root,"restore-preview").hidden=false;
  });
}

function cancelArchivedTask() {
  const ctx=tdxArchive;
  if(!ctx||!main.contains(ctx.root))return;
  ctx.confirmation=null;
  unitPart(ctx.root,"restore-preview").hidden=true;
}

function confirmArchivedTask() {
  const ctx=tdxArchive;
  if(!ctx?.confirmation||!main.contains(ctx.root))return;
  return perform(async()=>{
    const confirmation=ctx.confirmation;
    cancelArchivedTask();
    await call(C.ROUTE.TDX_SELECT,{task_id:confirmation.task_id,expected_current_task_id:confirmation.expected_current_task_id});
    await show(C.PAGE.CURRENT_TASK);
  });
}
