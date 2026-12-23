"""Run against an empty disposable library with the local server on port 8790."""
import os
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or None,args=["--no-sandbox"])
    p=b.new_page(viewport={"width":1260,"height":790})
    p.set_default_timeout(30000)
    errors=[]
    p.on("pageerror",lambda e: (print(e),errors.append(e)))
    p.route("**/api/quit",lambda r:r.fulfill(json={"stays":False}))
    p.add_init_script("window.pywebview={api:{desktop_ready:async()=>{window.desktopAcknowledged=true}}}")
    p.goto("http://127.0.0.1:8790/")
    p.wait_for_function("S.version==='1.0.0'")
    p.wait_for_function("window.desktopAcknowledged && window.polyciteReady")
    assert not p.evaluate("S.items.size"), "Use a new isolated library"
    click=p.click
    click("#bManual")
    title=p.locator("#pane textarea").first
    title.fill("AI in manufacturing")
    click("#quitBtn")
    p.screenshot(path=os.environ.get("SHOT","/tmp/polycite.png"))
    click('[data-choice=cancel]')
    assert title.input_value()=="AI in manufacturing"
    click(".ptabs button:nth-child(2)")
    p.fill("#pane textarea","Research gap")
    click(".ptabs button:first-child")
    assert title.input_value()=="AI in manufacturing"
    assert p.evaluate("drafts.size")==2
    p.route("**/api/items/1",lambda r:r.fulfill(status=500,json={"error":"Disk full"}))
    click("#quitBtn")
    click("[data-choice=save]")
    p.wait_for_function("!closing && !writing.size && drafts.size===2")
    p.unroute("**/api/items/1")
    # Stall a save until the actual abort signal fires, accelerating just the deadline.
    p.evaluate("""()=>{
      window.originalFetch=window.fetch;window.originalTimer=window.setTimeout;
      window.setTimeout=(fn,ms,...args)=>originalTimer(fn,ms===20000?120:ms,...args);
      window.fetch=(url,opts)=>url==='/api/items/1'?
        new Promise((_,reject)=>opts.signal.addEventListener('abort',()=>reject(new Error('aborted')))):originalFetch(url,opts)
    }""")
    click("#quitBtn")
    click("[data-choice=save]")
    p.wait_for_function("!closing && !writing.size && drafts.size===2 && document.querySelector('#stMsg').textContent.includes('in time')")
    p.evaluate("window.fetch=originalFetch;window.setTimeout=originalTimer")
    assert title.input_value()=="AI in manufacturing"
    p.evaluate("""()=>{window.slowJob=busy('Testing progress',()=>new Promise(r=>window.completeJob=r))}""")
    p.click(".busy button")
    assert p.locator(".busy").count()==0
    p.evaluate("completeJob(true)")
    p.keyboard.press("Control+s")
    p.wait_for_function("!drafts.size && !writing.size")
    assert p.evaluate("S.items.get(1).title")=="AI in manufacturing"
    assert p.evaluate("(async()=> (await api('/api/notes/1')).notes[0].html)()")=="Research gap"
    click("#saveLib")
    p.fill("dialog input","Research 2026")
    click("[data-choice=copy]")
    p.wait_for_function("document.querySelector('#toast').textContent.includes('Research 2026.zip')")
    click("#auditBtn")
    click(".auditRow button")
    p.route("**/api/updates",lambda r:r.fulfill(json={"repo":"publisher/releases","locked":True,"available":True,"latest":"1.0.1","name":"installer.exe","size":4096,"message":"New version"}))
    click("#updatesBtn")
    click('[data-choice=check]')
    p.wait_for_selector('[data-choice=get]')
    click('[data-choice=cancel]')
    p.evaluate("""()=>{
      window.setTimeout=(fn,ms,...args)=>originalTimer(fn,ms===6000?100:ms,...args);
      window.pywebview={api:{finish_close:()=>new Promise(()=>{})}}
    }""")
    click("#quitBtn")
    p.wait_for_function("!closing && !approved && document.querySelector('#toast').textContent.includes('retry Quit')")
    p.evaluate("window.setTimeout=originalTimer")
    p.evaluate("window.pywebview={api:{finish_close:()=>window.didFinish=true}}")
    title.fill("Updated reference")
    p.evaluate("window.polyciteClose(true);true")
    click("[data-choice=save]")
    p.wait_for_function("window.didFinish")
    assert p.evaluate("S.items.get(1).title")=="Updated reference"
    p.evaluate("approved=false;window.pywebview=null")
    title.fill("Discard me")
    click("#quitBtn")
    click("[data-choice=discard]")
    p.wait_for_selector("text=PolyCite has closed")
    assert p.evaluate("(async()=> (await api('/api/state')).items[0].title)()")=="Updated reference"
    assert not errors,errors
    b.close()
    print("PASS pending notes and references, cancelled quit, failed and stalled save, hidden progress, stalled close recovery, Ctrl+S, ZIP, audit, updates, native bridge, discard")
