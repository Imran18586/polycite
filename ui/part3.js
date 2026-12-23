/* ================= left navigation ================= */
function renderNav(){
  const nav=$("#nav");nav.innerHTML="";
  const all=[...S.items.values()],live=all.filter(d=>!d._meta.deleted);
  const cur=(k,id)=>S.view.kind===k&&(id==null||S.view.id===id);
  const NI=(k,label,ic,count,id,extra={})=>{const n=el("div",{class:"ni","aria-current":String(cur(k,id)),role:"button",tabindex:"0",onclick:()=>{S.view={kind:k,id};S.sel.clear();renderNav();renderList();renderPane();refreshRibbon()},...extra},
    extra.tw||null,el("span",{html:icon(ic)}),el("span",{class:"lbl"},label),count!=null?el("span",{class:"cnt"},count):null);dropTarget(n,k==="col"?id:null,k);return n};
  nav.append(NI("all","My Library","lib",live.length),NI("starred","Starred","star",live.filter(d=>d._meta.starred).length),
    NI("recent","Added recently","clock",live.filter(d=>Date.now()/1000-d._meta.added<86400*14).length),
    NI("pdf","With PDF","pdf",live.filter(isPdf).length),NI("unfiled","Not in a folder","unfiled",live.filter(d=>!(d._meta.collections||[]).length).length));
  if(S.view.kind==="dups")nav.append(NI("dups","Duplicates","dup",(S.dupIds||new Set()).size));
  nav.append(NI("trash","Trash","trash",all.filter(d=>d._meta.deleted).length));
  nav.append(el("h5",{},"Folders",el("button",{title:"New folder","aria-label":"New folder",onclick:()=>newFolder()},"+")));
  const count=cid=>{const ids=new Set([cid,...descendants(cid)]);return live.filter(d=>(d._meta.collections||[]).some(c=>ids.has(c))).length};
  const tree=(parent,depth)=>S.cols.filter(c=>(c.parent||null)===parent).forEach(c=>{
    const kids=S.cols.some(x=>x.parent===c.id),open=S.open[c.id]!==false;
    const tw=el("span",{class:"tw",onclick:e=>{e.stopPropagation();S.open[c.id]=!open;renderNav()}},kids?(open?"▾":"▸"):"");
    const n=NI("col",c.name,"folder",count(c.id),c.id,{tw,style:`padding-left:${8+depth*14}px`,oncontextmenu:e=>{e.preventDefault();folderMenu(e,c)},ondblclick:()=>renameFolder(c)});
    nav.append(n);if(kids&&open)tree(c.id,depth+1)});
  tree(null,0);
  if(!S.cols.length)nav.append(el("div",{class:"muted small",style:"padding:2px 10px"},"Make folders for each thesis chapter, paper or project."));
  const tc={};live.forEach(d=>(d._meta.tags||[]).forEach(t=>tc[t]=(tc[t]||0)+1));
  const tags=Object.keys(tc).sort((a,b)=>a.localeCompare(b));
  nav.append(el("h5",{},"Tags",S.tags.size?el("button",{title:"Clear tag filter",onclick:()=>{S.tags.clear();renderNav();renderList()}},"×"):null));
  nav.append(el("div",{class:"tagcloud"},tags.length?tags.map(t=>el("span",{class:"tg",role:"button",tabindex:"0","aria-pressed":String(S.tags.has(t)),title:tc[t]+" references. Right-click to rename or delete.",
    onclick:()=>{S.tags.has(t)?S.tags.delete(t):S.tags.add(t);renderNav();renderList()},oncontextmenu:e=>{e.preventDefault();tagMenu(e,t)}},t)):el("span",{class:"muted small"},"No tags yet.")));
}
function dropTarget(n,cid,kind){
  n.addEventListener("dragover",e=>{if(e.dataTransfer.types.includes("text/x-polycite")&&(cid||kind==="trash")){e.preventDefault();n.classList.add("drop")}});
  n.addEventListener("dragleave",()=>n.classList.remove("drop"));
  n.addEventListener("drop",async e=>{const raw=e.dataTransfer.getData("text/x-polycite");n.classList.remove("drop");if(!raw)return;e.preventDefault();e.stopPropagation();const ids=JSON.parse(raw);
    if(kind==="trash"){await post("/api/items/trash",{ids});toast(`${ids.length} moved to the Trash.`)}
    else{await post("/api/file_into",{ids,collection:cid});toast(`${ids.length} reference(s) added to ${S.cols.find(c=>c.id===cid).name}.`)}reload()});
}

/* ================= reference list (virtual scrolling) ================= */
const COLS=[{k:"star",t:"★",w:34,fixed:1},{k:"title",t:"Title",w:170},{k:"creator",t:"Authors",w:150},{k:"year",t:"Year",w:56},
  {k:"source",t:"Journal / Publisher",w:200},{k:"type",t:"Type",w:96},{k:"att",t:"",w:46,fixed:1}];
const LS=(k,v)=>{try{if(v===undefined)return JSON.parse(localStorage.getItem(k)||"null");localStorage.setItem(k,JSON.stringify(v))}catch(e){return null}};
S.colW=LS("pc_colW")||{};S.colHide=new Set(LS("pc_colHide")||[]);S.listMode=LS("pc_listMode")||"auto";
let RH=32,GRID="",GRIDW=0,TWO=false,VIS=[];
const cw=c=>S.colW[c.k]||c.w,shownCols=()=>COLS.filter(c=>!S.colHide.has(c.k));
/* table rows when there is room; two-line rows (title, then authors · year · journal) when the list is narrow */
function layoutCols(){
  const w=$("#rows").clientWidth||700,was=TWO;
  const cols=shownCols(),need=cols.reduce((a,c)=>a+cw(c),0);
  TWO=S.listMode==="two"||(S.listMode==="auto"&&w<need);  // auto: two lines whenever the columns would not fit
  if(TWO){RH=66;GRID="34px minmax(0,1fr) 46px";GRIDW=0}
  else{RH=32;GRID=cols.map(c=>c.k==="title"?`minmax(${cw(c)}px,1fr)`:cw(c)+"px").join(" ");GRIDW=need}
  $("#rows").classList.toggle("two",TWO);return was!==TWO}
function renderHead(){
  const th=$("#thead");th.style.gridTemplateColumns=GRID;
  const sortBtn=c=>el("button",{class:"hs"+(S.sort.key===c.k?" on":""),onclick:e=>{e.stopPropagation();sortBy(c.k)}},c.t+(S.sort.key===c.k?(S.sort.dir>0?" ▲":" ▼"):""));
  if(TWO){th.replaceChildren(el("div",{title:"Starred"},"★"),el("div",{class:"hsort"},el("span",{class:"muted"},"Sort:"),...COLS.filter(c=>!c.fixed&&c.k!=="type").map(sortBtn)),el("div"));return}
  th.replaceChildren(...shownCols().map(c=>{const h=el("div",{title:c.k==="star"?"Starred":c.t?"Sort by "+c.t.toLowerCase()+". Drag the right edge to resize; right-click to choose columns.":"",onclick:()=>{if(c.k!=="star"&&c.k!=="att")sortBy(c.k)}},
      c.t+(S.sort.key===c.k?(S.sort.dir>0?" ▲":" ▼"):""));
    if(!c.fixed)h.append(el("span",{class:"rz",title:"Drag to resize · double-click to reset",onclick:e=>e.stopPropagation(),ondblclick:e=>{e.stopPropagation();delete S.colW[c.k];LS("pc_colW",S.colW);layoutCols();renderHead();paintRows()},
      onpointerdown:e=>{e.preventDefault();e.stopPropagation();const x0=e.clientX,w0=cw(c),t=e.currentTarget;t.setPointerCapture(e.pointerId);
        const mv=ev=>{S.colW[c.k]=Math.max(50,Math.round(w0+ev.clientX-x0));layoutCols();renderHead();paintRows()};
        const up=()=>{t.removeEventListener("pointermove",mv);t.removeEventListener("pointerup",up);LS("pc_colW",S.colW)};
        t.addEventListener("pointermove",mv);t.addEventListener("pointerup",up)}}));
    return h}));
  th.scrollLeft=$("#rows").scrollLeft}
