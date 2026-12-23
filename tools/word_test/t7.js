const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const W=process.argv[2];const b=await chromium.launch();const p=await b.newPage({viewport:{width:1366,height:900}});
const errs=[];p.on('pageerror',e=>errs.push('PAGE '+e.message));p.on('console',m=>{if(m.type()==='error')errs.push('CONSOLE '+m.text())});
p.on('framenavigated',()=>{});
await p.route('https://appsforoffice.microsoft.com/**',r=>r.fulfill({contentType:'text/javascript',body:fs.readFileSync(W+'/mock_office.js','utf8')}));
await p.route('http://127.0.0.1:8790/word/harness.html',r=>r.fulfill({contentType:'text/html',body:fs.readFileSync(W+'/harness.html','utf8')}));
for(let i=0;i<40;i++){try{await p.goto('http://127.0.0.1:8790/word/harness.html');break}catch(e){await p.waitForTimeout(500)}}
const f=p.frameLocator('#pane');await f.locator('#list .it').first().waitFor();await p.waitForTimeout(600);
let fails=0;const ok=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)fails++};
const bibText=()=>p.evaluate(()=>{const b=document.querySelector('.cc.block');return b?[...b.querySelectorAll('p')].map(x=>x.textContent).join('\n'):''});
const cites=()=>p.evaluate(()=>[...document.querySelectorAll('#doc .cc:not(.block)')].map(c=>c.textContent));
const ins=async(after,q,page)=>{await p.evaluate(a=>caretAfter(a),after);await f.locator('#q').fill(q);await p.waitForTimeout(250);await f.locator('#list .it').first().click();if(page)await f.locator('#page').fill(page);await f.locator('#insertBtn').click();await p.waitForTimeout(900)};
const settle=()=>p.waitForTimeout(2600);  // the panel checks the document every 1.5 s
await ins('heterotrait-monotrait ratio','henseler','120');
await ins('construct correlations','fornell');
await ins('estimation approaches','sarstedt higher');
console.log('cites:',JSON.stringify(await cites()));
console.log('bib:\n'+await bibText());
ok((await bibText()).split('\n').length===4,'reference list has heading + 3 entries');
ok(await f.locator('#clist .cr').count()===3,'panel lists 3 citations');
ok(/PolyCite 1\.2\.4/.test(await f.locator('#build').textContent()),'version shown in panel footer');

// 1 font and size from the always-visible bar
await f.locator('#fFont').selectOption('Times New Roman');await p.waitForTimeout(1000);
await f.locator('#fSize').selectOption('12');await p.waitForTimeout(1000);
const fonts=await p.evaluate(()=>[...document.querySelectorAll('#doc .run')].filter(r=>r.closest('.cc')&&!(r.closest('p')&&r.closest('p').dataset.style==='Heading1')).map(r=>r.style.fontFamily+'/'+r.style.fontSize));
ok(fonts.length>0&&fonts.every(x=>/Times New Roman/.test(x)&&/12pt/.test(x)),'all citation and reference runs: Times New Roman 12 pt ('+fonts.length+' runs)');
await f.locator('#fFont').selectOption('Garamond');await p.waitForTimeout(1000);
const g2=await p.evaluate(()=>[...document.querySelectorAll('.cc .run')].map(r=>r.style.fontFamily));
ok(g2.every(x=>/Garamond/.test(x)),'font changed again to Garamond everywhere');
await f.locator('#fFont').selectOption('*');await f.locator('#fFontOther').fill('Bookman Old Style');await f.locator('#fFontOtherOk').click();await p.waitForTimeout(1000);
ok((await p.evaluate(()=>[...document.querySelectorAll('.cc .run')].map(r=>r.style.fontFamily))).every(x=>/Bookman/.test(x)),'other font typed by name');
await f.locator('#fFont').selectOption('Times New Roman');await p.waitForTimeout(1000);
await p.screenshot({path:W+'/n1_font.png'});

// 2 type over a citation in Word: the wording is kept, the list is unchanged
await p.evaluate(()=>{const c=document.querySelectorAll('#doc .cc:not(.block)')[0];c.querySelector('.run').textContent=' (Henseler and colleagues, 2015, p. 120)';c.querySelectorAll('.run').forEach((r,i)=>{if(i)r.remove()})});
await settle();await f.locator('#updBtn').click();await p.waitForTimeout(1000);
ok((await cites())[0].includes('Henseler and colleagues'),'hand-typed citation kept after update');
ok(/your wording/.test(await f.locator('#clist').textContent()),'panel marks it "your wording"');

