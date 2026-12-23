/* ================= Format Word document ================= */
function openWord(){
  const body=el("div",{});
  const intro=()=>body.replaceChildren(
    el("div",{class:"note ok",style:"margin-bottom:12px"},el("b",{},"How it works. "),"While you write in Word, put a placeholder where each citation goes. PolyCite then makes a formatted copy of your document with the citations and the reference list in the style you choose. Your original file is not changed, so you can switch styles any time."),
    el("table",{class:"t"},el("thead",{},el("tr",{},el("th",{},"Type in Word"),el("th",{},"Becomes (APA example)"))),el("tbody",{},
      [["{Smith, 2020}","(Smith, 2020)"],["{Smith, 2020, p. 45}","(Smith, 2020, p. 45)"],["{see Smith, 2020; Lee & Park, 2019}","(see Lee & Park, 2019; Smith, 2020)"],["{Hair et al., 2022}","(Hair et al., 2022)"],["{!Smith, 2020}","Smith (2020)  narrative"],["{-Smith, 2020}","(2020)  year only"],["{Smith, 2020 #12}","exact record #12 (use Copy Word Placeholder)"],["{Bibliography}","the reference list goes here (otherwise at the end)"]]
      .map(([a,b])=>el("tr",{},el("td",{},el("span",{class:"kbd"},a)),el("td",{},b))))),
    el("p",{class:"muted small",style:"margin-top:10px"},"Two references by the same author in the same year: write 2020a and 2020b in the order of their titles, or use the #number. Keep your draft with the placeholders; format again whenever you change it."),
    el("div",{class:"row2",style:"margin-top:14px"},el("button",{class:"btn primary",onclick:()=>$("#fWord").click()},"Choose Word document (.docx)…"),el("span",{class:"muted small"},"Style: ",el("button",{class:"linkbtn",onclick:()=>openStyles()},CP.info?CP.info.title:"choose"))));
  intro();
  $("#fWord").onchange=async e=>{const f=e.target.files[0];e.target.value="";if(!f)return;const fd=new FormData();fd.append("file",f);
    try{const j=await busy("Reading "+f.name,()=>api("/api/word/scan",{method:"POST",body:fd}));wordReview(body,j)}catch(err){toast(err.message,6000)}};
  WM.open("word","Format Word Document",()=>({el:body}),{w:860,h:640});
}
const isNumeric=()=>CP.info&&/numeric|label/.test(CP.info.fmt||"");
function nameForText(d){const a=d.author||d.editor||[];const f=x=>x.family||x.literal||"";if(!a.length)return(d.title||"").split(/\s+/).slice(0,3).join(" ");
  return a.length===1?f(a[0]):a.length===2?f(a[0])+" and "+f(a[1]):f(a[0])+" et al."}
function refLabel(d){return d?`${creators(d,2)} (${yearOf(d)||"n.d."}) ${d.title||""}`.slice(0,110):"?"}
function pickRef(cb,hint){
  const q=el("input",{class:"in",value:hint||"",placeholder:"Search author, year or title"}),list=el("div",{class:"stylelist",style:"height:300px;margin-top:8px"});
  const draw=()=>{const t=fold(q.value).split(/\s+/).filter(Boolean);const rows=[...S.items.values()].filter(d=>!d._meta.deleted&&t.every(w=>haystack(d).includes(w))).slice(0,100);
    list.replaceChildren(...rows.map(d=>el("div",{class:"st",onclick:()=>{WM.close("pick");cb(d.id)}},refLabel(d),el("small",{},"#"+d.id+" · "+(d["container-title"]||d.publisher||"")))),!rows.length?el("div",{class:"st muted"},"No reference matches. Add it to your library first."):null)};
  q.oninput=draw;WM.open("pick","Choose the reference",()=>({el:el("div",{},q,list)}),{w:620,h:460});draw();setTimeout(()=>q.focus(),30)}
// {Smith, 2020b}: which of Smith's 2020 references is "b" depends on the citation style (each style sorts in its own
// way), so the style in use is asked. If it prints no year letters (numeric styles), the order by title is used.
function resolveSuffix(c){
  try{const eng=freshEngine();eng.updateItems(c.matches.map(String));const y=String(c.year||"").slice(0,4),re=new RegExp(y+"\\s*"+c.suffix+"(?![a-z])");
    const hit=c.matches.filter(id=>{const t=String(eng.makeCitationCluster([{id:String(id)}])).replace(/<[^>]+>/g,"");return re.test(t)});
    if(hit.length===1)return hit[0]}catch(e){}
  return c.suffix_guess||null}
function wordReview(body,j){
  const phs=j.placeholders;
  phs.forEach(p=>p.cites.forEach(c=>{c.choice=c.matches.length===1?c.matches[0]:null;if(c.suffix&&c.matches.length>1){c._auto=true;c.choice=resolveSuffix(c)}}));
  const tb=el("tbody",{});
  const summary=el("div",{});
  const draw=()=>{tb.replaceChildren();let ok=0,todo=0;
    phs.forEach((p,pi)=>p.cites.forEach((c,ci)=>{const d=c.choice&&S.items.get(c.choice);if(d)ok++;else todo++;
      const cell=d?el("span",{class:"ok-t"},"✓ ",el("span",{style:"font-weight:400;color:var(--text)"},refLabel(d)))
        :c.matches.length>1?el("select",{class:"in",onchange:e=>{c._auto=false;c.choice=+e.target.value||null;draw()}},el("option",{value:""},`Choose one of ${c.matches.length} matches…`),c.matches.map(id=>el("option",{value:id},refLabel(S.items.get(id)))))
        :el("span",{class:"bad-t"},"Not in your library ",el("button",{class:"linkbtn",onclick:()=>pickRef(id=>{c.choice=id;draw()},(c.author||"").replace(/et al\.?|&|and/g," ")+" "+(c.year||"").replace(/[a-z]$/,""))},"Choose…"));
      tb.append(el("tr",{},ci===0?el("td",{rowspan:p.cites.length},el("span",{class:"kbd"},p.raw)):null,el("td",{},c.raw),el("td",{},cell,d&&c.matches.length!==1?el("button",{class:"linkbtn",style:"margin-left:6px",onclick:()=>pickRef(id=>{c._auto=false;c.choice=id;draw()})},"change"):null)))}));
    summary.replaceChildren(phs.length?el("div",{class:"note "+(todo?"warn":"ok")},`${phs.length} placeholder(s) with ${ok+todo} citation(s): ${ok} matched`+(todo?`, ${todo} still need a reference (they stay as typed if you format now).`:". Ready to format."))
      :el("div",{class:"note warn"},"No placeholders such as {Smith, 2020} were found in this document."),
      el("div",{class:"muted small",style:"margin-top:6px"},j.has_bib_placeholder?"The reference list will replace {Bibliography}.":"No {Bibliography} placeholder: the reference list will be added at the end."))};
  const heading=el("input",{class:"in",value:"References",style:"width:200px"});
  body.replaceChildren(el("div",{class:"row2",style:"justify-content:space-between;margin-bottom:8px"},el("b",{},j.name),el("button",{class:"linkbtn",onclick:()=>$("#fWord").click()},"Choose another document")),summary,
    el("div",{style:"max-height:330px;overflow:auto;margin-top:10px;border:1px solid var(--line);border-radius:7px"},el("table",{class:"t"},el("thead",{},el("tr",{},el("th",{},"Placeholder"),el("th",{},"Citation"),el("th",{},"Reference"))),tb)),
    el("div",{class:"form",style:"margin-top:14px"},el("label",{},"Citation style"),el("div",{},el("button",{class:"stylebtn",onclick:()=>openStyles()},CP.info.title),el("div",{class:"muted small",style:"margin-top:4px"},CP.note?"This style uses footnotes: PolyCite creates real Word footnotes.":"")),
      el("label",{},"Heading of the list",el("small",{},"used when there is no {Bibliography}")),heading),
    el("div",{class:"row2",style:"justify-content:flex-end;margin-top:14px"},el("button",{class:"btn primary",disabled:phs.length?null:"",onclick:()=>formatWord(j,phs,heading.value)},"Format and save the new document")));
  draw();
}
async function formatWord(j,phs,heading){
  phs.forEach(p=>p.cites.forEach(c=>{if(c._auto)c.choice=resolveSuffix(c)}));  // the style may have been changed in this window
  const eng=freshEngine(),cited=new Set(),pre=[],out=[];
  phs.forEach(p=>p.cites.forEach(c=>{if(c.choice)cited.add(String(c.choice))}));
  eng.updateItems([...cited]);
  for(let i=0;i<phs.length;i++){const p=phs[i];
    const items=p.cites.filter(c=>c.choice).map(c=>{const o={id:String(c.choice)};if(c.locator_value){o.locator=c.locator_value;o.label=c.label||"page"}if(c.prefix)o.prefix=c.prefix+" ";if(c.suppress||(c.narrative&&!CP.note&&!isNumeric()))o["suppress-author"]=true;return o});
    if(!items.length){out[i]={raw:p.raw};continue}
    const citation={citationID:"c"+i,citationItems:items,properties:{noteIndex:CP.note?i+1:0}};
    try{const r=eng.processCitationCluster(citation,pre.slice(),[]);pre.push(["c"+i,CP.note?i+1:0]);r[1].forEach(([idx,str,cid])=>{const k=+String(cid||pre[idx][0]).slice(1);out[k]=Object.assign(out[k]||{},{html:str})})}
    catch(e){out[i]={raw:p.raw}}
    const nar=p.cites.length===1&&p.cites[0].narrative&&p.cites[0].choice;
    if(nar){const d=S.items.get(p.cites[0].choice);let au=CP.note||isNumeric()?"":citeHTML([d.id],{authorOnly:true});if(!au||/NO_PRINTED_FORM/.test(au))au=esc(nameForText(d));out[i].author=au}
  }
  const citations=phs.map((p,i)=>{const o=out[i]||{raw:p.raw};if(o.raw)return{html:esc(o.raw),note:false};return{html:o.html,pre:o.author||"",note:CP.note,glue:/^\s*<sup>/.test(o.html)}});
  let bib=[],params={};if(eng.bibliography&&cited.size){const b=eng.makeBibliography();if(b){bib=b[1];params=b[0]}}
  try{const r=await busy("Formatting the document",()=>post("/api/word/format",{token:j.token,citations,bibliography:bib,options:{...bibOptions(params),heading}}));
    WM.open("wordDone","Document formatted",()=>({el:el("div",{},el("div",{class:"note ok"},"Saved in your Downloads folder:",el("br"),el("b",{},r.path)),
      el("p",{class:"muted small",style:"margin-top:10px"},"Your original document still has the placeholders. Keep writing in it and format again whenever you need a new version, in this or any other style."),
      el("div",{class:"row2",style:"justify-content:flex-end;margin-top:14px"},el("button",{class:"btn",onclick:()=>WM.close("wordDone")},"Close"),el("button",{class:"btn primary",onclick:()=>{post("/api/open_path",{path:r.path}).catch(e=>toast(e.message));WM.close("wordDone")}},"Open in Word")))}),{w:560,h:300})}
  catch(e){toast(e.message,6000)}
}

