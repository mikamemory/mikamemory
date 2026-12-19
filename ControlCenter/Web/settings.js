"use strict";

// Bind the shared Settings template and its module-specific data.
// One shared Settings page; HTML owns layout and actions.
let settingsContext=null;
function settingsElement(id){return document.getElementById(id);}
function settingsLive(ctx){return settingsContext===ctx&&main.contains(ctx.root);}
function settingsMessage(message){
 const e=settingsElement(C.SETTINGS.MESSAGE);renderDocument(e,message);e.hidden=!message;
}
async function administration(){
 const module=currentModule;
 const root=await loadHtml(main,C.ASSET.SETTINGS);
 const ctx={root,module,section:C.TOKEN.CONFIGURATION,data:null,tool:null,request:0,saving:false,portCheck:0,portConflict:null};
 settingsContext=ctx;
 renderDocument(settingsElement(C.SETTINGS.TITLE),moduleLabel(module)+C.FORMAT.SPACE+C.TEXT.SETTINGS);
 await loadSettingsSection(ctx,C.TOKEN.CONFIGURATION);
}
function settingsSection(section){
 return perform(()=>loadSettingsSection(settingsContext,section));
}
async function loadSettingsSection(ctx,section){
 if(!settingsLive(ctx))return;
 ctx.section=section;ctx.data=null;
 const request=++ctx.request,module=ctx.module;
 settingsMessage(C.FORMAT.EMPTY);
 selectButton(Array.from(settingsElement(C.SETTINGS.NAVIGATION).children).filter(b=>b.dataset.sectionKey),b=>C.TOKEN[b.dataset.sectionKey]===section);
 settingsElement(C.SETTINGS.SAVE).hidden=true;
 for(const panel of ctx.root.querySelectorAll(C.SELECTOR.SETTINGS_PANEL))panel.hidden=true;
 settingsElement(C.SETTINGS.RAW).replaceChildren();
 const data=section===C.TOKEN.GUIDE?await call(C.ROUTE.ADMIN_MANUAL,{module}):await call(C.ROUTE.ADMIN_READ,{module,section});
 if(!settingsLive(ctx)||request!==ctx.request)return;
 ctx.data=data;renderSettings(ctx);
}
function renderSettings(ctx){
 const d=ctx.data,section=ctx.section;
 for(const panel of ctx.root.querySelectorAll(C.SELECTOR.SETTINGS_PANEL))panel.hidden=C.TOKEN[panel.dataset.sectionKey]!==section;
 settingsElement(C.SETTINGS.SAVE).hidden=section!==C.TOKEN.CONFIGURATION;
 if(section===C.TOKEN.CONFIGURATION){
  const databases=(d.database_options||[]).map(x=>[x,x]);
  if(Object.hasOwn(d.settings,C.FIELD.DATABASE)&&!databases.some(([x])=>x===d.settings.database))databases.unshift([d.settings.database,d.settings.database]);
  populateForm(settingsElement(C.SETTINGS.FORM),d.settings,{[C.FIELD.CONNECTION_MODE]:d.connection_options,[C.FIELD.DATABASE]:databases,[C.FIELD.CAPTURE_MODE]:d.capture_options});
  ctx.portConflict=null;
  renderSettingsPortConflict(ctx);
  void refreshSettingsPortConflict(ctx.module);
  unitPart(ctx.root,"public-origin-help").hidden=!Object.hasOwn(d.settings,"public_origin");
  unitPart(ctx.root,"database-folder").textContent=d.database_folder??C.FORMAT.EMPTY;
  unitPart(ctx.root,"active-database").textContent=d.active_database??C.FORMAT.EMPTY;
  unitPart(ctx.root,"database-open").hidden=!d.active_database;
  unitPart(ctx.root,"database-closed").hidden=!Object.hasOwn(d,"active_database")||Boolean(d.active_database);
  const copyAvailable=Boolean(validSettingsEndpoint(d.endpoint));
  renderDocument(settingsElement(C.SETTINGS.ENDPOINT),d.endpoint);
  unitPart(ctx.root,"configured-endpoint").hidden=!copyAvailable;
  unitPart(ctx.root,"copy-endpoint").disabled=!copyAvailable;
  settingsEndpointStatus(ctx,C.FORMAT.EMPTY);
  renderDocument(settingsElement(C.SETTINGS.RESOURCE),d.resource);
  settingsElement(C.SETTINGS.NOTICES).replaceChildren(...(d.notices||[]).map(n=>node(C.TAG.P,n,C.CLASS.NOTICE)));
 }else if(section===C.TOKEN.INSTRUCTIONS){
  settingsElement(C.SETTINGS.INSTRUCTION_TEXT).value=d.current;
  renderDocument(settingsElement(C.SETTINGS.INSTRUCTION_ORIGINAL),d.original);
  renderDocument(settingsElement(C.SETTINGS.INSTRUCTION_NOTICE),d.notice);
 }else if(section===C.TOKEN.TOOLS){
  renderSettingsTools(ctx);
  renderDocument(settingsElement(C.SETTINGS.TOOL_NOTICE),d.notice);
 }else if(section===C.TOKEN.GUIDE){
  renderDocument(settingsElement(C.SETTINGS.GUIDE_DOCUMENT),d.manual);
 }
 settingsElement(C.SETTINGS.RAW).replaceChildren(...(section===C.TOKEN.GUIDE?[]:[raw(d)]));
}
function renderSettingsPortConflict(ctx){
 const input=ctx.root.querySelector("form").elements.namedItem(C.FIELD.PORT);
 const visible=!input.disabled&&ctx.portConflict!==null&&input.valueAsNumber===ctx.portConflict;
 const notice=unitPart(ctx.root,"port-conflict");
 unitPart(ctx.root,"port-conflict-value").textContent=visible?ctx.portConflict:C.FORMAT.EMPTY;
 notice.hidden=!visible;
 if(visible)input.setAttribute("aria-invalid","true");
 else input.removeAttribute("aria-invalid");
}
function settingsPortEdited(input){
 const ctx=settingsContext;
 if(ctx&&settingsLive(ctx)&&ctx.section===C.TOKEN.CONFIGURATION&&ctx.root.contains(input))renderSettingsPortConflict(ctx);
}
async function refreshSettingsPortConflict(module){
 const ctx=settingsContext;
 if(!ctx||!settingsLive(ctx)||ctx.section!==C.TOKEN.CONFIGURATION||(module&&module!==ctx.module))return;
 const port=ctx.data?.settings?.[C.FIELD.PORT];
 if(!Number.isInteger(port))return;
 const request=ctx.request,check=++ctx.portCheck;
 let d;
 try{d=await call(C.ROUTE.MODULE_DIAGNOSTICS,{module:ctx.module},{background:true});}
 catch{/* Diagnostics is optional here; do not make Settings fail. */}
 if(!settingsLive(ctx)||ctx.request!==request||ctx.portCheck!==check||ctx.data?.settings?.[C.FIELD.PORT]!==port)return;
 ctx.portConflict=d?.configured?.port===port&&d.configured_port_available===false?port:null;
 renderSettingsPortConflict(ctx);
}
function toolDescription(data,name){
 return data.editors[name]?.current??data.tools[name]?.description??C.FORMAT.EMPTY;
}
function renderSettingsTools(ctx){
 const d=ctx.data,table=settingsElement(C.SETTINGS.TOOL_TABLE),names=Object.keys(d.tools).sort();
 const selected=names.includes(ctx.tool)?ctx.tool:null;
 ctx.tool=null;
 renderTable(table,names.map(name=>[
  button(name,()=>settingsSelectTool(name)),
  toolDescription(d,name),
  d.editors[name]?.modified?C.TEXT.YES:C.TEXT.NO
 ]));
 ctx.toolRows=new Map(names.map((name,index)=>[name,table.tBodies[0].rows[index]]));
 selectButton(Array.from(ctx.toolRows.values(),row=>row.cells[0].firstElementChild),()=>false);
 if(selected)settingsSelectTool(selected,true);
}
function settingsSelectTool(name,restoring=false){
 const ctx=settingsContext,d=ctx.data;
 if(!settingsLive(ctx)||ctx.section!==C.TOKEN.TOOLS||!d||(!restoring&&ctx.saving))return;
 if(name===ctx.tool)return;
 if(ctx.toolRows.has(ctx.tool))ctx.toolRows.get(ctx.tool).cells[1].textContent=toolDescription(d,ctx.tool);
 ctx.tool=null;
 const editor=d.editors[name],row=ctx.toolRows.get(name);
 if(editor&&row){
  ctx.tool=name;
  row.cells[1].replaceChildren(settingsElement(C.SETTINGS.TOOL_TEMPLATE).content.cloneNode(true));
  const text=settingsElement(C.SETTINGS.TOOL_TEXT);
  text.value=editor.current;
  renderDocument(settingsElement(C.SETTINGS.TOOL_ORIGINAL),editor.original);
  settingsElement(C.SETTINGS.TOOL_CONTRACT).replaceChildren(present(d.tools[name]));
  if(!restoring)text.focus({preventScroll:true});
 }
 selectButton(Array.from(ctx.toolRows.values(),r=>r.cells[0].firstElementChild),b=>b.textContent===ctx.tool);
}
function settingsToolMessage(message){
 const e=settingsElement(C.SETTINGS.TOOL_MESSAGE);
 if(e){renderDocument(e,message);e.hidden=!message;}
}
function updateSettings(changes){
 return perform(async()=>{
  const ctx=settingsContext;
  if(!settingsLive(ctx)||!ctx.data||ctx.saving)return;
  const request=ctx.request,section=ctx.section,module=ctx.module,revision=ctx.data.revision;
  ctx.saving=true;
  try{
   const r=await call(C.ROUTE.ADMIN_UPDATE,{module,section,changes,expected_revision:revision});
   if(settingsLive(ctx)&&request===ctx.request){
    ctx.data=r.data;
    if(section===C.TOKEN.TOOLS&&ctx.toolRows.has(ctx.tool)){
     const name=ctx.tool,editor=ctx.data.editors[name];
     settingsElement(C.SETTINGS.TOOL_TEXT).value=editor.current;
     renderDocument(settingsElement(C.SETTINGS.TOOL_ORIGINAL),editor.original);
     settingsElement(C.SETTINGS.TOOL_CONTRACT).replaceChildren(present(ctx.data.tools[name]));
     ctx.toolRows.get(name).cells[2].textContent=editor.modified?C.TEXT.YES:C.TEXT.NO;
     settingsElement(C.SETTINGS.RAW).replaceChildren(raw(ctx.data));
     settingsToolMessage(r.message);
    }else{renderSettings(ctx);settingsMessage(r.message);}
   }
  }catch(e){
   if(settingsLive(ctx)&&request===ctx.request&&section===C.TOKEN.TOOLS&&ctx.tool)settingsToolMessage(e.message);
   else throw e;
  }finally{ctx.saving=false;}
 });
}
function saveSettingsConfiguration(){
 return updateSettings(readForm(settingsElement(C.SETTINGS.FORM),settingsContext.data.settings));
}
function saveSettingsInstructions(){return updateSettings({text:settingsElement(C.SETTINGS.INSTRUCTION_TEXT).value});}
function resetSettingsInstructions(){return updateSettings({text:null});}
function saveSettingsTool(){return updateSettings({[settingsContext.tool]:{description:settingsElement(C.SETTINGS.TOOL_TEXT).value}});}
function resetSettingsTool(){return updateSettings({[settingsContext.tool]:{description:null}});}
function settingsChoosePath(pick,field,route,params={}){
 return perform(async()=>{
  const ctx=settingsContext;
  if(!ctx||!settingsLive(ctx)||ctx.section!==C.TOKEN.CONFIGURATION||!ctx.root.contains(pick))return;
  const request=ctx.request,input=settingsElement(C.SETTINGS.FORM).elements.namedItem(field);
  const current=input.value;
  pick.disabled=true;
  try{
   const result=await call(route,{...params,current});
   if(settingsLive(ctx)&&request===ctx.request&&input.value===current&&result.path!==null)input.value=result.path;
  }finally{pick.disabled=false;}
 });
}
function settingsSelectFolder(pick){
 return settingsChoosePath(pick,C.FIELD.ROOT,C.ROUTE.ADMIN_SELECT_FOLDER,{module:settingsContext?.module});
}
function settingsSelectDatabase(pick){
 return settingsChoosePath(pick,C.FIELD.UNSLOTH_DATABASE,C.ROUTE.ADMIN_SELECT_UNSLOTH_FILE);
}


function validSettingsEndpoint(value){
 if(typeof value!=="string")return null;
 try{
  const url=new URL(value);
  return (url.protocol==="https:"||url.protocol==="http:")&&url.hostname&&!url.username&&!url.password?value:null;
 }catch{return null;}
}
function settingsEndpointStatus(ctx,message){
 const status=unitPart(ctx.root,"endpoint-status");
 status.textContent=message;
 status.hidden=!message;
}
async function copySettingsEndpoint(button){
 const ctx=settingsContext;
 if(!ctx||!settingsLive(ctx)||ctx.section!==C.TOKEN.CONFIGURATION||!ctx.root.contains(button)||button.disabled)return;
 const endpoint=validSettingsEndpoint(ctx.data?.endpoint);
 if(!endpoint)return;
 let message="MCP endpoint copied.";
 try{await navigator.clipboard.writeText(endpoint);}
 catch{message="Couldn't copy the endpoint. Select and copy the address manually.";}
 if(settingsLive(ctx)&&ctx.section===C.TOKEN.CONFIGURATION&&ctx.data?.endpoint===endpoint)settingsEndpointStatus(ctx,message);
}