// 3 type over a reference-list entry, then delete another citation in Word: list follows, the edit stays
await p.evaluate(()=>{const ps=[...document.querySelectorAll('.cc.block p')];const e=ps.find(x=>/Fornell/.test(x.textContent));const r=e.querySelectorAll('.run');r[0].textContent=r[0].textContent.replace('Fornell, C.','Fornell, Claes');});
await settle();await f.locator('#updBtn').click();await p.waitForTimeout(900);
ok((await bibText()).includes('Fornell, Claes'),'edited reference kept');
ok(!(await f.locator('#bibNote').isVisible()),'list is NOT frozen after editing one reference');
await p.evaluate(()=>{const c=[...document.querySelectorAll('#doc .cc:not(.block)')].find(x=>/Sarstedt/.test(x.textContent));c.remove()});  // Delete key in Word
await settle();
let bt=await bibText();console.log('bib after delete:\n'+bt);
ok(!bt.includes('Australasian'),'deleted citation: its reference left the list automatically');
ok(bt.includes('Fornell, Claes')&&bt.includes('Henseler'),'other references and the hand edit stay');
ok(await f.locator('#clist .cr').count()===2,'panel list shows 2 citations');
// italics kept in the edited entry
ok(await p.evaluate(()=>{const e=[...document.querySelectorAll('.cc.block p')].find(x=>/Claes/.test(x.textContent));return [...e.querySelectorAll('.run')].some(r=>r.style.fontStyle==='italic')}),'edited entry keeps the italic journal title');

// 4 empty a citation (text deleted, box left behind)
await ins('Reporting guidelines summarise','sarstedt higher');await p.waitForTimeout(500);
ok((await bibText()).includes('Australasian'),'re-cited: reference back in the list');
await p.evaluate(()=>{const c=[...document.querySelectorAll('#doc .cc:not(.block)')].find(x=>/Sarstedt/.test(x.textContent));c.replaceChildren()});
await settle();
ok(!(await bibText()).includes('Australasian')&&(await cites()).length===2,'emptied citation removed, list updated');

// 5 undo (citation comes back)
await p.evaluate(()=>{const c=document.querySelectorAll('#doc .cc:not(.block)')[1];window.__undo=c.outerHTML;c.remove()});await settle();
ok(!(await bibText()).includes('Fornell'),'Fornell citation deleted -> Fornell gone');
await p.evaluate(()=>{const p2=[...document.querySelectorAll('#doc p')][1];p2.insertAdjacentHTML('beforeend',window.__undo)});await settle();
ok((await bibText()).includes('Fornell'),'undo -> Fornell back in the list');
ok((await cites())[1].trim()===(await cites())[1].trim()&&/^ \(Fornell/.test((await cites())[1]),'undo keeps the citation data (space before it): '+JSON.stringify((await cites())[1]));

// 6 edit from the "Citations in this document" list
await f.locator('#clist [data-edit]').nth(1).click();await p.waitForTimeout(400);
await f.locator('#cBody input[data-f=locator]').first().fill('45');
await f.locator('#cBody input[data-f=prefix]').first().fill('see');
await p.screenshot({path:W+'/n2_editor.png'});
await f.locator('#cSave').click();await p.waitForTimeout(1000);
let c2=(await cites())[1];console.log('edited cite:',c2);
ok(/see Fornell/.test(c2)&&/45/.test(c2),'pages and prefix set in the editor');
await f.locator('#clist [data-edit]').nth(1).click();await p.waitForTimeout(400);
await f.locator('#cText').fill('(Fornell & Larcker, 1981, the classic test)');await f.locator('#cSave').click();await p.waitForTimeout(1000);
ok((await cites())[1].includes('the classic test'),'own wording typed in the editor');
// add a reference to a citation in the editor
await f.locator('#q').fill('sarstedt higher');await p.waitForTimeout(250);await f.locator('#list .it').first().click();
await f.locator('#clist [data-edit]').nth(0).click();await p.waitForTimeout(400);
await f.locator('#cAdd').click();await f.locator('#cText').fill('');await f.locator('#cSave').click();await p.waitForTimeout(1000);
c2=(await cites())[0];console.log('two-ref cite:',c2);
ok(/Sarstedt/.test(c2)&&/Henseler/.test(c2)&&(await bibText()).includes('Sarstedt'),'reference added to a citation from the editor');
await f.locator('#clist [data-edit]').nth(1).click();await p.waitForTimeout(400);await f.locator('#cSearch').fill('sarstedt higher');await p.waitForTimeout(200);
await p.screenshot({path:W+'/n5_search.png'});await f.locator('#cHits [data-addid]').first().click();await f.locator('#cText').fill('');await f.locator('#cSave').click();await p.waitForTimeout(1000);
ok(/Fornell[^)]*Sarstedt|Sarstedt[^)]*Fornell/.test((await cites())[1]),'reference added with the search box in the editor: '+(await cites())[1]);
// delete from the list
await f.locator('#clist [data-del]').nth(0).click();await p.waitForTimeout(1000);
bt=await bibText();ok(!bt.includes('Henseler, J.')&&bt.includes('Australasian')&&bt.includes('Fornell'),'Delete in the panel: Henseler removed, Sarstedt stays (still cited elsewhere)');