function sortBy(k){S.sort={key:k,dir:S.sort.key===k?-S.sort.dir:(k==="added"?-1:1)};renderList()}
function colMenu(e){e.preventDefault();
  const tick=(on,t)=>(on?"✓  ":"     ")+t;
  ctx(e,[{label:"Columns"},...COLS.filter(c=>!c.fixed&&c.k!=="title").map(c=>[tick(!S.colHide.has(c.k),c.t),()=>{S.colHide.has(c.k)?S.colHide.delete(c.k):S.colHide.add(c.k);LS("pc_colHide",[...S.colHide]);renderList()}]),
    {label:"Rows"},[tick(S.listMode==="auto","Two lines when the columns do not fit"),()=>setMode("auto")],[tick(S.listMode==="two","Always two lines"),()=>setMode("two")],[tick(S.listMode==="one","Always one line (scroll sideways)"),()=>setMode("one")],
    ["Reset column widths",()=>{S.colW={};LS("pc_colW",{});renderList()}]])}
function setMode(m){S.listMode=m;LS("pc_listMode",m);renderList()}
$("#thead").addEventListener("contextmenu",colMenu);
function renderList(){
  const v=S.view,names={all:"My Library",starred:"Starred",recent:"Added recently",pdf:"With PDF",unfiled:"Not in a folder",trash:"Trash",dups:"Duplicates"};
  $("#listTitle").textContent=v.kind==="col"?(S.cols.find(c=>c.id===v.id)||{}).name||"Folder":names[v.kind];
  layoutCols();renderHead();
  VIS=visible();
  const total=[...S.items.values()].filter(inView).length;
  $("#cnt").textContent=VIS.length===total?`${total} reference${total===1?"":"s"}`:`${VIS.length} of ${total}`;
  const box=$("#rows");box.innerHTML="";
  if(!VIS.length){box.append(el("div",{class:"empty"},el("div",{},
    v.kind==="trash"?[el("b",{},"The Trash is empty")]:S.q||S.tags.size?[el("b",{},"Nothing matches"),"Try fewer words, or clear the tag filter."]:
    [el("b",{},S.items.size?"No references here yet":"Your library is empty"),"Add references by DOI, ISBN or title, drop PDF files here, or import a file from EndNote, Mendeley or Zotero.",el("br"),
     el("div",{class:"row2",style:"justify-content:center"},el("button",{class:"btn primary",onclick:()=>openOnline()},"Find & Add references"),el("button",{class:"btn",onclick:()=>$("#fPdf").click()},"Add PDFs"),el("button",{class:"btn",onclick:()=>$("#fImport").click()},"Import file…"))])));return}
  const spacer=el("div",{class:"listSpacer",style:`height:${VIS.length*RH}px;width:${GRIDW?GRIDW+"px":"1px"}`});box.append(spacer);paintRows();
}
function paintRows(){
  const box=$("#rows");
  const top=box.scrollTop,h=box.clientHeight||600,a=Math.max(0,Math.floor(top/RH)-10),b=Math.min(VIS.length,Math.ceil((top+h)/RH)+10);
  const frag=document.createDocumentFragment(),wid=GRIDW?`max(100%,${GRIDW}px)`:"100%";
  for(let i=a;i<b;i++){const d=VIS[i];
    const src=d["container-title"]||d.publisher||"",who=creators(d),yr=yearOf(d);
    const star=el("div",{class:"star"+(d._meta.starred?" on":""),title:d._meta.starred?"Unstar":"Star",onclick:e=>{e.stopPropagation();post("/api/items/star",{ids:[d.id],on:!d._meta.starred}).then(()=>{d._meta.starred=!d._meta.starred;paintRows();renderNav()})}},"★");
    const ic=el("div",{class:"ic"},isPdf(d)?el("span",{title:"Open the PDF",style:"cursor:pointer;color:var(--bad)",html:icon("pdf"),onclick:e=>{e.stopPropagation();openReader(d.id)}}):null,d._meta.notes?el("span",{title:d._meta.notes+" note(s)",html:icon("note")}):null);
    const cells=TWO?[star,el("div",{class:"two",title:[d.title,creators(d,30),yr,src].filter(Boolean).join("\n")},el("div",{class:"ttl"},d.title||"(no title)"),
        el("div",{class:"meta"},[who,yr].filter(Boolean).join(" · ")),src?el("div",{class:"meta src"},src):null),ic]
      :shownCols().map(c=>c.k==="star"?star:c.k==="att"?ic:c.k==="title"?el("div",{class:"ttl",title:d.title||""},d.title||"(no title)"):c.k==="creator"?el("div",{title:creators(d,30)},who)
        :c.k==="year"?el("div",{},yr):c.k==="source"?el("div",{title:src},src):el("div",{},S.types[d.type]||d.type||""));
    const r=el("div",{class:"row"+(S.sel.has(d.id)?" sel":""),style:`top:${i*RH}px;height:${RH}px;width:${wid};grid-template-columns:${GRID}`,"data-id":d.id,draggable:"true",role:"row","aria-selected":String(S.sel.has(d.id))},...cells);
    frag.append(r)}
  $$(".row",box).forEach(r=>r.remove());
  box.append(frag);
}
function syncSelection(){
  for(const row of $$("#rows .row")){
    const active=S.sel.has(+row.dataset.id);
    if(row.classList.contains("sel")===active)continue;
    row.classList.toggle("sel",active);
    row.setAttribute("aria-selected",String(active));
  }
}
let pendingListFrame=0,needLayout=false,needPaint=false;
function queueListFrame(resized){
  if(resized)needLayout=true;else needPaint=true;
  if(pendingListFrame)return;
  pendingListFrame=requestAnimationFrame(()=>{
    pendingListFrame=0;
    const box=$("#rows");if(!box||!box.clientWidth)return;
    if(needLayout){
      needLayout=false;
      const oldHeight=RH,position=box.scrollTop/oldHeight;
      const changed=layoutCols();
      if(changed){
        const spacer=$(".listSpacer",box);
        if(spacer){
          spacer.style.height=VIS.length*RH+"px";
          spacer.style.width=GRIDW?GRIDW+"px":"1px";
        }
        renderHead();
        box.scrollTop=Math.round(position*RH);
        needPaint=true;
      }
      const last=Math.min(VIS.length,Math.ceil((box.scrollTop+box.clientHeight)/RH));
      if(last&&!box.querySelector('[data-id="'+VIS[last-1].id+'"]'))needPaint=true;
    }
    $("#thead").scrollLeft=box.scrollLeft;
    if(needPaint){needPaint=false;paintRows()}
  })
}
$("#rows").addEventListener("scroll",()=>queueListFrame(false),{passive:true});
new ResizeObserver(()=>queueListFrame(true)).observe($("#rows"));
$("#rows").addEventListener("click",e=>{const r=e.target.closest(".row");if(!r)return;const id=+r.dataset.id;
  if(e.shiftKey&&S.anchor!=null){const ids=VIS.map(d=>d.id),a=ids.indexOf(S.anchor),b=ids.indexOf(id);if(!(e.ctrlKey||e.metaKey))S.sel.clear();ids.slice(Math.min(a,b),Math.max(a,b)+1).forEach(i=>S.sel.add(i))}
  else if(e.ctrlKey||e.metaKey){S.sel.has(id)?S.sel.delete(id):S.sel.add(id);S.anchor=id}else{if(S.sel.size===1&&S.sel.has(id))return;S.sel.clear();S.sel.add(id);S.anchor=id}
  syncSelection();renderPane();refreshRibbon()});
