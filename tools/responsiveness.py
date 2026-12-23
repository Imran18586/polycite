"""Exercise the page without accessing a user library. Run against the isolated local server."""
from playwright.sync_api import sync_playwright
import os
import sys

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or None, args=["--no-sandbox"])
    p=browser.new_page(viewport={"width":1180,"height":740})
    errors=[]
    p.on("pageerror",lambda exc:errors.append(str(exc)))
    p.goto("http://127.0.0.1:8790/")
    p.wait_for_function("S.version && CP.info")
    assert not p.evaluate("S.items.size"),"Use a fresh isolated library"
    p.evaluate("""()=>{
      for(let id=1;id<=10000;id++)S.items.set(id,{id,title:'Research paper '+id,author:[{family:'Researcher '+(id%411)}],
        type:'article-journal',issued:{'date-parts':[[2025]]},_meta:{added:id}});
      S.sort={key:'creator',dir:1};renderList();renderNav();
      const orig=visible;window.fullSorts=0;visible=()=>{fullSorts++;return orig()};
      window.rowAdds=0;
      new MutationObserver(changes=>{for(const c of changes)for(const n of c.addedNodes)if(n.classList?.contains('row'))rowAdds++})
        .observe(document.querySelector('#rows'),{childList:true});
    }""")
    p.locator("#rows .row").first.click()
    p.wait_for_selector("#pane textarea")
    p.locator("#pane textarea").first.fill("Keep this pending edit")
    p.evaluate("window.initialId=Array.from(S.sel)[0]")
    for w,h in [(1920,1080),(1024,700),(1600,900),(1180,740)]*3:
        p.set_viewport_size({"width":w,"height":h})
        p.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true)))))")
        assert p.locator("#pane textarea").first.input_value()=="Keep this pending edit"
    print("Full sorts during 12 resizes",p.evaluate("fullSorts"),flush=True)
    p.evaluate("window.rowAdds=0")
    for i in range(12):
        p.locator("#rows .row").nth(i%5).click()
        p.locator(".ptabs button").nth(2).click()
        p.locator(".ptabs button").first.click()
        assert p.evaluate("document.querySelector('#pane textarea').value === (Array.from(S.sel)[0]===initialId?'Keep this pending edit':S.items.get([...S.sel][0]).title)")
    p.click("#aboutBtn")
    p.wait_for_selector("text=About PolyCite")
    p.evaluate("WM.close('about')")
    print("Row insertions during 12 selections and Info checks",p.evaluate("rowAdds"),flush=True)
    if "--baseline" not in sys.argv:
        assert p.evaluate("fullSorts===0 && rowAdds===0")
        p.set_viewport_size({"width":960,"height":670})
        p.wait_for_selector("#pane textarea")
        p.evaluate("S.sel=new Set(S.items.keys());renderPane()")
        assert p.evaluate("document.querySelector('#pane').textContent.includes('10000 references selected')")
        p.evaluate("S.sel=new Set([initialId]);renderPane()")
        assert p.locator("#pane textarea").first.input_value()=="Keep this pending edit"
        p.click("#quitBtn")
        p.click("[data-choice=cancel]")
        assert p.locator("#pane textarea").first.input_value()=="Keep this pending edit"
    assert not errors,errors
    print("PASS responsive interface")
    browser.close()