/* ================= tags on highlights and notes ================= */
let TAGS_KNOWN=new Set();
function normTags(v){return[...new Set(String(v||"").split(/[,;]+/).map(t=>t.trim().replace(/^#/,"").replace(/\s+/g," ")).filter(Boolean))].slice(0,30)}
function tagChips(tags,onClick){const t=tags||[];return el("div",{class:"tgs"},t.map(x=>el("span",{class:"tg",title:onClick?"Show everything tagged "+x:x,onclick:onClick?e=>{e.stopPropagation();onClick(x)}:null},"#"+x)))}
function tagInput(init){
  const inp=el("input",{class:"in",placeholder:"e.g. method, gap, quote — separate with commas",list:"tagList",value:(init||[]).join(", ")});
  let dl=$("#tagList");if(!dl){dl=el("datalist",{id:"tagList"});document.body.append(dl)}
  dl.replaceChildren(...[...TAGS_KNOWN].sort().map(t=>el("option",{value:t})));
  return{el:inp,get:()=>normTags(inp.value)}}
/* a small editor for a highlight's or page note's comment and tags */
function annEditor(title,init,at,commit){
    const key=Symbol(title);
    const c=el("textarea",{class:"in",rows:4,placeholder:"Your comment (optional)"},init.comment||""),tg=tagInput(init.tags||[]);
    const box=el("div",{class:"annedit",role:"dialog","aria-label":title},el("b",{},title),c,el("label",{class:"muted small",style:"margin-top:6px;display:block"},"Tags"),tg.el,
      el("div",{class:"row2",style:"justify-content:flex-end;margin-top:8px"},el("button",{class:"btn",onclick:()=>cancel()},"Cancel"),el("button",{class:"btn primary",onclick:()=>save()},"Save")));
    const done=()=>{box.remove();document.removeEventListener("keydown",k,true)};
    const cancel=()=>{if(!writing.has(key)){forget(key);done()}};
    const mark=()=>stage(key,{save:async()=>{
      c.disabled=tg.el.disabled=true;
      try{await commit({comment:c.value.trim(),tags:tg.get()})}finally{c.disabled=tg.el.disabled=false}
    },done});
    const save=()=>{if(!writing.has(key)){mark();saveOne(key)}};
    c.oninput=tg.el.oninput=mark;
    if(title.startsWith("Highlight")&&!Object.hasOwn(init,"comment"))mark();
    const k=e=>{if(e.key==="Escape"){e.stopPropagation();cancel()}else if(e.key==="Enter"&&(e.ctrlKey||e.metaKey)){e.preventDefault();save()}};
    document.addEventListener("keydown",k,true);document.body.append(box);
    const r=box.getBoundingClientRect();const x=at?Math.min(innerWidth-r.width-10,Math.max(10,at.x)):(innerWidth-r.width)/2,y=at?Math.min(innerHeight-r.height-10,Math.max(10,at.y)):(innerHeight-r.height)/3;
    box.style.left=x+"px";box.style.top=y+"px";(init.focusTags?tg.el:c).focus()}

/* ================= PDF reader: highlights, page notes, tags, search, summary ================= */
let PDFJS=null;
async function pdfLib(){if(!PDFJS){PDFJS=await import("/vendor/pdf.min.mjs");PDFJS.GlobalWorkerOptions.workerSrc="/vendor/pdf.worker.min.mjs"}return PDFJS}
const HL=[["#FFE066","Yellow"],["#8CE99A","Green"],["#74C0FC","Blue"],["#FFA8D5","Pink"],["#FFC078","Orange"]];
const NOTE_COLOR="#FFD43B";
async function openReader(itemId,fileId,focusId){
  const d=S.items.get(itemId);if(!d)return toast("This reference is no longer in the library.");
  const f=(d._meta.files||[]).find(x=>fileId?x.id===fileId:x.pdf);if(!f)return toast("This reference has no PDF.");
  const lib=await pdfLib();
  const R={scale:1.3,pages:[],anns:[],fid:f.id,ftag:"",fcol:"",placing:false,q:"",hits:[],hitAt:-1,texts:{}};
  const pagesBox=el("div",{class:"pages"}),side=el("div",{class:"annside"});
  const pageIn=el("input",{class:"in pgin",value:"1",title:"Go to page (type a number, then Enter)"}),pageTot=el("span",{class:"muted small"});
  const findIn=el("input",{class:"in",style:"width:170px",placeholder:"Find in this PDF",title:"Type a word, then Enter (Shift+Enter: previous)"}),findN=el("span",{class:"muted small",style:"min-width:70px"});
  const noteBtn=el("button",{class:"btn",title:"Add a note anywhere on a page: click this, then click the place on the page",onclick:()=>{R.placing=!R.placing;noteBtn.classList.toggle("on",R.placing);pagesBox.classList.toggle("placing",R.placing);if(R.placing)toast("Click the place on the page for your note. Esc cancels.",3000)}},"📝 Page note");
  const reader=el("div",{class:"reader"},pagesBox,side);
  const id="reader";
  WM.open(id,"PDF: "+(d.title||f.title),()=>({el:reader,tools:[
    el("button",{class:"btn",onclick:()=>zoom(1/1.15),title:"Zoom out"},"−"),el("button",{class:"btn",onclick:()=>zoom(1.15),title:"Zoom in"},"+"),el("button",{class:"btn",onclick:()=>fitWidth()},"Fit width"),
    el("span",{class:"muted small"},"Page"),pageIn,pageTot,el("span",{class:"tsep"}),findIn,findN,el("span",{class:"tsep"}),noteBtn,
    el("span",{style:"flex:1"}),el("button",{class:"btn",title:"Open the PDF in another program",onclick:()=>post(`/api/file/${f.id}/open`).catch(e=>toast(e.message))},"Open in other app")],pad:0}),{w:Math.min(innerWidth-30,1360),h:innerHeight-30,x:15,y:15});
  const w=WM.wins[id];w.node.querySelector(".win-body").style.padding="0";
  let doc;try{doc=await lib.getDocument({url:"/api/file/"+f.id,cMapUrl:"/vendor/cmaps/",cMapPacked:true,standardFontDataUrl:"/vendor/standard_fonts/"}).promise}catch(e){pagesBox.append(el("div",{class:"note warn",style:"margin:20px"},"This PDF could not be opened: "+e.message));return}
  const j=await api("/api/annotations/"+f.id);R.anns=j.annotations;R.anns.forEach(a=>(a.tags||[]).forEach(t=>TAGS_KNOWN.add(t)));
  for(let i=1;i<=doc.numPages;i++){const pg=await doc.getPage(i);const vp=pg.getViewport({scale:1});
    const box=el("div",{class:"page","data-p":i});const hl=el("div",{class:"hl-layer"});box.append(hl);pagesBox.append(box);R.pages.push({pg,vp,box,hl,done:false})}
  pageTot.textContent="of "+R.pages.length;
  const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){const p=R.pages[+e.target.dataset.p-1];if(!p.done)renderPage(p)}}),{root:pagesBox,rootMargin:"800px 0px"});
  const layout=()=>R.pages.forEach(p=>{p.box.style.width=p.vp.width*R.scale+"px";p.box.style.height=p.vp.height*R.scale+"px";drawHL(p)});
  const fitWidth=()=>{R.scale=Math.max(.5,(pagesBox.clientWidth-40)/R.pages[0].vp.width);rerender()};
  const zoom=k=>{R.scale=Math.min(4,Math.max(.4,R.scale*k));rerender()};
  const rerender=()=>{R.pages.forEach(p=>{p.done=false;$$("canvas,.textLayer",p.box).forEach(x=>x.remove())});layout();R.pages.forEach(p=>{io.unobserve(p.box);io.observe(p.box)})};
  const goPage=n=>{const p=R.pages[Math.max(1,Math.min(R.pages.length,n))-1];if(p)pagesBox.scrollTop=p.box.offsetTop-10};
  pageIn.addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();goPage(parseInt(pageIn.value,10)||1)}e.stopPropagation()});
  async function renderPage(p){p.done=true;const vp=p.pg.getViewport({scale:R.scale}),dpr=window.devicePixelRatio||1;
    const c=el("canvas");c.width=Math.floor(vp.width*dpr);c.height=Math.floor(vp.height*dpr);c.style.width=vp.width+"px";c.style.height=vp.height+"px";p.box.prepend(c);
    await p.pg.render({canvasContext:c.getContext("2d"),viewport:vp,transform:dpr!==1?[dpr,0,0,dpr,0,0]:null}).promise.catch(()=>{});
    const tl=el("div",{class:"textLayer"});p.box.style.setProperty("--scale-factor",R.scale);p.box.style.setProperty("--total-scale-factor",R.scale);p.box.style.setProperty("--user-unit","1");p.box.append(tl);
    try{const t=new lib.TextLayer({textContentSource:p.pg.streamTextContent(),container:tl,viewport:vp});await t.render()}catch(e){}
    markHits(p);
    tl.addEventListener("mousedown",()=>tl.classList.add("selecting"));
    tl.addEventListener("mouseup",e=>{tl.classList.remove("selecting");setTimeout(()=>selectionToHighlight(p,e),10)})}
  const visible=a=>(!R.ftag||(a.tags||[]).includes(R.ftag))&&(!R.fcol||a.color===R.fcol);
  function drawHL(p){const n=+p.box.dataset.p;
    p.hl.replaceChildren(...R.anns.filter(a=>a.page===n).flatMap(a=>a.kind==="note"
      ?[el("div",{class:"pin"+(visible(a)?"":" dim"),"data-a":a.id,title:(a.comment||"Page note")+((a.tags||[]).length?"\n#"+a.tags.join(" #"):""),style:`left:${a.rects[0][0]*100}%;top:${a.rects[0][1]*100}%`,onclick:e=>{e.stopPropagation();focusAnn(a.id,true)}},"📝")]
      :a.rects.map(r=>el("div",{class:"hl"+(visible(a)?"":" dim"),"data-a":a.id,title:(a.comment||a.text)+((a.tags||[]).length?"\n#"+a.tags.join(" #"):""),style:`left:${r[0]*100}%;top:${r[1]*100}%;width:${r[2]*100}%;height:${r[3]*100}%;background:${a.color}`,onclick:()=>focusAnn(a.id,true)}))))}
  /* a page note: click on the page while "Page note" is on */
  pagesBox.addEventListener("click",async e=>{if(!R.placing)return;const box=e.target.closest(".page");if(!box)return;e.preventDefault();e.stopPropagation();
    R.placing=false;noteBtn.classList.remove("on");pagesBox.classList.remove("placing");
    const pr=box.getBoundingClientRect(),x=(e.clientX-pr.left)/pr.width,y=(e.clientY-pr.top)/pr.height;
    annEditor("Note on page "+box.dataset.p,{},{x:e.clientX+12,y:e.clientY-20},async v=>{
    if(!v.comment&&!v.tags.length)throw Error("Enter note text or tags.");
    const r=await post("/api/annotations/"+f.id,{kind:"note",page:+box.dataset.p,color:NOTE_COLOR,text:"",comment:v.comment,tags:v.tags,rects:[[Math.min(.97,x),Math.min(.97,y),0,0]]});
    R.anns=r.annotations;v.tags.forEach(t=>TAGS_KNOWN.add(t));R.pages.forEach(drawHL);drawSide()})},true);
  function selectionToHighlight(p,e){if(R.placing)return;const s=getSelection();if(!s||s.isCollapsed)return;const text=s.toString().replace(/\s+/g," ").trim();if(text.length<2)return;
    const pr=p.box.getBoundingClientRect();const rects=[...s.getRangeAt(0).getClientRects()].filter(r=>r.width>1&&r.height>1&&r.top>=pr.top-2&&r.bottom<=pr.bottom+2)
      .map(r=>[(r.left-pr.left)/pr.width,(r.top-pr.top)/pr.height,r.width/pr.width,r.height/pr.height]);
    if(!rects.length)return;
    const merged=[];rects.sort((a,b)=>a[1]-b[1]||a[0]-b[0]).forEach(r=>{const m=merged.find(x=>Math.abs(x[1]-r[1])<.004&&Math.abs(x[3]-r[3])<.006&&r[0]<=x[0]+x[2]+.01);if(m){const x1=Math.min(m[0],r[0]),x2=Math.max(m[0]+m[2],r[0]+r[2]);m[0]=x1;m[2]=x2-x1}else merged.push([...r])});
    const pop=el("div",{class:"hlpop",style:`left:${Math.min(innerWidth-430,e.clientX)}px;top:${Math.max(10,e.clientY-50)}px`},
      ...HL.map(([c,n])=>el("span",{class:"sw",title:"Highlight "+n.toLowerCase(),style:"background:"+c,onclick:()=>save(c)})),
      el("button",{class:"btn",style:"height:26px",title:"Highlight and add a comment and tags",onclick:()=>save(HL[0][0],true)},"+ Comment & tags"),
      el("button",{class:"btn",style:"height:26px",onclick:()=>{copyText(`“${text}” (p. ${p.box.dataset.p})`,"Quote copied with the page number.");pop.remove()}},"Copy quote"));
    document.body.append(pop);const off=ev=>{if(!pop.contains(ev.target)){pop.remove();document.removeEventListener("mousedown",off,true)}};setTimeout(()=>document.addEventListener("mousedown",off,true),0);
    async function save(color,more){pop.remove();s.removeAllRanges();let v={comment:"",tags:[]};
      const commit=async v=>{
      const r=await post("/api/annotations/"+f.id,{page:+p.box.dataset.p,color,text,comment:v.comment,tags:v.tags,rects:merged});R.anns=r.annotations;v.tags.forEach(t=>TAGS_KNOWN.add(t));drawHL(p);drawSide()};if(more)annEditor("Highlight on page "+p.box.dataset.p,{},{x:e.clientX,y:e.clientY+16},commit);else await commit(v)}}
  function focusAnn(aid,fromPage){const a=R.anns.find(x=>x.id===aid);if(!a)return;const p=R.pages[a.page-1];
    if(!fromPage)pagesBox.scrollTop=p.box.offsetTop+a.rects[0][1]*p.box.offsetHeight-80;
    $$(`[data-a="${aid}"]`,pagesBox).forEach(h=>{h.classList.add("flash");setTimeout(()=>h.classList.remove("flash"),1200)});
    const card=side.querySelector(`.ann[data-a="${aid}"]`);if(card){card.scrollIntoView({block:"nearest"});card.classList.add("flash");setTimeout(()=>card.classList.remove("flash"),1200)}}
  async function editAnn(a,at){annEditor(a.kind==="note"?"Note on page "+a.page:"Highlight on page "+a.page,{comment:a.comment,tags:a.tags},at,async v=>{
    const r=await post("/api/annotations/"+f.id,{id:a.id,color:a.color,comment:v.comment,tags:v.tags});R.anns=r.annotations;v.tags.forEach(t=>TAGS_KNOWN.add(t));R.pages.forEach(drawHL);drawSide()})}
  function drawSide(){
    const tags=[...new Set(R.anns.flatMap(a=>a.tags||[]))].sort(),cols=[...new Set(R.anns.filter(a=>a.kind!=="note").map(a=>a.color))];
    if(R.ftag&&!tags.includes(R.ftag))R.ftag="";
    const shown=R.anns.filter(visible);
    const sumBtn=el("button",{class:"btn",title:"Save the highlights and notes of this PDF as a Word or PDF file",onclick:e=>summaryMenu(e.currentTarget,()=>sectionsFor([d.id],a=>a.attachment_id===f.id&&visible(a),!R.ftag&&!R.fcol),"Highlights - "+shortRef(d))},"Summary ▾");
    side.replaceChildren(...[
      el("div",{class:"row2",style:"justify-content:space-between;margin-bottom:6px;flex-wrap:nowrap"},el("b",{style:"font:700 14px var(--font-display)"},`Highlights & notes (${R.anns.length})`),R.anns.length?sumBtn:null),
      R.anns.length?el("div",{class:"row2",style:"gap:4px;margin-bottom:8px;flex-wrap:wrap"},
        el("button",{class:"chipbtn"+(!R.ftag&&!R.fcol?" on":""),onclick:()=>{R.ftag="";R.fcol="";R.pages.forEach(drawHL);drawSide()}},"All"),
        ...cols.map(c=>el("button",{class:"chipbtn dotc"+(R.fcol===c?" on":""),title:"Only this colour",style:"--c:"+c,onclick:()=>{R.fcol=R.fcol===c?"":c;R.pages.forEach(drawHL);drawSide()}},"")),
        ...tags.map(t=>el("button",{class:"chipbtn"+(R.ftag===t?" on":""),onclick:()=>{R.ftag=R.ftag===t?"":t;R.pages.forEach(drawHL);drawSide()}},"#"+t))):null,
      ...(shown.length?shown.map(a=>el("div",{class:"ann"+(a.kind==="note"?" pnote":""),"data-a":a.id,style:"border-left-color:"+a.color,onclick:()=>focusAnn(a.id)},
          el("div",{class:"m"},(a.kind==="note"?"📝 Note · page ":"Page ")+a.page,el("span",{},
            el("button",{class:"linkbtn",onclick:e=>{e.stopPropagation();editAnn(a,{x:e.clientX-300,y:e.clientY+10})}},"comment & tags")," · ",
            a.kind!=="note"?el("button",{class:"linkbtn",onclick:e=>{e.stopPropagation();copyText(`“${a.text}” (p. ${a.page})`,"Quote copied.")}},"copy"):null,a.kind!=="note"?" · ":null,
            el("button",{class:"linkbtn",style:"color:var(--bad)",onclick:async e=>{e.stopPropagation();if(!confirm(a.kind==="note"?"Delete this note?":"Delete this highlight?"))return;await del("/api/annotation/"+a.id);R.anns=R.anns.filter(x=>x.id!==a.id);R.pages.forEach(drawHL);drawSide()}},"delete"))),
          a.kind!=="note"?el("q",{},a.text):null,a.comment?el("div",{class:"c"},a.comment):null,tagChips(a.tags,t=>{R.ftag=t;R.fcol="";R.pages.forEach(drawHL);drawSide()})))
        :[el("p",{class:"muted small"},R.anns.length?"Nothing with this tag or colour.":"Select text in the PDF, then pick a colour; “+ Comment & tags” adds a comment and tags such as method, gap or quote. 📝 Page note puts a note anywhere on a page. Everything is saved in your library: find it later in Notes & Highlights.")]),
      R.anns.length?el("div",{class:"row2",style:"margin-top:8px"},el("button",{class:"btn",title:"Put all highlights and comments into a note of this reference",onclick:async()=>{const txt=R.anns.map(a=>(a.kind==="note"?`[Note, p. ${a.page}] `:`“${a.text}” (p. ${a.page})`)+(a.comment?`\n   → ${a.comment}`:"")+((a.tags||[]).length?`\n   #${a.tags.join(" #")}`:"")).join("\n\n");
        await post("/api/notes",{item_id:d.id,html:`Highlights from ${f.title}\n\n`+txt});toast("Highlights saved as a note of this reference.");reload()}},"Save as note")):null].filter(Boolean))}
  /* find in the PDF */
  async function pageText(i){if(R.texts[i]!=null)return R.texts[i];try{const tc=await R.pages[i].pg.getTextContent();R.texts[i]=tc.items.map(x=>x.str+(x.hasEOL?" ":"")).join("").replace(/\s+/g," ").toLowerCase()}catch(e){R.texts[i]=""}return R.texts[i]}
  function markHits(p){const q=R.q;$$(".textLayer span",p.box).forEach(s=>{const t=(s.textContent||"").toLowerCase();s.classList.toggle("hit",!!q&&!s.children.length&&(t.includes(q)||(q.length>3&&t.trim().length>2&&q.includes(t.trim()))))})}
  async function find(dir){const q=findIn.value.trim().toLowerCase();
    if(q!==R.q){R.q=q;R.hits=[];R.hitAt=-1;if(q){findN.textContent="searching…";for(let i=0;i<R.pages.length;i++){const t=await pageText(i);let k=t.indexOf(q);while(k>=0){R.hits.push(i);k=t.indexOf(q,k+1)}}}R.pages.forEach(p=>{if(p.done)markHits(p)})}
    if(!q){findN.textContent="";return}if(!R.hits.length){findN.textContent="not found";return}
    R.hitAt=(R.hitAt+dir+R.hits.length)%R.hits.length;findN.textContent=`${R.hitAt+1} of ${R.hits.length}`;
    const p=R.pages[R.hits[R.hitAt]];pagesBox.scrollTop=p.box.offsetTop-10;if(!p.done)await renderPage(p);markHits(p);
    const h=p.box.querySelector(".textLayer span.hit");if(h){$$(".textLayer span.now",pagesBox).forEach(x=>x.classList.remove("now"));h.classList.add("now");pagesBox.scrollTop=Math.max(0,p.box.offsetTop+h.offsetTop-pagesBox.clientHeight/3)}}
  findIn.addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();find(e.shiftKey?-1:1)}else if(e.key==="Escape"){findIn.value="";find(1)}e.stopPropagation()});
  w.node.addEventListener("keydown",e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="f"){e.preventDefault();e.stopPropagation();findIn.focus();findIn.select()}
    if(e.key==="Escape"&&R.placing){e.stopPropagation();R.placing=false;noteBtn.classList.remove("on");pagesBox.classList.remove("placing")}},true);
  pagesBox.addEventListener("scroll",()=>{const top=pagesBox.scrollTop+pagesBox.clientHeight/3;const p=R.pages.findIndex(p=>p.box.offsetTop+p.box.offsetHeight>top);if(document.activeElement!==pageIn)pageIn.value=String(p+1)});
  R.scale=Math.max(.6,Math.min(1.6,(pagesBox.clientWidth-40)/R.pages[0].vp.width));layout();R.pages.forEach(p=>io.observe(p.box));drawSide();
  if(focusId){const a=R.anns.find(x=>x.id===focusId);if(a){setTimeout(()=>focusAnn(a.id),60)}}
  return R;
}