$("#rows").addEventListener("dblclick",e=>{const r=e.target.closest(".row");if(!r)return;const d=S.items.get(+r.dataset.id);if(isPdf(d))openReader(d.id);else{S.ptab="info";renderPane()}});
$("#rows").addEventListener("dragstart",e=>{const r=e.target.closest(".row");if(!r)return;const id=+r.dataset.id;if(!S.sel.has(id)){S.sel.clear();S.sel.add(id);syncSelection();renderPane()}
  e.dataTransfer.setData("text/x-polycite",JSON.stringify([...S.sel]));e.dataTransfer.effectAllowed="copyMove"});
$("#rows").addEventListener("contextmenu",e=>{const r=e.target.closest(".row");if(!r)return;e.preventDefault();const id=+r.dataset.id;if(!S.sel.has(id)){S.sel.clear();S.sel.add(id);S.anchor=id;syncSelection();renderPane();refreshRibbon()}itemMenu(e)});
$("#rows").addEventListener("keydown",e=>{
  if(!VIS.length)return;const ids=VIS.map(d=>d.id);let i=ids.indexOf(S.anchor);
  if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();i=Math.max(0,Math.min(ids.length-1,i+(e.key==="ArrowDown"?1:-1)));if(!e.shiftKey)S.sel.clear();S.sel.add(ids[i]);S.anchor=ids[i];
    const box=$("#rows");if(i*RH<box.scrollTop)box.scrollTop=i*RH;else if((i+1)*RH>box.scrollTop+box.clientHeight)box.scrollTop=(i+1)*RH-box.clientHeight;paintRows();renderPane();refreshRibbon()}
  else if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="a"){e.preventDefault();ids.forEach(x=>S.sel.add(x));paintRows();renderPane();refreshRibbon()}
  else if(e.key==="Delete"||e.key==="Backspace"){e.preventDefault();trashSel()}
  else if(e.key==="Enter"){const d=S.items.get(S.anchor);if(d&&isPdf(d))openReader(d.id)}});
let qT;$("#q").addEventListener("input",e=>{clearTimeout(qT);qT=setTimeout(()=>{S.q=e.target.value;renderList()},120)});
$("#scope").addEventListener("change",async e=>{S.scope=e.target.value;if(S.scope==="all"&&!S.noteText)S.noteText={};renderList()});

/* ================= item pane ================= */
const FIELDS={ // per type: [field, label]
 _:[["container-title","Source"],["volume","Volume"],["issue","Issue"],["page","Pages"],["publisher","Publisher"],["publisher-place","Place"],["DOI","DOI"],["URL","URL"]],
 "article-journal":[["container-title","Journal"],["container-title-short","Journal abbr."],["volume","Volume"],["issue","Issue"],["page","Pages"],["number","Article no."],["DOI","DOI"],["ISSN","ISSN"],["URL","URL"]],
 book:[["edition","Edition"],["publisher","Publisher"],["publisher-place","Place"],["collection-title","Series"],["number-of-pages","No. of pages"],["ISBN","ISBN"],["DOI","DOI"],["URL","URL"]],
 chapter:[["container-title","Book title"],["edition","Edition"],["page","Pages"],["publisher","Publisher"],["publisher-place","Place"],["collection-title","Series"],["ISBN","ISBN"],["DOI","DOI"],["URL","URL"]],
 "paper-conference":[["container-title","Proceedings"],["event-title","Conference"],["event-place","Conference place"],["page","Pages"],["publisher","Publisher"],["publisher-place","Place"],["DOI","DOI"],["ISBN","ISBN"],["URL","URL"]],
 thesis:[["genre","Thesis type"],["publisher","University"],["publisher-place","Place"],["number","Number"],["URL","URL"],["DOI","DOI"]],
 report:[["number","Report no."],["genre","Report type"],["publisher","Institution"],["publisher-place","Place"],["collection-title","Series"],["page","Pages"],["DOI","DOI"],["URL","URL"]],
 webpage:[["container-title","Website"],["publisher","Publisher"],["URL","URL"],["accessed","Accessed"]],
 "article-newspaper":[["container-title","Newspaper"],["page","Pages"],["publisher-place","Place"],["URL","URL"],["accessed","Accessed"]],
 "article-magazine":[["container-title","Magazine"],["volume","Volume"],["issue","Issue"],["page","Pages"],["URL","URL"]],
 dataset:[["publisher","Repository"],["version","Version"],["DOI","DOI"],["URL","URL"],["accessed","Accessed"]],
 manuscript:[["genre","Type"],["publisher","Archive / server"],["number","Number"],["DOI","DOI"],["URL","URL"]],
 software:[["version","Version"],["publisher","Publisher"],["URL","URL"],["DOI","DOI"]]};
const ROLES=[["author","Author"],["editor","Editor"],["translator","Translator"],["collection-editor","Series editor"]];
function dateText(dt){if(!dt)return"";if(dt.literal)return dt.literal;try{return dt["date-parts"][0].map((x,i)=>i?String(x).padStart(2,"0"):x).join("-")}catch(e){return""}}
function parseDateText(s){s=String(s||"").trim();if(!s)return null;let m=s.match(/^(\d{4})(?:[-/.](\d{1,2})(?:[-/.](\d{1,2}))?)?$/);if(m)return{"date-parts":[[+m[1],...[m[2],m[3]].filter(Boolean).map(Number)]]};
  m=s.match(/^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$/);if(m)return{"date-parts":[[+m[3],+m[2],+m[1]]]};return{literal:s}}