// 7 numeric style: edit an entry, delete the first citation -> renumbering keeps the edit
await f.locator('#clist [data-edit]').nth(0).click();await p.waitForTimeout(400);await f.locator('#cBody [data-rm]').nth(1).click();await f.locator('#cSave').click();await p.waitForTimeout(900);
await ins('heterotrait-monotrait ratio','henseler');await ins('estimation approaches','sarstedt higher');
await f.locator('#styleBtn').click();await f.locator('#sq').fill('ieee');await p.waitForTimeout(300);await f.locator('#sList .st').first().click();await p.waitForTimeout(1500);
console.log('ieee cites:',JSON.stringify(await cites()));console.log('ieee bib:\n'+await bibText());
await p.evaluate(()=>{const e=[...document.querySelectorAll('.cc.block p')].find(x=>/Australasian/.test(x.textContent));const r=[...e.querySelectorAll('.run')].find(r=>/Sarstedt/.test(r.textContent));r.textContent=r.textContent.replace('Sarstedt','SARSTEDT');});
await settle();await f.locator('#updBtn').click();await p.waitForTimeout(900);
await p.evaluate(()=>{document.querySelectorAll('#doc .cc:not(.block)')[0].remove()});await settle();
bt=await bibText();console.log('ieee after delete:\n'+bt);
ok(bt.includes('SARSTEDT')&&/^\[2\]/m.test(bt)&&!/^\[3\]/m.test(bt),'numbers re-ordered, hand edit kept');
const cs=await cites();ok(cs.some(x=>/\[1[,\]]/.test(x))&&cs.some(x=>/\[2[,\]]/.test(x))&&!cs.some(x=>/\[3/.test(x)),'citations renumbered: '+JSON.stringify(cs));

// 8 Word style for the list
await f.locator('#fmtBox summary').click();await f.locator('#fPStyle').selectOption('Bibliography');await f.locator('#fmtApply').click();await p.waitForTimeout(1000);
ok(await p.evaluate(()=>[...document.querySelectorAll('.cc.block p')].slice(1).every(x=>x.dataset.style==='Bibliography')),'reference list uses the Word style "Bibliography"');
ok((await p.evaluate(()=>[...document.querySelectorAll('.cc.block p')].slice(1).map(x=>x.querySelector('.run').style.fontFamily))).every(x=>/Times/.test(x)),'font kept with the Word style');
await p.screenshot({path:W+'/n3_final.png'});
// selection card
await p.evaluate(()=>caretIn(0));await p.waitForTimeout(700);
ok(await f.locator('#selEdit').isVisible(),'cursor in a citation shows Edit citation');
await f.locator('#selEdit').click();await p.waitForTimeout(400);ok(await f.locator('#citePanel').isVisible(),'editor opens from the selected citation');
await p.screenshot({path:W+'/n4_sel.png'});
console.log(errs.join('\n')||'no errors');console.log(fails?fails+' FAILED':'ALL PASSED');await b.close()})();