/* ================= summaries (Word or PDF) ================= */
function shortRef(d){const a=(d.author||d.editor||[]);let who=a.length?(a[0].family||a[0].literal||""):"";if(a.length===2)who+=" & "+(a[1].family||a[1].literal||"");else if(a.length>2)who+=" et al.";
  return((who?who+" ":"")+(yearOf(d)||"")).trim()||String(d.title||"Reference").slice(0,40)}
let NB=null;   /* the library's highlights and notes, loaded when a summary or the Notes & Highlights window needs them */
async function loadNotebook(){NB=await api("/api/notebook");NB.annotations.forEach(a=>(a.tags||[]).forEach(t=>TAGS_KNOWN.add(t)));NB.notes.forEach(n=>(n.tags||[]).forEach(t=>TAGS_KNOWN.add(t)));return NB}
function refHTML(d){try{const b=bibEntries([d.id]);if(b.entries&&b.entries[0])return b.entries[0].replace(/<\/?div[^>]*>/g,"").trim()}catch(e){}
  return esc(`${creators(d,9)} (${yearOf(d)||"n.d."}). ${d.title||""}. ${d["container-title"]||d.publisher||""}`)}
/* sections of a summary: the references in ids (in that order), their highlights that pass `keep`, and their notes */
async function sectionsFor(ids,keep,withNotes=true,keepNote){await loadNotebook();
  const files=new Map();S.items.forEach(d=>(d._meta.files||[]).forEach(f=>files.set(f.id,f.title)));
  return ids.map(id=>S.items.get(id)).filter(Boolean).map(d=>({ref_html:refHTML(d),title:d.title||"",
      file:[...new Set(NB.annotations.filter(a=>a.item_id===d.id&&keep(a)).map(a=>files.get(a.attachment_id)||a.file_title))].join(", "),
      entries:NB.annotations.filter(a=>a.item_id===d.id&&keep(a)).map(a=>({kind:a.kind,page:a.page,color:a.color,text:a.text,comment:a.comment,tags:a.tags})),
      notes:withNotes?NB.notes.filter(n=>n.item_id===d.id&&(!keepNote||keepNote(n))).map(n=>({text:n.html,tags:n.tags})):[]}))
    .filter(s=>s.entries.length||s.notes.length)}