function renderPane(){
  const p=$("#pane");p.innerHTML="";
  const ids=[...S.sel].filter(i=>S.items.has(i));
  if(!ids.length){p.append(el("div",{class:"pbody",style:"display:grid;place-items:center;text-align:center;color:var(--text-3)"},el("div",{},el("b",{style:"display:block;font:700 16px var(--font-display);color:var(--text-2);margin-bottom:6px"},"No reference selected"),"Click a reference to see and edit its details, notes and PDF.")));return}
  if(ids.length>1){
    // Avoid synchronous citation formatting for every item after a bulk import or Select All.
    const preview=ids.length<=8;
    const h=preview?bibEntries(ids):null;
    p.append(el("div",{class:"pbody"},el("div",{class:"card"},el("h4",{},`${ids.length} references selected`),
      el("div",{class:"row2"},el("button",{class:"btn",onclick:copyCitation},"Copy citation"),el("button",{class:"btn",onclick:copyReference},"Copy references"),el("button",{class:"btn",onclick:copyPlaceholders},"Copy placeholders")),
      el("div",{class:"row2",style:"margin-top:6px"},el("button",{class:"btn",onclick:e=>addToFolderMenu(e.currentTarget)},"Add to folder…"),el("button",{class:"btn",onclick:tagSelected},"Add tag…"),ids.length<=8?el("button",{class:"btn",onclick:()=>mergeDialog(ids)},"Merge…"):null)),
      preview?el("div",{class:"card"},el("h4",{},"Citation"),el("div",{class:"cite",html:citeHTML(ids)})):null,
      preview?el("div",{class:"card"},el("h4",{},"Reference list"),el("div",{class:"cite",html:h.entries.join("")})):
        el("div",{class:"card"},el("p",{},"Choose one reference to see its details, or generate the full bibliography when you need it."),
          el("button",{class:"btn",onclick:()=>openBibliography({ids})},"Generate bibliography"))));return}
  const d=S.items.get(ids[0]);
  const tabs=[["info","Info"],["notes","Notes"+(d._meta.notes?` (${d._meta.notes})`:"")],["files","PDF & files"+((d._meta.files||[]).length?` (${d._meta.files.length})`:"")],["cite","Cite"]];
  p.append(el("div",{class:"ptabs",role:"tablist"},tabs.map(([k,t])=>el("button",{role:"tab","aria-selected":String(S.ptab===k),onclick:()=>{if(S.ptab!==k){S.ptab=k;renderPane()}}},t))));
  const body=el("div",{class:"pbody"});p.append(body);
  if(S.ptab==="notes")return paneNotes(body,d);if(S.ptab==="files")return paneFiles(body,d);if(S.ptab==="cite")return paneCite(body,d);
  paneInfo(body,d);
}
function paneInfo(body,d){
  if(d._meta.deleted)body.append(el("div",{class:"note warn",style:"margin-bottom:10px"},"This reference is in the Trash. ",el("button",{class:"linkbtn",onclick:async()=>{await post("/api/items/trash",{ids:[d.id],restore:true});reload()}},"Restore it")));
  const key="info:"+d.id,prev=drafts.get(key);
  const work=JSON.parse(JSON.stringify(prev?.data||d));delete work._meta;delete work.id;
  const mark=()=>{
    const data=collect(),extra=tagBox.querySelector("input")?.value||"",savedTags=[...tags];
    stage(key,{data,tags:savedTags,extra,save:async()=>{
      const tags=[...new Set([...savedTags,extra.trim()].filter(Boolean))];
      const j=await put("/api/items/"+d.id,{item:data,tags});
      j.item._meta={...S.items.get(d.id)?._meta,...j.item._meta,tags};
      S.items.set(d.id,j.item);renderList();renderNav()
    },done:()=>{saveBtn.disabled=true;if(S.sel.has(d.id)&&S.ptab==="info")renderPane()}});
    saveBtn.disabled=false;
  };
  const save=()=>saveOne(key);
  const saveBtn=el("button",{class:"btn primary",disabled:!prev,onclick:save},"Save");
  const inputs={};
  const F=(k,label,multi)=>{const v=k==="issued"||k==="accessed"?dateText(work[k]):work[k]??"";
    const grow=k==="title"||k==="container-title"||k==="publisher"||k==="event"||k==="collection-title";
    const fit=()=>fitGrow();
    const inp=grow?(()=>{const t=el("textarea",{class:"grow",rows:1,oninput:e=>{if(/\n/.test(e.target.value))e.target.value=e.target.value.replace(/\s*\n\s*/g," ");fit(e.target);mark()},onkeydown:e=>{if(e.key==="Enter"){e.preventDefault();e.target.blur()}}},v);fit(t);return t})()
      :multi?el("textarea",{rows:5,oninput:mark},v):el("input",{type:"text",value:v,oninput:mark,placeholder:k==="issued"?"2020 or 2020-05-03":k==="DOI"?"10.xxxx/…":""});inputs[k]=inp;
    return el("div",{class:"fld"},el("label",{},label),k==="DOI"&&v?el("div",{class:"row2",style:"flex-wrap:nowrap"},inp,el("button",{class:"btn",title:"Open the DOI in your browser",onclick:()=>window.open("https://doi.org/"+v)},"↗")):k==="URL"&&v?el("div",{class:"row2",style:"flex-wrap:nowrap"},inp,el("button",{class:"btn",title:"Open in browser",onclick:()=>{try{const u=new URL(v);if(/^https?:$/.test(u.protocol))return window.open(u.href,"_blank","noopener,noreferrer")}catch{}toast("Use a valid http or https link.")}},"↗")):inp)};
  const typeSel=el("select",{onchange:e=>{work.type=e.target.value;mark();renderPane()}},Object.entries(S.types).map(([k,t])=>{const o=el("option",{value:k},t);if(k===work.type)o.selected=true;return o}));
  const names=[];ROLES.forEach(([r])=>(work[r]||[]).forEach(n=>names.push({role:r,...n})));
  const nameBox=el("div",{});let allNames=names.length<=6;
  const drawNames=()=>{const shown=allNames?names:names.slice(0,3);
    nameBox.replaceChildren(...shown.map((n,i)=>{const lit=n.literal!=null;
    const role=el("select",{onchange:e=>{n.role=e.target.value;mark()}},ROLES.map(([r,t])=>{const o=el("option",{value:r},t);if(r===n.role)o.selected=true;return o}));
    const x=el("button",{class:"icon-x",title:"Remove",onclick:()=>{names.splice(i,1);drawNames();mark()}},"×");
    role.title="Role";
    return lit?el("div",{class:"namerow lit"},el("input",{value:n.literal,placeholder:"Organisation name",title:n.literal||"",oninput:e=>{n.literal=e.target.value;mark()}}),role,x)
      :el("div",{class:"namerow"},el("input",{value:n.family||"",placeholder:"Last name",title:[n.family,n.given].filter(Boolean).join(", "),oninput:e=>{n.family=e.target.value;mark()}}),el("input",{value:n.given||"",placeholder:"First name(s)",title:[n.family,n.given].filter(Boolean).join(", "),oninput:e=>{n.given=e.target.value;mark()}}),role,x)}),
    ...(allNames?[]:[el("button",{class:"linkbtn",style:"display:block;margin:0 0 4px",onclick:()=>{allNames=true;drawNames()}},`Show all ${names.length} names`)]),
    el("div",{class:"row2"},el("button",{class:"linkbtn",onclick:()=>{names.push({role:"author",family:"",given:""});drawNames()}},"+ person"),el("button",{class:"linkbtn",onclick:()=>{names.push({role:"author",literal:""});drawNames()}},"+ organisation")))};
  drawNames();
  const collect=()=>{const it={...work};
    for(const[k,inp]of Object.entries(inputs)){const v=inp.value.trim();if(k==="issued"||k==="accessed"){const dt=parseDateText(v);if(dt)it[k]=dt;else delete it[k]}else if(v)it[k]=v;else delete it[k]}
    ROLES.forEach(([r])=>delete it[r]);names.forEach(n=>{const{role,...rest}=n;const c={};for(const[k,v]of Object.entries(rest))if(String(v).trim())c[k]=String(v).trim();if(Object.keys(c).length)(it[role]=it[role]||[]).push(c)});
    return it};
  const tagBox=el("div",{});const tags=[...(prev?.tags||d._meta.tags||[])];let extraTag=prev?.extra||"";
  const drawTags=()=>tagBox.replaceChildren(...tags.map((t,i)=>el("span",{class:"chip"},t,el("button",{title:"Remove tag",onclick:async()=>{tags.splice(i,1);drawTags();mark()}},"×"))),
    el("input",{class:"in",style:"width:150px;height:26px",placeholder:"Add tag + Enter",value:extraTag,oninput:e=>{extraTag=e.target.value;mark()},onkeydown:async e=>{if(e.key==="Enter"&&e.target.value.trim()){tags.push(e.target.value.trim());extraTag="";drawTags();mark()}}}));
  drawTags();
  const flds=(FIELDS[work.type]||FIELDS._);
  body.append(
    el("div",{class:"fld"},el("label",{},"Type"),typeSel),F("title","Title",true),
    el("div",{class:"fld wide"},el("label",{},el("span",{},names.length>1?`Authors and editors (${names.length})`:"Authors"),el("span",{class:"muted small"},"Last name · First name(s) · Role")),nameBox),F("issued","Date"),
    ...flds.map(([k,l])=>F(k,l)),
    F("language","Language"),F("abstract","Abstract",true),F("note","Extra / note"),
    el("div",{class:"fld"},el("label",{},"Tags"),tagBox),
    el("div",{class:"row2",style:"justify-content:space-between;margin-top:10px"},el("span",{class:"muted small"},"Added "+new Date(d._meta.added*1000).toLocaleDateString()+" · record #"+d.id),
      el("div",{class:"row2"},d.DOI?el("button",{class:"btn",title:"Fill empty fields from the DOI",onclick:()=>refreshFromDOI(d)},"Update from DOI"):null,saveBtn)));
}
async function refreshFromDOI(d){if(!await saveOne("info:"+d.id))return;d=S.items.get(d.id);if(!d?.DOI)return;try{const j=await busy("Looking up "+d.DOI,()=>post("/api/lookup",{q:d.DOI}));const n=j.items[0];if(!n)throw Error("No DOI match found.");if(drafts.has("info:"+d.id))throw Error("Reference changed. Save and retry.");const it={...n};for(const[k,v]of Object.entries(d))if(!k.startsWith("_")&&k!=="id"&&v&&(!Array.isArray(v)||v.length))it[k]=v;
  await put("/api/items/"+d.id,{item:it});await reload();toast("Updated from the DOI.")}catch(e){toast(e.message,5000)}}
