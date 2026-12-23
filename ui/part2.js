/* ================= helpers ================= */
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
function el(tag,attrs={},...kids){const e=document.createElement(tag);for(const[k,v]of Object.entries(attrs||{})){if(v==null||v===false)continue;if(k==="class")e.className=v;else if(k.startsWith("on"))e.addEventListener(k.slice(2),v);else if(k==="html")e.innerHTML=v;else if(k==="value")e.value=v;else e.setAttribute(k,v===true?"":v)}for(const k of kids.flat(Infinity)){if(k==null||k===false)continue;e.append(k.nodeType?k:document.createTextNode(k))}return e}
const NS="http://www.w3.org/2000/svg";
const store={get(k){try{return JSON.parse(localStorage.getItem(k))}catch(e){return null}},set(k,v){try{localStorage.setItem(k,JSON.stringify(v))}catch(e){}}};
let toastT;function toast(m,ms=3600){const t=$("#toast");t.textContent=m;t.classList.add("show");clearTimeout(toastT);toastT=setTimeout(()=>t.classList.remove("show"),ms)}
function status(m,warn){$("#stMsg").title=m;$("#stMsg").replaceChildren(el("span",{class:"dot"+(warn?" warn":"")}),m)}
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const fold=s=>String(s||"").normalize("NFKD").replace(/[̀-ͯ]/g,"").toLowerCase();
const I={
 doi:'<circle cx="11" cy="11" r="7"/><path d="m21 21-5-5M8 11h6M11 8v6"/>',
 pdf:'<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v4h4"/><path d="M9 13h6M9 17h4"/>',
 read:'<path d="M2 6c3-1.5 6-1.5 10 1v13c-4-2.5-7-2.5-10-1z"/><path d="M22 6c-3-1.5-6-1.5-10 1v13c4-2.5 7-2.5 10-1z"/>',
 notebook:'<path d="M6 3h12a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H6z"/><path d="M6 3v18M3 7h3M3 12h3M3 17h3M10 8h6M10 12h6"/>',
 watch:'<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><circle cx="12" cy="13" r="2.2"/><path d="M7 13c1.4-2.3 3-3.3 5-3.3s3.6 1 5 3.3c-1.4 2.3-3 3.3-5 3.3S8.4 15.3 7 13z"/>',
 plus:'<path d="M12 5v14M5 12h14"/>', globe:'<circle cx="11" cy="11" r="7"/><path d="M4 11h14M11 4c2.2 2 3.2 4.5 3.2 7s-1 5-3.2 7c-2.2-2-3.2-4.5-3.2-7s1-5 3.2-7ZM21 21l-4.6-4.6"/>', paste:'<rect x="8" y="3" width="8" height="4" rx="1"/><path d="M8 5H6a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1h-2M9 12h6M9 16h4"/>', imp:'<path d="M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4M12 4v11m0 0-4-4m4 4 4-4"/>',
 exp:'<path d="M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4M12 15V4m0 0-4 4m4-4 4 4"/>',
 folder:'<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
 newf:'<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M12 10v6M9 13h6"/>',
 dup:'<rect x="8" y="8" width="12" height="12" rx="1.5"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>',
 trash:'<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>', tag:'<path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8.5" r="1.5"/>',
 quote:'<path d="M6 17c-1.7 0-3-1.3-3-3 0-3 2-6 5-7l.6 1.2C7 9 6.2 10.3 6 11.5c.3-.1.6-.2 1-.2 1.6 0 2.8 1.2 2.8 2.8S8 17 6 17zm9 0c-1.7 0-3-1.3-3-3 0-3 2-6 5-7l.6 1.2c-1.6.8-2.4 2.1-2.6 3.3.3-.1.6-.2 1-.2 1.6 0 2.8 1.2 2.8 2.8S17 17 15 17z"/>',
 list:'<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>', addin:'<path d="M4 4h10l4 4v12H4z"/><path d="M8 13h6M11 10v6"/><path d="M17 3v4M15 5h4"/>',restore:'<path d="M4 12a8 8 0 1 0 2.4-5.7"/><path d="M4 4v4h4"/><path d="M12 8v4l3 2"/>',word:'<path d="M6 3h9l4 4v14H6z"/><path d="m8.5 11 1.2 6 1.6-4.5 1.6 4.5 1.2-6"/>',
 copy:'<rect x="9" y="9" width="11" height="11" rx="1.5"/><path d="M5 15V5a1 1 0 0 1 1-1h10"/>', ph:'<path d="M8 4c-2 0-3 1-3 3v2c0 1.5-1 2-2 3 1 1 2 1.5 2 3v2c0 2 1 3 3 3M16 4c2 0 3 1 3 3v2c0 1.5 1 2 2 3-1 1-2 1.5-2 3v2c0 2-1 3-3 3"/>',
 lib:'<path d="M4 4h4v16H4zM10 4h4v16h-4zM16 5l3.5-.8 3 15.6-3.5.8z"/>', star:'<path d="m12 3 2.8 5.8 6.2.9-4.5 4.4 1 6.2L12 17.3 6.5 20.3l1-6.2L3 9.7l6.2-.9z"/>',
 unfiled:'<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="m9 11 6 5M15 11l-6 5"/>',
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>', backup:'<path d="M4 7c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 7v5c0 1.7 3.6 3 8 3s8-1.3 8-3V7M4 12v5c0 1.7 3.6 3 8 3s8-1.3 8-3v-5"/>',
 open:'<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v1H7l-4 9z"/><path d="M7 10h15l-3 9H3z"/>', clip:'<path d="m21 11-8.5 8.5a5 5 0 0 1-7-7L14 4a3.5 3.5 0 0 1 5 5l-8.5 8.5a2 2 0 0 1-3-3L15 7"/>',
 note:'<path d="M5 3h10l4 4v14H5z"/><path d="M8 10h8M8 14h8M8 18h5"/>', style:'<path d="M4 6h16M4 12h10M4 18h13"/><circle cx="19" cy="15" r="2.5"/>',
 gear:'<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1"/>',
 merge:'<path d="M6 3v6a6 6 0 0 0 6 6h0a6 6 0 0 0 6-6V3M12 15v6"/>', manual:'<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13.5 6.5 4 4"/>'
};
const icon=(n,w)=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"${w?` width="${w}" height="${w}"`:""}>${I[n]}</svg>`;

