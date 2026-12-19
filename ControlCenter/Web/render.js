"use strict";

// Shared rendering for variable JSON data and the document template.
function disclosure(title,children,open=false){const d=node(C.TAG.DETAILS);d.open=open;add(d,node(C.TAG.SUMMARY,title),...children);return d;}
// Generic client-side JSON renderer. No transport or mutations.
const isRecord=v=>v!==null&&typeof v===C.TYPE.OBJECT&&!Array.isArray(v);
const displayKey=k=>k.replaceAll(C.FORMAT.UNDERSCORE,C.FORMAT.SPACE).replace(C.PATTERN.DISPLAY_WORD,c=>c.toUpperCase());
const scalarValue=v=>v===null||v===undefined?C.FORMAT.UNAVAILABLE:typeof v===C.TYPE.BOOLEAN?(v?C.TEXT.YES:C.TEXT.NO):String(v);

function lazyDisclosure(title,build){
 const d=node(C.TAG.DETAILS);d.append(node(C.TAG.SUMMARY,title));let mounted=false;
 d.addEventListener(C.EVENT.TOGGLE,()=>{if(d.open&&!mounted){mounted=true;d.append(build());}});
 return d;
}
function raw(data){return lazyDisclosure(C.TEXT.RAW_RESPONSE,()=>node(C.TAG.PRE,JSON.stringify(data,null,C.NUMBER.JSON_INDENT)));}
function recordTitle(r){return r.display_title||r.title||r.filename||r.name||r.relative_path||r.objective||r.keyword||null;}
function bodyKey(r){return docFields.find(k=>typeof r[k]===C.TYPE.STRING&&r[k].length>0);}
function messageShape(r){return (typeof r.role===C.TYPE.STRING||typeof r.speaker===C.TYPE.STRING)&&bodyKey(r)&&(C.FIELD.SEQUENCE in r||C.FIELD.POSITION in r||C.FIELD.TIMESTAMP in r);}
function renderMessage(r){
 const x=node(C.TAG.DIV,null,C.CLASS.MESSAGE_JSON_MESSAGE),k=bodyKey(r);
 add(x,node(C.TAG.STRONG,r.role||r.speaker),node(C.TAG.SMALL,[r.sequence??r.position,r.timestamp||r.created_utc].filter(v=>v!==null&&v!==undefined).join(C.FORMAT.MIDDLE_DOT)),node(C.TAG.P,r[k],C.CLASS.RECORD_BODY));
 x.append(lazyDisclosure(C.TEXT.METADATA,()=>present(Object.fromEntries(Object.entries(r).filter(([a])=>a!==k)))));
 return x;
}
function renderRecord(r,omit=[],opts={}){
 const box=node(C.TAG.DIV,null,C.CLASS.JSON_RECORD),dl=node(C.TAG.DL);
 for(const [k,v] of Object.entries(r)){
  if(omit.includes(k))continue;
  if(v!==null&&typeof v===C.TYPE.OBJECT)box.append(lazyDisclosure(displayKey(k)+(Array.isArray(v)?C.FORMAT.OPEN_COUNT+v.length+C.FORMAT.CLOSE_COUNT:C.FORMAT.EMPTY),()=>present(v)));
  else {const dd=node(C.TAG.DD);if(v!=null&&opts.links?.includes(k)&&opts.onLink)dd.append(button(String(v),()=>opts.onLink(v)));else dd.textContent=scalarValue(v);add(dl,node(C.TAG.DT,displayKey(k)),dd);}
 }
 if(dl.children.length)box.prepend(dl);
 return box;
}
function renderJsonDocument(r){
 const k=bodyKey(r),x=node(C.TAG.DIV,null,C.CLASS.JSON_DOCUMENT),title=recordTitle(r);
 if(title)x.append(node(C.TAG.H3,title));
 x.append(node(C.TAG.P,r[k],C.CLASS.RECORD_BODY));
 const omit=[k];if(title&&title===r.title)omit.push(C.FIELD.TITLE);
 if(Object.keys(r).some(a=>!omit.includes(a)))x.append(lazyDisclosure(C.TEXT.METADATA,()=>renderRecord(r,omit)));
 return x;
}
function columnsFor(rows){
 const counts=new Map();
 for(const r of rows)for(const [k,v] of Object.entries(r))if(v===null||[C.TYPE.STRING,C.TYPE.NUMBER,C.TYPE.BOOLEAN].includes(typeof v))counts.set(k,(counts.get(k)||0)+1);
 const preferred=[C.FIELD.TITLE,C.FIELD.DISPLAY_TITLE,C.FIELD.FILENAME,C.FIELD.NAME,C.FIELD.MODULE,C.FIELD.TOOL,C.FIELD.KEYWORD,C.FIELD.OBJECTIVE,C.FIELD.RELATIVE_PATH,C.FIELD.STATUS,C.FIELD.EFFECTIVE_STATUS,C.FIELD.KIND,C.FIELD.TYPE,C.FIELD.ROLE,C.FIELD.SPEAKER,C.FIELD.PROJECT,C.FIELD.FREQUENCY,C.FIELD.COUNT,C.FIELD.MESSAGE_COUNT,C.FIELD.BYTES,C.FIELD.DURATION_MS,C.FIELD.PORT,C.FIELD.REVISION,C.FIELD.CREATED_UTC,C.FIELD.MODIFIED_UTC,C.FIELD.STARTED_UTC,C.FIELD.DATE];
 const candidates=[...counts].filter(([k,n])=>n===rows.length&&!docFields.includes(k)&&k!==C.FIELD.EXCERPT&&k!==C.FIELD.SHA256&&!k.endsWith(C.FORMAT.ID_SUFFIX)&&!k.endsWith(C.FORMAT.CURSOR_SUFFIX)).map(([k])=>k);
 const ordered=[...preferred.filter(k=>candidates.includes(k)),...candidates.filter(k=>!preferred.includes(k))];
 return ordered.slice(0,C.NUMBER.MAX_TABLE_COLUMNS);
}
function rowDetails(r){return lazyDisclosure(C.TEXT.DETAILS,()=>present(r));}
function tablePage(rows,opts){
 const cols=columnsFor(rows);if(!cols.length){const b=node(C.TAG.DIV);for(const r of rows)b.append(lazyDisclosure(recordTitle(r)||C.TEXT.RECORD,()=>present(r)));return b;}
 const wrap=node(C.TAG.DIV,null,C.CLASS.JSON_TABLE_WRAP),t=node(C.TAG.TABLE,null,C.CLASS.JSON_TABLE),head=node(C.TAG.THEAD),tr=node(C.TAG.TR);
 for(const k of cols)tr.append(node(C.TAG.TH,displayKey(k)));
 head.append(tr);t.append(head);
 renderTable(t,rows.map(r=>cols.map((k,index)=>{
  const val=scalarValue(r[k]);
  return opts.onOpen&&index===0?button(val,()=>opts.onOpen(r)):node(C.TAG.SPAN,val,C.CLASS.JSON_CELL);
 })));
 expandableTableRows(t,index=>present(rows[index]));
 wrap.append(t);return wrap;
}
function searchPage(rows,opts){
 const x=node(C.TAG.DIV,null,C.CLASS.JSON_SEARCH);
 for(const r of rows){
  const card=node(C.TAG.SECTION,null,C.CLASS.JSON_RESULT),label=recordTitle(r)||C.TEXT.RESULT;
  card.append(opts.onOpen?button(label,()=>opts.onOpen(r)):node(C.TAG.H4,label));
  const subtitle=[r.project,r.section,r.type].filter(Boolean).join(C.FORMAT.MIDDLE_DOT);
  if(subtitle)card.append(node(C.TAG.SMALL,subtitle));
  if(r.excerpt!==undefined)card.append(node(C.TAG.P,r.excerpt));
  card.append(rowDetails(r));x.append(card);
 }
 return x;
}
function boundedCollection(rows,renderPage){
 const root=node(C.TAG.DIV,null,C.CLASS.JSON_COLLECTION),body=node(C.TAG.DIV),bar=node(C.TAG.DIV,null,C.CLASS.JSON_PAGEBAR);let offset=0;
 function draw(){
  const end=Math.min(rows.length,offset+C.NUMBER.RENDER_PAGE_SIZE);body.replaceChildren(renderPage(rows.slice(offset,end)));
  bar.replaceChildren(node(C.TAG.SMALL,(offset+1)+C.FORMAT.RANGE_DASH+end+C.FORMAT.OF+rows.length));
  if(offset>0)bar.append(button(C.TEXT.PREVIOUS_DISPLAYED_ROWS,()=>{offset=Math.max(0,offset-C.NUMBER.RENDER_PAGE_SIZE);draw();}));
  if(end<rows.length)bar.append(button(C.TEXT.NEXT_DISPLAYED_ROWS,()=>{offset=end;draw();}));
 }
 if(rows.length>C.NUMBER.RENDER_PAGE_SIZE)add(root,bar,body);else root.append(body);draw();return root;
}
function renderTree(rows,opts={}){
 // Only build a tree if parent references form a complete, acyclic forest.
 const identity=[C.FIELD.ITEM_ID,C.FIELD.ID,C.FIELD.PROJECT_ID,C.FIELD.RECORD_ID].find(k=>rows.every(r=>r[k]!==null&&r[k]!==undefined)&&new Set(rows.map(r=>r[k])).size===rows.length);
 const parent=[C.FIELD.PARENT_ID,C.FIELD.PARENT_PROJECT_ID,C.FIELD.PARENT_RECORD_ID].find(k=>rows.every(r=>Object.hasOwn(r,k)));
 if(!identity||!parent||rows.length>C.NUMBER.RENDER_PAGE_SIZE||!rows.some(r=>r[parent]!=null))return null;
 const byId=new Map(rows.map(r=>[r[identity],r])),children=new Map();
 for(const r of rows){let p=r[parent],seen=new Set([r[identity]]);while(p!=null){if(seen.has(p)||!byId.has(p))return null;seen.add(p);p=byId.get(p)[parent];}const k=r[parent]??null;if(!children.has(k))children.set(k,[]);children.get(k).push(r);}
 function branch(r){const b=node(C.TAG.DIV,null,C.CLASS.INDENT);b.append(lazyDisclosure(C.TEXT.DETAILS,()=>renderRecord(r)));for(const c of children.get(r[identity])||[])b.append(branch(c));return disclosure(recordTitle(r)||String(r[identity]),[b],r[parent]==null);}
 const x=node(C.TAG.DIV,null,C.CLASS.JSON_TREE);for(const r of children.get(null)||[])x.append(branch(r));return x;
}
function present(data,opts={}){
 if(Array.isArray(data)){
  if(!data.length)return node(C.TAG.P,C.TEXT.NO_ENTRIES,C.CLASS.MUTED);
  if(data.every(isRecord)){
   if(data.every(messageShape))return boundedCollection(data,rows=>{const b=node(C.TAG.DIV);for(const r of rows)b.append(renderMessage(r));return b;});
   if(opts.kind===C.TOKEN.SEARCH||data.some(r=>typeof r.excerpt===C.TYPE.STRING))return boundedCollection(data,rows=>searchPage(rows,opts));
   const tree=renderTree(data,opts);if(tree)return tree;
   return boundedCollection(data,rows=>tablePage(rows,opts));
  }
  return boundedCollection(data,rows=>{const ul=node(C.TAG.UL);for(const v of rows){const li=node(C.TAG.LI);li.append(v!==null&&typeof v===C.TYPE.OBJECT?present(v):node(C.TAG.SPAN,scalarValue(v)));ul.append(li);}return ul;});
 }
 if(isRecord(data)){
  if(messageShape(data))return renderMessage(data);
  if(bodyKey(data))return renderJsonDocument(data);
  // A result envelope has primary collections and secondary context/continuation.
  const primary=[C.FIELD.MATCHES,C.FIELD.ITEMS,C.FIELD.ROWS,C.FIELD.FILES,C.FIELD.ENTRIES,C.FIELD.ARCHIVED,C.FIELD.CONVERSATIONS,C.FIELD.MESSAGES,C.FIELD.TURNS,C.FIELD.PROMPTS,C.FIELD.TOPICS,C.FIELD.PROJECTS].filter(k=>Array.isArray(data[k]));
  if(primary.length){
   const b=node(C.TAG.DIV,null,C.CLASS.JSON_ENVELOPE);
   for(const k of primary){b.append(node(C.TAG.H3,displayKey(k)+C.FORMAT.OPEN_COUNT+data[k].length+C.FORMAT.CLOSE_COUNT),present(data[k],k===C.FIELD.MATCHES?{kind:C.TOKEN.SEARCH,onOpen:opts.onOpen}:{}));}
   for(const k of [C.FIELD.CONTENT_OVERVIEW,C.FIELD.NEARBY_KEYWORDS,C.FIELD.WORD_BENDING])if(data[k]!=null)b.append(lazyDisclosure(displayKey(k),()=>present(data[k])));
   const rest=Object.fromEntries(Object.entries(data).filter(([k])=>!primary.includes(k)&&![C.FIELD.CONTENT_OVERVIEW,C.FIELD.NEARBY_KEYWORDS,C.FIELD.WORD_BENDING].includes(k)));
   if(Object.keys(rest).length)b.append(lazyDisclosure(C.TEXT.RESPONSE_METADATA,()=>renderRecord(rest)));
   return b;
  }
  return renderRecord(data);
 }
 return node(C.TAG.P,scalarValue(data));
}
function renderSearchResponse(data,{onOpen,onNext}={}){
 const b=node(C.TAG.DIV);b.append(present(data,{onOpen}));
 if(onNext&&(data.next_page!=null||data.next_offset!=null||data.next_cursor!=null))b.append(button(C.TEXT.NEXT_RESULTS,()=>onNext(data)));
 b.append(raw(data));return b;
}


async function showDocument(title,data){
 const page=await loadHtml(main,C.ASSET.DOCUMENT);
 renderDocument(document.getElementById(C.DOCUMENT.TITLE),title);
 const content=document.getElementById(C.DOCUMENT.CONTENT),key=isRecord(data)?bodyKey(data):null;
 if(key)renderDocument(content,data[key]);
 else if(typeof data===C.TYPE.STRING)renderDocument(content,data);
 else content.append(present(data));
 const details=document.getElementById(C.DOCUMENT.RAW_DETAILS);
 setUnitRaw(details,data);
 return page;
}
