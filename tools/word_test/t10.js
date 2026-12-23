// The PolyCite tab with windows (no side panel): Insert Citation, Edit & Manage Citations, Style & Format.
const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const W=process.argv[2],SHOT=process.argv[3]||'';const b=await chromium.launch();
const ctx=await b.newContext({viewport:{width:1366,height:820},deviceScaleFactor:SHOT?1.5:1});
await ctx.addInitScript(()=>{window.__styles=["Normal","Heading 1","Heading 2","Bibliography","Body Text","References APA","Quote"];
  document.addEventListener('DOMContentLoaded',()=>{const st=document.createElement('style');st.textContent='.toast{display:none!important}';if(location.pathname.includes('harness')===false&&location.search.includes('shot'))document.head.append(st)})});
await ctx.route('https://appsforoffice.microsoft.com/**',r=>r.fulfill({contentType:'text/javascript',body:fs.readFileSync(W+'/mock_office.js','utf8')}));
await ctx.route('http://127.0.0.1:8790/word/harness2.html',r=>r.fulfill({contentType:'text/html',body:fs.readFileSync(W+'/harness2.html','utf8')}));
const p=await ctx.newPage();const errs=[];p.on('pageerror',e=>errs.push('PAGE '+e.message));p.on('console',m=>{if(m.type()==='error'&&!/favicon/.test(m.text()))errs.push('CONSOLE '+m.text())});
await p.goto('http://127.0.0.1:8790/word/harness2.html');await p.waitForTimeout(1500);
let bad=0;const T=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)bad++};
const cmd=()=>p.frame({url:/commands\.html/});
const dlg=()=>p.frame({name:'pcdialog'});
const press=async fn=>{await p.evaluate(()=>{window.__done=0});await cmd().evaluate(f=>{window[f]({completed(){window.parent.__done=(window.parent.__done||0)+1}})},fn);
  for(let i=0;i<40&&!dlg();i++)await p.waitForTimeout(150);await p.waitForTimeout(900)};
const cites=()=>p.evaluate(()=>[...document.querySelectorAll('#doc .cc:not(.block)')].map(c=>c.textContent));
const bib=()=>p.evaluate(()=>{const b=document.querySelector('.cc.block');return b?b.textContent:''});
const shot=async n=>{if(SHOT){await p.waitForTimeout(300);await p.screenshot({path:SHOT+n+'.png'})}};