/* ================= state ================= */
const S={items:new Map(),cols:[],types:{},view:{kind:"all",id:null},tags:new Set(),q:"",scope:"main",sel:new Set(),anchor:null,
  sort:{key:"added",dir:-1},folder:"",style:"apa",locale:"",native:false,ptab:"info",open:{},version:""};
const POPULAR=["apa","modern-language-association","chicago-author-date","chicago-notes-bibliography","harvard-cite-them-right","ieee","american-medical-association","nlm-citation-sequence","nature","american-chemical-society","elsevier-harvard","springer-basic-author-date","taylor-and-francis-chicago-author-date","american-sociological-association","american-political-science-association","oscola","apa-6th-edition"];
async function api(path,opts={}){
  const ctl=new AbortController();
  const large=/^\/api\/(backup|restore|word\/|word_addin\/install|online\/add|updates|summary|export|import|pdf_import|files\/)/.test(path);
  const seconds=large?600:/^\/api\/(lookup|online\/search|state|duplicates)/.test(path)?90:20;
  const timeout=setTimeout(()=>ctl.abort(),seconds*1000);
  try{
    const r=await fetch(path,{...opts,signal:ctl.signal});
    const j=await r.json();
    if(!r.ok||j.error)throw new Error(j.error||("PolyCite returned an error ("+r.status+")."));
    return j
  }catch(e){
    if(ctl.signal.aborted)throw Error("The library did not respond in time. Check whether changes were saved before retrying.");
    throw e
  }finally{clearTimeout(timeout)}
}
window.addEventListener("unhandledrejection",e=>{
  if(e.reason?.message)toast(e.reason.message,6500);
});
const post=(p,b)=>api(p,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b||{})});
const put=(p,b)=>api(p,{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify(b||{})});
const del=p=>api(p,{method:"DELETE"});
async function busy(label,fn){
  const details=el("div",{},el("b",{},label),el("div",{class:"bar"},el("i")));
  const panel=el("div",{class:"busy",role:"status"},details);
  document.body.append(panel);
  const offer=setTimeout(()=>{
    if(label.startsWith("Restoring ")){
      details.append(el("p",{class:"small"},"Please wait while PolyCite replaces the library."));
      return;
    }
    details.append(el("button",{class:"btn",style:"margin-top:14px",onclick:()=>{
      panel.remove();status(label+"… The operation is still running.");
    }},"Hide progress"));
  },1500);
  try{return await fn()}finally{clearTimeout(offer);panel.remove()}
}