function summaryMenu(btn,getSections,name){const r=btn.getBoundingClientRect();
  ctx({clientX:r.left,clientY:r.bottom+3},[{label:"Save a summary of the highlights and notes"},["Word document (.docx)",()=>saveSummary(getSections,name,"docx")],["PDF document (.pdf)",()=>saveSummary(getSections,name,"pdf")]])}
async function saveSummary(getSections,name,format){
  try{const sections=await getSections();if(!sections.length)return toast("There are no highlights or notes to put in a summary.");
    const j=await busy("Making the summary",()=>post("/api/summary",{format,sections,name,title:name.replace(/^Highlights - /,"Highlights and notes: ")}));
    notice(`Summary saved in Downloads: ${j.path.split(/[\\/]/).pop()}`+(j.warning?" — "+j.warning:""),!!j.warning,[["Open",()=>post("/api/open_path",{path:j.path}).catch(e=>toast(e.message))]])}
  catch(e){toast(e.message,6000)}}

/* ================= Notes & Highlights: everything in one place ================= */
async function openNotebook(){
  try{await loadNotebook()}catch(e){return toast(e.message,5000)}
  const F={q:"",tag:"",col:"",scope:S.sel.size?"sel":"all",kind:"all"};
  const qIn=el("input",{class:"in",placeholder:"Search highlights, comments and notes",style:"flex:1;min-width:180px"});qIn.oninput=()=>{F.q=fold(qIn.value);draw()};
  const scope=el("select",{class:"in",style:"width:auto"},[["all","Whole library"],["sel","Selected references"],["view","References in the current list"]].map(([v,t])=>{const o=el("option",{value:v},t);if(v===F.scope)o.selected=true;return o}));scope.onchange=()=>{F.scope=scope.value;draw()};
  const kind=el("select",{class:"in",style:"width:auto"},[["all","Highlights and notes"],["hl","Highlights only"],["pn","Page notes only"],["notes","Notes only"]].map(([v,t])=>el("option",{value:v},t)));kind.onchange=()=>{F.kind=kind.value;draw()};
  const chips=el("div",{class:"row2",style:"gap:4px;flex-wrap:wrap;margin:8px 0"}),list=el("div",{class:"nblist"}),count=el("span",{class:"muted small"});
  const inScope=id=>F.scope==="all"?true:F.scope==="sel"?S.sel.has(id):visible().some(d=>d.id===id);
  const okA=a=>inScope(a.item_id)&&(F.kind==="all"||(F.kind==="hl"&&a.kind!=="note")||(F.kind==="pn"&&a.kind==="note"))&&(!F.tag||(a.tags||[]).includes(F.tag))&&(!F.col||a.color===F.col)&&(!F.q||fold([a.text,a.comment,(a.tags||[]).join(" ")].join(" ")).includes(F.q));
  const okN=n=>inScope(n.item_id)&&(F.kind==="all"||F.kind==="notes")&&!F.col&&(!F.tag||(n.tags||[]).includes(F.tag))&&(!F.q||fold(n.html+" "+(n.tags||[]).join(" ")).includes(F.q));
  const itemOrder=()=>{const ids=[...new Set([...NB.annotations.filter(okA).map(a=>a.item_id),...NB.notes.filter(okN).map(n=>n.item_id)])].filter(i=>S.items.has(i));
    return ids.sort((a,b)=>fold(creators(S.items.get(a),9)).localeCompare(fold(creators(S.items.get(b),9)))||(yearOf(S.items.get(a))||"").localeCompare(yearOf(S.items.get(b))||""))};
  function draw(){
    const tags=[...new Set([...NB.annotations.flatMap(a=>a.tags||[]),...NB.notes.flatMap(n=>n.tags||[])])].sort((a,b)=>a.localeCompare(b));
    const cols=[...new Set(NB.annotations.filter(a=>a.kind!=="note").map(a=>a.color))];
    chips.replaceChildren(el("button",{class:"chipbtn"+(!F.tag&&!F.col?" on":""),onclick:()=>{F.tag="";F.col="";draw()}},"All tags"),
      ...cols.map(c=>el("button",{class:"chipbtn dotc"+(F.col===c?" on":""),style:"--c:"+c,title:"Only this colour",onclick:()=>{F.col=F.col===c?"":c;draw()}},"")),
      ...tags.map(t=>el("button",{class:"chipbtn"+(F.tag===t?" on":""),onclick:()=>{F.tag=F.tag===t?"":t;draw()}},"#"+t)));
    const ids=itemOrder();let nA=0,nN=0;
    list.replaceChildren(...(ids.length?ids.map(id=>{const d=S.items.get(id),A=NB.annotations.filter(a=>a.item_id===id&&okA(a)),N=NB.notes.filter(n=>n.item_id===id&&okN(n));nA+=A.length;nN+=N.length;
      return el("div",{class:"nbref"},el("div",{class:"nbh",title:"Show this reference in the library",onclick:()=>{S.sel=new Set([id]);renderList();renderPane();refreshRibbon()}},el("b",{},shortRef(d)),el("span",{}," · "+(d.title||""))),
        ...A.map(a=>el("div",{class:"ann"+(a.kind==="note"?" pnote":""),style:"border-left-color:"+a.color,title:"Open the PDF at this place",onclick:()=>openReader(id,a.attachment_id,a.id)},
          el("div",{class:"m"},(a.kind==="note"?"📝 Note · page ":"Page ")+a.page,el("span",{},el("button",{class:"linkbtn",onclick:e=>{e.stopPropagation();copyText(a.kind==="note"?a.comment:`“${a.text}” (${shortRef(d)}, p. ${a.page})`,"Copied.")}},"copy"))),
          a.kind!=="note"?el("q",{},a.text):null,a.comment?el("div",{class:"c"},a.comment):null,tagChips(a.tags,t=>{F.tag=t;draw()}))),
        ...N.map(n=>el("div",{class:"ann nnote",style:"border-left-color:var(--action)",title:"Show this note",onclick:()=>{S.sel=new Set([id]);S.ptab="notes";renderList();renderPane();refreshRibbon()}},
          el("div",{class:"m"},"Note · "+new Date(n.modified*1000).toLocaleDateString(),el("span",{},el("button",{class:"linkbtn",onclick:e=>{e.stopPropagation();copyText(strip(n.html),"Note copied.")}},"copy"))),
          el("div",{class:"c",style:"white-space:pre-wrap"},strip(n.html).slice(0,600)),tagChips(n.tags,t=>{F.tag=t;draw()}))))})
      :[el("div",{class:"note",style:"margin:20px"},NB.annotations.length||NB.notes.length?"Nothing matches. Clear the search or choose another tag.":"No highlights or notes yet. Open a PDF (double-click a reference with a PDF), select text and pick a colour. Add tags such as method, gap or quote, to find them here later.")]));
    count.textContent=`${ids.length} reference(s) · ${nA} highlight(s) and page note(s) · ${nN} note(s)`}
  const getSecs=()=>sectionsFor(itemOrder(),okA,true,okN);
  WM.open("notebook","Notes & Highlights",()=>({el:el("div",{class:"nbook"},el("div",{class:"row2",style:"flex-wrap:wrap;gap:6px"},qIn,scope,kind),chips,list),
    tools:[count,el("span",{style:"flex:1"}),el("button",{class:"btn",title:"Reload",onclick:async()=>{await loadNotebook();draw()}},"Refresh"),
      el("button",{class:"btn primary",title:"Save what is shown as a Word or PDF file",onclick:e=>summaryMenu(e.currentTarget,getSecs,F.tag?"Highlights - "+F.tag:"Highlights and notes")},"Export summary ▾")]}),{w:Math.min(900,innerWidth-40),h:innerHeight-60});
  draw();
}

/* ================= Watch Folders: PDFs saved in a folder are added by themselves ================= */
function ask(title,text,buttons){return new Promise(res=>{const id="ask"+Date.now();
  WM.open(id,title,()=>({el:el("div",{style:"line-height:1.55"},el("p",{},text),el("div",{class:"row2",style:"justify-content:flex-end;margin-top:14px"},buttons.map(([v,t,cls])=>el("button",{class:"btn "+(cls||""),onclick:()=>{WM.close(id);res(v)}},t))))}),{w:520,h:240})})}
async function pickFolder(start){
  try{if(window.pywebview&&window.pywebview.api&&window.pywebview.api.pick_folder){const r=await window.pywebview.api.pick_folder(start||"");if(r&&r.path)return r.path;if(r&&r.cancelled)return null}}catch(e){}
  const p=window.prompt("Type or paste the folder (for example C:\\Users\\you\\Documents\\Papers or /Users/you/Papers):","");return p&&p.trim()||null}
async function openWatch(){
  let W;try{W=await api("/api/pdfwatch")}catch(e){return toast(e.message,5000)}
  const st=el("div",{class:"muted small",style:"min-height:18px"}),lst=el("div",{});
  const on=el("input",{type:"checkbox"});on.checked=W.on;on.onchange=async()=>{W=await post("/api/pdfwatch",{action:"on",on:on.checked});draw()};
  const addF=async()=>{const p=await pickFolder();if(!p)return;let c;try{c=await post("/api/pdfwatch",{action:"count",path:p,sub:true})}catch(e){return toast(e.message,6000)}
    let existing=true;if(c.pdfs>0){const a=await ask("Watch "+c.path,`This folder already has ${c.pdfs} PDF file(s) (with its subfolders). Add them to your library now, or only PDFs saved from now on?`,[["cancel","Cancel"],["new","Only new PDFs"],["all",`Add all ${c.pdfs} now`,"primary"]]);if(a==="cancel")return;existing=a==="all"}
    try{W=await post("/api/pdfwatch",{action:"add",path:c.path,sub:true,existing});draw();toast(existing&&c.pdfs?`Watching ${c.path}. Its ${c.pdfs} PDF(s) are being added; you can keep working.`:`Watching ${c.path}.`,6000)}catch(e){toast(e.message,6000)}};
  function draw(){
    lst.replaceChildren(...(W.dirs.length?W.dirs.map(d=>{const sub=el("input",{type:"checkbox"});sub.checked=d.sub;sub.onchange=async()=>{W=await post("/api/pdfwatch",{action:"sub",path:d.path,sub:sub.checked});draw()};
        return el("div",{class:"wfold"},el("span",{html:icon("folder",18),style:"display:contents"}),el("div",{style:"flex:1;min-width:0"},el("div",{class:"wpath",title:d.path},d.path),
          el("div",{class:"muted small"},d.exists?`${d.pdfs} PDF(s)`:"Folder not found (moved, renamed, or on a drive that is not connected)",
            el("label",{style:"margin-left:12px;cursor:pointer"},sub," include subfolders"))),
          el("button",{class:"btn",title:"Stop watching this folder (nothing is removed from your library or the folder)",onclick:async()=>{if(!confirm("Stop watching "+d.path+"?\n\nReferences already added stay in your library, and the PDFs stay in the folder."))return;W=await post("/api/pdfwatch",{action:"remove",path:d.path});draw()}},"Stop watching"))})
      :[el("div",{class:"note"},"No folder is watched yet. Add the folder where you save your PDFs (for example Documents\\Papers): every PDF saved there, now or later, becomes a reference with its details.")]));
    st.textContent=W.busy?`Adding ${W.file}…`+(W.queued>1?` (${W.queued-1} more waiting)`:""):W.queued?`${W.queued} PDF(s) waiting to be added…`:W.dirs.length&&W.on?"Watching. New PDFs are added within a few seconds.":W.dirs.length?"Paused.":"";
    const b=$("#stWatch");if(b)b.textContent=watchLabel(W)}
  WM.open("watch","Watch Folders",()=>({el:el("div",{style:"line-height:1.55"},
    el("p",{class:"small",style:"margin:0 0 10px"},"PolyCite watches these folders. When you save or copy a PDF into one of them, PolyCite reads its DOI, arXiv ID or title, finds the details (authors, year, journal…) and adds the reference with the PDF attached, ready to read, highlight and cite. A PDF whose DOI is already in your library is attached to that reference; the same PDF is never added twice. PolyCite keeps its own copy in the library, so your folder is never changed."),
    el("label",{class:"row2",style:"gap:8px;cursor:pointer;font-weight:600;margin-bottom:10px"},on,"Watch these folders"),lst,
    el("div",{class:"row2",style:"justify-content:space-between;margin-top:12px"},el("button",{class:"btn primary",onclick:addF},"+ Add folder…"),el("button",{class:"btn",onclick:async()=>{W=await post("/api/pdfwatch/check",{});draw()}},"Check now")),
    el("div",{style:"margin-top:10px"},st))}),{w:640,h:520});
  draw();
  const tick=setInterval(async()=>{if(!WM.wins.watch)return clearInterval(tick);try{W=await api("/api/pdfwatch");draw()}catch(e){}},2000);
}
function watchLabel(W){return W&&W.dirs&&W.dirs.length?`Watched folders: ${W.dirs.length}`+(W.on?"":" (paused)")+(W.busy||W.queued?" · adding PDFs…":""):"Watch folders for PDFs"}
async function drawWatchStatus(){try{const W=await api("/api/pdfwatch");const b=$("#stWatch");if(b)b.textContent=watchLabel(W)}catch(e){}}

