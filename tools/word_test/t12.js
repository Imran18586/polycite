// 1.2.3: change a citation's form from the right-click menu or the Insert window; edit a reference in the window;
// no "My citations" tab; documents are not asked to load PolyCite.
const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const W=process.argv[2],SHOT=process.argv[3]||'';const b=await chromium.launch();
const ctx=await b.newContext({viewport:{width:1366,height:820},deviceScaleFactor:SHOT?1.5:1});
await ctx.route('https://appsforoffice.microsoft.com/**',r=>r.fulfill({contentType:'text/javascript',body:fs.readFileSync(W+'/mock_office.js','utf8')}));
await ctx.route('http://127.0.0.1:8790/word/harness2.html',r=>r.fulfill({contentType:'text/html',body:fs.readFileSync(W+'/harness2.html','utf8')}));
const p=await ctx.newPage();const errs=[];p.on('pageerror',e=>errs.push('PAGE '+e.message));p.on('console',m=>{if(m.type()==='error'&&!/favicon/.test(m.text()))errs.push('CONSOLE '+m.text())});
await p.addInitScript(()=>{window.__shared=true});
await p.goto('http://127.0.0.1:8790/word/harness2.html');await p.waitForTimeout(1500);
let bad=0;const T=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)bad++};
const cmd=()=>p.frame({url:/commands\.html/});const dlg=()=>p.frame({name:'pcdialog'});
const press=async fn=>{await cmd().evaluate(f=>{window[f]({completed(){window.parent.__done=(window.parent.__done||0)+1}})},fn);for(let i=0;i<40&&!dlg();i++)await p.waitForTimeout(150);await p.waitForTimeout(900)};
const run=async fn=>{await cmd().evaluate(f=>new Promise(r=>window[f]({completed:r})),fn);await p.waitForTimeout(600)};
const cites=()=>p.evaluate(()=>[...document.querySelectorAll('#doc .cc:not(.block)')].map(c=>c.textContent));
const bib=()=>p.evaluate(()=>{const b=document.querySelector('.cc.block');return b?b.textContent:''});
T(await p.evaluate(()=>window.__startup)==='none','documents are not asked to load PolyCite (startup behaviour: none)');
// insert one citation
await p.evaluate(()=>caretAfter('estimation approaches'));await press('polyciteInsert');
T(!(await dlg().locator('#tabs').isVisible()),'no "My citations" tab in the Insert Citation window');
await dlg().locator('#q').fill('henseler');await p.waitForTimeout(400);await dlg().locator('#rows tr[data-i]').first().dblclick();await p.waitForTimeout(1800);
let c=await cites();T(c.length===1&&/\(Henseler et al\., 2015\)/.test(c[0]),'inserted: '+c[0]);
// right-click menu: the three forms
await p.evaluate(()=>caretIn(0));await run('polyciteAsNarrative');c=await cites();T(/^ ?Henseler et al\. \(2015\)$/.test(c[0]),'right-click → Author (Year): '+c[0]);
await p.evaluate(()=>caretIn(0));await run('polyciteAsYear');c=await cites();T(/^ ?\(2015\)$/.test(c[0]),'right-click → (Year) only: '+c[0]);
await p.evaluate(()=>caretIn(0));await run('polyciteAsParen');c=await cites();T(/^ ?\(Henseler et al\., 2015\)$/.test(c[0]),'right-click → (Author, Year): '+c[0]);
T(/Henseler/.test(await bib()),'the reference list keeps the reference');
// right-click outside a citation: a short message
await p.evaluate(()=>caretAfter('Reporting guidelines'));
await cmd().evaluate(()=>{window.polyciteAsNarrative({completed(){window.parent.__ctxDone=1}})});await p.waitForTimeout(1500);
T(!!dlg()&&/Put the cursor in a PolyCite citation/.test(await dlg().locator('#m').textContent()),'outside a citation: a clear message');
await dlg().locator('#ok').click();await p.waitForTimeout(500);T(!(await p.$('#pcdlg'))&&await p.evaluate(()=>window.__ctxDone===1),'OK closes the message');
// Insert window with the cursor in the citation: change its form and page there
await p.evaluate(()=>caretIn(0));await press('polyciteInsert');let f=dlg();
T(await f.locator('#selNote').isVisible()&&/Henseler et al\., 2015/.test(await f.locator('#selText').textContent()),'the window shows the citation at the cursor');
T(await f.locator('#selForm').inputValue()==='','its current form is selected');
await f.locator('#selForm').selectOption('composite');await f.locator('#selPage').fill('12');
if(SHOT)await p.screenshot({path:SHOT+'w_change.png'});
await f.locator('#selApply').click();await p.waitForTimeout(1800);c=await cites();
T(/^ ?Henseler et al\. \(2015, p\. 12\)$/.test(c[0])&&!(await p.$('#pcdlg')),'Change citation: form and page changed, window closed: '+c[0]);
// adding a reference with another form chosen applies the form to the whole citation
await p.evaluate(()=>caretIn(0));await press('polyciteInsert');f=dlg();
await f.locator('#selForm').selectOption('');await f.locator('#q').fill('fornell');await p.waitForTimeout(400);await f.locator('#rows tr[data-i]').first().dblclick();await p.waitForTimeout(1800);
c=await cites();T(c.length===1&&/^ ?\(Fornell & Larcker, 1981; Henseler et al\., 2015, p\. 12\)$/.test(c[0]),'reference added and the chosen form applied: '+c[0]);
// edit a reference in the window
await p.evaluate(()=>caretAfter('Reporting guidelines'));await press('polyciteInsert');f=dlg();
await f.locator('#q').fill('fornell');await p.waitForTimeout(400);await f.locator('#rows tr[data-i]').first().click();await p.waitForTimeout(500);
T(await f.locator('#edRef').isVisible(),'Edit reference button under the details');
await f.locator('#edRef').click();await p.waitForTimeout(300);
T(/Fornell, Claes|Fornell/.test(await f.locator('[data-k=author]').inputValue()),'the editor shows the authors');
await f.locator('[data-k=title]').fill('Evaluating structural equation models with unobservable variables and measurement error (edited)');
await f.locator('[data-k=type]').selectOption('article-journal');
if(SHOT)await p.screenshot({path:SHOT+'w_editref.png'});
await f.locator('#edSave').click();await p.waitForTimeout(2500);
T(/\(edited\)/.test(await f.locator('#det').textContent()),'details show the corrected title');
T(/\(edited\)/.test(await bib()),'the reference list in the document follows');
const lib=await p.evaluate(async()=>{const j=await (await fetch('/api/state')).json();return j.items.find(x=>/Fornell/.test(JSON.stringify(x.author||''))).title});
T(/\(edited\)/.test(lib),'saved in the PolyCite library');
await f.locator('#cancel').click();await p.waitForTimeout(400);
console.log(errs.join('\n')||'no errors');console.log(bad?bad+' FAILED':'ALL PASSED');await b.close()})();
