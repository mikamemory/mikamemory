"use strict";
// Generic HTML and data helpers. No MikaMemory module or API knowledge.
function node(tag,text,cls){const e=document.createElement(tag);if(text!==undefined&&text!==null)e.textContent=String(text);if(cls)e.className=cls;return e;}
function add(parent,...children){parent.append(...children);return parent;}
function button(text,action){const b=node(C.TAG.BUTTON,text);b.type=C.TAG.BUTTON;b.addEventListener(C.EVENT.CLICK,()=>perform(action));return b;}
// Reference count overlapping foreground work; leave background polls out.
let foregroundCount=0, foregroundTimer;
async function withWorkIndicator(action){
 const panel=document.getElementById(C.ID.MAIN),status=document.getElementById(C.ID.WORK_STATUS);
 if(foregroundCount++===0){
  panel.setAttribute("aria-busy","true");
  foregroundTimer=setTimeout(()=>{status.textContent=status.dataset.pendingLabel;},C.WORK_INDICATOR_DELAY_MS);
 }
 try{return await action();}
 finally{
  if(--foregroundCount===0){
   clearTimeout(foregroundTimer);
   panel.removeAttribute("aria-busy");
   status.textContent="";
  }
 }
}
function loadHtml(container,path){
 return withWorkIndicator(async()=>{
  const response=await fetch(path);
  if(!response.ok)throw Error(await response.text());
  const template=document.createElement(C.TAG.TEMPLATE);
  template.innerHTML=await response.text();
  container.replaceChildren(template.content.cloneNode(true));
  for(const form of container.querySelectorAll(C.TAG.FORM))alignFormLabels(form);
  return container.firstElementChild;
 });
}
function populateSelect(select,options,value){
 select.replaceChildren(...options.map(([key,label])=>{
  const option=document.createElement(C.TAG.OPTION);
  option.value=String(key);option.textContent=label;return option;
 }));
 select.value=String(value??C.FORMAT.EMPTY);
}
function formFields(form){return Array.from(form.elements).filter(field=>field.name);}
function alignFormLabels(form){
 const labels=Array.from(form.querySelectorAll(C.SELECTOR.FORM_LABEL)).filter(label=>label.getClientRects().length);
 if(labels.length)form.style.setProperty(C.CSS.FORM_LABEL_WIDTH,Math.max(...labels.map(label=>label.getBoundingClientRect().width))+C.FORMAT.PX);
}
function populateForm(form,data,options={}){
 for(const field of formFields(form)){
  const exists=Object.hasOwn(data,field.name);
  field.disabled=!exists;
  const label=field.closest(C.SELECTOR.SETTING_ROW)||field.closest(C.TAG.LABEL);
  if(label)label.hidden=!exists;
  if(!exists)continue;
  if(Object.hasOwn(options,field.name))populateSelect(field,options[field.name],data[field.name]);
  else field.value=String(data[field.name]??C.FORMAT.EMPTY);
 }
 for(const fieldset of form.querySelectorAll(C.TAG.FIELDSET))
  fieldset.hidden=!Array.from(fieldset.elements).some(field=>field.name&&!field.disabled);
 alignFormLabels(form);
}
function readForm(form,original){
 const result={};
 for(const field of formFields(form)){
  if(field.disabled||!Object.hasOwn(original,field.name))continue;
  const old=original[field.name];
  const value=typeof old===C.TYPE.BOOLEAN?field.value===C.TYPE.TRUE:typeof old===C.TYPE.NUMBER?Number(field.value):field.value;
  if(value!==old)result[field.name]=value;
 }
 return result;
}
function renderTable(table,rows){
 const body=table.tBodies[0]||table.createTBody();
 body.replaceChildren(...rows.map(values=>{
  const row=document.createElement(C.TAG.TR);
  for(const [index,value] of values.entries()){
   const cell=document.createElement(C.TAG.TD);
   cell.className=table.tHead?.rows[0]?.cells[index]?.className??C.FORMAT.EMPTY;
   if(value instanceof Node)cell.append(value);
   else cell.textContent=value==null?C.FORMAT.UNAVAILABLE:String(value);
   row.append(cell);
  }
  return row;
 }));
}

// Static page templates declare slots and actions; bind only runtime values.
function unitPart(root,name){return root.querySelector('[data-unit="'+name+'"]');}
function unitCopy(root,name){return unitPart(root,name).content.firstElementChild.cloneNode(true);}
const unitRawData=new WeakMap();
function setUnitRaw(details,data){
 unitRawData.set(details,data);
 details.querySelector(C.TAG.PRE).textContent=C.FORMAT.EMPTY;
 showUnitRaw(details);
}
function showUnitRaw(details){
 if(!details.open||!unitRawData.has(details))return;
 const output=details.querySelector(C.TAG.PRE);
 if(!output.textContent)output.textContent=JSON.stringify(unitRawData.get(details),null,C.NUMBER.JSON_INDENT);
}
const expandableRowActions=new WeakMap();
function toggleExpandableRow(event,row){
 if(!event.target.closest(C.SELECTOR.ROW_INTERACTIVE))return expandableRowActions.get(row)?.();
}
function keyExpandableRow(event,row){
 if(event.target===row&&(event.key===C.KEY.ENTER||event.key===C.KEY.SPACE)){
  event.preventDefault();
  return expandableRowActions.get(row)?.();
 }
}

// Design rule: table details expand directly below the clicked row; repeat click collapses.
// One expanded row at a time; detail content is supplied by the caller.
function expandableTableRows(table,loadContent,{detailTemplate,inline=false}={}){
 const rows=Array.from(table.tBodies[0].rows);
 let selected=null,detail=null;
 function close(){
  if(selected)selected.setAttribute(C.ATTR.ARIA_EXPANDED,C.TYPE.FALSE);
  detail?.remove();
  selected=null;detail=null;
 }
 async function toggle(row,index){
  if(selected===row){close();return;}
  close();
  selected=row;
  row.setAttribute(C.ATTR.ARIA_EXPANDED,C.TYPE.TRUE);
  const expanded=detailTemplate?detailTemplate.content.firstElementChild.cloneNode(true):document.createElement(C.TAG.TR);
  const cell=expanded.cells[0]||expanded.insertCell();
  expanded.classList.add(C.CLASS.EXPANDED_TABLE_DETAIL);
  cell.colSpan=row.cells.length;
  cell.textContent=C.TEXT.LOADING;
  row.after(expanded);detail=expanded;
  try{
   const content=await loadContent(index);
   if(detail===expanded&&expanded.isConnected)cell.replaceChildren(content);
  }catch(error){
   if(detail===expanded&&expanded.isConnected)cell.textContent=error.message;
  }
 }
 for(const [index,row] of rows.entries()){
  row.classList.add(C.CLASS.EXPANDABLE_TABLE_ROW);
  row.tabIndex=0;
  row.setAttribute(C.ATTR.ARIA_EXPANDED,C.TYPE.FALSE);
  expandableRowActions.set(row,()=>toggle(row,index));
  if(!inline){
   row.addEventListener(C.EVENT.CLICK,event=>toggleExpandableRow(event,row));
   row.addEventListener(C.EVENT.KEYDOWN,event=>keyExpandableRow(event,row));
  }
 }
 return close;
}
function renderDocument(container,content){container.textContent=content??C.FORMAT.EMPTY;}

// One selected-button convention for every navigation group.
function selectButton(buttons,isSelected){
 for(const button of buttons)button.setAttribute(C.ATTR.ARIA_CURRENT,isSelected(button)?C.TOKEN.PAGE:C.TYPE.FALSE);
}