/* ================= windows, menus ================= */
const WM={wins:{},z:100,n:0,
  open(id,title,build,o={}){let w=this.wins[id];if(w){w.title=title;w.build=build;this.fill(w);this.focus(w);return w}
    const W=Math.min(o.w||700,innerWidth-20),H=Math.min(o.h||500,innerHeight-30),k=this.n++%6;
    const node=el("section",{class:"win",role:"dialog","aria-label":title,style:`left:${o.x??Math.max(8,(innerWidth-W)/2+k*24-60)}px;top:${o.y??Math.max(8,Math.min(innerHeight-H-10,70+k*22))}px;width:${W}px;height:${H}px`});
    const tb=el("div",{class:"win-tb"},el("span",{class:"wt"},title),el("button",{title:"Maximise","aria-label":"Maximise",onclick:()=>node.classList.toggle("max"),html:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="5" y="5" width="14" height="14"/></svg>'}),
      el("button",{class:"cl",title:"Close","aria-label":"Close",onclick:()=>this.close(id),html:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M6 6l12 12M18 6 6 18"/></svg>'}));
    node.append(tb);document.body.append(node);w={id,node,title,build};this.wins[id]=w;
    tb.addEventListener("pointerdown",e=>{if(e.target.closest("button"))return;this.focus(w);if(node.classList.contains("max"))return;const r=node.getBoundingClientRect(),sx=e.clientX-r.left,sy=e.clientY-r.top;tb.setPointerCapture(e.pointerId);
      const mv=ev=>{node.style.left=Math.min(innerWidth-80,Math.max(-r.width+120,ev.clientX-sx))+"px";node.style.top=Math.min(innerHeight-40,Math.max(0,ev.clientY-sy))+"px"};const up=()=>{tb.removeEventListener("pointermove",mv);tb.removeEventListener("pointerup",up)};tb.addEventListener("pointermove",mv);tb.addEventListener("pointerup",up)});
    tb.addEventListener("dblclick",()=>node.classList.toggle("max"));node.addEventListener("pointerdown",()=>this.focus(w),true);
    this.fill(w);this.focus(w);return w},
  fill(w){[...w.node.children].slice(1).forEach(c=>c.remove());w.node.querySelector(".wt").textContent=w.title;const out=w.build(w);
    if(out.tools)w.node.append(el("div",{class:"win-tools"},out.tools));w.node.append(el("div",{class:"win-body"},out.el))},
  focus(w){Object.values(this.wins).forEach(x=>x.node.classList.toggle("inactive",x!==w));w.node.style.zIndex=++this.z},
  close(id){const w=this.wins[id];if(!w)return;w.node.remove();delete this.wins[id]}};
let ctxEl=null;
function ctx(e,items){closeCtx();ctxEl=el("div",{class:"ctx",role:"menu"},items.map(it=>it==="-"?el("hr"):it.label?el("div",{class:"lbl"},it.label):el("button",{role:"menuitem",class:it[2]||null,onclick:()=>{closeCtx();it[1]()}},it[0])));
  document.body.append(ctxEl);const r=ctxEl.getBoundingClientRect();ctxEl.style.left=Math.min(e.clientX,innerWidth-r.width-6)+"px";ctxEl.style.top=Math.min(e.clientY,innerHeight-r.height-6)+"px"}
function closeCtx(){ctxEl&&ctxEl.remove();ctxEl=null}
document.addEventListener("pointerdown",e=>{if(ctxEl&&!ctxEl.contains(e.target))closeCtx()});
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&$(".annedit"))return;if(e.key==="Escape"){closeCtx();const top=Object.values(WM.wins).sort((a,b)=>b.node.style.zIndex-a.node.style.zIndex)[0];if(top&&!/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName))WM.close(top.id)}
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="f"){e.preventDefault();$("#q").focus()}
  if((e.ctrlKey||e.metaKey)&&e.shiftKey&&e.key.toLowerCase()==="c"&&S.sel.size){e.preventDefault();copyCitation()}});

/* ================= drag and drop files onto the window ================= */
let dd=0,dz=null;
document.addEventListener("dragenter",e=>{if(![...e.dataTransfer.types].includes("Files"))return;dd++;if(!dz){dz=el("div",{class:"dropzone"},el("div",{},"Drop to add",el("small",{},"PDFs are recognised and added; RIS, BibTeX, EndNote XML and other reference files are imported.")));document.body.append(dz)}});
document.addEventListener("dragleave",e=>{if(![...e.dataTransfer.types].includes("Files"))return;if(--dd<=0){dd=0;dz&&dz.remove();dz=null}});
document.addEventListener("dragover",e=>{if([...e.dataTransfer.types].includes("Files"))e.preventDefault()});
document.addEventListener("drop",async e=>{if(!e.dataTransfer.files.length)return;e.preventDefault();dd=0;dz&&dz.remove();dz=null;
  const fs=[...e.dataTransfer.files],row=e.target.closest&&e.target.closest(".row");
  const pdfs=fs.filter(f=>/\.pdf$/i.test(f.name)),others=fs.filter(f=>!/\.pdf$/i.test(f.name));
  if(row&&fs.length){const fd=new FormData();fs.forEach(f=>fd.append("file",f));await api("/api/files/"+row.dataset.id,{method:"POST",body:fd});toast(`${fs.length} file(s) attached to the reference.`);return reload()}
  for(const f of others){if(/\.docx$/i.test(f.name)){toast("To format a Word document, use Format Word Document.");continue}await importFile(f)}
  if(pdfs.length)importPdfs(pdfs)});

/* ================= title bar, help, start ================= */
function applyTheme(t){t?document.documentElement.setAttribute("data-theme",t):document.documentElement.removeAttribute("data-theme")}
applyTheme(store.get("polycite:theme"));
$("#themeBtn").onclick=()=>{const cur=document.documentElement.getAttribute("data-theme"),dark=cur==="dark"||(!cur&&matchMedia("(prefers-color-scheme: dark)").matches);const t=dark?"light":"dark";applyTheme(t);store.set("polycite:theme",t)};
$("#aboutBtn").onclick=()=>WM.open("about","About PolyCite",()=>({el:el("div",{style:"line-height:1.65"},
  el("p",{style:"font:700 20px var(--font-display)"},"PolyCite ",el("span",{class:"release"},"1.0.0")),
  el("p",{class:"note",style:"margin:6px 0 10px"},"Please report problems and suggestions, with a short description of what you did, so that they can be corrected."),
  el("p",{},"A reference manager that runs on your own computer: collect references and PDFs, organise them, highlight and take notes, cite in more than 10,000 styles and format Word documents."),
  el("p",{class:"muted",style:"margin-top:8px"},"Your library: ",el("b",{},S.folder)),
  el("h4",{style:"margin:14px 0 6px;font-size:14px"},"Credits"),
  el("ul",{class:"small",style:"padding-left:18px;margin:0"},el("li",{},"Citation styles and locales: the Citation Style Language project (citationstyles.org), licensed CC BY-SA 3.0."),
    el("li",{},"Citation formatting: citeproc-js by Frank Bennett, Common Public Attribution License."),el("li",{},"PDF display: pdf.js by Mozilla, Apache License 2.0."),
    el("li",{},"Reference data when you look up identifiers: Crossref, DataCite, PubMed (NCBI), arXiv, Open Library, Google Books.")),
  el("p",{class:"muted small",style:"margin-top:10px"},"© Academic Consultant & Publisher. Free for research and teaching."))}),{w:620,h:470});

/* ================= Word add-in (cite while you write) ================= */
async function openAddin(){
  const body=el("div",{});
  let st=null;
  const tick=(ok,label,help)=>el("div",{class:"row2",style:"gap:10px;padding:7px 0;border-bottom:1px solid var(--line);flex-wrap:nowrap"},
    el("span",{style:`width:22px;height:22px;border-radius:50%;display:grid;place-items:center;flex:none;font-weight:700;color:#fff;background:${ok?"#0F7B5F":"#B9C2CF"}`},ok?"✓":"·"),
    el("div",{},el("b",{},label),help?el("div",{class:"muted small"},help):null));
  const draw=()=>{
    const mac=st&&st.platform==="darwin",all=st&&st.trusted&&st.registered&&st.https;
    body.replaceChildren(
      el("div",{class:"note ok",style:"margin:0 0 12px"},el("b",{},"Cite while you write. "),"PolyCite adds a PolyCite tab to Microsoft Word: search your library, insert citations at the cursor, and the reference list is created at the end of your document and kept up to date in the style you choose. Switching styles, numbering and footnotes are handled for you."),
      !st?el("p",{},"Checking…"):!st.supported?el("div",{class:"note"},"The Word add-in is available for Microsoft Word on Windows and Mac."):el("div",{},
        tick(st.trusted,"Secure connection for Word",st.trusted?"A certificate valid only for this computer (localhost) is trusted.":(mac?"macOS will ask for your login password once.":"Windows will ask once whether to install the certificate “PolyCite Word Add-in (localhost only)”: click Yes.")),
        tick(st.registered&&(mac||!!st.catalog),mac||st.catalog||!st.registered?"PolyCite offered to Word":"PolyCite registered with Word (the developer way)",
          mac?(st.registered?"Word loads PolyCite when it starts.":"PolyCite tells Word where to find its PolyCite tab.")
          :st.catalog?"As a Trusted Add-in Catalog: Word keeps the PolyCite tab after a restart.":st.registered?"Since a Microsoft 365 update (September 2026) Word forgets add-ins registered this way when it restarts. Click Repair: Windows asks once to share PolyCite's add-in folder with you (click Yes).":"PolyCite tells Word where to find its PolyCite tab."),
        tick(st.https,"PolyCite connection for Word is running",st.https?(st.helper&&st.keep?"Ready whenever Word is open, even after you close this window.":"Keep PolyCite open while you write."):(st.error||"Starts after set-up, and whenever PolyCite is open.")),
        el("div",{class:"row2",style:"margin-top:14px;gap:8px"},
          el("button",{class:"btn primary",onclick:install},all?"Repair or renew":"Set up Word add-in"),
          (st.registered||st.trusted)?el("button",{class:"btn",onclick:remove},"Remove from Word"):null,
          el("label",{class:"row2",style:"gap:6px;margin-left:auto;cursor:pointer"},el("input",{type:"checkbox",checked:st.helper?(st.keep&&st.autostart):st.autostart,onchange:e=>autostart(e.target.checked)}),st.helper?"Keep PolyCite ready for Word (starts quietly when I log in)":"Start PolyCite when I log in")),
        all?el("div",{class:"note",style:"margin-top:14px"},el("b",{},"Next: "),el("ol",{style:"margin:6px 0 0;padding-left:20px"},
          el("li",{},"Quit Word completely and open it again."),
          !mac&&st.catalog?el("li",{},el("b",{},"One time only: "),"in Word choose ",el("b",{},"Home → Add-ins → More Add-ins")," (or ",el("b",{},"Get Add-ins"),"), open the tab ",el("b",{},"SHARED FOLDER"),", click ",el("b",{},"PolyCite")," and ",el("b",{},"Add"),". From then on the PolyCite tab is there every time Word opens."):null,
          el("li",{},"Open the ",el("b",{},"PolyCite")," tab of Word's ribbon and click ",el("b",{},"Insert Citation"),". A PolyCite window opens: type an author or title and double-click the reference."),
          el("li",{},"The reference list appears at the end of the document. Right-click a citation → ",el("b",{},"PolyCite")," to show it as (Smith, 2020) or Smith (2020); ",el("b",{},"Style & Format")," sets style and font."),
          el("li",{},"Don't see the PolyCite tab? ",st.helper&&!(st.keep&&st.autostart)?"Tick “Keep PolyCite ready for Word” above, restart Word, and check again. Otherwise ":"",mac?"In Word choose Insert → Add-ins → My Add-ins and pick PolyCite.":st.catalog?"Restart Word and add it from Add-ins → More Add-ins → SHARED FOLDER (step 2).":"In Word choose Home (or Insert) → Add-ins → My Add-ins → Developer Add-ins and pick PolyCite, then click Repair above so Word keeps it."))):null,
        el("p",{class:"muted small",style:"margin-top:12px"},"Needs Word for Microsoft 365 or Word 2021/2024, on Windows or Mac. Word needs an internet connection when it opens a PolyCite window (to load Microsoft's add-in library). Your references stay on this computer. ",
          el("button",{class:"linkbtn",onclick:()=>post("/api/word_addin/show_manifest").catch(e=>toast(e.message))},"Show the add-in file"))));
  };
  const refresh=async()=>{try{st=await api("/api/word_addin/status")}catch(e){st={supported:false}}draw()};
  const install=async()=>{try{st=await busy(st&&st.platform==="darwin"?"Setting up: enter your password if macOS asks":"Setting up: click Yes if Windows asks about a certificate or about sharing PolyCite's add-in folder",()=>post("/api/word_addin/install"));draw();toast(st.catalog?"PolyCite is ready. Restart Word, then add it once from Add-ins → More Add-ins → SHARED FOLDER.":"PolyCite is ready in Word. Restart Word to see it.",9000)}catch(e){toast(e.message,9000);refresh()}};
  const remove=async()=>{if(!confirm("Remove PolyCite from Word? Close Word first, so that Word's own copy of the add-in can be cleared too. Citations already in your documents stay as they are."))return;try{st=await post("/api/word_addin/remove");draw();toast("Removed. Restart Word.")}catch(e){toast(e.message,7000)}};
  const autostart=async on=>{try{st=await post("/api/word_addin/autostart",{on});draw()}catch(e){toast(e.message,6000);refresh()}};
  WM.open("addin","PolyCite for Microsoft Word",()=>({el:body}),{w:720,h:600});
  draw();refresh();
}

