"use strict";
const main=document.getElementById(C.ID.MAIN),nav=document.getElementById(C.ID.NAV);
let active,renderVersion=0;
async function perform(action){try{await withWorkIndicator(action);}catch(e){main.prepend(node(C.TAG.P,e.message,C.CLASS.NOTICE));}}
const pages={[C.PAGE.CURRENT_TASK]:currentTask,[C.PAGE.TASK_ARCHIVE]:archive,[C.PAGE.MEMORY]:orientation,[C.PAGE.MEMORY_SEARCH]:memorySearch,[C.PAGE.MEMORY_CONTENT_BROWSER]:memoryContentBrowser,[C.PAGE.CONTEXT_TAGS]:contextTags,[C.PAGE.MEMORY_CONTENT_MAP]:async()=>showDocument(C.TEXT.CONTENT_MAP,await call(C.ROUTE.MEMORY_CONTENT_MAP,{})),[C.PAGE.SKILLS]:skills,[C.PAGE.SKILLS_IMPORT]:skillsImport,[C.PAGE.SKILLS_CONTENT_MAP]:async()=>showDocument(C.TEXT.SKILLS_CONTENT_MAP,await call(C.ROUTE.SKILLS_CONTENT_MAP)),[C.PAGE.PROMPT_LOG]:prompts,[C.PAGE.PROMPTLOG_TEST]:promptLogTest,[C.PAGE.USAGE_LOG]:usage,[C.PAGE.ADMINISTRATION]:administration,[C.PAGE.DIAGNOSTICS]:diagnostics,[C.PAGE.AUTHENTICATION]:auth,[C.PAGE.GENERAL]:()=>generalSettings()};