async function paneNotes(body,d){
  const j=await api("/api/notes/"+d.id);
  const keyOf=n=>"note:"+d.id+":"+(n?.id||"new");
  function editor(n){
    const key=keyOf(n),v=drafts.get(key)?.data||n||{};
    const ta=el("textarea",{class:"in",rows:6,placeholder:"Write a note, quote or research idea…"},v.html||"");
    const tg=tagInput(v.tags||[]);
    const mark=()=>{
      const data={item_id:d.id,id:n?.id||drafts.get(key)?.data.id,html:ta.value,tags:tg.get()};
      if(!n&&!data.html&&!data.tags.length){forget(key);return}
      stage(key,{data,save:async()=>{
        if(!data.html.trim())throw Error("Enter note text or cancel the note.");
        const r=await post("/api/notes",data);
        data.id=r.id;
        if(drafts.has(key))drafts.get(key).data.id=r.id;
        const current=S.items.get(d.id);if(current)current._meta.notes=r.notes.length;
      },done:()=>{if(S.sel.has(d.id)&&S.ptab==="notes")renderPane();paintRows()}});
    };
    ta.oninput=tg.el.oninput=mark;
    return el("div",{class:"card"},el("h4",{},n?"Edit note":"New note"),ta,tg.el,
      el("div",{class:"row2",style:"justify-content:flex-end;margin-top:8px"},
        el("button",{class:"btn",onclick:()=>{if(writing.has(key))return;forget(key);renderPane()}},"Cancel"),
        el("button",{class:"btn primary",onclick:()=>{if(!drafts.has(key))mark();saveOne(key)}},n?"Save":"Add note")))
  }
  body.append(editor(null));
  if(!j.notes.length)body.append(el("p",{class:"muted small"},"No saved notes yet. You can also make notes from PDF highlights."));
  for(const n of j.notes.slice().reverse()){
    if(drafts.has(keyOf(n))){body.append(editor(n));continue}
    const box=el("div",{class:"noteitem"},el("div",{class:"meta"},new Date(n.modified*1000).toLocaleString(),
      el("span",{},el("button",{class:"linkbtn",onclick:()=>{const ed=editor(n);box.replaceWith(ed);ed.querySelector("textarea").focus()}},"Edit")," · ",
      el("button",{class:"linkbtn",onclick:()=>copyText(n.html,"Note copied.")},"Copy")," · ",
      el("button",{class:"linkbtn",style:"color:var(--bad)",onclick:async()=>{if(!confirm("Delete this note?"))return;await del("/api/notes/"+n.id);d._meta.notes=Math.max(0,(d._meta.notes||1)-1);renderPane();paintRows()}},"Delete"))),tagChips(n.tags),el("div",{class:"body"},n.html));
    body.append(box)
  }
}
function paneFiles(body,d){
  const files=d._meta.files||[];
  body.append(el("div",{class:"row2",style:"margin-bottom:10px"},el("button",{class:"btn primary",onclick:()=>{S.attachTo=d.id;$("#fAttach").click()}},"Attach file…"),files.some(f=>f.pdf)?el("button",{class:"btn",title:"Read the DOI or title from the PDF and fill in the details",onclick:async()=>{try{const j=await busy("Reading the PDF",()=>post("/api/recognise/"+d.id));toast("Details filled in ("+j.how+").");reload()}catch(e){toast(e.message,5000)}}},"Recognise PDF"):null));
  if(!files.length)body.append(el("div",{class:"note"},"No files yet. Attach the PDF of this reference, or drop a PDF onto the reference in the list."));
  files.forEach(f=>body.append(el("div",{class:"file"},el("span",{html:icon(f.pdf?"pdf":"clip"),style:"display:contents"}),el("span",{title:f.title},f.title),
    f.pdf?el("button",{class:"btn",onclick:()=>openReader(d.id,f.id)},"Read & highlight"):null,
    el("button",{class:"btn",title:"Open with your usual program",onclick:()=>post(`/api/file/${f.id}/open`).catch(e=>toast(e.message))},"Open"),
    el("button",{class:"icon-x",title:"Remove this file",onclick:async()=>{if(!confirm("Remove "+f.title+" from this reference? The file is deleted from the library folder."))return;await del("/api/file/"+f.id);reload()}},"×"))));
  body.append(el("p",{class:"muted small",style:"margin-top:10px"},"Files are copied into your library folder, so they stay with the reference even if you move the original."));
}
function paneCite(body,d){
  if(!CP.engine){body.append(el("p",{class:"muted"},"Loading the citation style…"));return}
  const loc=el("input",{class:"in",placeholder:"page, e.g. 45 or 12-14",style:"width:170px"});
  const out=el("div",{});
  const draw=()=>{const L=loc.value.trim();const cit=citeHTML([d.id],L?{locator:L,label:"page"}:{}),nar=CP.note?"":citeHTML([d.id],{authorOnly:true})+" "+citeHTML([d.id],L?{locator:L,label:"page",suppress:true}:{suppress:true});const b=bibEntries([d.id]);
    out.replaceChildren(
      el("div",{class:"card"},el("h4",{},CP.note?"Footnote":"In-text citation",el("button",{class:"btn",onclick:()=>copyRich(cit,"Citation copied")},"Copy")),el("div",{class:"cite",html:cit})),
      !CP.note?el("div",{class:"card"},el("h4",{},"Narrative citation",el("button",{class:"btn",onclick:()=>copyRich(nar,"Citation copied")},"Copy")),el("div",{class:"cite",html:nar})):null,
      el("div",{class:"card"},el("h4",{},"Reference list entry",el("button",{class:"btn",onclick:()=>copyRich(b.entries.join(""),"Reference copied")},"Copy")),el("div",{class:"cite",html:b.entries.join("")})),
      el("div",{class:"card"},el("h4",{},"Word placeholder",el("button",{class:"btn",onclick:()=>copyText(placeholder(d),"Placeholder copied. Paste it into your Word document.")},"Copy")),el("pre",{class:"ph"},placeholder(d)),
        el("p",{class:"muted small"},"Type or paste placeholders while you write; Format Word Document turns them into citations in any style.")))};
  loc.oninput=draw;
  body.append(el("div",{class:"row2",style:"margin-bottom:10px;justify-content:space-between"},el("button",{class:"stylebtn",onclick:()=>openStyles()},CP.info.title),el("label",{class:"muted small"},"Page ",loc)),out);draw();
}

