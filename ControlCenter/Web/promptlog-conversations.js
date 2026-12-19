"use strict";

let promptLogPage;

function applyPromptLogFilter(ctx) {
  const query=ctx.filter.value.toLowerCase();
  let matches=0;
  for(const entry of ctx.entries.values()){
    const visible=entry.title.includes(query)||entry.id.includes(query);
    entry.row.hidden=!visible;
    if(visible)matches++;
  }
  unitPart(ctx.root,"no-matches").hidden=matches!==0||ctx.entries.size===0;
}

function filterPromptLog(input) {
  const ctx=promptLogPage;
  if(!ctx||ctx.filter!==input)return;
  ctx.list.scrollTop=0;
  applyPromptLogFilter(ctx);
}

function openPromptLogConversation(button) {
  const ctx=promptLogPage;
  if(!ctx||!ctx.list.contains(button))return;
  return perform(()=>loadPromptLog(ctx,{record_id:Number(button.dataset.key),before:ctx.data.before}));
}

function pagePromptLog(button) {
  const ctx=promptLogPage;
  if(!ctx||!ctx.root.contains(button))return;
  const d=ctx.data;
  const params={
    "latest-list":{},
    "older-list":{before:d.next_before,record_id:d.record_id},
    "latest-messages":{record_id:d.record_id,before:d.before},
    "older-messages":{record_id:d.record_id,before:d.before,sequence:d.next_sequence}
  };
  return perform(()=>loadPromptLog(ctx,params[button.dataset.page]));
}

async function loadPromptLog(ctx,params={}) {
  const request=++ctx.request;
  const d=await call(C.ROUTE.PROMPTLOG_CONVERSATIONS,params);
  if(request!==ctx.request||!main.contains(ctx.root))return;
  ctx.data=d;
  if(d.before!==ctx.shownBefore||!params.record_id){
    ctx.shownBefore=d.before;
    for(const entry of ctx.entries.values())entry.row.remove();
    ctx.entries.clear();
    unitPart(ctx.root,"latest-list").hidden=d.before==null;
    unitPart(ctx.root,"older-list").hidden=d.next_before==null;
    for(const record of d.conversations){
      const row=unitCopy(ctx.root,"conversation");
      const button=row.querySelector(C.TAG.BUTTON);
      button.textContent=record.title||record.conversation_id;
      button.dataset.key=record.id;
      row.querySelector(C.TAG.SMALL).textContent=record.message_count+C.FORMAT.MESSAGES_SUFFIX;
      ctx.entries.set(record.id,{row,button,title:String(record.title??C.FORMAT.EMPTY).toLowerCase(),id:String(record.conversation_id??C.FORMAT.EMPTY).toLowerCase()});
      unitPart(ctx.root,"conversation-slot").before(row);
    }
    applyPromptLogFilter(ctx);
    ctx.list.scrollTop=0;
  }
  selectButton([...ctx.entries.values()].map(entry=>entry.button),button=>button===ctx.entries.get(d.record_id)?.button);
  for(const row of ctx.messages)row.remove();
  ctx.messages=[];
  const selected=Boolean(d.selected);
  unitPart(ctx.root,"select-hint").hidden=selected||!d.conversations.length;
  unitPart(ctx.root,"empty-hint").hidden=selected||Boolean(d.conversations.length);
  const title=unitPart(ctx.root,"title");
  title.hidden=!selected;
  title.textContent=d.selected?.title||d.selected?.conversation_id||C.FORMAT.EMPTY;
  unitPart(ctx.root,"latest-messages").hidden=!selected||!d.sequence;
  unitPart(ctx.root,"older-messages").hidden=!selected||d.next_sequence==null;
  const metadata=unitPart(ctx.root,"metadata");
  metadata.hidden=!selected;
  metadata.open=false;
  unitPart(ctx.root,"metadata-body").replaceChildren(...(selected?[present(d.selected)]:[]));
  if(selected)for(const message of d.messages){
    const row=unitCopy(ctx.root,"message");
    row.querySelector(C.TAG.STRONG).textContent=message.role+C.FORMAT.MIDDLE_DOT+message.sequence;
    row.querySelector(C.TAG.SMALL).textContent=message.timestamp;
    row.querySelector(C.TAG.P).textContent=message.content;
    unitPart(ctx.root,"message-slot").before(row);
    ctx.messages.push(row);
  }
  ctx.reader.scrollTop=0;
}

async function prompts() {
  const root=await loadHtml(main,C.ASSET.PROMPTLOG_CONVERSATIONS);
  const ctx={root,filter:unitPart(root,"filter"),list:unitPart(root,"list"),reader:unitPart(root,"reader"),entries:new Map(),messages:[],request:0};
  promptLogPage=ctx;
  await loadPromptLog(ctx);
}
