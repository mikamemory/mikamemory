"use strict";

const contentBrowserActions=new WeakMap();
const contentBrowserControl=control=>contentBrowserActions.get(control.closest(".content-browser-page"));
function previousContentBrowserPage(control){return contentBrowserControl(control)?.previous();}
function nextContentBrowserPage(control){return contentBrowserControl(control)?.next();}
function clearContentBrowserFilter(control){return contentBrowserControl(control)?.clear();}
function filterContentBrowser(control){return contentBrowserControl(control)?.search();}
function showContentBrowserSources(control){return contentBrowserControl(control)?.sources();}
function showMemoryBrowserOverview(control){return contentBrowserControl(control)?.overview();}
function showMemoryBrowserTree(control){return contentBrowserControl(control)?.tree();}
function browseMemoryCollection(control){return contentBrowserControl(control)?.collection(control);}
async function mountContentBrowser(root,initialId=null){
const $=id=>root.querySelector("#"+id);
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=String(text);if(cls)n.className=cls;return n};
const btn=(text,fn,cls)=>{const b=el("button",text,cls);b.type="button";b.onclick=fn;return b};
const human=v=>String(v??"").replace(/_/g," ").replace(/^./,c=>c.toUpperCase());
const labels=()=>Object.fromEntries((catalog?.sections||[]).map(x=>[x.id,x.title]));
let catalog,parent=null,recordType=null,listOffset=0,listMore=false,current=null,trail=[],listVersion=0,detailVersion=0,searchTimer;
const home=$("browser-overview"),overviewButton=$("browser-overview-button"),treeButton=$("browser-tree-button");
const grid=home.parentElement;
const folderControls=new Map();
async function api(route,params={}){
    const routes={catalog:C.ROUTE.MEMORY_BROWSE_CATALOG,list:C.ROUTE.MEMORY_BROWSE_LIST,detail:C.ROUTE.MEMORY_BROWSE_DETAIL,section:C.ROUTE.MEMORY_BROWSE_SECTION};
    return call(routes[route],params);
}
function fail(host,e){host.replaceChildren(el("p",e.message,"error"));$("status").textContent=e.message}
function prose(value){return el("div",value??"No text recorded.","prose")}
function link(id,label){return btn(label||"#"+id,()=>openRecord(id),"plain")}
function fields(row,exclude=[]){
    return renderRecord(row,exclude,{links:catalog?.links||[],onLink:id=>openRecord(id)});
}
async function treeBranch(host,id=null,offset=0){
    try{
        const r=await api("list",{parent_id:id,folders:1,offset});
        for(const x of r.items){
            const d=el("details",null,"navgroup"),s=el("summary",x[catalog.tree.title]+(x[catalog.tree.hidden]?" (archive)":""));
            d.append(s);const sub=el("div",null,"treechildren");
            const folderId=x[catalog.tree.id];folderControls.set(folderId,s);
            s.onclick=()=>choose(folderId,x[catalog.tree.title]);
            d.append(sub);
            let loaded=false;
            d.ontoggle=()=>{if(d.open&&!loaded){loaded=true;treeBranch(sub,x[catalog.tree.id])}};
            host.append(d);
        }
        if(r.more){const m=btn("More folders",()=>{m.remove();treeBranch(host,id,offset+catalog.page_size)},"plain");host.append(m)}
    }catch(e){host.append(el("p",e.message,"error"))}
}
function display(mode){
    grid.dataset.browserView=mode;
    home.hidden=mode!=="overview";
    $("listing").hidden=mode!=="records";
    $("detail").hidden=mode==="overview";
}
function populateOverview(){
    const fmt=new Intl.NumberFormat();
    let populated=false;
    for(const group of home.querySelectorAll(".browser-collection")){
        let shown=false;
        for(const card of group.querySelectorAll("button[data-collection]")){
            const entry=catalog.collections[card.dataset.collection];
            card.hidden=!entry;
            if(entry){
                card.querySelector("[data-count]").textContent=fmt.format(entry.count);
                shown=true;
            }
        }
        group.hidden=!shown;populated||=shown;
    }
    $("browser-empty-overview").hidden=populated;
}
function showHome(focus=false){
    if(!catalog)return;
    clearTimeout(searchTimer);
    ++listVersion;++detailVersion;
    parent=recordType=current=null;trail=[];
    selectButton(folderControls.values(),b=>b===overviewButton);
    display("overview");
    $("status").textContent="Local read-only browser · Overview";
    home.scrollTop=0;
    if(focus)home.focus({preventScroll:true});
}
function selectTitle(title,collection){
    $("viewTitle").textContent=title;
    $("listSection").textContent=collection?"Collection":"Record tree";
    $("listHint").textContent=collection?"Find a record in this collection by title or ID.":parent==null?
        "Find stored records by title or ID, or open a folder.":"Direct contents; find by title or ID.";
}
function choose(id,title,{type=null,collection=false,focus=false}={}){
    if(!catalog)return;
    clearTimeout(searchTimer);
    parent=id;recordType=type;listOffset=0;$("search").value="";
    selectButton(folderControls.values(),b=>b===folderControls.get(id));
    display("records");selectTitle(title,collection);loadList();
    if(id!=null)openRecord(id);else {++detailVersion;current=null;trail=[];$("detail").replaceChildren(el("h2","Select a record","welcome"))}
    $("status").textContent="Local read-only browser · "+title;
    if(focus)$("search").focus();
}
async function loadList(){
    const token=++listVersion,host=$("list");host.replaceChildren(el("p","Loading…","empty"));
    $("prev").disabled=$("next").disabled=true;
    try{
        const r=await api("list",{parent_id:parent,record_type:recordType,q:$("search").value.trim(),offset:listOffset});
        if(token!==listVersion)return;host.replaceChildren();listMore=r.more;
        for(const x of r.items){
            const b=btn("",()=>x[catalog.tree.folder.field]===catalog.tree.folder.value||x[catalog.tree.children]?choose(x[catalog.tree.id],x[catalog.tree.title]):openRecord(x[catalog.tree.id]),"recorditem");
            b.dataset.recordId=String(x[catalog.tree.id]);b.append(el("strong",(x[catalog.tree.folder.field]===catalog.tree.folder.value?"▤ ":"")+x[catalog.tree.title]),el("small",human(x[catalog.tree.type])+" · #"+x[catalog.tree.id]));host.append(b)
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
    root.querySelectorAll(".tabs button").forEach(b=>b.setAttribute(C.ATTR.ARIA_CURRENT,b.dataset.section===name?C.TOKEN.PAGE:C.TYPE.FALSE));
    host.replaceChildren(el("p","Loading…","empty"));
    try{
        const r=await api("section",{id:c.navigation.open_id,section:name,offset});
        if(token!==detailVersion)return;host.replaceChildren();
        const spec=catalog.sections.find(x=>x.id===name)||{},shape=spec.shape||"auto";
        if(shape==="record")for(const row of r.items)host.append(fields(row));
        else if(shape==="text")for(const row of r.items)host.append(prose(row[catalog.display.body]));
        else if(shape==="records")for(const row of r.items)host.append(rowBox(row,spec));
        else host.append(present(r.items));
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
    current.tab="overview";root.querySelectorAll(".tabs button").forEach(b=>b.setAttribute(C.ATTR.ARIA_CURRENT,b.dataset.section==="overview"?C.TOKEN.PAGE:C.TYPE.FALSE));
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
        current=d;selectButton(root.querySelectorAll(".recorditem"),b=>b.dataset.recordId===String(d.navigation.record_id));const r=d.record,h=el("div",null,"recordhead"),tools=el("div",null,"tools");
        if(trail.length)tools.append(btn("← Back",()=>openRecord(trail.pop().id,null,false)));
        const display=catalog.display,n=d.navigation,title=first(r,display.record_title)||"#"+id;
        if(r[display.record_parent]!=null)tools.append(btn("Parent",()=>openRecord(r[display.record_parent])));
        if(r[display.record_children]||r[catalog.tree.folder.field]===catalog.tree.folder.value)tools.append(btn("Browse contents",()=>choose(r[display.record_identity],title)));
        h.append(tools,el("h2",title),el("p","#"+n.id+" · "+human(n.type)+(n.revision!=null?" · revision "+n.revision:""),"muted"));
        const tabs=el("div",null,"tabs");
        for(const name of ["overview",...d.sections]){
            const b=btn(labels()[name]||human(name),()=>name==="overview"?overview():section(name));
            b.dataset.section=name;b.setAttribute(C.ATTR.ARIA_CURRENT,C.TYPE.FALSE);tabs.append(b);
        }
        h.append(tabs);const body=el("div",null,"tabbody");body.id="section";host.replaceChildren(h,body);overview();
        const dflt=catalog.display.default_section;if(dflt&&r[dflt.field]===dflt.value&&d.sections.includes(dflt.section))section(dflt.section);
        $("status").textContent="Read-only · object "+d.navigation.id;
    }catch(e){if(token===detailVersion)fail(host,e)}
}
contentBrowserActions.set(root,{
    previous(){listOffset=Math.max(0,listOffset-catalog.page_size);return loadList()},
    next(){if(listMore){listOffset+=catalog.page_size;return loadList()}},
    clear(){$("search").value="";listOffset=0;return loadList()},
    search(){clearTimeout(searchTimer);searchTimer=setTimeout(()=>{listOffset=0;loadList()},250)},
    overview(){showHome(true)},
    tree(){choose(null,catalog.root)},
    collection(card){
        const entry=catalog.collections[card.dataset.collection];
        if(entry)choose(entry.folder_id??null,card.querySelector("[data-collection-title]").textContent,
            {type:entry.record_type??null,collection:true,focus:true});
    },
    sources(){
        if(!catalog)return;
        if(!home.hidden){display("sources");selectButton(folderControls.values(),()=>false)}
        ++detailVersion;const h=$("detail");h.replaceChildren(el("h2","Data source"),prose(catalog.database),el("p","Configured local database; read-only."))
    }
});
try{
    catalog=await api("catalog");
    folderControls.set("overview",overviewButton);
    folderControls.set(null,treeButton);
    overviewButton.disabled=treeButton.disabled=false;
    populateOverview();
    const folders=treeBranch($("tree"));
    if(initialId==null)showHome();
    else {choose(null,catalog.root);await openRecord(initialId)}
    await folders;
}catch(e){fail($("detail"),e)}
}

async function memoryContentBrowser(initialId=pendingBrowserId){
 pendingBrowserId=null;
 const root=await loadHtml(main,C.ASSET.MEMORY_CONTENT_BROWSER);
 await mountContentBrowser(root,initialId);
}
let pendingBrowserId=null;
async function openMemoryRecord(id){
 pendingBrowserId=id;
 await show(C.PAGE.MEMORY_CONTENT_BROWSER);
}
