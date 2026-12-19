"use strict";
/* Generic JSON presentation. Data and hints are inert; only trusted callers
   supply callbacks. No application routes, field exclusions or record limits. */
globalThis.JsonRenderer=(()=>{
    const obj=v=>v!==null&&typeof v==="object"&&!Array.isArray(v);
    const own=(v,k)=>Object.prototype.hasOwnProperty.call(v,k);
    const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=String(text);if(cls)n.className=cls;return n};
    const human=v=>String(v??"").replace(/_/g," ").replace(/^./,c=>c.toUpperCase());
    const button=(label,fn)=>{const b=el("button",label,"plain");b.type="button";b.onclick=fn;return b};
    const scalar=v=>v==null||typeof v!=="object";
    function label(k,labels){return own(labels,k)?labels[k]:human(k)}
    function childOptions(o){return {...o,shape:"auto",exclude:[],depth:(o.depth||0)+1}}
    function expandable(title,build,open=false){
        const d=el("details"),s=el("summary",title);d.append(s);let loaded=false;
        const load=()=>{if(!loaded){loaded=true;d.append(build())}};
        d.addEventListener("toggle",()=>{if(d.open)load()});
        if(open){d.open=true;load()}
        return d;
    }
    function render(data,options={}){
        const {shape="auto",exclude=[],links=[],onLink=null,canLink=null,labels={},depth=0,
               maxDepth=null,hideNull=false,expand=false}=options;
        const next=childOptions(options);
        if(maxDepth!==null&&depth>maxDepth)return el("div","Further nested data (display limit)","muted");
        if(data==null)return el("span","—","muted");
        if(typeof data!=="object")return el("span",typeof data==="boolean"?(data?"Yes":"No"):data,"json-scalar");
        if(Array.isArray(data)){
            if(!data.length)return el("p","No records.","empty");
            const host=el("div",null,"json-collection");
            const relation=options.tree===false?null:(options.tree||{id:"id",parent:"parent_id",title:"title"});
            const looksLikeTree=relation&&data.every(row=>obj(row)&&row[relation.id||"id"]!=null&&own(row,relation.parent||"parent_id"));
            if(shape==="tree"||(shape==="auto"&&looksLikeTree)){
                const {id="id",parent="parent_id",title="title"}=relation||{};
                const map=new Map(),children=new Map();
                for(const row of data){
                    if(!obj(row)||row[id]==null||!scalar(row[id])||map.has(row[id]))
                        return render(data,{...options,shape:"records"});
                    map.set(row[id],row);
                }
                for(const row of data){
                    const p=map.has(row[parent])?row[parent]:null;
                    if(!children.has(p))children.set(p,[]);
                    children.get(p).push(row);
                }
                // Identify components without recursively walking their entire depth.
                // Cycles and orphan components are rendered rather than discarded.
                const covered=new Set(),roots=[];
                function cover(row){
                    roots.push(row);const pending=[row];
                    while(pending.length){
                        const node=pending.pop(),key=node[id];
                        if(covered.has(key))continue;
                        covered.add(key);
                        for(const child of children.get(key)||[])pending.push(child);
                    }
                }
                for(const row of children.get(null)||[])cover(row);
                for(const row of data)if(!covered.has(row[id]))cover(row);
                function branch(row,ancestors=new Set(),level=0){
                    if(ancestors.has(row[id]))return el("div","Repeated node "+row[id],"muted");
                    if(maxDepth!==null&&depth+level>maxDepth)return el("div","Further nested data (display limit)","muted");
                    const seen=new Set(ancestors);seen.add(row[id]);
                    return expandable(row[title]??row[id],()=>{
                        const body=el("div",null,"tree-branch");
                        body.append(render(row,{...next,exclude:[...exclude,parent]}));
                        for(const child of children.get(row[id])||[])body.append(branch(child,seen,level+1));
                        return body;
                    },expand);
                }
                host.classList.add("json-tree");for(const row of roots)host.append(branch(row));
                return host;
            }
            if(shape!=="records"&&data.every(obj)&&(shape==="table"||data.every(row=>Object.values(row).every(scalar)))){
                const cols=[...new Set(data.flatMap(Object.keys))].filter(k=>!exclude.includes(k));
                const table=el("table",null,"json-table"),head=el("thead"),tr=el("tr");
                for(const k of cols){const th=el("th",label(k,labels));th.scope="col";tr.append(th)}
                head.append(tr);table.append(head);
                const body=el("tbody");
                for(const row of data){
                    const line=el("tr");
                    for(const k of cols){
                        const td=el("td");td.append(render(own(row,k)?row[k]:null,next));
                        if(onLink&&links.includes(k)&&row[k]!=null&&(!canLink||canLink(row[k],k,row)))td.append(button("Open",()=>onLink(row[k],k,row)));
                        line.append(td);
                    }
                    body.append(line);
                }
                table.append(body);host.append(table);return host;
            }
            for(const row of data){const item=el("div",null,"record");item.append(render(row,next));host.append(item)}
            return host;
        }
        const host=el("div",null,"json-record");
        for(const [k,v] of Object.entries(data)){
            if(exclude.includes(k)||(hideNull&&v==null))continue;
            const field=el("div",null,"field"),value=el("div",null,"value");
            if(v!==null&&typeof v==="object"){
                value.append(expandable(Array.isArray(v)?v.length+" items":"Fields",()=>render(v,next),expand));
            }else value.append(render(v,next));
            if(onLink&&links.includes(k)&&v!=null&&(!canLink||canLink(v,k,data)))value.append(button("Open",()=>onLink(v,k,data)));
            field.append(el("div",label(k,labels),"key"),value);host.append(field);
        }
        if(!host.children.length)host.append(el("p","No fields.","empty"));
        return host;
    }
    function form(spec,onSubmit){
        const host=el("form",null,"json-form");host.method="post";
        const fields=[],names=new Set();
        for(const field of spec.fields||[]){
            const name=field.name;
            if(typeof name!=="string"||!name||names.has(name))throw Error("Invalid or duplicate form field.");
            names.add(name);
            const kind=field.kind||"text",wrap=el("label",null,"form-field");
            wrap.append(el("span",field.label??human(name),"key"));
            let input;
            if(kind==="select"){
                input=el("select");
                for(const choice of field.choices||[]){
                    const opt=el("option",choice.label??choice.value);
                    opt.value=String(choice.value);input.append(opt);
                }
            }else if(kind==="textarea")input=el("textarea");
            else{
                input=el("input");
                if(!["text","number","checkbox","password","email","date","search","url"].includes(kind))throw Error("Unsupported control type.");
                input.type=kind;
            }
            input.name=name;
            if(kind==="checkbox")input.checked=Boolean(field.value);
            else if(field.value!=null)input.value=String(field.value);
            for(const k of ["required","disabled","readOnly"])if(field[k]===true)input[k]=true;
            for(const k of ["min","max","step","placeholder","maxLength"])if(field[k]!=null)input[k]=field[k];
            wrap.append(input);host.append(wrap);fields.push([field,input]);
        }
        const submit=el("button",spec.submitLabel||"Submit","primary");submit.type="submit";
        const status=el("div",null,"form-status");status.setAttribute("role","status");
        if(typeof onSubmit!=="function"){submit.disabled=true;status.textContent="No action handler supplied."}
        host.append(submit,status);
        host.addEventListener("submit",async e=>{
            e.preventDefault();if(!onSubmit||submit.disabled)return;
            const values=Object.fromEntries(fields.filter(([,input])=>!input.disabled).map(([field,input])=>[field.name,
                field.kind==="checkbox"?input.checked:field.kind==="number"?(input.value===""?null:input.valueAsNumber):input.value]));
            submit.disabled=true;status.textContent="";
            try{const result=await onSubmit(spec.action,values);
                if(result!==undefined)status.append(render(result));
            }catch(error){status.textContent=String(error?.message||error)}
            finally{submit.disabled=false}
        });
        return host;
    }
    // Declarative same-page GET navigation. Rules are supplied by the
    // trusted page model, never inferred from archived record contents.
    function navigation(spec,current=location.search,navigate=q=>{location.search=q}){
        const scalarParam=v=>typeof v==="string"||typeof v==="number"&&Number.isFinite(v)||typeof v==="boolean";
        const set=(q,k,v)=>{if(scalarParam(v))q.set(k,String(v));else q.delete(k)};
        const link=(value,key,row)=>{
            const rules=spec.links?.[key];
            if(!rules)return null;
            for(const rule of Array.isArray(rules)?rules:[rules]){
                if(!Object.entries(rule.when||{}).every(([k,v])=>row?.[k]===v))continue;
                if(!(rule.require||[]).every(k=>scalarParam(row?.[k])))continue;
                const q=new URLSearchParams();
                const previous=new URLSearchParams(current);
                for(const k of rule.keep||[])if(previous.has(k))q.set(k,previous.get(k));
                for(const [k,v] of Object.entries(rule.set||{}))set(q,k,v);
                for(const [k,field] of Object.entries(rule.fields||{}))set(q,k,row?.[field]);
                set(q,rule.param||key,value);
                return q.toString();
            }
            return null;
        };
        return {
            onLink:(value,key,row)=>{const q=link(value,key,row);if(q!==null)navigate(q)},
            onSubmit:(action,values)=>{
                const rule=spec.forms?.[action];if(!rule)throw Error("Unknown navigation action.");
                const q=new URLSearchParams();
                for(const [k,v] of Object.entries(rule.set||{}))set(q,k,v);
                for(const k of rule.fields||[])set(q,k,values[k]);
                navigate(q.toString());
            },
            canLink:(value,key,row)=>link(value,key,row)!==null
        };
    }
    function sections(specs,options={}){
        const host=el("div",null,"ui-sections"),nav=el("nav",null,"ui-tabs"),panel=el("section",null,"ui-panel");
        nav.setAttribute("aria-label","Sections");host.append(nav,panel);
        const show=index=>{
            [...nav.children].forEach((b,i)=>b.setAttribute("aria-pressed",String(index===i)));
            const spec=specs[index];panel.replaceChildren();
            if(spec.title!=null)panel.append(el("h2",spec.title));
            if(spec.description!=null)panel.append(el("p",spec.description,"muted"));
            if(spec.form)panel.append(form(spec.form,options.onSubmit));
            else panel.append(render(spec.data,{...options,...spec.options,shape:spec.shape||spec.options?.shape||"auto",onLink:options.onLink}));
        };
        specs.forEach((s,i)=>nav.append(button(s.title??human(s.id??i+1),()=>show(i))));
        if(specs.length)show(0);else panel.append(el("p","No sections.","empty"));
        return host;
    }
    function mount(root=document,options={}){
        for(const target of root.querySelectorAll("[data-json-view]")){
            try{target.replaceChildren(render(JSON.parse(target.dataset.jsonView)));target.removeAttribute("data-json-view")}
            catch(e){target.textContent="Unable to display record."}
        }
        for(const target of root.querySelectorAll("[data-ui-model]")){
            try{
                const model=JSON.parse(target.dataset.uiModel);
                const handlers=model.navigation?navigation(model.navigation,options.currentQuery,options.navigate):{};
                target.replaceChildren(sections(model.sections||[],{...options,...handlers}));
                target.removeAttribute("data-ui-model");
            }catch(e){target.textContent="Unable to display interface."}
        }
    }
    return {render,element:el,mount,form,sections,navigation};
})();
document.addEventListener("DOMContentLoaded",()=>JsonRenderer.mount(),{once:true});
