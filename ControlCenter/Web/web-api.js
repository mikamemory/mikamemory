"use strict";

// HTTP transport and the local browser session token.
let csrf;

function call(path,data,options){
 const request=data===undefined?{}:{method:C.HTTP.POST,headers:{[C.HTTP.CONTENT_TYPE]:C.HTTP.APPLICATION_JSON,[C.HTTP.X_MM_CSRF]:csrf},body:JSON.stringify(data)};
 return requestJson(path,request,options);
}
function requestJson(path,options,{background=false}={}){
 const run=async()=>{
  const r=await fetch(C.ROUTE.API+path,options);
  if(!r.ok){
   const t=await r.text();
   let msg=t;try{msg=JSON.parse(t).error||t;}catch{}
   throw Error(msg);
  }
  return r.json();
 };
 return background?run():withWorkIndicator(run);
}
