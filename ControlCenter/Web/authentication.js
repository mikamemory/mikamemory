"use strict";

let authenticationPage;

async function toggleLocalCredentials(button){
 const panel=document.getElementById(C.ID.LOCAL_CREDENTIALS_PANEL);
 if(!panel||button.disabled)return;
 if(!panel.hidden){
  panel.hidden=true;panel.replaceChildren();
  button.textContent=C.TEXT.SHOW_LOCAL_CLIENT_CREDENTIALS;
  button.setAttribute(C.ATTR.ARIA_EXPANDED,C.TYPE.FALSE);
  return;
 }
 button.disabled=true;
 try{
  const result=await call(C.ROUTE.AUTHENTICATION,{action:C.TOKEN.LOCAL_CLIENT});
  if(!main.contains(panel))return;
  panel.replaceChildren(present(result.client));
  panel.hidden=false;
  button.textContent=C.TEXT.HIDE_LOCAL_CLIENT_CREDENTIALS;
  button.setAttribute(C.ATTR.ARIA_EXPANDED,C.TYPE.TRUE);
 }catch(e){
  if(main.contains(panel)){
   renderDocument(panel,e.message);panel.hidden=false;
   button.textContent=C.TEXT.HIDE_LOCAL_CLIENT_CREDENTIALS;
   button.setAttribute(C.ATTR.ARIA_EXPANDED,C.TYPE.TRUE);
  }
 }finally{button.disabled=false;}
}

async function refreshAuthentication(ctx,message=C.FORMAT.EMPTY) {
  const request=++ctx.request;
  const d=await call(C.ROUTE.AUTHENTICATION);
  if(!main.contains(ctx.root)||request!==ctx.request)return;
  ctx.configured=d.configured;
  const root=ctx.root;
  const notice=unitPart(root,"notice");
  notice.textContent=message;
  notice.hidden=!message;
  unitPart(root,"status").textContent=d.configured?C.TEXT.CONFIGURED:C.STATUS.NOT_CONFIGURED;
  unitPart(root,"password-action").textContent=d.configured?C.TEXT.CHANGE_PASSWORD:C.TEXT.SET_PASSWORD;
  unitPart(root,"credentials").hidden=!d.configured;
  const panel=root.querySelector("#"+C.ID.LOCAL_CREDENTIALS_PANEL);
  const toggle=root.querySelector("[aria-controls='"+C.ID.LOCAL_CREDENTIALS_PANEL+"']");
  panel.hidden=true;panel.replaceChildren();
  toggle.textContent=C.TEXT.SHOW_LOCAL_CLIENT_CREDENTIALS;
  toggle.setAttribute(C.ATTR.ARIA_EXPANDED,C.TYPE.FALSE);
  unitPart(root,"modules").replaceChildren(...d.modules.map(module=>{
    const row=unitCopy(root,"module-row");
    unitPart(row,"module").textContent=module.module;
    unitPart(row,"endpoint").textContent=module.endpoint;
    const action=unitPart(row,"disconnect");
    action.textContent=C.FORMAT.DISCONNECT_PREFIX+module.module+C.FORMAT.CLIENTS_SUFFIX;
    action.dataset.key=module.key;
    action.hidden=!d.configured;
    return row;
  }));
}

function submitAuthenticationPassword(event,form) {
  event.preventDefault();
  const ctx=authenticationPage;
  if(!ctx||!ctx.root.contains(form))return;
  return perform(async()=>{
    const input=form.elements[C.TOKEN.PASSWORD];
    const r=await call(C.ROUTE.AUTHENTICATION,{action:ctx.configured?C.EVENT.CHANGE:C.TOKEN.SETUP,password:input.value});
    input.value=C.FORMAT.EMPTY;
    await refreshAuthentication(ctx,r.message);
  });
}

function disconnectAuthenticationModule(button) {
  const ctx=authenticationPage;
  if(!ctx||!ctx.root.contains(button))return;
  return perform(async()=>{
    const r=await call(C.ROUTE.AUTHENTICATION,{action:C.TOKEN.REVOKE,service:button.dataset.key});
    await refreshAuthentication(ctx,r.message);
  });
}

async function auth() {
  const root=await loadHtml(main,C.ASSET.AUTHENTICATION);
  const ctx={root,request:0,configured:false};
  authenticationPage=ctx;
  await refreshAuthentication(ctx);
}
