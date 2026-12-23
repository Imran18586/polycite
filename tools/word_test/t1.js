const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const W=process.argv[2];const b=await chromium.launch();const p=await b.newPage({viewport:{width:1366,height:820}});
const errs=[];p.on('pageerror',e=>errs.push('PAGE '+e.message));p.on('console',m=>{if(m.type()==='error')errs.push('CONSOLE '+m.text())});
await p.route('https://appsforoffice.microsoft.com/**',r=>r.fulfill({contentType:'text/javascript',body:fs.readFileSync(W+'/mock_office.js','utf8')}));
await p.route('http://127.0.0.1:8790/word/harness.html',r=>r.fulfill({contentType:'text/html',body:fs.readFileSync(W+'/harness.html','utf8')}));
for(let i=0;i<30;i++){try{await p.goto('http://127.0.0.1:8790/word/harness.html');break}catch(e){await p.waitForTimeout(500)}}
const f=p.frameLocator('#pane');const fr=()=>p.frame({url:/taskpane/});
await f.locator('#list .it').first().waitFor();await p.waitForTimeout(500);
const doc=async()=>p.evaluate(()=>[...document.querySelectorAll('#doc p')].map(x=>x.textContent).join('\n')+'\n--notes--\n'+[...document.querySelectorAll('#notes .fn')].map(x=>x.dataset.n+' '+x.textContent).join('\n'));
const status=async()=>f.locator('#docStatus').textContent();
// 1 single citation with page
await p.evaluate(()=>caretAfter('heterotrait-monotrait ratio'));
await f.locator('#q').fill('henseler');await p.waitForTimeout(300);await f.locator('#list .it').first().click();
await f.locator('#page').fill('120');await p.waitForTimeout(400);
console.log('preview:',await f.locator('#preview').textContent());
await f.locator('#insertBtn').click();await p.waitForTimeout(800);
console.log('1>',await doc());console.log(await status());
await p.screenshot({path:W+'/s1.png'});
// 2 two references
await p.evaluate(()=>caretAfter('construct correlations'));
await f.locator('#q').fill('');await f.locator('#q').fill('fornell');await p.waitForTimeout(250);await f.locator('#list .it').first().click();
await f.locator('#q').fill('hair 2019');await p.waitForTimeout(250);await f.locator('#list .it').first().click();
await f.locator('#insertBtn').click();await p.waitForTimeout(800);
// 3 narrative
await p.evaluate(()=>caretAfter('Higher-order constructs'));
await f.locator('#q').fill('sarstedt higher');await p.waitForTimeout(250);await f.locator('#list .it').first().click();
await f.locator('#form').selectOption('composite');await f.locator('#insertBtn').click();await p.waitForTimeout(800);
console.log('3>',await doc());console.log(await status());
await p.screenshot({path:W+'/s2.png'});
// 4 edit first citation: caret inside -> card
await p.evaluate(()=>caretIn(0));await p.waitForTimeout(700);
console.log('card visible:',await f.locator('#selCard').isVisible());
await f.locator('#selCard input[data-f=locator]').first().fill('115-135');await f.locator('#selSave').click();await p.waitForTimeout(800);
console.log('4>',(await doc()).split('\n')[0]);
await p.screenshot({path:W+'/s3.png'});
// 5 IEEE
await f.locator('#styleBtn').click();await f.locator('#sq').fill('ieee');await p.waitForTimeout(300);await f.locator('#sList .st').first().click();await p.waitForTimeout(1200);
await p.waitForTimeout(1500);console.log('5>',await doc());
// 6 superscript AMA
await f.locator('#styleBtn').click();await f.locator('#sq').fill('american medical association');await p.waitForTimeout(300);await f.locator('#sList .st').first().click();await p.waitForTimeout(1200);
console.log('6 sup:',await p.evaluate(()=>[...document.querySelectorAll('#doc .cc:not(.block) .run')].map(r=>r.textContent+'/'+r.style.verticalAlign).join(' | ')));
await p.screenshot({path:W+'/s4.png'});
// 7 Chicago notes with footnotes API
await p.evaluate(()=>{window.__api15=true});
await f.locator('#styleBtn').click();await f.locator('#sq').fill('chicago notes bibliography');await p.waitForTimeout(300);await f.locator('#sList .st').first().click();await p.waitForTimeout(1200);
console.log('note checkbox visible:',await f.locator('#noteWrap').isVisible());
await p.evaluate(()=>caretAfter('standard method in business research'));
await f.locator('#q').fill('primer');await p.waitForTimeout(250);await f.locator('#list .it').first().click();await f.locator('#page').fill('45');
await f.locator('#insertBtn').click();await p.waitForTimeout(1000);
console.log('7>',await doc());
await p.screenshot({path:W+'/s5.png'});
await f.locator('#styleBtn').click();await f.locator('#sq').fill('apa 7');await p.waitForTimeout(300);await f.locator('#sList .st').first().click();await p.waitForTimeout(1500);
console.log('7b back to APA>',await doc());
// 8 lost settings: reconstruct from tags
await p.evaluate(()=>{window.__settings={}});await p.evaluate(()=>{window.__api15=false});
await f.locator('#updBtn').click();await p.waitForTimeout(1200);console.log('8 status:',await status());
// 9 unlink
await f.locator('summary:has-text("Finish")').click();await f.locator('#unlinkAsk').click();await f.locator('#unlinkYes').click();await p.waitForTimeout(800);
console.log('9 cc left:',await p.evaluate(()=>document.querySelectorAll('.cc').length),'|',(await doc()).slice(0,200));
console.log(errs.join('\n')||'no errors');await b.close()})();