const tabs=document.getElementById(C.ID.TABS),footer=document.getElementById(C.ID.STATUSBAR),title=document.getElementById(C.ID.PAGE_TITLE);
const rows={},navButtons={},navigationGroups={};
let currentModule=C.MODULE.MEMORY,busy=false;
function statusText(message){footer.textContent=message;}
function renderStates(states){for(const r of states){const row=rows[r.key];if(!row)continue;row.dot.dataset.state=r.status;row.state.textContent=r.status+(r.port!==null?C.FORMAT.DOUBLE_SPACE+r.port:C.FORMAT.EMPTY);row.state.title=r.mcp||r.status;const managed=!r.automatic;row.start.disabled=busy||!managed||[C.STATUS.RUNNING,C.STATUS.DISABLED,C.STATUS.NOT_CONFIGURED].includes(r.status);row.stop.disabled=busy||!managed||![C.STATUS.RUNNING,C.STATUS.FAILED].includes(r.status);row.restart.disabled=row.stop.disabled;}}
async function refresh(){if(!busy)renderStates(await call(C.ROUTE.STATUS,undefined,{background:true}));}
function command(action,name){
 return perform(async()=>{
 if(busy)return;busy=true;statusText(action+C.FORMAT.SPACE+(name||C.TOKEN.ALL)+C.FORMAT.ELLIPSIS);
 for(const b of nav.querySelectorAll(C.SELECTOR.CONTROLS_BUTTON))b.disabled=true;
 try{const p=action===C.TOKEN.RESTART?C.ROUTE.SERVICE_RESTART:C.ROUTE.SERVICE_PREFIX+action+(name?C.FORMAT.EMPTY:C.FORMAT.ALL_SUFFIX);
  const r=await call(p,name?{name}:{});renderStates(r);statusText(C.TEXT.READY);
 }catch(e){statusText(e.message);throw e;}finally{busy=false;for(const b of nav.querySelectorAll(C.SELECTOR.CONTROLS_ALL_BUTTON))b.disabled=false;void refreshSettingsPortConflict(name);await refresh();}
 });
}
// The HTML groups own button labels, order, actions and default pages.
function navigationKey(element){const key=element.dataset.navKey;return C.MODULE[key]??C.PAGE[key];}
function moduleLabel(name){return navButtons[name]?.textContent.trim()||name;}
function renderNavigation(container,group) {
 const buttons=Array.from(group.content.children,definition=>{
  const button=definition.cloneNode(true);
  button.dataset.page=C.PAGE[button.dataset.pageKey];
  return button;
 });
 container.replaceChildren(...buttons);
}
function selectPage(page){return perform(()=>show(page));}
function containsPage(group,page){
 return Array.from(group.content.children).some(button=>C.PAGE[button.dataset.pageKey]===page);
}
function moduleOpeningPage(module,group){
 const fallback=C.PAGE[group.dataset.defaultPageKey]??C.PAGE[group.content.firstElementChild.dataset.pageKey];
 if(!group.dataset.defaultPageKey)return fallback;
 // A stored page can disappear between releases or belong to another module.
 try{
  const saved=localStorage.getItem(C.LAST_PAGE_STORAGE_PREFIX+module);
  if(containsPage(group,saved))return saved;
 }catch{} // Settings still opens if browser storage is unavailable.
 return containsPage(group,fallback)?fallback:C.PAGE[group.content.firstElementChild.dataset.pageKey];
}
function rememberModulePage(module,page){
 const group=navigationGroups[module];
 if(!group?.dataset.defaultPageKey||!containsPage(group,page))return;
 try{localStorage.setItem(C.LAST_PAGE_STORAGE_PREFIX+module,page);}catch{}
}
function selectModule(name){
 return perform(()=>{
 currentModule=name;title.textContent=moduleLabel(name);
 selectButton(Object.values(navButtons),b=>b===navButtons[name]);
 const group=navigationGroups[name];
 renderNavigation(tabs,group);
 return show(moduleOpeningPage(name,group));
 });
}
// Locate existing HTML elements for status updates; no click dispatch.
function initSidebar(){
 for(const group of document.querySelectorAll(C.SELECTOR.NAVIGATION_GROUP))navigationGroups[navigationKey(group)]=group;
 for(const entry of nav.querySelectorAll(C.SELECTOR.NAVIGATION_ENTRY)){
  const name=navigationKey(entry);
  // An already-running web server may not yet serve the new page asset.
  if(name===C.PAGE.GENERAL&&typeof generalSettings!=="function"){entry.remove();continue;}
  navButtons[name]=entry;
 }
 for(const box of nav.querySelectorAll(C.SELECTOR.DATA_SERVICE)){
  const key=box.dataset.service;
  const control=action=>document.getElementById(key+C.FORMAT.HYPHEN+action);
  rows[key]={dot:box.querySelector(C.SELECTOR.DOT),state:box.querySelector(C.SELECTOR.MODULE_STATE),start:control(C.TOKEN.START),stop:control(C.TOKEN.STOP),restart:control(C.TOKEN.RESTART)};
 }
}
function refreshSidebar(){return refresh().catch(e=>statusText(e.message));}
// Serialize navigation: an earlier asynchronous page cannot replace a later selection.
let navigation=Promise.resolve();
function show(name){
 const version=++renderVersion,module=currentModule;
 delete document.body.dataset.ready;
 selectButton(tabs.children,b=>b.dataset.page===name);
 navigation=navigation.catch(()=>{}).then(async()=>{
  if(version!==renderVersion)return;
  active=name;main.replaceChildren();
  await pages[name]();
  if(version===renderVersion){
   rememberModulePage(module,name);
   document.body.dataset.ready=name;
  }
 });
 return navigation;
}
async function watchControlCenterConnection(){
 const banner=document.getElementById("control-center-connection");
 // A running older server can serve newer files from disk. Wait for its restart.
 try{
  const probe=await fetch(banner.dataset.presenceRoute,{method:"HEAD",cache:"no-store"});
  if(probe.status!==204)return;
 }catch{return;}
 // Each normal browser window owns one stream, even while the user is reading.
 const delay=Number(banner.dataset.retryMs);
 let stream,retry,warning;
 function connect(){
  clearTimeout(retry);
  stream?.close();
  stream=new EventSource(banner.dataset.presenceRoute);
  stream.onmessage=()=>{
   clearTimeout(warning);
   warning=null;
   banner.hidden=true;
  };
  stream.onerror=()=>{
   if(!warning)warning=setTimeout(()=>{banner.hidden=false;warning=null;},delay);
   if(stream.readyState===EventSource.CLOSED)retry=setTimeout(connect,delay);
  };
 }
 window.addEventListener("pageshow",()=>{if(!stream||stream.readyState===EventSource.CLOSED)connect();});
 connect();
}
watchControlCenterConnection();
withWorkIndicator(async()=>{try{csrf=(await call(C.ROUTE.SESSION)).csrf;const info=await call(C.ROUTE.UI_INFO);document.getElementById(C.ID.VERSION).textContent=info.version;initSidebar();await refresh();await selectModule(C.MODULE.MEMORY);setInterval(refreshSidebar,info.refresh_ms);}catch(e){main.replaceChildren(node(C.TAG.P,e.message,C.CLASS.NOTICE));}});