// 1 Insert Citation: window, search, details, page, Insert
await p.evaluate(()=>caretAfter('heterotrait-monotrait ratio'));
await press('polyciteInsert');
T(!!dlg(),'Insert Citation opens a PolyCite window (no side panel)');
let f=dlg();
T(!(await f.locator('#find').isVisible()),'no Find button when searching your library');
T((await f.locator('#q').evaluate(e=>e.getBoundingClientRect().width))>600,'the search box is wide');
await f.locator('#q').fill('henseler');await p.waitForTimeout(400);
T(await f.locator('#rows tr.on').count()===1,'typing selects the first match');
T(/Journal of the Academy of Marketing Science/.test(await f.locator('#det').textContent()),'full details of the reference are shown');
await f.locator('#page').fill('120');await p.waitForTimeout(500);
T(/Henseler et al\., 2015, p\. 120/.test(await f.locator('#det .prev').textContent()),'citation preview with the page');
await shot('w_insert');
await f.locator('#insert').click();await p.waitForTimeout(1500);
T(!dlg()||!(await p.$('#pcdlg')),'the window closes after Insert');
T((await p.evaluate(()=>window.__done))===1,'the button finishes properly (event.completed)');
let c=await cites();T(c.length===1&&/Henseler et al\., 2015, p\. 120/.test(c[0]),'citation inserted at the cursor: '+JSON.stringify(c));
T(/Henseler, J\./.test(await bib()),'reference list created');
// 2 two references at once (Ctrl+click) by keyboard search
await p.evaluate(()=>caretAfter('construct correlations'));await press('polyciteInsert');f=dlg();
await f.locator('#q').fill('pls');await p.waitForTimeout(400);const n=await f.locator('#rows tr[data-i]').count();
await f.locator('#rows tr[data-i]').nth(0).click();await f.locator('#rows tr[data-i]').nth(1).click({modifiers:['Control']});
T((await f.locator('#insert').textContent())==='Insert (2)','Ctrl+click selects two references ('+n+' matches)');
await f.locator('#insert').click();await p.waitForTimeout(1500);c=await cites();T(c.length===2&&/2019/.test(c[1])&&/2022/.test(c[1]),'one citation with two references: '+c[1]);
await p.evaluate(()=>caretAfter('Reporting guidelines summarise the main thresholds.'));await press('polyciteInsert');f=dlg();
await f.locator('#q').fill('fornell');await p.waitForTimeout(400);await f.locator('#rows tr[data-i]').first().dblclick();await p.waitForTimeout(1600);
c=await cites();T(c.length===3&&/Fornell/.test(c[2])&&!(await p.$('#pcdlg')),'double-click inserts at once and closes the window: '+c[2]);
await p.evaluate(()=>{const x=document.querySelectorAll('#doc .cc:not(.block)')[2];x.remove()});
// 3 search online inside the window, insert -> added to the library too
await p.evaluate(()=>caretAfter('estimation approaches'));await press('polyciteInsert');f=dlg();
await f.locator('#where').selectOption('online');T(await f.locator('#find').isVisible(),'Search online button appears for online searching');await f.locator('#q').fill('SME performance');await f.locator('#q').press('Enter');await p.waitForTimeout(1500);
const rowsTxt=await f.locator('#rows').textContent();T(/SME performance and entrepreneurial orientation/.test(rowsTxt),'online search inside the window');
await f.locator('#rows tr[data-i]').filter({hasText:'SME performance'}).click();await shot('w_online');
await f.locator('#insert').click();await p.waitForTimeout(2000);c=await cites();T(c.length===3&&/Lee/.test(c[2]),'online result added to the library and cited: '+c[2]);
// 4 Edit & Manage: cursor in the first citation -> it is opened; change page and prefix; delete another
await p.evaluate(()=>caretIn(0));await press('polyciteManage');f=dlg();await p.waitForTimeout(800);T(await f.locator('#tabCit').isVisible(),'the earlier Edit & Manage button still opens the citation list');
T(await f.locator('.clist .ci').count()===3,'all citations are listed');
T((await f.locator('.clist .ci.on').textContent()).includes('Henseler'),'the citation at the cursor is opened');
await f.locator('#mEd input[data-f=locator]').first().fill('118');await f.locator('#mEd input[data-f=prefix]').first().fill('see');await shot('w_manage');
await f.locator('#mSave').click();await p.waitForTimeout(1500);c=await cites();T(/see Henseler et al\., 2015, p\. 118/.test(c[0]),'edit saved in the document: '+c[0]);
T(/see Henseler/.test(await f.locator('.clist .ci.on').textContent()),'the window shows the new text');
await f.locator('.clist .ci').nth(2).click();await f.locator('#mDel').click();await p.waitForTimeout(1500);
c=await cites();T(c.length===2&&!/Lee/.test(await bib()),'delete from the window: citation and its reference removed');
T(await f.locator('.clist .ci').count()===2,'the list in the window follows');
await f.locator('#mClose').click();await p.waitForTimeout(500);T(!(await p.$('#pcdlg')),'Close closes the window');
// 5 Style & Format: style, font, Word style
await p.evaluate(()=>{window.__api15=true});await press('polyciteFormat');f=dlg();
await f.locator('#sq').fill('ieee');await p.waitForTimeout(400);await f.locator('#sList .st').first().click();await p.waitForTimeout(1800);
c=await cites();T(c.some(x=>/\[1/.test(x)),'style changed to IEEE: '+JSON.stringify(c));
await f.locator('#fFont').selectOption('Times New Roman');await p.waitForTimeout(1500);await f.locator('#fSize').selectOption('12');await p.waitForTimeout(1500);
const fonts=await p.evaluate(()=>[...document.querySelectorAll('.cc .run')].filter(r=>!(r.closest('p')&&/Heading/.test(r.closest('p').dataset.style||''))).map(r=>r.style.fontFamily+'/'+r.style.fontSize));
T(fonts.length&&fonts.every(x=>/Times New Roman/.test(x)&&/12pt/.test(x)),'font and size applied to citations and the list');
const opts=await f.locator('#fPStyle option').allTextContents();T(opts.includes('References APA')&&opts.includes('Body Text'),'Word style list shows the document styles');
await f.locator('#fPStyle').selectOption('References APA');await p.waitForTimeout(1500);
T(await p.evaluate(()=>[...document.querySelectorAll('.cc.block p')].slice(1).every(x=>x.dataset.style==='References APA')),'Word style applied to the list');
await shot('w_format');
await p.evaluate(()=>{window.__api15=false});
// X button of the window
await p.evaluate(()=>document.querySelector('#pcdlgx').click());await p.waitForTimeout(400);T((await p.evaluate(()=>window.__done))===1,'closing with X finishes the button');
// ribbon buttons without windows still work
await cmd().evaluate(()=>new Promise(r=>window.polyciteUpdate({completed:r})));T(true,'Update References runs');
if(SHOT){await p.evaluate(()=>caretAfter('Reporting guidelines'));await press('polyciteInsert');await dlg().locator('#q').fill('fornell');await p.waitForTimeout(600);await shot('w_insert2');}
console.log(errs.join('\n')||'no errors');console.log(bad?bad+' FAILED':'ALL PASSED');await b.close()})();
