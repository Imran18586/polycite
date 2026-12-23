// 1.2.2: citations next to each other are joined; a deleted citation updates the list by itself; Word refusing a request.
const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const W=process.argv[2],SHOT=process.argv[3]||'';const b=await chromium.launch();
const ctx=await b.newContext({viewport:{width:1366,height:820},deviceScaleFactor:SHOT?1.5:1});
await ctx.route('https://appsforoffice.microsoft.com/**',r=>r.fulfill({contentType:'text/javascript',body:fs.readFileSync(W+'/mock_office.js','utf8')}));
await ctx.route('http://127.0.0.1:8790/word/harness2.html',r=>r.fulfill({contentType:'text/html',body:fs.readFileSync(W+'/harness2.html','utf8')}));
const p=await ctx.newPage();const errs=[];p.on('pageerror',e=>errs.push('PAGE '+e.message));p.on('console',m=>{if(m.type()==='error'&&!/favicon/.test(m.text()))errs.push('CONSOLE '+m.text())});
await p.goto('http://127.0.0.1:8790/word/harness2.html');await p.waitForTimeout(1500);
let bad=0;const T=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)bad++};
const cmd=()=>p.frame({url:/commands\.html/});const dlg=()=>p.frame({name:'pcdialog'});
const press=async fn=>{await cmd().evaluate(f=>{window[f]({completed(){window.parent.__done=(window.parent.__done||0)+1}})},fn);for(let i=0;i<40&&!dlg();i++)await p.waitForTimeout(150);await p.waitForTimeout(900)};
const cites=()=>p.evaluate(()=>[...document.querySelectorAll('#doc .cc:not(.block)')].map(c=>c.textContent));
const bib=()=>p.evaluate(()=>{const b=document.querySelector('.cc.block');return b?[...b.querySelectorAll('p')].map(x=>x.textContent).join('\n'):''});
const insert=async(q,opt)=>{await press('polyciteInsert');const f=dlg();await f.locator('#q').fill(q);await p.waitForTimeout(400);if(opt&&opt.form)await f.locator('#form').selectOption(opt.form);await f.locator('#rows tr[data-i]').first().dblclick();await p.waitForTimeout(1800)};
const caretAfterCite=()=>p.evaluate(()=>{const cs=document.querySelectorAll('#doc .cc:not(.block)');const c=cs[cs.length-1];const r=document.createRange();r.setStartAfter(c);r.collapse(true);window.__sel=r});

// 1 insert two references one after the other: one citation
await p.evaluate(()=>caretAfter('estimation approaches'));await insert('henseler');
await caretAfterCite();await insert('fornell');
let c=await cites();T(c.length===1&&/\(Fornell & Larcker, 1981; Henseler et al\., 2015\)/.test(c[0]),'second citation right after the first joins it, APA order: '+JSON.stringify(c));
T(/Fornell/.test(await bib())&&/Henseler/.test(await bib()),'both references in the list');
// 2 with a space typed between
await p.evaluate(()=>{const cs=document.querySelectorAll('#doc .cc:not(.block)');const c=cs[cs.length-1];const s=document.createElement('span');s.className='run';s.textContent=' ';c.after(s);const r=document.createRange();r.setStartAfter(s);r.collapse(true);window.__sel=r});
await insert('pls');c=await cites();T(c.length===1&&/Hair et al\., 2019; Henseler/.test(c[0]),'a space between still joins: '+c[0]);
// 3 cursor BEFORE a citation (only a space between) joins too
await p.evaluate(()=>caretAfter('the older criterion'));await insert('fornell');c=await cites();T(c.length===2,'citation in another sentence stays separate: '+c.length);
// 4 a narrative citation is never joined
await caretAfterCite();await insert('henseler',{form:'composite'});c=await cites();T(c.length===3&&/Henseler et al\. \(2015\)/.test(c[2]),'narrative citation stays on its own: '+c[2]);
// 5 old documents: two separate citations side by side are joined by Update References
await p.evaluate(()=>{window.__settings.polycite.merge=false});
await p.evaluate(()=>caretAfter('construct correlations'));await insert('henseler');
await p.evaluate(()=>{const c=[...document.querySelectorAll('#doc .cc:not(.block)')].find(x=>x.closest('p').textContent.includes('construct correlations'));const r=document.createRange();r.setStartAfter(c);r.collapse(true);window.__sel=r});await insert('fornell');
c=await cites();const before=c.length;T(before===5&&await p.evaluate(()=>{const cs=[...document.querySelectorAll('#doc .cc:not(.block)')].filter(x=>x.closest('p').textContent.includes('construct correlations'));return cs.length===2}),'with joining off, two citations side by side: '+JSON.stringify(c));
await press('polyciteFormat');const f=dlg();T(!(await f.locator('#merge').isChecked()),'Style & Format shows the joining option (off)');
await f.locator('#merge').check();await p.waitForTimeout(2200);c=await cites();T(c.length===4&&c.some(x=>/\(Fornell & Larcker, 1981; Henseler et al\., 2015\)/.test(x)),'turning it on joins them: '+JSON.stringify(c));
await p.evaluate(()=>document.querySelector('#pcdlgx').click());await p.waitForTimeout(400);
if(SHOT){await p.screenshot({path:SHOT+'merge.png'})}
// 6 delete a citation in Word: the list follows by itself (no button)
const nRefs=()=>bib().then(t=>t.split('\n').length);
const r0=await nRefs();
await p.evaluate(()=>{const cs=[...document.querySelectorAll('#doc .cc:not(.block)')];cs.find(x=>/Hair/.test(x.textContent)).remove()});
await p.waitForTimeout(4000);
const bt=await bib();if(/Hair/.test(bt))console.log('DEBUG',bt,JSON.stringify(await cites()));T(!/Hair/.test(bt),'deleted citation: its reference leaves the list without any button ('+r0+' -> '+(await nRefs())+' lines)');
// delete all: the list shows the empty note
await p.evaluate(()=>document.querySelectorAll('#doc .cc:not(.block)').forEach(x=>x.remove()));await p.waitForTimeout(4000);
T(/reference list appears here/.test(await bib()),'all citations deleted: the list empties by itself');
// 7 Word refuses requests (recovered document): the window still opens, warns, and inserting works
await p.evaluate(()=>{window.__fail=4});await p.evaluate(()=>caretAfter('Reporting guidelines summarise the main thresholds.'));
await press('polyciteInsert');T(!!dlg(),'the Insert window opens although Word refused to read the document');
const toast=await dlg().locator('#toast').textContent();T(/save it first/i.test(toast)&&!/GeneralException\)?$/.test(toast),'a clear message instead of GeneralException: '+toast.slice(0,90));
await dlg().locator('#q').fill('fornell');await p.waitForTimeout(400);await dlg().locator('#rows tr[data-i]').first().dblclick();await p.waitForTimeout(2000);
c=await cites();T(c.length===1&&/Fornell/.test(c[0]),'inserting still works: '+JSON.stringify(c));
console.log(errs.join('\n')||'no errors');console.log(bad?bad+' FAILED':'ALL PASSED');await b.close()})();
