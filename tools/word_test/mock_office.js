/* Test double for office.js: a tiny Word document model (in the parent page) behind the subset of the
   Word JavaScript API that PolyCite uses. Only for automated tests outside Word. */
(function () {
  const P = window.parent, D = P.document;
  const ROOT = () => D.getElementById("doc"), NOTES = () => D.getElementById("notes");
  let ccSeq = 1;
  const coll = (fn) => { let cache = null; return { get items() { if (!cache) cache = fn(); return cache; }, load() { return this; }, getFirst() { return this.items[0]; } }; };
  const nullObj = () => ({ isNullObject: true, load() { return this; } });
  const span = (t) => { const s = D.createElement("span"); s.className = "run"; s.textContent = t; return s; };

  function Font(el) {
    return {
      set italic(v) { el.style.fontStyle = v ? "italic" : "normal"; },
      set bold(v) { el.style.fontWeight = v ? "700" : "inherit"; },
      set superscript(v) { if (v) { el.style.verticalAlign = "super"; el.style.fontSize = "70%"; } else if (el.style.verticalAlign === "super") { el.style.verticalAlign = ""; el.style.fontSize = ""; } },
      set subscript(v) { if (v) { el.style.verticalAlign = "sub"; el.style.fontSize = "70%"; } },
      set underline(v) { el.style.textDecoration = v && v !== "None" ? "underline" : "none"; },
      set name(v) { el.style.fontFamily = v; }, set size(v) { el.style.fontSize = v + "pt"; },
      get name() { return el.isConnected ? getComputedStyle(el).fontFamily.split(",")[0].replace(/"/g, "") : ""; },
      get size() { return el.isConnected ? Math.round(parseFloat(getComputedStyle(el).fontSize) * 0.75) : 0; },
      load() { return this; },
    };
  }
  function place(node, ref, loc) {  // put node relative to ref element
    if (loc === "After") ref.after(node); else if (loc === "Before") ref.before(node);
    else if (loc === "Start") ref.prepend(node); else if (loc === "End") ref.append(node);
    else { ref.replaceChildren(node); }
  }
  function RangeObj(rng, el) {
    return {
      _r: rng, _el: el,
      get font() { if (el) return Font(el); const n = rng && rng.startContainer; const e = n && (n.nodeType === 3 ? n.parentNode : n); return Font(e || D.createElement("span")); },
      insertText(t, loc) {
        const s = span(t);
        if (el && (loc === "Start" || loc === "End" || loc === "Replace")) { place(s, el, loc); return RangeObj(null, s); }
        if (el) { place(s, el, loc); return RangeObj(null, s); }
        const r = rng.cloneRange();
        if (loc === "After" || loc === "End") r.collapse(false); else if (loc === "Before" || loc === "Start") r.collapse(true); else r.deleteContents();
        r.insertNode(s); return RangeObj(null, s);
      },
      insertContentControl() {
        const target = el || (() => { const s = span(rng.toString()); rng.deleteContents(); rng.insertNode(s); return s; })();
        const cc = D.createElement("span"); cc.className = "cc"; cc.dataset.ccid = ccSeq++;
        target.replaceWith(cc); cc.append(target); return CC(cc);
      },
      get parentContentControlOrNullObject() {
        let n = el || (rng && rng.startContainer); if (n && n.nodeType === 3) n = n.parentNode;
        const c = n && n.closest ? n.closest(".cc") : null; return c ? Object.assign(CC(c), { isNullObject: false }) : nullObj();
      },
      insertFootnote(text) {
        const ref = D.createElement("sup"); ref.className = "fnref";
        const r = rng.cloneRange(); r.collapse(false); r.insertNode(ref);
        const fn = D.createElement("div"); fn.className = "fn"; const p = D.createElement("p"); p.append(span(text)); fn.append(p);
        NOTES().append(fn); ref._fn = fn; fn._ref = ref; renumber(); return Note(fn);
      },
      insertParagraph(t, loc) { const n = el || rng.startContainer; const pe = (n.nodeType === 3 ? n.parentNode : n).closest("p"); const p = D.createElement("p"); if (t) p.append(span(t)); place(p, pe, loc === "Before" ? "Before" : "After"); return Para(p); },
      search(t) { return Body(el || rng.commonAncestorContainer).search(t); },
      get paragraphs() { const n = el || rng.startContainer; const pe = (n.nodeType === 3 ? n.parentNode : n).closest("p"); return coll(() => [Para(pe)]); },
      getRange(loc) { const r = D.createRange(); if (el) r.selectNode(el); else { r.setStart(rng.startContainer, rng.startOffset); r.setEnd(rng.endContainer, rng.endOffset); } if (loc === "Start" || loc === "Before") r.collapse(true); if (loc === "End" || loc === "After") r.collapse(false); return RangeObj(r, null); },
      expandTo(o) { const r = D.createRange(); r.setStart(rng.startContainer, rng.startOffset); r.setEnd(o._r.endContainer, o._r.endOffset); return RangeObj(r, null); },
      get text() { return el ? el.textContent : rng.toString(); },
      delete() { if (el) el.remove(); else rng.deleteContents(); },
      compareLocationWith(o) {  // enough of Word's answer for PolyCite: Before / After / Overlapping
        const me = el ? (() => { const r = D.createRange(); r.selectNode(el); return r; })() : rng, other = o._el ? (() => { const r = D.createRange(); r.selectNode(o._el); return r; })() : o._r;
        const at = (c, o2) => { const r = D.createRange(); r.setStart(c, o2); r.collapse(true); return r; };
        const os = at(other.startContainer, other.startOffset), oe = at(other.endContainer, other.endOffset);
        const v = os.comparePoint(me.endContainer, me.endOffset) <= 0 ? "Before" : oe.comparePoint(me.startContainer, me.startOffset) >= 0 ? "After" : "Overlapping";
        return { value: v };
      },
      select(mode) { const r = D.createRange(); if (el) { r.selectNode(el); } else r.setStart(rng.startContainer, rng.startOffset); if (mode === "Start") r.collapse(true); if (mode === "End") r.collapse(false); P.__sel = r; },
      load() { return this; },
    };
  }
  function Note(fn) {
    return { body: Body(fn), get reference() { return RangeObj(null, fn._ref); }, delete() { fn._ref.remove(); fn.remove(); renumber(); } };
  }
  function renumber() {
    const refs = [...ROOT().querySelectorAll("sup.fnref")];
    refs.forEach((r, i) => { r.textContent = String(i + 1); if (r._fn) { r._fn.dataset.n = i + 1; NOTES().append(r._fn); } });
  }
  function CC(el) {
    const block = () => el.classList.contains("block");
    const o = {
      isNullObject: false,
      get id() { return +el.dataset.ccid; }, get tag() { return el.dataset.tag || ""; }, set tag(v) { el.dataset.tag = v; },
      get title() { return el.dataset.title || ""; }, set title(v) { el.dataset.title = v; },
      set cannotEdit(v) { el.dataset.lock = v ? "1" : ""; }, set cannotDelete(v) { }, set appearance(v) { },
      get font() { return { set name(v) { el.querySelectorAll(".run").forEach(r => r.style.fontFamily = v); P.__ccFont = (P.__ccFont || 0) + 1; }, set size(v) { el.querySelectorAll(".run").forEach(r => r.style.fontSize = v + "pt"); }, load() { return this; } }; },
      select() { const r = D.createRange(); r.selectNodeContents(el); P.__sel = r; P.__selected = el.dataset.tag; },
      get text() { return el.textContent; },
      clear() { if (block()) el.replaceChildren(D.createElement("p")); else el.replaceChildren(); },
      insertText(t, loc) { const s = span(t); if (block()) { const ps = el.querySelectorAll("p"); place(s, loc === "Start" ? ps[0] : ps[ps.length - 1], loc); } else place(s, el, loc); return RangeObj(null, s); },
      insertParagraph(t, loc) { const p = D.createElement("p"); if (t) p.append(span(t)); if (loc === "End" || loc === "Start") place(p, el, loc); else place(p, el, loc); return Para(p); },
      get paragraphs() { return coll(() => block() ? [...el.querySelectorAll("p")].map(Para) : [Para(el.closest("p"))]); },
      delete(keep) { if (keep) el.replaceWith(...el.childNodes); else el.remove(); },
      getRange(loc) { const r = D.createRange(); r.selectNode(el); if (loc === "After" || loc === "End") r.collapse(false); if (loc === "Before" || loc === "Start") r.collapse(true); return RangeObj(r, null); },
      load() { return this; },
    };
    return o;
  }
  function Para(p) {
    return {
      get text() { return p.textContent; },
      get contentControls() { return coll(() => [...p.querySelectorAll(".cc")].map(CC)); },
      set style(v) { p.dataset.style = v; },
      get font() { return Font(p.querySelector(".run") || p); },
      insertText(t, loc) { const s = span(t); place(s, p, loc === "Start" ? "Start" : loc === "Replace" ? "Replace" : "End"); return RangeObj(null, s); },
      insertParagraph(t, loc) { const n = D.createElement("p"); if (t) n.append(span(t)); place(n, p, loc === "Before" ? "Before" : "After"); return Para(n); },
      getRange(loc) { if (loc === "Whole") return { font: { set name(v) { p.querySelectorAll(".run").forEach(r => r.style.fontFamily = v); }, set size(v) { p.querySelectorAll(".run").forEach(r => r.style.fontSize = v + "pt"); } } }; const r = D.createRange(); r.selectNodeContents(p); if (loc === "Start") r.collapse(true); if (loc === "End") r.collapse(false); return RangeObj(r, null); },
      set leftIndent(v) { p.style.marginLeft = v + "pt"; }, set firstLineIndent(v) { p.style.textIndent = v + "pt"; },
      set styleBuiltIn(v) { p.dataset.style = v; },
      set lineSpacing(v) { p.dataset.ls = v; p.style.lineHeight = (v / 12 * 1.15).toFixed(2); }, set spaceAfter(v) { p.style.marginBottom = v + "pt"; },
      insertContentControl() { const d = D.createElement("div"); d.className = "cc block"; d.dataset.ccid = ccSeq++; p.replaceWith(d); d.append(p); return CC(d); },
      load() { return this; },
    };
  }
  function Body(root) {
    return {
      get contentControls() { return coll(() => [...root.querySelectorAll(".cc")].map(CC)); },
      get paragraphs() { return coll(() => [...root.querySelectorAll("p")].map(Para)); },
      get footnotes() { return coll(() => [...NOTES().querySelectorAll(".fn")].sort((a, b) => a.dataset.n - b.dataset.n).map(Note)); },
      insertParagraph(t, loc) { const p = D.createElement("p"); if (t) p.append(span(t)); place(p, root, loc === "Start" ? "Start" : "End"); return Para(p); },
      search(t) {
        return coll(() => {
          const out = []; const w = D.createTreeWalker(root, NodeFilter.SHOW_TEXT); let n;
          while ((n = w.nextNode())) { const i = n.nodeValue.indexOf(t); if (i >= 0) { const r = D.createRange(); r.setStart(n, i); r.setEnd(n, i + t.length); const s = span(t); r.deleteContents(); r.insertNode(s); out.push(RangeObj(null, s)); break; } }
          return out;
        });
      },
    };
  }
  const settings = {
    get(k) { const v = (P.__settings || {})[k]; return v === undefined ? null : JSON.parse(JSON.stringify(v)); },
    set(k, v) { P.__settings = P.__settings || {}; P.__settings[k] = JSON.parse(JSON.stringify(v)); },
    saveAsync(cb) { P.__saves = (P.__saves || 0) + 1; setTimeout(() => cb && cb({ status: "succeeded" }), 0); },
  };
  const ui = {
    displayDialogAsync(url, opts, cb) {  // a PolyCite window: shown as a box over the document
      const wrap = D.createElement("div"); wrap.id = "pcdlg";
      wrap.style.cssText = "position:fixed;inset:0;background:rgba(0,0,0,.25);display:flex;align-items:center;justify-content:center;z-index:50";
      const box = D.createElement("div"); box.style.cssText = `width:${Math.round((opts.width || 60) * 13.66)}px;height:${Math.round((opts.height || 70) * 8.2)}px;background:#fff;box-shadow:0 8px 30px rgba(0,0,0,.35);display:flex;flex-direction:column;border:1px solid #888`;
      const bar = D.createElement("div"); bar.style.cssText = "height:30px;flex:none;background:#f0f0f0;border-bottom:1px solid #ccc;display:flex;align-items:center;justify-content:space-between;padding:0 10px;font:12px Segoe UI,Arial";
      bar.innerHTML = '<span>PolyCite</span><span id="pcdlgx" style="cursor:pointer">\u2715</span>';
      const fr = D.createElement("iframe"); fr.src = url; fr.name = "pcdialog"; fr.style.cssText = "flex:1;border:0;width:100%";
      box.append(bar, fr); wrap.append(box); D.body.append(wrap);
      const h = {};
      const dlg = { addEventHandler(t, fn) { h[t] = fn; }, close() { wrap.remove(); P.__dlgClosed = (P.__dlgClosed || 0) + 1; } };
      P.__dlgMsg = m => { if (h.dialogMessageReceived) h.dialogMessageReceived({ message: m }); };
      bar.querySelector("#pcdlgx").onclick = () => { wrap.remove(); if (h.dialogEventReceived) h.dialogEventReceived({ error: 12006 }); };
      setTimeout(() => cb({ status: "succeeded", value: dlg }), 0);
    },
    messageParent(m) { P.__dlgMsg && P.__dlgMsg(m); },
  };
  window.Office = {
    AsyncResultStatus: { Succeeded: "succeeded", Failed: "failed" },
    HostType: { Word: "Word" }, StartupBehavior: { load: "load", none: "none" },
    addin: { setStartupBehavior(b) { P.__startup = b; return Promise.resolve(); } }, EventType: { DocumentSelectionChanged: "documentSelectionChanged", DialogMessageReceived: "dialogMessageReceived", DialogEventReceived: "dialogEventReceived" },
    onReady(cb) { const info = { host: "Word", platform: "PC" }; setTimeout(() => cb && cb(info), 0); return Promise.resolve(info); },
    context: {
      document: { settings, addHandlerAsync(t, h) { (P.__selHandlers = P.__selHandlers || []).push(h); } },
      ui,
      requirements: { isSetSupported(n, v) { return (n === "WordApi" && (parseFloat(v) <= 1.3 || !!P.__api15)) || (n === "SharedRuntime" && !!P.__shared); } },
    },
    actions: { associate() { } },
  };
  window.Word = {
    run: async (fn) => {
      if (P.__fail > 0) { P.__fail--; const e = new Error("GeneralException"); e.code = "GeneralException"; throw e; }  // a document that refuses a request
      const ctx = { sync: () => Promise.resolve(), document: { getStyles: () => ({ items: (P.__styles || []).map(n => ({ nameLocal: n, type: /Char$/.test(n) ? "Character" : "Paragraph", builtIn: /^(Normal|Bibliography|Heading 1|Heading 2)$/.test(n) })), load() { return this; } }), body: Body(ROOT()), getSelection: () => RangeObj((P.__sel || (() => { const r = D.createRange(); r.selectNodeContents(ROOT()); r.collapse(false); return r; })()).cloneRange(), null) } };
      return fn(ctx);
    },
  };
})();