/* ================= restore a backup ================= */
$("#fRestore").onchange=async e=>{const f=e.target.files[0];e.target.value="";if(!f)return;
  if(!confirm(`Replace your library with the backup "${f.name}"?\n\nYour current library is first saved as a backup in Downloads, so nothing is lost.`))return;
  if(!await saveAll())return;
  const fd=new FormData();fd.append("file",f);
  try{const j=await busy("Restoring "+f.name,()=>api("/api/restore",{method:"POST",body:fd}));await reload(false);
    toast(`Library restored: ${j.items} reference(s). The previous library was saved as ${j.safety.split(/[\\/]/).pop()}.`,8000)}catch(err){toast(err.message,7000)}};

/* ================= files arriving from outside (double-click, Downloads) ================= */
function drawAuto(){const b=$("#stAuto");if(b)b.textContent="Auto-import from Downloads: "+(S.autoImport?"On":"Off")}
$("#stAuto").onclick=()=>openAutoImport();
async function openAutoImport(){
  let w={};try{w=await api("/api/watch")}catch(e){}
  const path=el("input",{class:"in",value:w.custom?w.dir:"",placeholder:w.downloads||"Downloads"});
  const sw=el("input",{type:"checkbox"});sw.checked=!!S.autoImport;
  const res=el("div",{class:"muted small",style:"margin-top:8px"});
  sw.onchange=async()=>{S.autoImport=sw.checked;drawAuto();try{await post("/api/settings",{auto_import:S.autoImport})}catch(e){}};
  WM.open("autoimp","Auto-import from Downloads",()=>({el:el("div",{style:"line-height:1.55"},
    el("label",{class:"row2",style:"gap:8px;cursor:pointer;font-weight:600"},sw,"Import reference files I download automatically"),
    el("p",{class:"small",style:"margin:8px 0"},"PolyCite watches ",el("b",{},w.dir||"your Downloads folder"),". Files saved there (RIS, EndNote .enw, BibTeX .bib, RefWorks, PubMed .nbib) are imported within a few seconds, also those downloaded while PolyCite was closed."),
    el("h4",{style:"margin:12px 0 4px;font-size:13.5px"},"From Google Scholar"),
    el("ul",{class:"small",style:"margin:0;padding-left:18px"},
      el("li",{},"Click ",el("b",{},"Cite")," under an article, then ",el("b",{},"RefMan")," or ",el("b",{},"EndNote"),": the file is downloaded and imported by itself."),
      el("li",{},el("b",{},"BibTeX")," opens as text in a browser tab: press Ctrl+A, Ctrl+C there, then Ctrl+V in PolyCite (or ",el("b",{},"Paste References"),")."),
      el("li",{},el("b",{},"RefWorks")," sends the reference to the RefWorks website, not to a file: use RefMan instead.")),
    el("h4",{style:"margin:12px 0 4px;font-size:13.5px"},"Your browser saves downloads somewhere else?"),
    el("p",{class:"small",style:"margin:0 0 6px"},"Paste that folder (for example D:\\Downloads), or leave empty for the Downloads folder."),
    el("div",{class:"row2",style:"flex-wrap:nowrap"},path,el("button",{class:"btn",onclick:async()=>{try{await post("/api/settings",{watch_dir:path.value});toast("Saved. PolyCite now watches "+(path.value.trim()||"your Downloads folder")+".");WM.close("autoimp");openAutoImport()}catch(e){toast(e.message,6000)}}},"Save")),
    el("div",{class:"row2",style:"justify-content:space-between;margin-top:14px"},el("button",{class:"btn",onclick:async()=>{try{const j=await post("/api/watch/check",{minutes:120});res.textContent=j.n?`${j.n} file(s) imported.`:"No new reference files from the last two hours.";if(j.n)reload()}catch(e){res.textContent=e.message}}},"Check now"),res))}),{w:600,h:560});
}
/* ---------- Search Online: Semantic Scholar and OpenAlex ---------- */
async function openOnline(q0){
  const q=el("textarea",{class:"in grow1",rows:1,placeholder:"A topic, title or author (e.g. SME performance) — or paste DOIs, ISBNs, PubMed or arXiv IDs"},q0||"");
  const fitQ=()=>{q.style.height="34px";q.style.height=Math.min(120,Math.max(34,q.scrollHeight+2))+"px"};q.addEventListener("input",fitQ);
  const where=el("select",{class:"in",style:"width:auto",title:"Where to search"},[["all","All: Semantic Scholar, OpenAlex, Crossref"],["s2","Semantic Scholar"],["openalex","OpenAlex"],["crossref","Crossref"]].map(([v,t])=>{const o=el("option",{value:v},t);if(v===(S.onlineWhere||"all"))o.selected=true;return o}));
  const warn=el("div",{class:"note warn",style:"display:none;margin-top:8px"});
  const showWarn=msgs=>{if(!msgs||!msgs.length){warn.style.display="none";return}
    warn.replaceChildren(el("div",{},msgs.join(" ")),...(/OpenAlex/.test(msgs.join(" "))&&!(S.onlineKeys||{}).openalex?[el("div",{class:"row2",style:"margin-top:6px"},el("button",{class:"btn primary",onclick:()=>{keys.open=true;keys.scrollIntoView({block:"end"})}},"Get a free OpenAlex key (1 minute)"))]:[]));warn.style.display="block"};
  const yr=el("input",{class:"in",style:"width:110px",placeholder:"Years, e.g. 2018-2025",title:"Publication years: 2020, 2018-2025, 2018- or -2010"});
  const res=el("div",{class:"olres"},el("div",{class:"empty",style:"position:static;padding:30px"},el("div",{},el("b",{},"Find a paper and add it"),"Type a topic, title or author to search Semantic Scholar, OpenAlex and Crossref, or paste one or more DOIs, ISBNs, PubMed or arXiv IDs to fetch them exactly. Then click Add, and cite in Word as usual.")));
  const addBtn=el("button",{class:"btn primary",disabled:""},"Add selected");
  const info=el("span",{class:"muted small"});
  let rows=[],picked=new Set();
  const draw=()=>{addBtn.disabled=!picked.size;addBtn.textContent=picked.size?`Add ${picked.size} selected`:"Add selected";
    if(!rows.length)return;
    res.replaceChildren(...rows.map((r,i)=>{const c=r.csl,au=(c.author||[]).map(a=>a.family||a.literal||"").filter(Boolean),yr=c.issued&&c.issued["date-parts"]?c.issued["date-parts"][0][0]:"";
      const cb=el("input",{type:"checkbox",checked:picked.has(i),disabled:r.in_library?"":null,onchange:e=>{e.target.checked?picked.add(i):picked.delete(i);draw()}});
      return el("div",{class:"olr"},cb,el("div",{},el("div",{class:"t"},c.title),
        el("div",{class:"m"},[au.length>3?au.slice(0,3).join(", ")+" et al.":au.join(", "),yr].filter(Boolean).join(" · ")),
        c["container-title"]?el("div",{class:"v"},c["container-title"]+(c.volume?`, ${c.volume}`:"")+(c.issue?`(${c.issue})`:"")+(c.page?`, ${c.page}`:"")):null,
        el("div",{class:"bd"},el("span",{},r.source),r.cites!=null?el("span",{},`Cited by ${Number(r.cites).toLocaleString()}`):null,c.DOI&&r.source!=="DOI"?el("span",{},"DOI"):null,
          r.pdf?el("a",{title:r.pdf,onclick:()=>{if(/^https?:\/\//i.test(r.pdf))window.open(r.pdf)}},"Free PDF ↗"):null,r.in_library?el("span",{class:"lib"},"In your library"):null)),
        r.in_library?el("button",{class:"btn",onclick:()=>{S.view={kind:"all"};S.sel=new Set([r.in_library]);renderNav();renderList();renderPane();refreshRibbon();WM.close("online")}},"Show")
          :el("button",{class:"btn",onclick:()=>add([i])},"Add"))}))};
  const go=async()=>{const t=q.value.trim();if(t.length<2){q.focus();return}
    S.onlineWhere=where.value;post("/api/settings",{online_where:where.value}).catch(()=>{});
    res.replaceChildren(el("div",{class:"empty",style:"position:static;padding:30px"},"Searching "+where.options[where.selectedIndex].text.replace(/^All: /,"")+"…"));picked.clear();rows=[];draw();showWarn([]);
    try{const j=await post("/api/online/search",{q:t,where:where.value,year:yr.value.trim(),limit:25});rows=j.results;
      info.textContent=`${rows.length} result${rows.length===1?"":"s"}`;showWarn(j.messages);
      rows.forEach((r,i)=>{if(r.exact&&!r.in_library)picked.add(i)});  // fetched by DOI/ISBN/PubMed/arXiv: ready to add
      if(!rows.length)res.replaceChildren(el("div",{class:"empty",style:"position:static;padding:30px"},"Nothing found. Try other words or fewer years."));else draw()}
    catch(e){res.replaceChildren(el("div",{class:"empty",style:"position:static;padding:30px"},el("div",{},el("b",{},"No results this time"),e.message)));showWarn(/OpenAlex/.test(e.message)?["Tip: with a free OpenAlex key you get your own daily searches."]:[])}};
  const add=async idx=>{const items=idx.map(i=>rows[i].csl);
    try{const j=await busy(`Adding ${items.length} reference${items.length>1?"s":""} (complete details from the DOI)`,()=>post("/api/online/add",{items,collection:S.view.kind==="col"?S.view.id:null}));
      await reload();idx.forEach(i=>{rows[i].in_library=j.ids[idx.indexOf(i)]||j.existing[0]||true;picked.delete(i)});draw();
      toast(`${j.ids.length} reference${j.ids.length===1?"":"s"} added to your library`+(j.existing.length?`; ${j.existing.length} already there`:"")+".",4500);
      S.sel=new Set(j.ids);renderList();renderPane();refreshRibbon()}catch(e){toast(e.message,6000)}};
  addBtn.onclick=()=>add([...picked]);
  q.addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();go()}});yr.addEventListener("keydown",e=>{if(e.key==="Enter")go()});
  const K=S.onlineKeys||{};
  const keys=el("details",{style:"margin-top:8px"},el("summary",{class:"small",style:"cursor:pointer;color:var(--action)"},"API keys (free, optional)"+(K.openalex||K.s2?": saved":"")),
    (()=>{const a=el("input",{class:"in",placeholder:K.s2?"Semantic Scholar key saved (type to replace)":"Semantic Scholar API key"}),b=el("input",{class:"in",placeholder:K.openalex?"OpenAlex key saved (type to replace)":"Paste your OpenAlex API key here"});
      const save=async()=>{const v={s2:a.value.trim()||undefined,openalex:b.value.trim()||undefined};const cur={};if(v.s2!==undefined)cur.s2=v.s2;if(v.openalex!==undefined)cur.openalex=v.openalex;
        if(!Object.keys(cur).length)return toast("Paste a key first.");
        await post("/api/settings",{online_keys:cur});S._keys=Object.assign({},S._keys||{},cur);S.onlineKeys=Object.assign({},S.onlineKeys,{s2:!!S._keys.s2||K.s2,openalex:!!S._keys.openalex||K.openalex});
        toast("Key saved. Search again.");a.value="";b.value=""};
      return el("div",{class:"small",style:"line-height:1.55"},
        el("p",{style:"margin:6px 0"},el("b",{},"OpenAlex (recommended): "),"without a key, all computers on your internet connection share about 100 searches a day. A free key gives you your own, ten times more. ",
          el("button",{class:"linkbtn",onclick:()=>window.open("https://openalex.org/settings/api")},"1. Open openalex.org/settings/api ↗"),", sign in or create a free account with your e-mail, copy the key, then 2. paste it here:"),
        el("div",{class:"row2",style:"flex-wrap:nowrap"},b,el("button",{class:"btn primary",onclick:save},"Save")),
        el("p",{style:"margin:8px 0 4px"},el("b",{},"Semantic Scholar: "),"works without a key but is often busy. A free key is approved by e-mail within a few days: ",el("button",{class:"linkbtn",onclick:()=>window.open("https://www.semanticscholar.org/product/api#api-key-form")},"request a key ↗")),
        el("div",{class:"row2",style:"flex-wrap:nowrap"},a,el("button",{class:"btn",onclick:save},"Save")),
        el("p",{class:"muted",style:"margin:6px 0 0"},"Crossref needs no key. Keys are stored only on this computer, in your PolyCite library."))})());
  WM.open("online","Find & Add References",()=>({el:el("div",{style:"display:flex;flex-direction:column;height:100%"},
    el("div",{class:"olbar"},q,where,yr,el("button",{class:"btn primary",onclick:go},"Search")),warn,res,
    el("div",{class:"row2",style:"justify-content:space-between;margin-top:8px"},info,addBtn),keys)}),{w:860,h:640});
  setTimeout(()=>{q.focus();if(q0)go()},30)}
/* ---------- paste references (Google Scholar BibTeX page, RIS text, a reference file's content) ---------- */
const looksRefs=t=>/^\s*@\w+\s*[{(]/m.test(t)||/^TY  - /m.test(t)||/^%0 /m.test(t)||/^RT /m.test(t)||/^PMID- /m.test(t);
async function importText(t){
  try{const j=await busy("Importing pasted references",()=>post("/api/import_text",{text:t,collection:S.view.kind==="col"?S.view.id:null}));
    await reload();S.sel=new Set(j.ids);renderList();renderPane();refreshRibbon();
    notice(`${j.ids.length} reference${j.ids.length===1?"":"s"} imported from pasted ${j.kind} text.`,false,[["Undo",async()=>{await post("/api/items/purge",{ids:j.ids});await reload();toast("Import undone.")}]]);return true}
  catch(e){toast(e.message,6000);return false}}
function openPaste(){
  const ta=el("textarea",{class:"in",rows:12,placeholder:"@article{henseler2015new,\n  title={A new criterion for assessing discriminant validity…},\n  author={Henseler, J{\\\"o}rg and Ringle, Christian M and Sarstedt, Marko},\n  …\n}\n\nor RIS (TY  - JOUR …), EndNote, RefWorks or PubMed text"});
  ta.value=drafts.get("paste")?.data||"";
  ta.oninput=()=>{const data=ta.value;if(!data.trim()){forget("paste");return}
    stage("paste",{data,save:async()=>{if(!await importText(data))throw Error("Check the text in Paste References.")},done:()=>WM.close("paste")})};
  WM.open("paste","Paste References",()=>({el:el("div",{},
    el("p",{class:"muted small",style:"margin:0 0 8px"},"Google Scholar: click Cite → BibTeX, press Ctrl+A and Ctrl+C on the page that opens, and paste it here (Ctrl+V). Several references at once are fine."),ta,
    el("div",{class:"row2",style:"justify-content:flex-end;margin-top:8px"},el("button",{class:"btn primary",onclick:async()=>{ta.oninput();await saveOne("paste")}},"Import")))}),{w:640,h:470});
  setTimeout(()=>ta.focus(),30)}
document.addEventListener("paste",e=>{
  const a=document.activeElement;if(a&&(a.tagName==="INPUT"||a.tagName==="TEXTAREA"||a.isContentEditable))return;
  const t=(e.clipboardData&&e.clipboardData.getData("text"))||"";
  if(t&&looksRefs(t)){e.preventDefault();importText(t)}});
/* ---------- drag the border to widen the reference details ---------- */
(function splitter(){
  const work=$("#work"),pane=$("#pane"),h=el("div",{class:"split",title:"Drag to widen or narrow the details"});work.append(h);
  let frame=0,width=-1;
  const place=()=>{
    if(frame)return;
    frame=requestAnimationFrame(()=>{
      frame=0;
      const next=pane.offsetWidth,left=pane.offsetLeft;
      h.style.left=left+"px";h.style.display=next?"block":"none";
      if(next!==width){width=next;fitGrow()}
    });
  };
  try{const w=+localStorage.getItem("pc_paneW");if(w>=300)work.style.setProperty("--paneW",w+"px")}catch(e){}
  h.addEventListener("pointerdown",e=>{
    e.preventDefault();h.classList.add("on");h.setPointerCapture(e.pointerId);
    const bounds=work.getBoundingClientRect();
    const mv=ev=>{const w=Math.max(300,Math.min(bounds.width-420,bounds.right-ev.clientX));work.style.setProperty("--paneW",w+"px");place()};
    const up=()=>{h.classList.remove("on");h.removeEventListener("pointermove",mv);h.removeEventListener("lostpointercapture",up);
      try{localStorage.setItem("pc_paneW",parseInt(getComputedStyle(work).getPropertyValue("--paneW")))}catch(e){}};
    h.addEventListener("pointermove",mv);h.addEventListener("lostpointercapture",up)
  });
  h.addEventListener("dblclick",()=>{work.style.removeProperty("--paneW");try{localStorage.removeItem("pc_paneW")}catch(e){}place()});
  window.addEventListener("resize",place);new ResizeObserver(place).observe(pane);place();
})();
let fitFrame=0;
function fitGrow(){
  if(fitFrame)return;
  fitFrame=requestAnimationFrame(()=>{
    fitFrame=0;
    const fields=$$("#pane textarea.grow");
    for(const field of fields)field.style.height="30px";
    const heights=fields.map(t=>Math.max(30,t.scrollHeight+2));
    fields.forEach((t,i)=>t.style.height=heights[i]+"px");
  })
}
function notice(text,bad,actions){const box=$("#notice"),n=el("div",{class:"nt"+(bad?" bad":"")},el("span",{},text),...(actions||[]).map(([l,f])=>el("button",{onclick:()=>{f();n.remove()}},l)),el("button",{class:"x","aria-label":"Close",onclick:()=>n.remove()},"×"));
  box.append(n);setTimeout(()=>n.remove(),20000)}
let evLast=0;
async function pollEvents(){
  if(approved)return;
  try{const j=await api("/api/events?since="+evLast);evLast=j.last;
    if(j.events.length){await reload();
      for(const e of j.events){
        const how=e.source==="downloads"?" from your Downloads":"";
        if(e.kind==="pdf_watch"){const id0=e.ids[0],show=()=>{S.view={kind:"recent"};S.sel=new Set(e.ids);renderNav();renderList();renderPane();refreshRibbon()};
          notice(e.status==="attached"?`PDF from your watched folder attached to a reference already in your library (${e.file}).`
            :e.recognised?`PDF from your watched folder added with its details: ${e.file}.`:`PDF from your watched folder added: ${e.file}. Its details were not found: please check them, or use Update from DOI.`,!e.recognised&&e.status!=="attached",
            [["Show",show],["Read",()=>openReader(id0)]]);drawWatchStatus();continue}
        if(e.kind==="import")notice(`${e.n} reference${e.n===1?"":"s"} imported${how} (${e.file}).`,false,[["Show",()=>{S.view={kind:"recent"};S.sel=new Set(e.ids);renderNav();renderList();renderPane();refreshRibbon()}],["Undo",async()=>{await post("/api/items/purge",{ids:e.ids});await reload();toast("Import undone.")}]]);
        else notice(`${e.file} could not be imported: ${e.error}`,true);
      }}}catch(e){}
  setTimeout(pollEvents,2500)}
setTimeout(pollEvents,800);

$("#helpBtn").onclick=()=>WM.open("help","Help: getting started",()=>({el:el("div",{style:"line-height:1.6"},
  el("ol",{style:"padding-left:20px;margin:0"},
    el("li",{},el("b",{},"Add references: "),"Find & Add (search a topic, title or author, or paste DOIs, ISBNs, PubMed or arXiv IDs), drop PDF files on the window, Paste References, or Import File (RIS, BibTeX, EndNote, RefWorks, PubMed, CSL-JSON)."),
    el("li",{},el("b",{},"From Google Scholar: "),"click Cite → RefMan or EndNote under an article. With Auto-import from Downloads on (bottom of the window) the reference arrives in PolyCite by itself; or double-click the downloaded file. BibTeX opens as text: copy it (Ctrl+A, Ctrl+C) and press Ctrl+V in PolyCite. RefWorks goes to the RefWorks website, so use RefMan."),
    el("li",{},el("b",{},"Coming from EndNote: "),"in EndNote choose File > Export, Output style 'RefMan (RIS) Export' or 'XML', then Import File here. ",el("b",{},"Mendeley: "),"File > Export > BibTeX or RIS. ",el("b",{},"Zotero: "),"right-click My Library > Export > RIS or BibTeX."),
    el("li",{},el("b",{},"Organise: "),"folders (drag references onto a folder), tags, stars, Find Duplicates."),
    el("li",{},el("b",{},"Read: "),"Open & Read PDF, or double-click a reference with a PDF. Select text and pick a colour to highlight it; “+ Comment & tags” adds a comment and tags (method, gap, quote…); 📝 Page note puts a note anywhere on a page; Find searches the PDF."),
    el("li",{},el("b",{},"Notes & Highlights: "),"every highlight, page note and note of your library in one window: search, filter by tag or colour, click one to open the PDF at that place, and Export summary to Word or PDF."),
    el("li",{},el("b",{},"Watch Folders: "),"choose the folders where you save PDFs. PDFs saved there are added by themselves, with their details (authors, year, journal) read from the DOI or title."),
    el("li",{},el("b",{},"Cite: "),"choose a style (10,000+), select references, then Citation or Reference copies formatted text that keeps italics in Word. Bibliography makes a full reference list, also as a Word file."),
    el("li",{},el("b",{},"Cite while you write in Word: "),"click Word Add-in once to set it up. Then in Word, PolyCite tab → Insert Citation opens a PolyCite window: insert citations at the cursor; the reference list is kept up to date at the end of the document."),
    el("li",{},el("b",{},"Or use placeholders: "),"put placeholders like {Smith, 2020} or the copied {Smith, 2020 #12} in your text, then Format Word Document creates a formatted copy with citations and the reference list."),
    el("li",{},el("b",{},"Safety: "),"Back Up Library saves everything (references, notes, PDFs) in one ZIP file in Downloads; Restore Backup brings it back.")),
  el("h4",{style:"margin:14px 0 6px;font-size:14px"},"Keyboard"),el("p",{class:"small"},"Ctrl+S or ⌘S save all edits · Ctrl+F search · Ctrl+A select all · Delete move to Trash · Ctrl+Shift+C copy citation · Enter open PDF · Esc close a window"))}),{w:700,h:560});
// Each draft survives pane changes. Serialize commits per editor, including repeated save commands.
const drafts=new Map(),writing=new Map();
let closing=false,approved=false;
function saveLabel(){
  const b=$("#saveLib");
  b.textContent=writing.size?"Saving…":drafts.size?"Save · "+drafts.size:"Save";
  b.classList.toggle("pending",!!drafts.size);
}
function stage(key,d){drafts.set(key,d);saveLabel()}
function forget(key){drafts.delete(key);saveLabel()}
async function saveOne(key){
  if(writing.has(key))return writing.get(key);
  const run=async()=>{
    try{
      while(drafts.has(key)){
        const d=drafts.get(key);
        await d.save();
        if(drafts.get(key)===d){forget(key);d.done?.()}
      }
      status("Saved to your library.");return true;
    }catch(e){toast("Could not save. "+e.message,8000);status("Save failed. "+e.message,true);return false}
    finally{writing.delete(key);saveLabel()}
  };
  const task=Promise.resolve().then(run);writing.set(key,task);saveLabel();return task
}
async function saveAll(){
  while(drafts.size||writing.size){
    const key=writing.size?writing.keys().next().value:drafts.keys().next().value;
    if(!await saveOne(key))return false;
  }
  return true
}
function choice(title,content,actions){
  return new Promise(resolve=>{
    const d=el("dialog",{class:"pcDialog","aria-label":title},el("h2",{},title),content,
      el("div",{class:"row2",style:"justify-content:flex-end;margin-top:22px;gap:8px"},
      actions.map(([value,label,primary])=>el("button",{class:"btn"+(primary?" primary":""),"data-choice":value,autofocus:value==="cancel",onclick:()=>d.close(value)},label))));
    document.body.append(d);
    d.onclose=()=>{d.remove();resolve(d.returnValue||"cancel")};d.showModal();
  })
}
async function saveMenu(exit=false){
  const n=drafts.size;
  const name=el("input",{class:"in",placeholder:"Optional file name",maxlength:80,"aria-label":"Copy name"});
  const msg=n?n+" unsaved "+(n===1?"edit":"edits")+" in your library. Discard affects only pending changes.":"Your library is saved locally.";
  const r=await choice(exit?"Save changes before closing?":"Save your library",
    el("div",{},el("p",{},msg),el("p",{class:"muted small"},"Choose Save a copy to keep a ZIP of your library and attachments in Downloads. Use Restore Backup to reopen it."),name,
      exit&&S.keep?el("p",{class:"small"},"The Word helper will stay available in the background."):null),
    [["cancel","Cancel"],...(exit?[["discard","Discard"]]:[]),["copy",exit?"Save copy & close":"Save a copy"],["save",exit?"Save & close":"Save now",true]]);
  if(r==="cancel")return false;
  if(r==="discard")return !writing.size;
  if(!await saveAll())return false;
  if(r==="copy"){
    const j=await busy("Saving a copy",()=>post("/api/backup",{name:name.value.trim()}));
    toast("Copy saved in "+j.path,7000);
  }else toast("Saved to your library.");
  return !drafts.size
}
window.polyciteClose=async()=>{
  if(closing||approved)return;
  closing=true;
  try{
    if(writing.size)status("Finishing your save before closing…");
    for(const w of writing.values())if(!await w)return;
    if(drafts.size&&!await saveMenu(true))return;
    approved=true;
    if(window.pywebview?.api?.finish_close){
      let guard;
      try{
        await Promise.race([window.pywebview.api.finish_close(),new Promise((_,reject)=>{
          guard=setTimeout(()=>reject(Error("The window did not respond. Please retry Quit.")),6000);
        })]);
      }finally{clearTimeout(guard)}
      return;
    }
    const r=await post("/api/quit",{});
    for(const node of document.body.children)node.style.display="none";
    document.body.append(el("p",{style:"padding:36px;text-align:center"},r.stays?"PolyCite stays ready for Word. You can close this tab.":"PolyCite has closed. You can close this tab."));
  }catch(e){approved=false;toast("PolyCite is still open. "+e.message,8000)}
  finally{closing=false}
};
$("#quitBtn").onclick=()=>window.polyciteClose();
$("#saveLib").onclick=()=>saveMenu().catch(e=>toast(e.message,7000));
window.addEventListener("beforeunload",e=>{if(!approved&&(drafts.size||writing.size)){e.preventDefault();e.returnValue=""}});
window.addEventListener("keydown",e=>{
  if($("dialog[open]")){e.stopPropagation();if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="s")e.preventDefault();return}
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="s"){
    e.preventDefault();e.stopPropagation();saveAll().then(ok=>{if(ok)toast("Saved to your library.")})
  }
},true);
async function checkUpdates(manual=false){
  try{
    let cfg=await post("/api/updates",{settings:true});
    if(manual){
      const repo=el("input",{class:"in",value:cfg.repo,placeholder:"owner/repository",disabled:cfg.locked,"aria-label":"GitHub release repository"});
      const a=await choice("PolyCite 1.0.0 updates",el("div",{},
        el("p",{},"PolyCite checks GitHub when you open the app and once a day while it stays open. You choose when to download and install."),
        el("p",{class:"small"},cfg.locked?"Publisher’s release repository":"Only use the public GitHub repository supplied by the publisher. Leave it blank to disable checks."),repo),
        [["cancel","Cancel"],["check",cfg.locked?"Check now":"Save & check",true]]);
      if(a!=="check")return;
      if(!cfg.locked){cfg=await post("/api/updates",{settings:true,configure:repo.value.trim()});$("#updatesBtn").textContent="Updates";$("#updatesBtn").classList.remove("pending")}
    }
    if(!cfg.repo){if(manual)toast("Update checks are off.");return}
    if(manual)status("Checking for updates…");
    const info=await post("/api/updates",{});
    if(manual)status(info.message);
    if(!info.available){if(manual)toast(info.message,5500);return}
    $("#updatesBtn").textContent="Update "+info.latest;
    $("#updatesBtn").classList.add("pending");
    const offer=async()=>{
      if(await choice("Update available",el("div",{},el("p",{},info.message),el("p",{class:"small"},info.repo+" · "+info.name+" · "+Math.ceil(info.size/1048576)+" MB"),el("p",{},"Save your work and close Word and PolyCite before running the installer.")),[["cancel","Later"],["get","Download",true]])!=="get")return;
      try{
        const r=await busy("Downloading and verifying PolyCite",()=>post("/api/updates",{download:info.latest}));
        await choice("Download verified",el("div",{},el("p",{},"Close Word and PolyCite and run this installer to replace the installed version."),el("p",{class:"small"},r.path)),[["cancel","Done",true]]);
      }catch(e){toast(e.message,9000)}
    };
    if(manual)await offer();else notice(info.message,false,[["Review update",offer]]);
  }catch(e){if(manual){status(e.message,true);toast(e.message,8000)}}
}
$("#updatesBtn").onclick=()=>checkUpdates(true);
$("#auditBtn").onclick=()=>{
  const rows=[],ids=new Map();
  for(const d of S.items.values()){
    if(d._meta.deleted)continue;
    const x=drafts.get("info:"+d.id)?.data||d;
    const doi=String(x.DOI||"").trim().toLowerCase().replace(/^https?:\/\/(dx\.)?doi\.org\//,"");
    if(doi)ids.set(doi,(ids.get(doi)||0)+1);
    rows.push({x,id:d.id,doi})
  }
  const list=el("div",{}),count=el("p",{class:"small muted"});
  const filter=el("input",{class:"in",placeholder:"Filter by title or issue…","aria-label":"Filter references"});
  function draw(){
    list.replaceChildren();let n=0;
    for(const {x,id,doi} of rows){
      const issues=[];
      if(!x.title||x.title==="New reference")issues.push("Missing title");
      if(!x.author?.length&&!x.editor?.length)issues.push("No author or editor");
      if(!dateText(x.issued))issues.push("Missing date");
      if(x.type==="article-journal"&&!x["container-title"])issues.push("Missing journal");
      if(doi&&!/^10\.\d{4,9}\/\S+$/.test(doi))issues.push("Check DOI format");
      if(ids.get(doi)>1)issues.push("Repeated DOI");
      if(!issues.length||!fold([x.title,...issues].join(" ")).includes(fold(filter.value)))continue;
      n++;
      const review=()=>{WM.close("audit");S.view={kind:"all"};S.tags.clear();S.q="";$("#q").value="";S.sel=new Set([id]);S.ptab="info";renderNav();renderList();renderPane();refreshRibbon()};
      list.append(el("div",{class:"auditRow"},el("button",{class:"linkbtn",onclick:review},x.title||"Reference #"+id),el("div",{class:"small muted"},issues.join(" · "))))
    }
    count.textContent=n+" to review · "+rows.length+" checked locally. Suggestions only. No records changed.";
  }
  filter.oninput=draw;draw();
  WM.open("audit","Check references",()=>({el:el("div",{},filter,count,list)}),{w:610,h:500});
};

function signalDesktopReady(){
  if(window.polyciteReady && window.pywebview?.api?.desktop_ready){
    window.pywebview.api.desktop_ready().catch(e=>console.warn("Desktop connection",e));
  }
}
window.addEventListener("pywebviewready",signalDesktopReady);
(async function init(){
  buildRibbon();
  setTimeout(()=>checkUpdates(),2200);setInterval(()=>checkUpdates(),86400000);
  status("Opening your library…");
  try{
    const m=await api("/api/mode");
    S.native=m.native;S.keep=!!m.keep;
    await reload(false);
    window.polyciteReady=true;
    signalDesktopReady();
    status(S.items.size?"Ready.":"Welcome to PolyCite 1.0.0. Add a reference or drop a PDF here.");
    drawWatchStatus();setInterval(drawWatchStatus,15000);
    await setStyle(S.style,false);
  }catch(e){
    status("Could not open the library. "+e.message,true);
    notice("Could not open the library. "+e.message,true,[["Retry",()=>location.reload()]]);
  }
})();
</script>
</body>
</html>