async function reload(keepSel=true){
  const j=await api("/api/state");
  S.items=new Map(j.items.map(d=>[d.id,d]));S.cols=j.collections;S.types=j.types;S.folder=j.folder;S.version=j.version;
  if(j.settings.style&&!S.styleLoaded)S.style=j.settings.style;if(j.settings.locale!=null)S.locale=j.settings.locale||"";
  if(j.settings.recent_styles)S.recent=j.settings.recent_styles;
  S.autoImport=j.settings.auto_import!==false;drawAuto();S.onlineWhere=j.settings.online_where==="both"?"all":(j.settings.online_where||"all");S.onlineKeys=j.settings.online_keys||{};
  if(!keepSel)S.sel.clear();for(const i of [...S.sel])if(!S.items.has(i))S.sel.delete(i);
  const itemCount=[...S.items.values()].filter(d=>!d._meta.deleted).length;
  $("#pill").textContent=`${itemCount} reference${itemCount===1?"":"s"} · ${S.folder}`;
  renderNav();renderList();renderPane();refreshRibbon();
}

/* ================= citation engine (citeproc-js + CSL styles) ================= */
const CP={id:null,xml:null,locales:{},engine:null,index:null,note:false,bib:true,info:null};
async function styleIndex(){if(!CP.index){const j=await api("/api/styles/index");CP.index=j.map(r=>({id:r[0],title:r[1],short:r[2],fmt:r[3],fields:r[4],parent:r[5],loc:r[6]}))}return CP.index}
async function loadLocale(lang){if(CP.locales[lang])return;const r=await fetch("/api/locale/"+encodeURIComponent(lang));CP.locales[lang]=await r.text()}
function cslItem(d){const o={};for(const[k,v]of Object.entries(d)){if(k!=="_meta")o[k]=v}o.id=String(d.id);return o}
const SYS={retrieveLocale:l=>CP.locales[l]||CP.locales[(l||"").split("-")[0]]||CP.locales["en-US"],retrieveItem:id=>{const d=S.items.get(+id)||CP.extra&&CP.extra[id];return d?cslItem(d):{id,type:"document",title:"(missing reference)"}}};
async function setStyle(id,save=true){
  try{
    const xml=await (await fetch("/api/style/"+encodeURIComponent(id))).text();
    if(!/<style/.test(xml))throw new Error("style not found");
    const def=(xml.match(/<style[^>]*default-locale="([^"]+)"/)||[])[1];
    const lang=S.locale||def||"en-US";
    await loadLocale("en-US");await loadLocale(lang);
    const eng=new CSL.Engine(SYS,xml,lang,!!S.locale);
    CP.id=id;CP.xml=xml;CP.engine=eng;CP.lang=lang;CP.note=eng.opt.xclass==="note";CP.bib=!!eng.bibliography;
    const idx=await styleIndex();CP.info=idx.find(s=>s.id===id)||{title:id};
    S.style=id;S.styleLoaded=true;
    if(save){S.recent=[id,...(S.recent||[]).filter(x=>x!==id)].slice(0,8);post("/api/settings",{style:id,recent_styles:S.recent})}
    refreshRibbon();renderPane();$("#stStyle").textContent="Citation style: "+CP.info.title;
  }catch(e){toast("That style could not be loaded: "+e.message,5000)}
}
function freshEngine(){return new CSL.Engine(SYS,CP.xml,CP.lang,!!S.locale)}
function citeHTML(ids,opts={}){
  if(!CP.xml||!ids.length)return"";
  const eng=freshEngine();
  try{const items=ids.map(i=>({id:String(i),...(opts.locator?{locator:opts.locator,label:opts.label||"page"}:{}),...(opts.suppress?{"suppress-author":true}:{}),...(opts.authorOnly?{"author-only":true}:{})}));
    eng.updateItems(ids.map(String));return eng.makeCitationCluster(items)}catch(e){return"<i>(could not format: "+esc(e.message)+")</i>"}
}
function bibEntries(ids){
  if(!CP.xml||!ids.length)return{entries:[],params:{}};
  const eng=freshEngine();eng.updateItems(ids.map(String));
  if(!eng.bibliography){return{entries:ids.map(i=>citeHTML([i])),params:{nobib:true}}}
  const b=eng.makeBibliography();if(!b)return{entries:[],params:{}};
  return{entries:b[1],params:b[0]};
}
const strip=h=>{const d=document.createElement("div");d.innerHTML=h;return(d.innerText||d.textContent||"").replace(/\s+\n/g,"\n").trim()};
async function copyRich(html,label){
  const text=strip(html);
  try{await navigator.clipboard.write([new ClipboardItem({"text/html":new Blob([`<div style="font-family:Times New Roman,serif;font-size:12pt">${html}</div>`],{type:"text/html"}),"text/plain":new Blob([text],{type:"text/plain"})})])}
  catch(e){const d=el("div",{contenteditable:"true",style:"position:fixed;left:-9999px;top:0",html});document.body.append(d);const r=document.createRange();r.selectNodeContents(d);const s=getSelection();s.removeAllRanges();s.addRange(r);try{document.execCommand("copy")}catch(_){}s.removeAllRanges();d.remove()}
  toast((label||"Copied")+". Paste it into Word (Ctrl+V); italics are kept.")
}
async function copyText(t,msg){try{await navigator.clipboard.writeText(t)}catch(e){const ta=el("textarea",{style:"position:fixed;opacity:0"});ta.value=t;document.body.append(ta);ta.select();document.execCommand("copy");ta.remove()}toast(msg||"Copied.")}
function placeholder(d){const a=(d.author||d.editor||[]);let who=a.length?(a[0].family||a[0].literal||""):(d.title||"").split(/\s+/).slice(0,3).join(" ");
  if(a.length===2)who+=" & "+(a[1].family||a[1].literal||"");else if(a.length>2)who+=" et al.";const y=yearOf(d)||"n.d.";return`{${who}, ${y} #${d.id}}`}

