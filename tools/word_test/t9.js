const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const W=process.argv[2];const b=await chromium.launch();const p=await b.newPage({viewport:{width:1366,height:900}});
const errs=[];p.on('pageerror',e=>errs.push('PAGE '+e.message));p.on('console',m=>{if(m.type()==='error')errs.push('CONSOLE '+m.text())});
await p.route('https://appsforoffice.microsoft.com/**',r=>r.fulfill({contentType:'text/javascript',body:fs.readFileSync(W+'/mock_office.js','utf8')}));
await p.route('http://127.0.0.1:8790/word/harness.html',r=>r.fulfill({contentType:'text/html',body:fs.readFileSync(W+'/harness.html','utf8')}));
await p.addInitScript(()=>{window.__styles=["Normal","Heading 1","Heading 2","Bibliography","Body Text","References APA","Quote","Emphasis Char"]});
await p.goto('http://127.0.0.1:8790/word/harness.html');const f=p.frameLocator('#pane');await f.locator('#list .it').first().waitFor();await p.waitForTimeout(600);
let bad=0;const T=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)bad++};
const ins=async(after,q)=>{await p.evaluate(a=>caretAfter(a),after);await f.locator('#q').fill(q);await p.waitForTimeout(250);await f.locator('#list .it').first().click();await f.locator('#insertBtn').click();await p.waitForTimeout(900)};
await ins('heterotrait-monotrait ratio','henseler');await ins('construct correlations','fornell');await ins('estimation approaches','sarstedt higher');
// 1 ribbon buttons (commands page)
await p.evaluate(()=>{const fr=document.createElement('iframe');fr.id='cmd';fr.src='/word/commands.html';fr.style.display='none';document.body.append(fr)});await p.waitForTimeout(1500);
const cmd=p.frame({url:/commands\.html/});
T(await cmd.evaluate(()=>['polyciteUpdate','polyciteBibHere','polyciteGoBib','polyciteOpenApp'].every(k=>typeof window[k]==='function')),'all four ribbon functions exist');
await cmd.evaluate(()=>new Promise(r=>window.polyciteGoBib({completed:r})));
T(await p.evaluate(()=>{const s=window.__sel,b=document.querySelector('.cc.block');return !!s&&(b.contains(s.startContainer)||s.startContainer.childNodes[s.startOffset]===b)}),'Go to Reference List puts the cursor at the reference list');
await p.evaluate(()=>caretAfter('Partial least squares structural equation modelling has become a standard method in business research.'));
await cmd.evaluate(()=>new Promise(r=>window.polyciteBibHere({completed:r})));await p.waitForTimeout(600);
T(await p.evaluate(()=>{const ps=[...document.querySelectorAll('#doc > p, #doc > div')];const i=ps.findIndex(x=>x.classList.contains('block'));return i===1}),'Reference List Here moves the list to the cursor');
T(await cmd.evaluate(()=>fetch('/api/focus',{method:'POST'}).then(r=>r.ok)),'Open PolyCite answers');
// 2 the Word style list from the document
await p.evaluate(()=>{window.__api15=true});
await f.locator('#fmtBox summary').click();await p.waitForTimeout(800);
const opts=await f.locator('#fPStyle option').allTextContents();console.log('styles:',opts.join(' | '));
T(opts.includes('References APA')&&opts.includes('Body Text')&&!opts.includes('Emphasis Char')&&!opts.includes('Heading 1'),'list shows the document\'s paragraph styles (not character styles or headings)');
await f.locator('#fPStyle').selectOption('References APA');await p.waitForTimeout(1200);
T(await p.evaluate(()=>[...document.querySelectorAll('.cc.block p')].slice(1).every(x=>x.dataset.style==='References APA')),'choosing a style applies it to the list at once (no Apply needed)');
await p.screenshot({path:W+'/n7_styles.png'});
// 3 a font change while PolyCite is busy is not lost
await p.evaluate(()=>{window.__api15=false;document.querySelectorAll('#doc .cc:not(.block)')[2].remove()});await p.waitForTimeout(1600);  // the panel is now updating
await f.locator('#fFont').selectOption('Georgia');await p.waitForTimeout(2500);
const fonts=await p.evaluate(()=>[...document.querySelectorAll('#doc .cc:not(.block) .run')].map(r=>r.style.fontFamily));
T(fonts.length&&fonts.every(x=>/Georgia/.test(x)),'font chosen during an automatic update is still applied');
T(/Georgia/.test(await f.locator('#fmtNote').textContent()),'the note under Font says Georgia');
// 4 one box: paste a DOI in the panel
await f.locator('#addBox summary').click();await f.locator('#olq').fill('10.1007/s11747-014-0403-8');await f.locator('#olBtn').click();await p.waitForTimeout(1200);
const t=await f.locator('#olList').textContent();T(/A new criterion/.test(t),'a DOI typed in the Find box fetches that paper');
console.log(errs.join('\n')||'no errors');console.log(bad?bad+' FAILED':'ALL PASSED');await b.close()})();
