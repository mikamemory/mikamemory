"use strict";

// Bind the Skills Documents and Import templates.
let skillsContext=null;
async function skills(){
 const root=await loadHtml(main,C.ASSET.SKILLS_DOCUMENTS);
 const books=await call(C.ROUTE.SKILLS_BOOKS);
 if(!main.contains(root))return;
 const ctx={root,books,selected:null,buttons:new Map(),request:0};
 skillsContext=ctx;
 const list=document.getElementById(C.SKILLS_DOCUMENTS.LIST);
 for(const book of [null,...books]){
  const id=book?.id??null,b=button(book?.title??C.TEXT.ALL_BOOKS,()=>selectSkillsBook(ctx,id));
  ctx.buttons.set(id,b);list.append(b);
 }
 selectSkillsBook(ctx,null);
}
function skillsLive(ctx){return skillsContext===ctx&&main.contains(ctx.root);}
function selectSkillsBook(ctx,id){
 if(!skillsLive(ctx))return;
 ctx.selected=id;++ctx.request;
 selectButton(ctx.buttons.values(),b=>b===ctx.buttons.get(id));
 const book=ctx.books.find(b=>b.id===id),el=id=>document.getElementById(id);
 renderDocument(el(C.SKILLS_DOCUMENTS.TITLE),book?.title??C.TEXT.ALL_BOOKS);
 el(C.SKILLS_DOCUMENTS.MAP).hidden=!book;
 el(C.SKILLS_DOCUMENTS.RESULTS).replaceChildren();
 if(!book)return;
 const listText=values=>(values||[]).join(C.FORMAT.SEMICOLON_SPACE)||C.FORMAT.UNAVAILABLE;
 renderDocument(el(C.SKILLS_DOCUMENTS.SUBJECTS),listText(book.bibliographic_subjects));
 renderDocument(el(C.SKILLS_DOCUMENTS.DESCRIPTION),book.published_description||C.FORMAT.UNAVAILABLE);
 renderDocument(el(C.SKILLS_DOCUMENTS.TAGS),listText(book.tags));
 renderDocument(el(C.SKILLS_DOCUMENTS.STATUS),book.bibliographic_status||C.TEXT.METADATA_NOT_ATTEMPTED);
 const sources=[...new Set((book.bibliographic_sources||[]).filter(s=>s.fields?.length).map(s=>s.url||s.title).filter(Boolean))];
 el(C.SKILLS_DOCUMENTS.SOURCES_SECTION).hidden=!sources.length;
 renderDocument(el(C.SKILLS_DOCUMENTS.SOURCES),listText(sources));
}
function searchSkillsDocuments(){
 return perform(()=>{
  const ctx=skillsContext;
  if(!ctx||!skillsLive(ctx))return;
  const query=document.getElementById(C.SKILLS_DOCUMENTS.FORM).elements.namedItem(C.FIELD.QUERY).value;
  return searchSkills(ctx,{query,book_id:ctx.selected});
 });
}
async function searchSkills(ctx,args){
 const current=++ctx.request,out=document.getElementById(C.SKILLS_DOCUMENTS.RESULTS);
 renderDocument(out,C.TEXT.LOADING);
 const d=await call(C.ROUTE.SKILLS_SEARCH,args);
 if(!skillsLive(ctx)||current!==ctx.request)return;
 out.replaceChildren(renderSearchResponse(d,{onOpen:m=>readSkillsPassage(ctx,m.read_with),onNext:d=>searchSkills(ctx,{...args,offset:d.next_offset})}));
}
async function readSkillsPassage(ctx,args){
 const current=++ctx.request,out=document.getElementById(C.SKILLS_DOCUMENTS.RESULTS);
 const d=await call(C.ROUTE.SKILLS_READ,args);
 if(!skillsLive(ctx)||current!==ctx.request)return;
 out.replaceChildren(present(d),raw(d));
 if(d.next_offset!==null&&d.next_offset!==undefined)out.append(button(C.TEXT.NEXT_PASSAGE_PAGE,()=>readSkillsPassage(ctx,{...args,offset:d.next_offset})));
}
const skillsDrafts=new WeakMap();
async function skillsImport(){await loadHtml(main,C.ASSET.SKILLS_IMPORT);}
function chooseSkillsFile(form){
 form.elements.namedItem(C.FIELD.FILE).click();
}
function forgetSkillsPreview(form){
 const draft=skillsDrafts.get(form);
 skillsDrafts.delete(form);
 unitPart(form,"preview").hidden=true;
 unitPart(form,"preview-text").textContent="";
 return draft;
}
function discardSkillsPreview(form){
 const draft=forgetSkillsPreview(form);
 if(!draft)return;
 return perform(async()=>{
  try{
   await call(C.ROUTE.SKILLS_IMPORT_DISCARD,{draft:draft.ticket});
  }catch(e){
   if(main.contains(form))renderDocument(document.getElementById(C.ID.SKILLS_IMPORT_RESULT),"Could not discard preview on the server: "+e.message);
  }
 });
}
function skillsFileSelected(input){
 const file=input.files[0],form=input.form,name=form.querySelector("#"+C.ID.SKILLS_IMPORT_FILENAME);
 discardSkillsPreview(form);
 name.value=file?.name??name.dataset.emptyLabel;
 form.elements.namedItem(C.FIELD.TITLE).value=file?file.name.replace(C.PATTERN.FILE_EXTENSION,C.FORMAT.EMPTY):C.FORMAT.EMPTY;
 document.getElementById(C.ID.SKILLS_IMPORT_RESULT).replaceChildren();
}
function renderSkillsPreviewPage(form,draft,page){
 draft.previous=page.previous_offset;
 draft.next=page.next_offset;
 const body=unitPart(form,"preview-text");
 body.textContent=page.preview;
 body.scrollTop=0;
 unitPart(form,"preview-info").textContent=page.chars.toLocaleString()+" extracted characters. Nothing has been added yet.";
 unitPart(form,"preview-range").textContent=(page.offset+1).toLocaleString()+"–"+page.end_offset.toLocaleString()+" of "+page.chars.toLocaleString();
 unitPart(form,"preview-paging").hidden=draft.previous==null&&draft.next==null;
 unitPart(form,"preview-previous").disabled=draft.previous==null;
 unitPart(form,"preview-next").disabled=draft.next==null;
}
function pageSkillsPreview(form,next){
 const draft=skillsDrafts.get(form),offset=next?draft?.next:draft?.previous;
 if(offset==null||draft.paging)return;
 return perform(async()=>{
  draft.paging=true;
  const previous=unitPart(form,"preview-previous"),following=unitPart(form,"preview-next");
  previous.disabled=following.disabled=true;
  try{
   const page=await call(C.ROUTE.SKILLS_IMPORT_PAGE,{draft:draft.ticket,offset});
   if(main.contains(form)&&skillsDrafts.get(form)===draft)renderSkillsPreviewPage(form,draft,page);
  }catch(e){
   if(main.contains(form)&&skillsDrafts.get(form)===draft)renderDocument(document.getElementById(C.ID.SKILLS_IMPORT_RESULT),e.message);
  }finally{
   draft.paging=false;
   if(skillsDrafts.get(form)===draft){
    previous.disabled=draft.previous==null;
    following.disabled=draft.next==null;
   }
  }
 });
}
function previewSkillsDocument(form){
 return perform(async()=>{
  const picking=unitPart(form,"file-picker"),submit=unitPart(form,"preview-button");
  const input=form.elements.namedItem(C.FIELD.FILE),file=input.files[0];
  const out=document.getElementById(C.ID.SKILLS_IMPORT_RESULT);
  if(!file||submit.disabled)return;
  picking.disabled=submit.disabled=input.disabled=true;
  renderDocument(out,"Extracting text…");
  try{
   const previous=forgetSkillsPreview(form);
   if(previous)await call(C.ROUTE.SKILLS_IMPORT_DISCARD,{draft:previous.ticket});
   const query=new URLSearchParams({[C.FIELD.NAME]:file.name});
   const d=await requestJson(C.ROUTE.SKILLS_IMPORT_PREVIEW+C.FORMAT.QUESTION+query.toString(),{method:C.HTTP.POST,headers:{[C.HTTP.X_MM_CSRF]:csrf},body:file});
   if(!main.contains(form)){
    await call(C.ROUTE.SKILLS_IMPORT_DISCARD,{draft:d.draft});
    return;
   }
   const draft={ticket:d.draft};
   skillsDrafts.set(form,draft);
   renderSkillsPreviewPage(form,draft,d);
   const warnings=unitPart(form,"preview-warnings");
   warnings.replaceChildren(...d.warnings.map(value=>node("li",value)));
   warnings.hidden=!d.warnings.length;
   unitPart(form,"preview").hidden=false;
   out.replaceChildren();
  }catch(e){if(main.contains(form))renderDocument(out,e.message);}
  finally{picking.disabled=submit.disabled=input.disabled=false;}
 });
}
function commitSkillsDocument(form){
 return perform(async()=>{
  const draft=skillsDrafts.get(form),title=form.elements.namedItem(C.FIELD.TITLE),value=title.value.trim();
  const out=document.getElementById(C.ID.SKILLS_IMPORT_RESULT),commit=unitPart(form,"commit-button");
  if(!draft||commit.disabled||draft.paging)return;
  if(!value){renderDocument(out,"Supply a document title.");title.focus();return;}
  const controls=[...form.elements].filter(el=>!el.disabled);
  for(const el of controls)el.disabled=true;
  renderDocument(out,C.TEXT.IMPORTING);
  try{
   const d=await call(C.ROUTE.SKILLS_IMPORT_COMMIT,{draft:draft.ticket,title:value});
   if(!main.contains(form))return;
   forgetSkillsPreview(form);
   renderDocument(out,d.already_indexed?"Already in Skills: "+d.title:"Added to Skills: "+d.title);
   out.append(raw(d));
  }catch(e){if(main.contains(form))renderDocument(out,e.message);}
  finally{for(const el of controls)el.disabled=false;}
 });
}