/* ================= actions ================= */
async function addItems(items,label){
  const col=S.view.kind==="col"?S.view.id:null;
  const j=await post("/api/items",{items,collection:col});await reload();S.sel=new Set(j.ids);S.anchor=j.ids[0];S.ptab="info";renderList();renderPane();refreshRibbon();
  const i=VIS.findIndex(d=>d.id===j.ids[0]);if(i>=0)$("#rows").scrollTop=Math.max(0,i*RH-80);toast(label||`${j.ids.length} reference(s) added.`)}
function openLookup(q){return openOnline(q)}
function openLookupOld(){
  const inp=el("textarea",{class:"in",rows:3,placeholder:"10.1016/j.jbusres.2020.01.001\n9781544396408\nor a title: Partial least squares structural equation modeling"});
  const out=el("div",{style:"margin-top:12px"});
  const go=async()=>{const lines=inp.value.split(/\n+/).map(s=>s.trim()).filter(Boolean);if(!lines.length)return;out.replaceChildren(el("div",{class:"note"},"Looking up…"));
    const found=[],failed=[],choose=[];
    for(const q of lines){try{const j=await post("/api/lookup",{q});if(j.choose)choose.push({q,items:j.items});else found.push(...j.items)}catch(e){failed.push(q+": "+e.message)}}
    if(found.length)await addItems(found,`${found.length} reference(s) added.`);
    out.replaceChildren(...failed.map(f=>el("div",{class:"note warn"},f)));
    choose.forEach(c=>out.append(el("div",{class:"card"},el("h4",{},`Results for "${c.q}"`),...c.items.map(it=>el("div",{class:"row2",style:"justify-content:space-between;flex-wrap:nowrap;padding:6px 0;border-bottom:1px solid var(--line)"},
      el("div",{class:"small"},el("b",{},it.title),el("br"),creators(it),", ",yearOf(it),it["container-title"]?" · "+it["container-title"]:"",it.DOI?el("span",{class:"muted"}," · doi "+it.DOI):""),
      el("button",{class:"btn primary",onclick:async e=>{e.target.disabled=true;delete it._score;await addItems([it]);e.target.textContent="Added"}},"Add"))))));
    if(found.length&&!failed.length&&!choose.length)WM.close("lookup")};
  inp.addEventListener("keydown",e=>{if(e.key==="Enter"&&(e.ctrlKey||!e.shiftKey)&&!inp.value.includes("\n")){e.preventDefault();go()}});
  WM.open("lookup","Add by DOI, ISBN, PubMed ID or Title",()=>({el:el("div",{},el("p",{class:"muted small",style:"margin-bottom:8px"},"Paste one identifier per line: DOI, ISBN, PubMed ID, arXiv ID, or a title (you then pick the right result). PolyCite fetches the full details from Crossref, PubMed, arXiv and Open Library."),inp,el("div",{class:"row2",style:"justify-content:flex-end;margin-top:8px"},el("button",{class:"btn primary",onclick:go},"Add")),out)}),{w:640,h:480});
  setTimeout(()=>inp.focus(),30);
}
async function newManual(){await addItems([{type:"article-journal",title:"New reference"}],"New reference added: fill in its details on the right.");setTimeout(()=>{const t=$("#pane textarea");if(t){t.focus();t.select()}},50)}
$("#fImport").onchange=async e=>{const fs=[...e.target.files];e.target.value="";for(const f of fs)await importFile(f)};
async function importFile(f){const fd=new FormData();fd.append("file",f);if(S.view.kind==="col")fd.append("collection",S.view.id);
  try{const j=await busy("Importing "+f.name,()=>api("/api/import",{method:"POST",body:fd}));await reload();S.sel=new Set(j.ids);renderList();renderPane();refreshRibbon();
    toast(`${j.ids.length} reference(s) imported from ${j.kind}`+(j.attached?`, ${j.attached} PDF(s) attached`:"")+". Use Find Duplicates if some were already in your library.",6500)}catch(e){toast(f.name+": "+e.message,6000)}}
$("#fPdf").onchange=e=>{const fs=[...e.target.files];e.target.value="";if(!fs.length){S.readAfterImport=false;return}importPdfs(fs)};
async function importPdfs(fs){if(!fs.length)return;const fd=new FormData();fs.forEach(f=>fd.append("file",f));if(S.view.kind==="col")fd.append("collection",S.view.id);
  try{const j=await busy(`Reading ${fs.length} PDF${fs.length>1?"s":""}`,()=>api("/api/pdf_import",{method:"POST",body:fd}));await reload();S.sel=new Set(j.results.map(r=>r.id));renderList();renderPane();refreshRibbon();
    const bad=j.results.filter(r=>!r.recognised);
    toast(`${j.results.length} PDF(s) added`+(bad.length?`; ${bad.length} could not be recognised: check their details, or use Update from DOI.`:", details filled in."),7000);
    if(S.readAfterImport&&j.results.length)openReader(j.results[0].id)}catch(e){toast(e.message,6000)}finally{S.readAfterImport=false}}
$("#fAttach").onchange=async e=>{const fs=[...e.target.files];e.target.value="";if(!fs.length||!S.attachTo)return;const fd=new FormData();fs.forEach(f=>fd.append("file",f));
  await api("/api/files/"+S.attachTo,{method:"POST",body:fd});await reload();toast(`${fs.length} file(s) attached.`)};
function askName(title,val,cb,label="Name"){const inp=el("input",{class:"in",value:val||""});
  WM.open("ask",title,()=>({el:el("form",{onsubmit:e=>{e.preventDefault();WM.close("ask");cb(inp.value)}},el("label",{class:"muted small"},label),inp,el("div",{class:"row2",style:"justify-content:flex-end;margin-top:12px"},el("button",{type:"button",class:"btn",onclick:()=>WM.close("ask")},"Cancel"),el("button",{class:"btn primary"},"OK")))}),{w:400,h:220});
  setTimeout(()=>{inp.focus();inp.select()},30)}
function newFolder(parent){askName(parent?"New subfolder":"New folder","",async n=>{if(!n.trim())return;const j=await post("/api/collections",{name:n,parent:parent||null});S.cols=j.collections;if(S.sel.size&&confirm(`Add the ${S.sel.size} selected reference(s) to "${n}"?`)){await post("/api/file_into",{ids:[...S.sel],collection:j.id})}if(parent)S.open[parent]=true;reload()})}
function renameFolder(c){askName("Rename folder",c.name,async n=>{if(!n.trim())return;await put("/api/collections/"+c.id,{name:n});reload()})}
function folderMenu(e,c){ctx(e,[["Rename…",()=>renameFolder(c)],["New subfolder…",()=>newFolder(c.id)],["Reference list of this folder",()=>openBibliography({folder:c.id})],["Export this folder…",()=>exportMenu(null,{folder:c.id},e)],"-",["Delete folder",async()=>{if(!confirm(`Delete the folder "${c.name}"? The references stay in your library.`))return;await del("/api/collections/"+c.id);if(S.view.id===c.id)S.view={kind:"all"};reload()},"danger"]])}
function tagMenu(e,t){ctx(e,[["Rename tag…",()=>askName("Rename tag",t,async n=>{if(!n.trim())return;await post("/api/tags",{action:"rename",old:t,new:n});S.tags.delete(t);reload()})],["Delete tag",async()=>{if(!confirm(`Remove the tag "${t}" from every reference?`))return;await post("/api/tags",{action:"delete",tag:t});S.tags.delete(t);reload()},"danger"]])}
function addToFolderMenu(anchor){if(!S.sel.size)return;const r=anchor.getBoundingClientRect();const ids=[...S.sel];
  const items=S.cols.length?S.cols.map(c=>[c.name,async()=>{await post("/api/file_into",{ids,collection:c.id});toast(`Added to ${c.name}.`);reload()}]):[{label:"No folders yet"}];
  ctx({clientX:r.left,clientY:r.bottom+2},[...items,"-",["New folder…",()=>newFolder()],...(S.view.kind==="col"?[["Remove from this folder",async()=>{await post("/api/file_into",{ids,collection:S.view.id,remove:true});reload()}]]:[])])}