/* ================= helpers on items ================= */
function yearOf(d){try{return String(d.issued["date-parts"][0][0]||"")}catch(e){const m=String((d.issued||{}).literal||"").match(/\d{4}/);return m?m[0]:""}}
function creators(d,max=3){const a=d.author||d.editor||[];if(!a.length)return"";const n=a.map(x=>x.family||x.literal||"");return n.length>max?n.slice(0,max).join(", ")+" et al.":n.join(", ")}
const isPdf=d=>(d._meta.files||[]).some(f=>f.pdf);
function inView(d){const v=S.view,m=d._meta;
  if(v.kind==="trash")return m.deleted;if(m.deleted)return false;
  if(v.kind==="all")return true;if(v.kind==="starred")return m.starred;if(v.kind==="unfiled")return!(m.collections||[]).length;
  if(v.kind==="recent")return(Date.now()/1000-m.added)<86400*14;if(v.kind==="pdf")return isPdf(d);
  if(v.kind==="col"){const ids=new Set([v.id,...descendants(v.id)]);return(m.collections||[]).some(c=>ids.has(c))}
  if(v.kind==="dups")return(S.dupIds||new Set()).has(d.id);
  return true}
function descendants(cid){const out=[];const walk=p=>S.cols.filter(c=>c.parent===p).forEach(c=>{out.push(c.id);walk(c.id)});walk(cid);return out}
function haystack(d){const parts=[d.title,creators(d,99),(d.editor||[]).map(x=>x.family||x.literal).join(" "),yearOf(d),d["container-title"],d.DOI,d.ISBN,d.publisher,(d._meta.tags||[]).join(" ")];
  if(S.scope==="all")parts.push(d.abstract,d.note,d.URL,d.volume,d.issue,d.page,S.noteText&&S.noteText[d.id]);return fold(parts.join(" "))}
function visible(){
  const toks=fold(S.q).split(/\s+/).filter(Boolean);
  let list=[...S.items.values()].filter(inView);
  if(S.tags.size)list=list.filter(d=>[...S.tags].every(t=>(d._meta.tags||[]).includes(t)));
  if(toks.length)list=list.filter(d=>{const h=haystack(d);return toks.every(t=>h.includes(t))});
  const k=S.sort.key,dir=S.sort.dir;
  const val=d=>k==="title"?fold(d.title):k==="creator"?fold(creators(d,9)):k==="year"?(yearOf(d)||"0000"):k==="source"?fold(d["container-title"]||d.publisher||""):k==="type"?(S.types[d.type]||d.type):d._meta.added;
  const keys=k==="added"?null:new Map(list.map(d=>[d.id,val(d)]));
  list.sort((a,b)=>{const x=keys?keys.get(a.id):a._meta.added,y=keys?keys.get(b.id):b._meta.added;return(x<y?-1:x>y?1:0)*dir||(b.id-a.id)});
  return list;
}

