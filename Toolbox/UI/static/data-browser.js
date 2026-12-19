"use strict";
const $=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=String(text);if(cls)n.className=cls;return n};
const btn=(text,fn,cls)=>{const b=el("button",text,cls);b.type="button";b.onclick=fn;return b};
const human=v=>String(v??"").replace(/_/g," ").replace(/^./,c=>c.toUpperCase());
const labels=()=>Object.fromEntries((catalog?.sections||[]).map(x=>[x.id,x.title]));
let catalog,parent=null,listOffset=0,listMore=false,current=null,trail=[],listVersion=0,detailVersion=0,searchTimer;
async function api(route,params={}){
    const query=new URLSearchParams(Object.entries(params).filter(([,v])=>v!=null));
    const r=await fetch((catalog?.endpoint||document.body.dataset.endpoint)+route+"?"+query,{cache:"no-store"});
    const d=await r.json();if(!r.ok)throw Error(d.error||"HTTP "+r.status);return d;
}
function fail(host,e){host.replaceChildren(el("p",e.message,"error"));$("status").textContent=e.message}
function prose(value){return el("div",value??"No text recorded.","prose")}
function link(id,label){return btn(label||"#"+id,()=>openRecord(id),"plain")}
function fields(row,exclude=[]){
    return JsonRenderer.render(row,{exclude,links:catalog?.links||[],onLink:id=>openRecord(id)});
}
async function treeBranch(host,id=null,offset=0){
    try{
        const r=await api("list",{parent_id:id,folders:1,offset});
        for(const x of r.items){
            const d=el("details",null,"navgroup"),s=el("summary",x[catalog.tree.title]+(x[catalog.tree.hidden]?" (archive)":""));
            d.append(s);const sub=el("div",null,"treechildren");
            d.append(btn("Browse "+x[catalog.tree.title],()=>choose(x[catalog.tree.id],x[catalog.tree.title]),"navitem"),sub);
            let loaded=false;
            d.ontoggle=()=>{if(d.open&&!loaded){loaded=true;treeBranch(sub,x[catalog.tree.id])}};
            host.append(d);
        }
        if(r.more){const m=btn("More folders",()=>{m.remove();treeBranch(host,id,offset+catalog.page_size)},"plain");host.append(m)}
    }catch(e){host.append(el("p",e.message,"error"))}
}
function selectTitle(title){
    $("viewTitle").textContent=title;
    $("listSection").textContent="Record tree";
    $("listHint").textContent=parent==null?"Search all stored records, or open a folder.":"Direct contents; search within this node.";
}
function choose(id,title){
    parent=id;listOffset=0;$("search").value="";selectTitle(title);loadList();
    if(id!=null)openRecord(id);else {++detailVersion;current=null;trail=[];$("detail").replaceChildren(el("h2","Select a record","welcome"))}
}
async function loadList(){
    const token=++listVersion,host=$("list");host.replaceChildren(el("p","Loading…","empty"));
    $("prev").disabled=$("next").disabled=true;
    try{
        const r=await api("list",{parent_id:parent,q:$("search").value.trim(),offset:listOffset});
        if(token!==listVersion)return;host.replaceChildren();listMore=r.more;
        for(const x of r.items){
            const b=btn("",()=>x[catalog.tree.folder.field]===catalog.tree.folder.value||x[catalog.tree.children]?choose(x[catalog.tree.id],x[catalog.tree.title]):openRecord(x[catalog.tree.id]),"recorditem");
            b.append(el("strong",(x[catalog.tree.folder.field]===catalog.tree.folder.value?"▤ ":"")+x[catalog.tree.title]),el("small",human(x[catalog.tree.type])+" · #"+x[catalog.tree.id]));host.append(b)
        }
        if(!r.items.length)host.append(el("p","No matching records.","empty"));
        $("page").textContent=r.items.length?(listOffset+1)+"–"+(listOffset+r.items.length):"0 results";
        $("resultCount").textContent=r.more?"More results available":r.items.length+" on this page";
        $("prev").disabled=listOffset===0;$("next").disabled=!r.more;
        $("clear").hidden=!$("search").value;
    }catch(e){if(token===listVersion)fail(host,e)}
}
function first(row,keys){return (keys||[]).map(k=>row[k]).find(v=>v!=null&&v!=="")}
function rowBox(row,spec={}){
    const d=el("div",null,"record"),display=catalog.display;
    const id=first(row,[spec.identity,...display.identity].filter(Boolean));
    const title=first(row,[spec.heading,...display.title].filter(Boolean))||
        (display.row_label_fields||[]).map(k=>row[k]).filter(v=>v!=null).join(" · ")||"#"+id;
    if(id!=null)d.append(link(id,title));else if(title!=="#undefined")d.append(el("strong",title));
    for(const k of display.preview_fields||[])if(row[k]!=null)d.append(prose(row[k]));
    if(id!=null&&(row[display.body_length]||0)>catalog.text_page_size)d.append(link(id,"Read complete text"));
    const meta=el("details",null,"metadata");meta.append(el("summary","Stored fields"),fields(row,[...(display.hidden_fields||[]),...display.identity,...display.title,...(display.preview_fields||[])]));d.append(meta);
    return d;
}
async function section(name,offset=0){
    const token=++detailVersion;
    if(!current)return;
    const c=current,host=$("section");c.tab=name;c.offset=offset;
    document.querySelectorAll(".tabs button").forEach(b=>b.setAttribute("aria-selected",String(b.dataset.section===name)));
    host.replaceChildren(el("p","Loading…","empty"));
    try{
        const r=await api("section",{id:c.navigation.open_id,section:name,offset});
        if(token!==detailVersion)return;host.replaceChildren();
        const spec=catalog.sections.find(x=>x.id===name)||{},shape=spec.shape||"auto";
        if(shape==="record")for(const row of r.items)host.append(fields(row));
        else if(shape==="text")for(const row of r.items)host.append(prose(row[catalog.display.body]));
        else if(shape==="records")for(const row of r.items)host.append(rowBox(row,spec));
        else host.append(JsonRenderer.render(r.items,{shape,tree:catalog.tree,links:catalog.links,onLink:id=>openRecord(id)}));
        if(!r.items.length)host.append(el("p","No records.","empty"));
        if(offset||r.more){
            const step=r.step||catalog.page_size,p=btn("← Previous",()=>section(name,Math.max(0,offset-step))),n=btn("Next →",()=>section(name,offset+step));
            p.disabled=!offset;n.disabled=!r.more;
            const tools=el("div",null,"tools");tools.append(p,n);host.append(tools);
        }
    }catch(e){if(token===detailVersion)fail(host,e)}
}
function overview(){
    if(!current)return;++detailVersion;
    current.tab="overview";document.querySelectorAll(".tabs button").forEach(b=>b.setAttribute("aria-selected",String(b.dataset.section==="overview")));
    const host=$("section"),r=current.record;host.replaceChildren();
    const display=catalog.display;
    if(r[display.body]!=null)host.append(prose(r[display.body]));
    if((r[display.body_length]||0)>catalog.text_page_size)host.append(btn("Read full text",()=>section(display.body_section)));
    host.append(fields(r,[display.body,...display.record_title,display.record_children]));
}
async function openRecord(id,revision=null,push=true){
    if(push&&current)trail.push({id:current.navigation.open_id});
    const token=++detailVersion,host=$("detail");host.replaceChildren(el("p","Loading record…","empty"));
    try{
        const d=await api("detail",{id,revision});
        if(token!==detailVersion)return;
        current=d;const r=d.record,h=el("div",null,"recordhead"),tools=el("div",null,"tools");
        if(trail.length)tools.append(btn("← Back",()=>openRecord(trail.pop().id,null,false)));
        const display=catalog.display,n=d.navigation,title=first(r,display.record_title)||"#"+id;
        if(r[display.record_parent]!=null)tools.append(btn("Parent",()=>openRecord(r[display.record_parent])));
        if(r[display.record_children]||r[catalog.tree.folder.field]===catalog.tree.folder.value)tools.append(btn("Browse contents",()=>choose(r[display.record_identity],title)));
        h.append(tools,el("h2",title),el("p","#"+n.id+" · "+human(n.type)+(n.revision!=null?" · revision "+n.revision:""),"muted"));
        const tabs=el("div",null,"tabs");
        for(const name of ["overview",...d.sections]){
            const b=btn(labels()[name]||human(name),()=>name==="overview"?overview():section(name));
            b.dataset.section=name;b.setAttribute("aria-selected","false");tabs.append(b);
        }
        h.append(tabs);const body=el("div",null,"tabbody");body.id="section";host.replaceChildren(h,body);overview();
        const dflt=catalog.display.default_section;if(dflt&&r[dflt.field]===dflt.value&&d.sections.includes(dflt.section))section(dflt.section);
        $("status").textContent="Read-only · object "+d.navigation.id;
    }catch(e){if(token===detailVersion)fail(host,e)}
}
$("prev").onclick=()=>{listOffset=Math.max(0,listOffset-catalog.page_size);loadList()};
$("next").onclick=()=>{if(listMore){listOffset+=catalog.page_size;loadList()}};
$("clear").onclick=()=>{$("search").value="";listOffset=0;loadList()};
$("search").oninput=()=>{clearTimeout(searchTimer);searchTimer=setTimeout(()=>{listOffset=0;loadList()},250)};
$("sources").onclick=()=>{++detailVersion;const h=$("detail");h.replaceChildren(el("h2","Data source"),prose(catalog.database),el("p","Configured local database; read-only."))};
(async()=>{try{
    catalog=await api("catalog");
    $("tree").append(btn("⌂ "+catalog.root,()=>choose(null,catalog.root),"navhome"));
    await treeBranch($("tree"));
    $("listing").hidden=false;choose(null,catalog.root);
    const p=new URLSearchParams(location.search);
    if(p.get("record")||p.get("id"))openRecord(p.get("id")||p.get("record"),p.get("revision"));
}catch(e){fail($("detail"),e)}})();