async function tagSelected(){if(!await saveAll())return;if(!S.sel.size)return;askName("Add a tag to "+S.sel.size+" reference(s)","",async t=>{if(!t.trim())return;await post("/api/tags",{action:"add",ids:[...S.sel],tag:t});reload()},"Tag")}
async function trashSel(){if(!await saveAll())return;if(!S.sel.size)return;const ids=[...S.sel];
  if(S.view.kind==="trash"){if(!confirm(`Delete ${ids.length} reference(s) forever, with their notes and files?`))return;await post("/api/items/purge",{ids})}
  else{await post("/api/items/trash",{ids});toast(`${ids.length} moved to the Trash. Open the Trash to restore.`)}S.sel.clear();reload()}
function itemMenu(e){const ids=[...S.sel],one=ids.length===1?S.items.get(ids[0]):null,tr=S.view.kind==="trash";
  ctx(e,tr?[["Restore",async()=>{await post("/api/items/trash",{ids,restore:true});reload()}],["Delete forever",()=>trashSel(),"danger"],"-",["Empty the Trash",async()=>{if(!confirm("Delete everything in the Trash forever?"))return;if(!await saveAll())return;await post("/api/trash/empty");reload()},"danger"]]:[
    ["Copy citation",copyCitation],["Copy reference",copyReference],["Copy Word placeholder",copyPlaceholders],"-",
    ...(one&&isPdf(one)?[["Read PDF",()=>openReader(one.id)]]:[]),...(one?[["Attach file…",()=>{S.attachTo=one.id;$("#fAttach").click()}]]:[]),
    ["Add to folder…",()=>addToFolderMenu(e.target)],["Add tag…",tagSelected],["Star",async()=>{await post("/api/items/star",{ids,on:true});reload()}],
    ...(ids.length>1&&ids.length<=8?[["Merge as duplicates…",()=>mergeDialog(ids)]]:[]),...(S.view.kind==="col"?[["Remove from this folder",async()=>{await post("/api/file_into",{ids,collection:S.view.id,remove:true});reload()}]]:[]),
    "-",["Reference list of selection",()=>openBibliography({ids})],["Export selection…",()=>exportMenu(null,{ids},e)],"-",["Move to Trash",trashSel,"danger"]])}
async function copyCitation(){if(drafts.size&&!await saveAll())return;const ids=[...S.sel];if(!ids.length)return;copyRich(citeHTML(sortByList(ids)),CP.note?"Footnote copied":"Citation copied")}
async function copyReference(){if(drafts.size&&!await saveAll())return;const ids=[...S.sel];if(!ids.length)return;copyRich(bibEntries(ids).entries.join(""),"Reference(s) copied")}
async function copyPlaceholders(){if(drafts.size&&!await saveAll())return;const ids=sortByList([...S.sel]);if(!ids.length)return;const ds=ids.map(i=>S.items.get(i));const t=ds.length===1?placeholder(ds[0]):"{"+ds.map(d=>placeholder(d).slice(1,-1)).join("; ")+"}";copyText(t,"Placeholder copied. Paste it into Word where the citation goes.")}
const sortByList=ids=>VIS.map(d=>d.id).filter(i=>ids.includes(i)).concat(ids.filter(i=>!VIS.some(d=>d.id===i)));
function exportMenu(anchor,scope,ev){const r=anchor?anchor.getBoundingClientRect():null;const pos=anchor?{clientX:r.left,clientY:r.bottom+2}:ev;
  const ids=scope&&scope.ids?scope.ids:scope&&scope.folder?[...S.items.values()].filter(d=>!d._meta.deleted&&(d._meta.collections||[]).some(c=>[scope.folder,...descendants(scope.folder)].includes(c))).map(d=>d.id):S.sel.size?[...S.sel]:[];
  const what=ids.length?`${ids.length} reference(s)`:"the whole library";
  const go=async fmt=>{if(!await saveAll())return;try{const j=await post("/api/export?save=1",{format:fmt,ids,name:ids.length?"PolyCite export":"PolyCite library"});status("Saved: "+j.path);toast("Saved in Downloads: "+j.path.split(/[\\/]/).pop(),6000)}catch(e){toast(e.message)}};
  ctx(pos,[{label:"Export "+what},["RIS (EndNote, Mendeley, Zotero)",()=>go("ris")],["BibTeX (LaTeX, Overleaf, JabRef)",()=>go("bibtex")],["CSL-JSON (Zotero, Pandoc)",()=>go("csljson")]])}
async function backupLib(){if(!await saveAll())return;try{const j=await busy("Backing up the library",()=>post("/api/backup"));toast("Backup saved in Downloads: "+j.path.split(/[\\/]/).pop(),6000)}catch(e){toast(e.message)}}

/* ================= duplicates ================= */
async function findDuplicates(){if(!await saveAll())return;
  const j=await busy("Looking for duplicates",()=>api("/api/duplicates"));
  if(!j.groups.length){toast("No duplicates found.");return}
  S.dupIds=new Set(j.groups.flat());
  WM.open("dups",`Duplicates: ${j.groups.length} group(s)`,()=>({el:el("div",{},el("p",{class:"muted small",style:"margin-bottom:10px"},"Same DOI, or nearly the same title, year and first author. Merging keeps the most complete record, fills its empty fields from the others, and moves their notes, files, tags and folders to it."),
    ...j.groups.map(g=>{const ds=g.map(i=>S.items.get(i)).filter(Boolean);let keep=ds[0].id;
      return el("div",{class:"card"},el("table",{class:"t"},el("tbody",{},ds.map(d=>el("tr",{},el("td",{style:"width:28px"},el("input",{type:"radio",name:"k"+g[0],checked:d.id===keep?"":null,onchange:()=>keep=d.id,title:"Keep this one"})),
        el("td",{},el("b",{},d.title||""),el("div",{class:"muted small"},creators(d)," · ",yearOf(d)," · ",d["container-title"]||d.publisher||""," · #",d.id,d.DOI?" · doi "+d.DOI:"",isPdf(d)?" · PDF":"")))))),
        el("div",{class:"row2",style:"justify-content:flex-end;margin-top:6px"},el("button",{class:"btn",onclick:e=>{e.target.closest(".card").remove()}},"Not duplicates"),el("button",{class:"btn primary",onclick:async e=>{await post("/api/merge",{ids:g,keep});e.target.closest(".card").remove();reload()}},"Merge")))}))}),{w:780,h:560});
  S.view={kind:"dups"};reload();
}
async function mergeDialog(ids){if(!await saveAll())return;const ds=ids.map(i=>S.items.get(i));let keep=ds[0].id;
  WM.open("merge","Merge references",()=>({el:el("div",{},el("p",{class:"muted small"},"Choose the record to keep. Empty fields are filled from the others; notes, files, tags and folders are moved to it."),
    el("table",{class:"t",style:"margin-top:8px"},el("tbody",{},ds.map(d=>el("tr",{},el("td",{},el("input",{type:"radio",name:"mk",checked:d.id===keep?"":null,onchange:()=>keep=d.id})),el("td",{},el("b",{},d.title),el("div",{class:"muted small"},creators(d)," · ",yearOf(d)," · #",d.id)))))),
    el("div",{class:"row2",style:"justify-content:flex-end;margin-top:10px"},el("button",{class:"btn primary",onclick:async()=>{await post("/api/merge",{ids,keep});WM.close("merge");S.sel=new Set([keep]);reload()}},"Merge")))}),{w:640,h:380})}