/* ================= ribbon ================= */
function buildRibbon(){
  const rb=$("#ribbon");rb.innerHTML="";
  const B=(id,label,ic,fn,cls="rb",tip)=>el("button",{class:cls,id,title:tip||label,"aria-label":tip||label,onclick:fn,html:icon(ic)+`<span>${label}</span>`});
  const grp=(cap,...b)=>el("div",{class:"grp","data-g":cap},el("div",{class:"btns"},b),el("div",{class:"cap"},cap));
  rb.append(
    grp("Add",B("bOnline","Find & Add","globe",()=>openOnline(),"rb go","Search Semantic Scholar, OpenAlex and Crossref by topic, title or author, or paste DOIs, ISBNs, PubMed or arXiv IDs"),
      B("bPdf","Add PDFs","pdf",()=>$("#fPdf").click(),"rb","Add PDF files: PolyCite reads the DOI or title and fills in the details"),
      B("bWatchF","Watch Folders","watch",()=>openWatch(),"rb","Watch folders on your computer: PDFs saved there are added with their details automatically (like Mendeley)"),
      B("bPaste","Paste References","paste",()=>openPaste(),"rb","Paste references copied from Google Scholar (BibTeX), a database export or a .ris file"),
      el("div",{class:"stackbtns"},B("bManual","New Reference","manual",()=>newManual(),"sb"),B("bImport","Import File…","imp",()=>$("#fImport").click(),"sb","Import from EndNote, Mendeley, Zotero, Scopus, Web of Science, PubMed or Google Scholar"),B("bDupes","Find Duplicates","dup",findDuplicates,"sb"))),
    grp("Read",B("bReadPdf","Open & Read PDF","read",()=>{S.readAfterImport=true;$("#fPdf").click()},"rb","Open a PDF to read it here: highlight, tag and comment. It is added to your library with its details"),
      B("bNotebook","Notes & Highlights","notebook",()=>openNotebook(),"rb","All your highlights, page notes and notes in one place: filter by tag or colour, and export a summary to Word or PDF")),
    grp("Organise",B("bFolder","New Folder","newf",()=>newFolder(),"rb"),
      el("div",{class:"stackbtns"},B("bAddTo","Add to Folder…","folder",e=>addToFolderMenu(e.currentTarget),"sb"),B("bTag","Add Tag…","tag",()=>tagSelected(),"sb"),B("bDel","Move to Trash","trash",()=>trashSel(),"sb"))),
    grp("Cite",el("div",{class:"stackbtns"},el("button",{class:"stylebtn",id:"styleBtn",title:"Change the citation style (10,000+ styles)",onclick:()=>openStyles()},el("span",{html:icon("style",15)}),el("span",{id:"styleName"},"APA 7th")),
        el("div",{class:"row2",style:"gap:3px"},B("bCite","Citation","quote",()=>copyCitation(),"sb","Copy the in-text citation of the selected references"),B("bRef","Reference","copy",()=>copyReference(),"sb","Copy the reference-list entries of the selected references")),
        B("bPh","Copy Word Placeholder","ph",()=>copyPlaceholders(),"sb","Copy {Author, Year #id} to paste into Word; Format Word Document turns it into a citation")),
      B("bBib","Bibliography","list",()=>openBibliography(),"rb","Reference list of the selected references, a folder or the whole library")),
    grp("Word",B("bAddin","Word Add-in","addin",()=>openAddin(),"rb go","Cite while you write: a PolyCite panel inside Microsoft Word"),
      B("bWord","Format Word Document","word",()=>openWord(),"rb","Turn {Author, Year} placeholders in a .docx into citations and a reference list")),
    grp("Library",B("bLibMenu","Library","backup",e=>{const r=e.currentTarget.getBoundingClientRect();ctx({clientX:r.left,clientY:r.bottom+2},[["Export…",()=>exportMenu($("#bLibMenu"))],["Back Up Library",backupLib],["Restore Backup…",()=>$("#fRestore").click()],["Open Library Folder",()=>post("/api/open_library_folder").catch(x=>toast(x.message))]])},"rb libmenu","Export, back up, restore or open the library folder"),
      el("div",{class:"stackbtns libfull"},B("bExport","Export…","exp",e=>exportMenu(e.currentTarget),"sb","Export to RIS, BibTeX or CSL-JSON (EndNote, Mendeley, Zotero, LaTeX)"),B("bBackup","Back Up Library","backup",backupLib,"sb")),
      el("div",{class:"stackbtns libfull"},B("bRestore","Restore Backup…","restore",()=>$("#fRestore").click(),"sb","Replace the library with a backup ZIP made by Back Up Library"),B("bOpenLib","Open Library Folder","open",()=>post("/api/open_library_folder").catch(e=>toast(e.message)),"sb"))))
}
function refreshRibbon(){
  const n=S.sel.size,d=(id,v)=>{const b=$("#"+id);if(b)b.disabled=!!v};
  ["bAddTo","bTag","bDel","bCite","bRef","bPh"].forEach(id=>d(id,!n));
  const sn=$("#styleName");if(sn)sn.textContent=CP.info?(CP.info.short&&CP.info.short.length<28&&!/with|\//.test(CP.info.short)?CP.info.short:CP.info.title).replace(/ edition/i," ed."):"Choose style";
  $("#bDel")&&($("#bDel").lastChild.textContent=S.view.kind==="trash"?"Delete Forever":"Move to Trash");
}
