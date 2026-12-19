"use strict";

let diagnosticsPage;
const diagnosticFields=Object.freeze(["port","endpoint","resource"]);
const diagnosticText=Object.freeze({
    AUTOMATIC:"Memory handles automatic capture. PromptLog has no separate MCP listener.",
    UNCONFIRMED:"This module did not answer its local health check.",
    NO_PROCESS:"No active process was confirmed.",
    RESOURCE_EXISTS:"The configured resource exists.",
    RESOURCE_MISSING:"The configured resource was not found."
});

function fillDiagnosticAdvice(root,data){
    const show=(slot,value)=>unitPart(root,slot).textContent=scalarValue(value);
    const is=(status)=>data.status===status;
    const available=data.configured_port_available===true;
    const unavailable=data.configured_port_available===false;
    const stopped=!data.automatic&&!data.confirmed&&!is("Disabled");
    const hasResource=data.configured.resource_exists;
    const differs=data.confirmed&&data.running&&diagnosticFields.some(field=>data.running[field]!==data.configured[field]);
    const publicEndpoint=data.confirmed&&data.running?.endpoint?.startsWith("https://");
    const advice={
        "next-automatic":data.automatic&&(is("Not configured")||is("Failed")||is("Automatic import (Memory stopped)")),
        "next-automatic-restart":data.automatic&&is("Automatic import (restart Memory)"),
        "next-disabled":!data.automatic&&is("Disabled"),
        "next-resource":stopped&&!hasResource,
        "next-occupied":stopped&&unavailable,
        "next-not-ready":stopped&&hasResource&&available&&data.has_process_record,
        "next-start":stopped&&hasResource&&available&&!data.has_process_record,
        "next-restart":differs,
        "next-remote":publicEndpoint,
    };
    for(const [slot,visible] of Object.entries(advice))unitPart(root,slot).hidden=!visible;
    show("occupied-port",data.configured.port);
    show("start-port",data.configured.port);
    show("module-log",data.module_log);
}

function fillDiagnostics(root,data){
    const show=(slot,value)=>unitPart(root,slot).textContent=scalarValue(value);
    show("module",data.module);
    show("status",data.status);
    unitPart(root,"state-note").textContent=data.automatic?diagnosticText.AUTOMATIC:
        data.confirmed?C.FORMAT.EMPTY:data.has_process_record?diagnosticText.UNCONFIRMED:diagnosticText.NO_PROCESS;
    for(const field of diagnosticFields){
        show("configured-"+field,data.configured[field]);
        show("running-"+field,data.running?.[field]);
    }
    unitPart(root,"resource-check").textContent=data.configured.resource_exists?diagnosticText.RESOURCE_EXISTS:diagnosticText.RESOURCE_MISSING;
    show("pid",data.running?.pid);
    show("launch",data.launch_requested_utc);
    show("checked",data.checked_utc);
    for(const field of ["build","platform","python","root"])show(field,data.installation[field]);
    show("cloudflared",data.installation.cloudflared_on_path);
    fillDiagnosticAdvice(root,data);
}

async function loadDiagnostics(ctx){
    const request=++ctx.request;
    const data=await call(C.ROUTE.MODULE_DIAGNOSTICS,{module:ctx.module});
    if(main.contains(ctx.root)&&request===ctx.request)fillDiagnostics(ctx.root,data);
}

function refreshDiagnostics(button){
    const ctx=diagnosticsPage;
    if(!ctx||!ctx.root.contains(button))return;
    return perform(async()=>{
        button.disabled=true;
        try{await loadDiagnostics(ctx);}
        finally{button.disabled=false;}
    });
}

async function diagnostics(){
    const module=currentModule;
    const root=await loadHtml(main,C.ASSET.DIAGNOSTICS);
    diagnosticsPage={root,module,request:0};
    await loadDiagnostics(diagnosticsPage);
}