/* ================= styles ================= */
async function openStyles(){
  const idx=await styleIndex();
  const q=el("input",{class:"in",placeholder:"Search 10,000+ styles: APA, Harvard, IEEE, Vancouver, a journal name…"});
  const fmtSel=el("select",{class:"in",style:"width:auto"},[["","All formats"],["author-date","Author-date (Smith, 2020)"],["numeric","Numeric [1]"],["note","Footnotes"],["author","Author (MLA)"],["label","Label [Smi20]"]].map(([v,t])=>el("option",{value:v},t)));
  const list=el("div",{class:"stylelist",style:"height:300px"}),prev=el("div",{class:"card",style:"margin-top:10px"});
  let sel=S.style;
  const sample=()=>{const ids=[...S.sel].slice(0,3);if(ids.length)return ids;return VIS.slice(0,2).map(d=>d.id)};
  const preview=async id=>{sel=id;$$(".st",list).forEach(x=>x.setAttribute("aria-selected",String(x.dataset.id===id)));
    const info=idx.find(s=>s.id===id)||{};prev.replaceChildren(el("h4",{},info.title||id),el("div",{class:"muted small"},"Loading preview…"));
    try{const xml=await (await fetch("/api/style/"+id)).text();const def=(xml.match(/<style[^>]*default-locale="([^"]+)"/)||[])[1];const lang=S.locale||def||"en-US";await loadLocale(lang);
      const eng=new CSL.Engine(SYS,xml,lang,!!S.locale);const ids=sample().map(String);
      let cit="",bib="";if(ids.length){eng.updateItems(ids);cit=eng.makeCitationCluster(ids.map(i=>({id:i})));const b=eng.bibliography?eng.makeBibliography():null;bib=b?b[1].join(""):""}
      prev.replaceChildren(el("h4",{},info.title||id,el("span",{class:"muted small",style:"font-weight:400"},(info.fmt||"")+(info.fields?" · "+info.fields.replace(/,/g,", "):""))),
        ids.length?el("div",{},el("div",{class:"muted small"},eng.opt.xclass==="note"?"Footnote":"In-text citation"),el("div",{class:"cite",html:cit}),el("div",{class:"muted small",style:"margin-top:6px"},"Reference list"),el("div",{class:"cite",html:bib||"<i>(this style has no reference list)</i>"})):el("p",{class:"muted small"},"Add references to see a preview."))}
    catch(e){prev.replaceChildren(el("div",{class:"note warn"},"Preview failed: "+e.message))}};
  const draw=()=>{const t=fold(q.value).split(/\s+/).filter(Boolean),f=fmtSel.value;
    const rank=s=>{const q=t.join(" "),ti=fold(s.title),pi=POPULAR.indexOf(s.id);return(s.id===q.replace(/ /g,"-")?0:pi>=0?1+pi/100:ti.startsWith(q)?3:fold(s.short).startsWith(q)?4:5)+(s.parent?0.5:0)+ti.length/1000};
    let rows=t.length||f?idx.filter(s=>(!f||s.fmt===f)&&t.every(w=>fold(s.title+" "+s.short+" "+s.id).includes(w))).sort((a,b)=>rank(a)-rank(b)):[...(S.recent||[]),...POPULAR].map(id=>idx.find(s=>s.id===id)).filter(Boolean).filter((s,i,a)=>a.indexOf(s)===i);
    const shown=rows.slice(0,300);
    list.replaceChildren(...(t.length||f?[]:[el("div",{class:"st",style:"cursor:default;background:var(--surface-2);font-weight:600;font-size:12px"},"Recent and popular styles. Search to see all "+idx.length.toLocaleString()+".")]),
      ...shown.map(s=>el("div",{class:"st","data-id":s.id,"aria-selected":String(s.id===sel),onclick:()=>preview(s.id),ondblclick:()=>{setStyle(s.id);WM.close("styles")}},s.title,el("small",{},[s.fmt,s.parent?"based on "+s.parent:"",s.fields].filter(Boolean).join(" · ")))),
      rows.length>300?el("div",{class:"st muted small",style:"cursor:default"},`${rows.length-300} more: type more words to narrow the list.`):null,
      !rows.length?el("div",{class:"st muted",style:"cursor:default"},"No style matches. Try the journal's full name or publisher."):null)};
  q.oninput=draw;fmtSel.onchange=draw;
  const langSel=el("select",{class:"in",style:"width:auto",title:"Language of words such as 'and', 'edited by', 'retrieved from'"},el("option",{value:""},"Language: style default"));
  try{const L=await api("/api/locales");Object.entries(L["language-names"]).forEach(([k,v])=>{const o=el("option",{value:k},v[1]&&v[1]!==v[0]?`${v[0]} (${v[1]})`:v[0]);if(k===S.locale)o.selected=true;langSel.append(o)})}catch(e){}
  WM.open("styles","Citation Style",()=>({el:el("div",{},el("div",{class:"row2",style:"flex-wrap:nowrap"},q,fmtSel),el("div",{style:"margin-top:8px"},list),prev),
    tools:[langSel,el("span",{style:"flex:1"}),el("button",{class:"btn",onclick:()=>WM.close("styles")},"Cancel"),el("button",{class:"btn primary",onclick:async()=>{S.locale=langSel.value;post("/api/settings",{locale:S.locale});await setStyle(sel);WM.close("styles");toast("Citation style: "+(CP.info.title))}},"Use this style")]}),{w:780,h:680});
  draw();preview(sel);setTimeout(()=>q.focus(),30);
}

/* ================= bibliography window ================= */
async function openBibliography(scope){if(!await saveAll())return;
  const ids=scope&&scope.ids?scope.ids:scope&&scope.folder?[...S.items.values()].filter(d=>!d._meta.deleted&&(d._meta.collections||[]).some(c=>[scope.folder,...descendants(scope.folder)].includes(c))).map(d=>d.id)
    :S.sel.size>1?[...S.sel]:VIS.filter(d=>!d._meta.deleted).map(d=>d.id);
  const name=scope&&scope.folder?(S.cols.find(c=>c.id===scope.folder)||{}).name:S.sel.size>1?"Selected references":$("#listTitle").textContent;
  if(!ids.length)return toast("There are no references to list.");
  const b=bibEntries(ids);
  const html=b.entries.join("");
  WM.open("bib",`Reference list: ${name} (${ids.length})`,()=>({el:el("div",{},el("div",{class:"muted small",style:"margin-bottom:8px"},"Style: "+CP.info.title),el("div",{class:"cite",style:"font-family:'Times New Roman',serif;font-size:15px",html})),
    tools:[el("button",{class:"stylebtn",onclick:()=>{WM.close("bib");openStyles()}},"Change style"),el("span",{style:"flex:1"}),
      el("button",{class:"btn",onclick:()=>copyRich(html,"Reference list copied")},"Copy"),
      el("button",{class:"btn primary",onclick:async()=>{try{const j=await post("/api/bibliography_docx",{entries:b.entries,options:bibOptions(b.params),title:"References",name:"References - "+name});toast("Saved in Downloads: "+j.path.split(/[\\/]/).pop(),6000);if(confirm("Open the Word file now?"))post("/api/open_path",{path:j.path}).catch(e=>toast(e.message))}catch(e){toast(e.message)}}},"Save as Word")]}),{w:820,h:620});
}
const bibOptions=p=>({hanging:!!(p&&p.hangingindent),second_field:!!(p&&p["second-field-align"]),linespacing:(p&&p.linespacing)||1,entryspacing:(p&&p.entryspacing)||1});
