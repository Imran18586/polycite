const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const W=process.argv[2];const b=await chromium.launch();const p=await b.newPage({viewport:{width:1366,height:820}});
const errs=[];p.on('pageerror',e=>errs.push('PAGE '+e.message));p.on('console',m=>{if(m.type()==='error')errs.push('CONSOLE '+m.text())});
await p.route('https://appsforoffice.microsoft.com/**',r=>r.fulfill({contentType:'text/javascript',body:fs.readFileSync(W+'/mock_office.js','utf8')}));
await p.route('http://127.0.0.1:8790/word/harness.html',r=>r.fulfill({contentType:'text/html',body:fs.readFileSync(W+'/harness.html','utf8')}));
for(let i=0;i<30;i++){try{await p.goto('http://127.0.0.1:8790/word/harness.html');break}catch(e){await p.waitForTimeout(500)}}
const f=p.frameLocator('#pane');await f.locator('#list .it').first().waitFor();await p.waitForTimeout(500);
const doc=async()=>p.evaluate(()=>[...document.querySelectorAll('#doc p')].map(x=>x.textContent).join('\n'));
const ins=async(after,q,page)=>{await p.evaluate(a=>caretAfter(a),after);await f.locator('#q').fill(q);await p.waitForTimeout(250);await f.locator('#list .it').first().click();if(page)await f.locator('#page').fill(page);await f.locator('#insertBtn').click();await p.waitForTimeout(900)};
await ins('heterotrait-monotrait ratio','henseler','120');
await ins('construct correlations','fornell');
// 1 formatting
await f.locator('#fmtBox summary').click();
await f.locator('#fFont').selectOption('Times New Roman');await f.locator('#fSize').selectOption('12');await f.locator('#fSpacing').selectOption('24');await f.locator('#fAfter').selectOption('0');await f.locator('#fHead').selectOption('Heading2');
await f.locator('#fmtApply').click();await p.waitForTimeout(1000);
console.log('fmt:',await p.evaluate(()=>{const c=document.querySelector('#doc .cc .run');const bp=[...document.querySelectorAll('.cc.block p')];return JSON.stringify({citeFont:c.style.fontFamily,citeSize:c.style.fontSize,head:bp[0].dataset.style,headText:bp[0].textContent,ls:bp[1].dataset.ls,after:bp[1].style.marginBottom,entryFont:bp[1].querySelector('.run').style.fontFamily})}));
await p.screenshot({path:W+'/f1.png'});
// 2 hand-edit citation
await p.evaluate(()=>{const c=document.querySelectorAll('#doc .cc:not(.block)')[0];c.textContent=' (Henseler and colleagues, 2015)'});
await f.locator('#updBtn').click();await p.waitForTimeout(900);
console.log('after edit+update:',(await doc()).split('\n')[0].slice(-110));console.log('status:',await f.locator('#docStatus').textContent());
await p.evaluate(()=>caretIn(0));await p.waitForTimeout(800);console.log('card note:',await f.locator('#selReset').isVisible());
await p.screenshot({path:W+'/f2.png'});
await f.locator('#selReset').click();await p.waitForTimeout(900);console.log('after reset:',(await doc()).split('\n')[0].slice(-80));
// 3 hand-edit bibliography
await p.evaluate(()=>{const e=document.querySelectorAll('.cc.block p')[1];e.textContent='Fornell, C. (1981). MY OWN EDIT.'});
await f.locator('#updBtn').click();await p.waitForTimeout(900);console.log('bibNote:',await f.locator('#bibNote').isVisible());
await ins('Higher-order constructs','sarstedt higher');
console.log('bib kept:',await p.evaluate(()=>document.querySelector('.cc.block').textContent.includes('MY OWN EDIT')&&!document.querySelector('.cc.block').textContent.includes('Australasian')));
await f.locator('#bibRebuild').click();await p.waitForTimeout(900);console.log('rebuilt has Sarstedt:',await p.evaluate(()=>document.querySelector('.cc.block').textContent.includes('Australasian')));
// 4 edit details
await p.evaluate(()=>caretIn(1));await p.waitForTimeout(800);
await f.locator('#selCard [data-ed]').first().click();await p.waitForTimeout(300);
await f.locator('#rBody input[data-k=title]').fill('Evaluating structural equation models with unobservable variables (edited)');
await p.screenshot({path:W+'/f3.png'});
await f.locator('#rSave').click();await p.waitForTimeout(1200);
console.log('bib has edited title:',await p.evaluate(()=>document.querySelector('.cc.block').textContent.includes('(edited)')));
const st=await p.evaluate(async()=>{const j=await (await fetch('/api/state')).json();return j.items.find(x=>/edited/.test(x.title||''))?.title});console.log('library title:',st);
// 5 style switch keeps hand edit
await p.evaluate(()=>{const c=document.querySelectorAll('#doc .cc:not(.block)')[0];c.textContent=' (my text)'});await f.locator('#updBtn').click();await p.waitForTimeout(800);
await f.locator('#styleBtn').click();await f.locator('#sq').fill('ieee');await p.waitForTimeout(300);await f.locator('#sList .st').first().click();await p.waitForTimeout(1300);
console.log('ieee:',(await doc()).split('\n').slice(0,3).join(' | ').replace(/Partial least[^.]*\./,'').slice(0,330));
console.log(errs.join('\n')||'no errors');await b.close()})();
