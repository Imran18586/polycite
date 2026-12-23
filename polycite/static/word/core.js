/* PolyCite for Word: shared logic of the task pane and the ribbon's "Update References" button.
   Citations are content controls tagged  PC_CITE:<cid>:<item ids>, the reference list one tagged PC_BIB.
   The citation data (items, pages, mode, the user's own wording) and a copy of each cited reference are kept
   in the document's add-in settings, so the document can be updated on another computer too.

   Hand edits: a citation or a reference-list entry that the user retyped in Word keeps the user's wording.
   The edit is tied to the text PolyCite generated at that moment; if that text changes (other style, the
   reference was edited in the library), PolyCite writes the new text and reports it. Deleting a citation
   removes its reference from the list (unless another citation still cites it), even when entries were edited. */
"use strict";
const PCW = (function () {
  const KEY = "polycite";
  const BUILD = "1.2.4 (2026-11-17)";
  const st = { lib: new Map(), cols: [], libAt: 0, settings: {}, style: null, idx: null, locales: {}, info: null };

  /* ---------------- server ---------------- */
  async function api(url, body) {
    const r = await fetch(url, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const ct = r.headers.get("content-type") || "";
    const j = ct.includes("json") ? await r.json() : await r.text();
    if (!r.ok) throw new Error((j && j.error) || ("HTTP " + r.status));
    return j;
  }
  async function loadLibrary(force) {
    if (!force && st.libAt && Date.now() - st.libAt < 15000) return st.lib;
    const j = await api("/api/state");
    st.lib = new Map(j.items.filter(d => !(d._meta && d._meta.deleted)).map(d => [String(d.id), d]));
    st.cols = j.collections || []; st.settings = j.settings || {}; st.libAt = Date.now();
    return st.lib;
  }
  async function styleIndex() {
    if (!st.idx) { const j = await api("/api/styles/index"); st.idx = j.map(r => ({ id: r[0], title: r[1], short: r[2], fmt: r[3], parent: r[5] })); }
    return st.idx;
  }
  async function loadLocale(l) { if (!st.locales[l]) { const r = await fetch("/api/locale/" + encodeURIComponent(l)); st.locales[l] = await r.text(); } }

  /* ---------------- document data ---------------- */
  function getData() {
    let d = null;
    try { d = Office.context.document.settings.get(KEY); } catch (e) { d = null; }
    if (typeof d === "string") { try { d = JSON.parse(d); } catch (e) { d = null; } }
    d = d && typeof d === "object" ? d : {};
    d.v = 2; d.items = d.items || {}; d.cites = d.cites || {}; d.refEdit = d.refEdit || {};
    if (!d.style) d.style = st.settings.style || "apa";
    if (d.locale === undefined) d.locale = st.settings.locale || "";
    if (d.bibTitle === undefined) d.bibTitle = "References";
    if (d.bibHeading === undefined) d.bibHeading = true;
    if (d.auto === undefined) d.auto = true;
    d.fmt = Object.assign({ font: "", size: 0, spacing: 0, after: -1, heading: "Heading1", hang: "style", pstyle: "", headFont: true }, d.fmt || {});
    if (d.lock === undefined) d.lock = false;
    // documents from the first 1.2.0 panel: "edited" without the user's text
    for (const k in d.cites) { const c = d.cites[k]; if (c.edited && c.custom === undefined) c.legacyEdit = true; delete c.edited; }
    return d;
  }
  function saveData(d) {
    return new Promise(res => {
      try {
        Office.context.document.settings.set(KEY, d);
        Office.context.document.settings.saveAsync(() => res());
      } catch (e) { res(); }
    });
  }

  /* ---------------- citation engine ---------------- */
  function cslItem(d) { const o = {}; for (const k in d) if (k !== "_meta") o[k] = d[k]; o.id = String(d.id); return o; }
  async function engineFor(d, itemsById) {
    if (!st.style || st.style.id !== d.style) {
      const xml = await (await fetch("/api/style/" + encodeURIComponent(d.style))).text();
      if (!/<style/.test(xml)) throw new Error("The citation style “" + d.style + "” could not be loaded.");
      const idx = await styleIndex();
      st.style = { id: d.style, xml, def: (xml.match(/<style[^>]*default-locale="([^"]+)"/) || [])[1], info: idx.find(s => s.id === d.style) || { title: d.style } };
    }
    const lang = d.locale || st.style.def || "en-US";
    await loadLocale("en-US"); await loadLocale(lang);
    const sys = {
      retrieveLocale: l => st.locales[l] || st.locales[(l || "").split("-")[0]] || st.locales["en-US"],
      retrieveItem: id => itemsById[id] || { id, type: "document", title: "(reference not found)" }
    };
    const eng = new CSL.Engine(sys, st.style.xml, lang, !!d.locale);
    eng.setOutputFormat("html");
    return eng;
  }
  function styleInfo() { return st.style ? st.style.info : null; }

  /* ---------------- HTML from citeproc -> formatted runs ---------------- */
  function runsOf(node) {
    const out = [];
    (function walk(n, f) {
      if (n.nodeType === 3) { if (n.nodeValue) out.push({ t: n.nodeValue, i: !!f.i, b: !!f.b, sup: !!f.sup, sub: !!f.sub, u: !!f.u }); return; }
      if (n.nodeType !== 1) return;
      const g = Object.assign({}, f), tag = n.tagName.toLowerCase(), css = (n.getAttribute("style") || "").toLowerCase();
      if (tag === "i" || tag === "em" || /font-style:\s*italic/.test(css)) g.i = !f.i;
      if (/font-style:\s*normal/.test(css)) g.i = false;
      if (tag === "b" || tag === "strong" || /font-weight:\s*bold/.test(css)) g.b = true;
      if (/font-weight:\s*normal/.test(css)) g.b = false;
      if (tag === "sup") g.sup = true;
      if (tag === "sub") g.sub = true;
      if (tag === "u" || /text-decoration:\s*underline/.test(css)) g.u = true;
      if (tag === "br") { out.push({ t: "\n" }); return; }
      for (const c of n.childNodes) walk(c, g);
    })(node, {});
    return tidy(out);
  }
  const sameF = (a, b) => !!a.i === !!b.i && !!a.b === !!b.b && !!a.sup === !!b.sup && !!a.sub === !!b.sub && !!a.u === !!b.u;
  function tidy(out) {
    const merged = [];
    for (const r of out) { const p = merged[merged.length - 1]; if (p && sameF(p, r)) p.t += r.t; else merged.push(Object.assign({}, r)); }
    merged.forEach(r => { r.t = r.t.replace(/ /g, " "); });
    if (merged.length) { merged[0].t = merged[0].t.replace(/^\s+/, ""); const l = merged[merged.length - 1]; l.t = l.t.replace(/\s+$/, ""); }
    return merged.filter(r => r.t);
  }
  function runs(html) { const box = document.createElement("div"); box.innerHTML = html; return runsOf(box); }
  /* a reference-list entry: number column (numeric styles) and the reference itself */
  function entryParts(html) {
    const box = document.createElement("div"); box.innerHTML = html;
    const L = box.querySelector(".csl-left-margin"), R = box.querySelector(".csl-right-inline");
    if (L && R) return { left: runsOf(L), right: runsOf(R) };
    return { left: null, right: runsOf(box) };
  }
  const txtOf = rs => rs.map(r => r.t).join("");
  const plain = html => txtOf(runs(html));
  /* the user's wording with PolyCite's formatting: unchanged beginning and end keep their italics etc.,
     retyped text takes the formatting of the text it replaced */
  function transfer(gen, text) {
    const g = txtOf(gen), fm = [];
    gen.forEach(r => { for (let i = 0; i < r.t.length; i++) fm.push(r); });
    let a = 0; while (a < g.length && a < text.length && g[a] === text[a]) a++;
    let b = 0; while (b < g.length - a && b < text.length - a && g[g.length - 1 - b] === text[text.length - 1 - b]) b++;
    const out = [], blank = {};
    for (let i = 0; i < text.length; i++) {
      const f = i < a ? fm[i] : i >= text.length - b ? fm[g.length - (text.length - i)] : (fm[a] || fm[a - 1] || blank);
      out.push({ t: text[i], i: f.i, b: f.b, sup: f.sup, sub: f.sub, u: f.u });
    }
    const m = [];
    for (const r of out) { const p = m[m.length - 1]; if (p && sameF(p, r)) p.t += r.t; else m.push(r); }
    return m;
  }
  function writeRuns(target, rs, fmt) {
    for (const r of rs) {
      const rg = target.insertText(r.t, "End");
      const f = rg.font;
      f.italic = !!r.i; f.bold = !!r.b; f.superscript = !!r.sup; f.subscript = !!r.sub; f.underline = r.u ? "Single" : "None";
      if (fmt && fmt.font) f.name = fmt.font;
      if (fmt && fmt.size) f.size = fmt.size;
    }
  }
  // compare texts without any spaces or paragraph marks: Word joins paragraphs and spaces in its own way
  const norm = t => String(t || "").replace(/[\s   ​]+/g, "");
  // an emptied citation (the user deleted its text but not the box), or Word's placeholder text
  const emptied = t => { const n = norm(t).toLowerCase(); return !n || /^(click|tap)(or(tap|click))?here(toentertext)?\.?$/.test(n); };

  function authorText(it) {
    const a = (it && (it.author || it.editor)) || [];
    const n = a.map(p => p.family || p.literal || "").filter(Boolean);
    if (!n.length) return (it && it.title) ? "“" + it.title.split(/[:.?]/)[0] + "”" : "";
    return n.length === 1 ? n[0] : n.length === 2 ? n[0] + " and " + n[1] : n[0] + " et al.";
  }
  const isNoteStyle = () => !!(st.style && /<style[^>]*class="note"/.test(st.style.xml.slice(0, 3000)));
  const isSuperStyle = () => { if (!st.style) return false; const c = (st.style.xml.split("<citation")[1] || "").split("</citation>")[0]; return /vertical-align="sup"/.test(c); };

  /* ---------------- tags ---------------- */
  const newId = () => Math.random().toString(36).slice(2, 10);
  function citeTag(cid, ids) { let t = "PC_CITE:" + cid + ":" + ids.join(","); if (t.length > 240) t = t.slice(0, 240); return t; }
  function parseTag(tag) {
    const m = /^PC_CITE:([a-z0-9]+):?([0-9,]*)/.exec(tag || ""); if (!m) return null;
    return { cid: m[1], ids: m[2] ? m[2].split(",").filter(Boolean) : [] };
  }
  const footnotesOK = () => { try { return Office.context.requirements.isSetSupported("WordApi", "1.5"); } catch (e) { return false; } };

  /* all citations in document order (text first, then footnotes) and the reference list */
  async function collect(ctx, what) {
    const body = ctx.document.body;
    const ccs = body.contentControls; ccs.load(what || "items/id,items/tag,items/text");
    await ctx.sync();
    const inNotes = [], noteIds = new Set();
    let notesFailed = false;
    if (footnotesOK()) {
      // footnotes are read separately: some documents (recovered or damaged ones) refuse it, and that must not stop PolyCite
      try {
        const fns = body.footnotes; fns.load("items"); await ctx.sync();
        if (fns.items.length) {
          const lists = fns.items.map(fn => { const c = fn.body.contentControls; c.load(what || "items/id,items/tag,items/text"); return c; });
          await ctx.sync();
          lists.forEach((c, k) => c.items.forEach(cc => { const p = parseTag(cc.tag); if (p) { noteIds.add(cc.id); inNotes.push({ cc, cid: p.cid, ids: p.ids, note: k + 1 }); } }));
        }
      } catch (e) { notesFailed = true; console.log("PolyCite: footnotes could not be read: " + (e && e.message)); }
    }
    const found = []; let bib = null;
    for (const cc of ccs.items) {
      if (cc.tag === "PC_BIB") { if (!bib) bib = cc; continue; }
      if (noteIds.has(cc.id)) continue;
      const p = parseTag(cc.tag); if (p) found.push({ cc, cid: p.cid, ids: p.ids, note: 0 });
    }
    found.push(...inNotes);
    return { found, bib, notesFailed };
  }

  /* the font of the user's own text, for "Same as my text" after another font was used */
  async function textFont(ctx, found) {
    try {
      const at = found.length ? found[0].cc.getRange("Before") : ctx.document.body.paragraphs.getFirst().getRange("Start");
      const f = at.font; f.load("name,size"); await ctx.sync();
      return { font: f.name || "", size: f.size || 0 };
    } catch (e) { return null; }
  }

  /* ---------------- citations next to each other ---------------- */
  // a citation that can take more references: in the text, the standard form, no wording typed by the user
  const mergeable = c => !!c && !c.mode && c.custom === undefined && !c.legacyEdit;
  // nothing but spaces between two places, within one paragraph
  const onlySpace = t => !/[\r\n\u000b\f]/.test(t || "") && !norm(t);
  function joinItems(into, from) {
    for (const it of from.items) if (!into.items.some(x => String(x.id) === String(it.id))) into.items.push(it);
    delete into.custom; delete into.base;
  }
  async function mergeNeighbours(ctx, d, found) {
    const pairs = [];
    for (let k = 0; k + 1 < found.length; k++) {
      const a = found[k], b = found[k + 1];
      if (a.note || b.note || a.cid === b.cid) continue;
      const ca = d.cites[a.cid] || { items: a.ids.map(id => ({ id })), mode: "" }, cb = d.cites[b.cid] || { items: b.ids.map(id => ({ id })), mode: "" };
      if (!mergeable(ca) || !mergeable(cb)) continue;
      try { const g = a.cc.getRange("After").expandTo(b.cc.getRange("Before")); g.load("text"); pairs.push({ k, a, b, ca, cb, g }); } catch (e) { /* not comparable */ }
    }
    if (!pairs.length) return 0;
    try { await ctx.sync(); } catch (e) { return 0; }
    let n = 0; const gone = new Set();
    for (const p of pairs) {
      if (gone.has(p.k) || !onlySpace(p.g.text)) continue;
      // b joins the citation before it (which may itself have taken an earlier neighbour)
      let k = p.k; while (gone.has(k)) k--;
      const host = found[k], hc = d.cites[host.cid] || p.ca;
      joinItems(hc, p.cb); delete hc.last; d.cites[host.cid] = hc;
      host.cc.tag = citeTag(host.cid, hc.items.map(i => i.id));
      if (p.g.text) { try { p.g.delete(); } catch (e) { /* leave the space */ } }
      p.b.cc.cannotDelete = false; p.b.cc.cannotEdit = false; p.b.cc.delete(false);
      delete d.cites[p.b.cid];
      gone.add(p.k + 1); n++;
    }
    if (n) { const keep = found.filter((f, i) => !gone.has(i)); found.length = 0; found.push(...keep); }
    return n;
  }
  /* the citation right before or right after the cursor (only spaces between), in the same paragraph */
  async function neighbourAt(ctx, sel, d) {
    let ccs;
    try { ccs = sel.paragraphs.getFirst().contentControls; ccs.load("items/tag,items/text"); await ctx.sync(); } catch (e) { return null; }
    const cands = [];
    for (const cc of ccs.items) {
      const p = parseTag(cc.tag); if (!p || emptied(cc.text)) continue;
      try { cands.push({ cc, p, rel: cc.getRange("Whole").compareLocationWith(sel) }); } catch (e) { /* skip */ }
    }
    if (!cands.length) return null;
    try { await ctx.sync(); } catch (e) { return null; }
    // the gap between the citation and the cursor, on the correct side
    const near = [];
    for (const x of cands) {
      const r = String(x.rel.value || "");
      try {
        if (/^(Before|AdjacentBefore)$/.test(r)) { x.gap = x.cc.getRange("After").expandTo(sel.getRange("Start")); x.side = 0; }
        else if (/^(After|AdjacentAfter)$/.test(r)) { x.gap = sel.getRange("End").expandTo(x.cc.getRange("Before")); x.side = 1; }
        else continue;
        x.gap.load("text"); near.push(x);
      } catch (e) { /* skip */ }
    }
    if (!near.length) return null;
    try { await ctx.sync(); } catch (e) { return null; }
    const ok = x => onlySpace(x.gap.text) && mergeable(d.cites[x.p.cid] || { items: [], mode: "" });
    return near.find(x => x.side === 0 && ok(x)) || near.find(x => x.side === 1 && ok(x)) || null;
  }

  /* ---------------- update everything ---------------- */
  async function update(opts) {
    opts = opts || {};
    await loadLibrary(opts.reloadLibrary);
    return Word.run(async ctx => {
      const d = getData();
      const body = ctx.document.body;
      const { found: all, bib: bib0, notesFailed } = await collect(ctx);
      // without the footnotes, citations there would look deleted: change nothing rather than lose them
      if (notesFailed) { const e = new Error("GeneralException (footnotes)"); e.code = "GeneralException"; throw e; }
      let bib = bib0;
      // a citation whose text the user deleted (the empty box is left behind) counts as deleted
      const found = [], removed = [];
      for (const f of all) {
        const c = d.cites[f.cid];
        if (c && c.last !== undefined && emptied(f.cc.text)) { removed.push(f); continue; }
        found.push(f);
      }
      for (const f of removed) { f.cc.cannotDelete = false; f.cc.cannotEdit = false; f.cc.delete(false); }
      // citations side by side, e.g. (Smith, 2020) (Lee, 2021), become one: (Smith, 2020; Lee, 2021)
      let merged = 0;
      if (d.merge !== false && found.length > 1) merged = await mergeNeighbours(ctx, d, found);
      // references: newest library data, else the copy stored in the document
      const itemsById = {}; let missing = 0;
      const used = new Set();
      d.gone = d.gone || {};
      for (const f of found) {
        // a citation brought back with Undo (or pasted after Cut) gets its pages, form and wording back
        if (!d.cites[f.cid] && d.gone[f.cid]) { d.cites[f.cid] = d.gone[f.cid]; delete d.cites[f.cid].last; delete d.cites[f.cid].gone; }
        delete d.gone[f.cid];
        const c = d.cites[f.cid] || { items: f.ids.map(id => ({ id })), mode: "" };
        if (!d.cites[f.cid]) d.cites[f.cid] = c;
        f.c = c;
        for (const it of c.items) used.add(String(it.id));
      }
      for (const id of used) {
        const L = st.lib.get(id);
        if (L) { itemsById[id] = cslItem(L); d.items[id] = itemsById[id]; }
        else if (d.items[id]) itemsById[id] = d.items[id];
        else { itemsById[id] = { id, type: "document", title: "(reference " + id + " not found)" }; missing++; }
      }
      // forget data of citations that were deleted from the document
      const live = new Set(found.map(f => f.cid));
      for (const k of Object.keys(d.cites)) if (!live.has(k)) { d.gone[k] = Object.assign(d.cites[k], { gone: Date.now() }); delete d.cites[k]; }
      const gone = Object.keys(d.gone).sort((a, b) => d.gone[b].gone - d.gone[a].gone);
      gone.slice(30).forEach(k => delete d.gone[k]);  // remember the last 30 deleted citations
      const keep = new Set(used); gone.slice(0, 30).forEach(k => (d.gone[k].items || []).forEach(it => keep.add(String(it.id))));
      for (const k of Object.keys(d.items)) if (!keep.has(k)) delete d.items[k];
      for (const k of Object.keys(d.refEdit)) if (!used.has(k)) delete d.refEdit[k];

      const eng = await engineFor(d, itemsById);
      const seen = {};
      const citations = found.map((f, n) => {
        const cidU = seen[f.cid] ? f.cid + "_" + n : f.cid; seen[f.cid] = 1; f.uid = cidU;
        const props = { noteIndex: f.note };
        if (f.c.mode && !(isNoteStyle() && f.c.mode === "composite")) props.mode = f.c.mode;
        return { citationID: cidU, citationItems: f.c.items.map(it => {
          const o = { id: String(it.id) };
          if (it.locator) { o.locator = it.locator; o.label = it.label || "page"; }
          if (it.prefix) o.prefix = it.prefix + " ";
          if (it.suffix) o.suffix = (/^[,;.]/.test(it.suffix) ? "" : " ") + it.suffix;
          return o; }), properties: props };
      });
      let out = [];
      if (citations.length) out = eng.rebuildProcessorState(citations, "html", []);
      const byId = {}; out.forEach(r => { byId[r[0]] = r[2]; });
      for (const f of found) {  // narrative citation in a numeric style: write the authors' names
        const h = byId[f.uid];
        if (h && h.indexOf("[NO_PRINTED_FORM]") >= 0) byId[f.uid] = h.replace(/\[NO_PRINTED_FORM\]\s*/, authorText(itemsById[String(f.c.items[0].id)]) + " ");
      }
      const F = d.fmt || {};
      let reset = null;
      if (opts.fmt && (!F.font || !F.size)) reset = await textFont(ctx, found);
      let changed = 0, edited = 0, refreshed = 0;
      for (const f of found) {
        const c = f.c;
        const gen = runs(byId[f.uid] || "");
        // the space before an in-text citation lives inside the citation, so it disappears in footnotes and before superscripts
        if (c.sp && !f.note && gen.length && !gen[0].sup) gen.unshift({ t: " " });
        const gN = norm(txtOf(gen)), curN = norm(f.cc.text);
        if (opts.reset === f.cid) { delete c.custom; delete c.base; delete c.legacyEdit; }
        else if (c.last !== undefined && curN !== c.last) {  // retyped in Word: keep the user's wording
          c.custom = f.cc.text; c.base = c.lastGen !== undefined ? c.lastGen : gN; delete c.legacyEdit;
        }
        if (c.legacyEdit) { c.custom = f.cc.text; c.base = gN; delete c.legacyEdit; }
        if (c.custom !== undefined && c.base === "__next") c.base = gN;  // wording typed in the PolyCite editor
        if (c.custom !== undefined && c.base !== gN) { delete c.custom; delete c.base; refreshed++; }  // new style or new data
        let rs = gen;
        if (c.custom !== undefined) {
          let ct = String(c.custom).replace(/[\r\n]+/g, " ");
          if (gen.length && gen[0].t === " " && !/^\s/.test(ct)) ct = " " + ct;  // keep the space before the citation
          rs = transfer(gen, ct); edited++;
        }
        const txt = txtOf(rs);
        c.lastGen = gN;
        if (norm(txt) === curN && !opts.force) {
          c.last = curN;
          if (opts.fmt) applyFont(f.cc.font, F, reset);
          continue;
        }
        changed++;
        f.cc.cannotEdit = false;
        f.cc.clear();
        writeRuns(f.cc, rs, F);
        if (opts.fmt) applyFont(f.cc.font, F, reset);
        f.cc.tag = citeTag(f.cid, c.items.map(i => i.id));
        f.cc.cannotEdit = !!d.lock;
        c.last = norm(txt);
      }
      // reference list
      let nRefs = 0, refEdits = 0, refRefreshed = 0;
      const hasBib = !!eng.bibliography;
      if (hasBib && (found.length || bib)) {
        const b = found.length ? eng.makeBibliography() : null;
        const entries = b ? b[1] : [], params = b ? b[0] : {};
        const ids = (params.entry_ids || []).map(x => String(Array.isArray(x) ? x[0] : x));
        nRefs = entries.length;
        let bibNew = false;
        if (!bib && found.length && d.bibAuto !== false) {
          bibNew = true; d.bibEdited = false; delete d.bibLines;
          const p = body.insertParagraph("", "End");
          bib = p.insertContentControl();
          bib.tag = "PC_BIB"; bib.title = "Reference list (PolyCite)";
        }
        if (bib) {
          if (opts.resetBib) { d.bibEdited = false; d.refEdit = {}; delete d.bibLines; }
          if (!bibNew && !d.bibEdited && d.bibLines) {
            const r = await readBibEdits(ctx, bib, d);
            if (!r.ok) d.bibEdited = true;
          }
          if (!d.bibEdited) {
            const lines = bibLines(d, entries, ids, params);
            refEdits = lines.filter(l => l.custom).length; refRefreshed = lines.refreshed;
            let same = !bibNew && !opts.force && !opts.fmt && d.bibLines && d.bibLines.length === lines.length && d.bibLines.every((w, i) => w.n === lines[i].n);
            if (same) {  // nothing new: leave the list (and any formatting the user gave it) alone
              bib.load("text"); await ctx.sync();
              same = norm(bib.text) === lines.map(l => l.n).join("");
            }
            if (!same) await writeBibliography(ctx, bib, d, lines, reset);
            d.bibLines = lines.map(l => ({ k: l.k, n: l.n, g: l.g }));
          }
        }
      }
      await ctx.sync();
      await saveData(d);
      return { citations: found.length, references: nRefs, changed, missing, edited, refreshed: refreshed + refRefreshed, removed: removed.length, merged,
        refEdits, bibEdited: !!d.bibEdited, style: styleInfo() };
    });
  }
  function applyFont(font, F, reset) {
    const name = F.font || (reset && reset.font), size = F.size || (reset && reset.size);
    if (name) font.name = name;
    if (size) font.size = size;
  }

  /* lines of the reference list: heading and entries, with the user's own wording where they retyped an entry */
  function bibLines(d, entries, ids, params) {
    const F = d.fmt || {}, lines = [];
    lines.refreshed = 0;
    lines.hang = !!(params && (params.hangingindent || params["second-field-align"]));
    const head = d.bibHeading && d.bibTitle && F.heading !== "none";
    if (head) { const rs = [{ t: d.bibTitle, b: F.heading === "bold" }]; lines.push({ k: "_h", head: true, rs, n: norm(d.bibTitle), g: norm(d.bibTitle) }); }
    if (!entries.length) { const rs = [{ t: "(The reference list appears here when the document has citations.)", i: true }]; lines.push({ k: "_e", rs, n: norm(txtOf(rs)), g: "" }); }
    entries.forEach((e, k) => {
      const id = ids[k] || ("#" + k), P = entryParts(e), g = norm(txtOf(P.right));
      let right = P.right, custom = false;
      const ed = d.refEdit[id];
      if (ed && ed.base !== g) { delete d.refEdit[id]; lines.refreshed++; }
      else if (ed) { right = transfer(P.right, ed.text); custom = true; }
      const rs = P.left ? [...P.left, { t: "\t" }, ...right] : right;
      lines.push({ k: id, rs, n: norm(txtOf(rs)), g, custom, num: !!P.left });
    });
    return lines;
  }
  /* find entries the user retyped in Word. Returns ok:false when the list was changed in a way that cannot
     be matched to the references (then the whole list is kept as typed, as before). */
  async function readBibEdits(ctx, bib, d) {
    const ps = bib.paragraphs; ps.load("items/text"); await ctx.sync();
    const cur = ps.items.map(p => p.text || "").filter(t => norm(t));
    const want = d.bibLines;
    if (cur.length === want.length && cur.every((t, i) => norm(t) === want[i].n)) return { ok: true };
    const used = new Array(want.length).fill(false), un = [];
    cur.forEach(t => { const n = norm(t); const j = want.findIndex((w, i) => !used[i] && w.n === n); if (j >= 0) used[j] = true; else un.push(t); });
    const left = want.filter((w, i) => !used[i] && w.k !== "_e");
    if (!un.length) return { ok: true };  // only lines removed: references that are still cited come back
    if (un.length !== left.length) return { ok: false };
    un.forEach((t, i) => {
      const w = left[i];
      if (w.k === "_h") { d.bibTitle = t.trim(); return; }
      let text = t.replace(/[\r\n]+/g, " ").replace(/\s+$/, "").replace(/^\s+/, "");
      const tab = text.indexOf("\t");
      if (tab >= 0 && tab < 12) text = text.slice(tab + 1).replace(/^\s+/, "");  // keep the number column automatic
      d.refEdit[w.k] = { text, base: w.g };
    });
    return { ok: true };
  }

  async function writeBibliography(ctx, bib, d, lines, reset) {
    const F = d.fmt || {};
    bib.cannotEdit = false;
    bib.clear();
    await ctx.sync();
    const paras = bib.paragraphs; paras.load("items"); await ctx.sync();
    let p = paras.items[0];
    const real = lines.filter(l => !l.head && l.k !== "_e");
    const hang = F.hang === "always" ? true : F.hang === "never" ? false : lines.hang;
    lines.forEach((ln, k) => {
      if (k > 0) p = bib.insertParagraph("", "End");
      if (ln.head) p.styleBuiltIn = F.heading === "bold" ? "Normal" : (F.heading === "Heading2" ? "Heading2" : "Heading1");
      else if (F.pstyle === "Bibliography") p.styleBuiltIn = "Bibliography";
      else if (F.pstyle) { try { p.style = F.pstyle; } catch (e) { p.styleBuiltIn = "Normal"; } }
      else p.styleBuiltIn = "Normal";
      if (!ln.head && hang && real.length) { p.leftIndent = 36; p.firstLineIndent = -36; }
      else { p.leftIndent = 0; p.firstLineIndent = 0; }
      if (!ln.head && F.spacing) p.lineSpacing = F.spacing;
      if (!ln.head && F.after >= 0) p.spaceAfter = F.after;
      const headStyled = ln.head && F.heading !== "bold";
      writeRuns(p, ln.rs, headStyled ? (F.headFont !== false ? { font: F.font } : null) : F);
      if (reset && !headStyled) { const g = p.getRange("Whole") || p; if (g && g.font) applyFont(g.font, F, reset); }
    });
    bib.cannotEdit = !!d.lock;
  }

  /* ---------------- insert / edit ---------------- */
  async function insertCitation(items, opt) {
    opt = opt || {};
    const lib = await loadLibrary();
    return Word.run(async ctx => {
      const d = getData();
      const sel = ctx.document.getSelection();
      const parent = sel.parentContentControlOrNullObject; parent.load("tag");
      await ctx.sync();
      const add = items.map(it => Object.assign({ id: String(it.id) }, it.locator ? { locator: it.locator, label: it.label || "page" } : {}));
      for (const it of items) { const L = lib.get(String(it.id)); if (L) d.items[String(it.id)] = cslItem(L); }
      const p = !parent.isNullObject && parseTag(parent.tag);
      if (p) {  // cursor inside a citation: add to it
        const c = d.cites[p.cid] || { items: p.ids.map(id => ({ id })), mode: "" };
        for (const a of add) if (!c.items.some(x => String(x.id) === a.id)) c.items.push(a);
        delete c.custom; delete c.base;
        if (typeof opt.form === "string") c.mode = opt.form;  // a form chosen in the window applies to the whole citation
        d.cites[p.cid] = c;
        parent.tag = citeTag(p.cid, c.items.map(i => i.id));
        await ctx.sync(); await saveData(d);
        return { added: true };
      }
      if (!parent.isNullObject && parent.tag === "PC_BIB") throw new Error("Put the cursor in your text, not in the reference list.");
      // right next to a citation (with nothing but spaces between): add to that citation instead of starting a new one
      if (!opt.note && !opt.mode && d.merge !== false) {
        const nb = await neighbourAt(ctx, sel, d);
        if (nb) {
          const c = d.cites[nb.p.cid] || { items: nb.p.ids.map(id => ({ id })), mode: "" };
          joinItems(c, { items: add }); delete c.last;
          d.cites[nb.p.cid] = c;
          nb.cc.tag = citeTag(nb.p.cid, c.items.map(i => i.id));
          await ctx.sync(); await saveData(d);
          try { nb.cc.getRange("After").select("Start"); await ctx.sync(); } catch (e) { /* cursor stays */ }
          return { added: true, merged: true };
        }
      }
      const cid = newId();
      d.cites[cid] = { items: add, mode: opt.mode || "" };
      const asNote = opt.note && footnotesOK();
      let before = "";
      if (!asNote && !isSuperStyle()) {
        try {
          const head = sel.paragraphs.getFirst().getRange("Start").expandTo(sel.getRange("Start"));
          head.load("text"); await ctx.sync();
          if (/[\p{L}\p{N}\)\]”"']$/u.test(head.text || "")) before = " ";
        } catch (e) { before = ""; }
      }
      if (before) d.cites[cid].sp = true;
      let rng;
      if (asNote) {
        const fn = sel.insertFootnote("…");
        const hits = fn.body.search("…"); hits.load("items"); await ctx.sync();
        rng = hits.items[0];
      } else {
        rng = sel.insertText("…", "After");
      }
      const cc = rng.insertContentControl();
      cc.tag = citeTag(cid, add.map(a => a.id)); cc.title = "Citation (PolyCite)"; cc.cannotDelete = false;
      await ctx.sync(); await saveData(d);
      if (!asNote) { try { cc.getRange("After").select("Start"); await ctx.sync(); } catch (e) { /* cursor stays */ } }
      return { cid };
    });
  }

  async function selectedCitation() {
    return Word.run(async ctx => {
      const sel = ctx.document.getSelection();
      const parent = sel.parentContentControlOrNullObject; parent.load("tag,text");
      await ctx.sync();
      if (parent.isNullObject) return null;
      if (parent.tag === "PC_BIB") return { bib: true };
      const p = parseTag(parent.tag); if (!p) return null;
      const d = getData();
      const c = d.cites[p.cid] || { items: p.ids.map(id => ({ id })), mode: "" };
      return { cid: p.cid, c: JSON.parse(JSON.stringify(c)), text: parent.text };
    });
  }
  /* every citation of the document, in order, for the "Citations in this document" list */
  async function citationList() {
    return Word.run(async ctx => {
      const d = getData();
      const { found } = await collect(ctx);
      return found.map((f, k) => {
        const c = d.cites[f.cid] || { items: f.ids.map(id => ({ id })) };
        return { cid: f.cid, n: k + 1, text: f.cc.text, note: f.note, items: c.items.length, custom: c.custom !== undefined, c: JSON.parse(JSON.stringify(c)) };
      });
    });
  }
  /* a quick fingerprint of the citations: changes when one is added, deleted, emptied, moved or pasted */
  async function signature() {
    return Word.run(async ctx => {
      const { found, bib, notesFailed } = await collect(ctx, "items/id,items/tag,items/text");
      if (notesFailed) throw new Error("footnotes could not be read");
      return found.map(f => f.cid + (emptied(f.cc.text) ? "-" : "") + (f.note ? "n" : "")).join(",") + "|" + (bib ? 1 : 0);
    });
  }
  async function getCitation(cid) {
    const d = getData(); const c = d.cites[cid];
    return c ? JSON.parse(JSON.stringify(c)) : null;
  }
  async function forEachCC(ctx, cid, fn) {
    const { found } = await collect(ctx, "items/id,items/tag");
    let n = 0; for (const f of found) if (f.cid === cid) { fn(f.cc); n++; }
    return n;
  }
  async function saveCitation(cid, c) {
    return Word.run(async ctx => {
      const d = getData();
      if (!c.items.length) {  // no references left: remove the citation
        await forEachCC(ctx, cid, cc => { cc.cannotDelete = false; cc.cannotEdit = false; cc.delete(false); });
        delete d.cites[cid];
      } else {
        const old = d.cites[cid] || {};
        if (c.custom == null || !norm(c.custom)) { delete c.custom; delete c.base; }
        else { c.custom = String(c.custom); if (c.base === undefined) c.base = "__next"; }
        c.lastGen = old.lastGen; c.sp = old.sp; delete c.last;
        d.cites[cid] = c;
        await forEachCC(ctx, cid, cc => { cc.tag = citeTag(cid, c.items.map(i => i.id)); });
      }
      await ctx.sync(); await saveData(d);
    });
  }
  async function deleteCitation(cid) {
    return Word.run(async ctx => {
      const n = await forEachCC(ctx, cid, cc => { cc.cannotDelete = false; cc.cannotEdit = false; cc.delete(false); });
      await ctx.sync(); return n;
    });
  }
  async function deleteSelectedCitation() {
    return Word.run(async ctx => {
      const parent = ctx.document.getSelection().parentContentControlOrNullObject; parent.load("tag"); await ctx.sync();
      if (parent.isNullObject || !parseTag(parent.tag)) return false;
      parent.cannotEdit = false; parent.delete(false); await ctx.sync(); return true;
    });
  }
  async function goTo(cid) {
    return Word.run(async ctx => {
      let first = null; await forEachCC(ctx, cid, cc => { if (!first) first = cc; });
      if (first) { first.select("Select"); await ctx.sync(); }
      return !!first;
    });
  }

  /* Note styles cite in footnotes; author-date and numeric styles in the text. Move citations when the style changes. */
  async function placeNotes() {
    if (!footnotesOK()) return 0;
    const toNotes = isNoteStyle();
    return Word.run(async ctx => {
      const d = getData();
      const body = ctx.document.body;
      const fns = body.footnotes; fns.load("items"); await ctx.sync();
      const lists = fns.items.map(fn => { const c = fn.body.contentControls; c.load("items/id,items/tag,items/text"); return c; });
      const ccs = body.contentControls; ccs.load("items/id,items/tag"); await ctx.sync();
      const noteIds = new Set(); lists.forEach(l => l.items.forEach(cc => noteIds.add(cc.id)));
      let n = 0;
      const fresh = pc => { if (pc && d.cites[pc.cid]) { delete d.cites[pc.cid].last; delete d.cites[pc.cid].custom; delete d.cites[pc.cid].base; } };
      if (toNotes) {
        const todo = ccs.items.filter(cc => !noteIds.has(cc.id) && parseTag(cc.tag));
        for (const cc of todo) {
          const fn = cc.getRange("Whole").insertFootnote("…");
          const hits = fn.body.search("…"); hits.load("items"); await ctx.sync();
          const nc = hits.items[0].insertContentControl(); nc.tag = cc.tag; nc.title = "Citation (PolyCite)";
          fresh(parseTag(cc.tag));
          cc.cannotEdit = false; cc.delete(false); n++;
        }
      } else {
        fns.items.forEach((fn, k) => {
          const cites = lists[k].items.filter(cc => parseTag(cc.tag));
          if (!cites.length) return;
          const only = cites.length === 1 && lists[k].items.length === 1;
          if (!only) return;  // the footnote has the user's own text too: leave it
          const r = fn.reference.insertText("…", "After");
          const nc = r.insertContentControl(); nc.tag = cites[0].tag; nc.title = "Citation (PolyCite)";
          const p = parseTag(cites[0].tag); if (p && d.cites[p.cid]) d.cites[p.cid].sp = true; fresh(p);
          fn.delete(); n++;
        });
      }
      await ctx.sync();
      if (n) await saveData(d);
      return n;
    });
  }

  async function bibliographyHere() {
    return Word.run(async ctx => {
      const ccs = ctx.document.body.contentControls; ccs.load("items/tag"); await ctx.sync();
      for (const cc of ccs.items) if (cc.tag === "PC_BIB") { cc.cannotDelete = false; cc.cannotEdit = false; cc.delete(false); }
      { const d = getData(); delete d.bibLines; d.bibEdited = false; await saveData(d); }
      const sel = ctx.document.getSelection();
      const p = sel.insertParagraph("", "After");
      const bib = p.insertContentControl(); bib.tag = "PC_BIB"; bib.title = "Reference list (PolyCite)";
      await ctx.sync();
    });
  }

  async function unlinkAll() {
    return Word.run(async ctx => {
      const body = ctx.document.body;
      const lists = [body.contentControls];
      if (footnotesOK()) { const fns = body.footnotes; fns.load("items"); await ctx.sync(); fns.items.forEach(fn => lists.push(fn.body.contentControls)); }
      lists.forEach(l => l.load("items/tag")); await ctx.sync();
      let n = 0;
      for (const l of lists) for (const cc of l.items) if (cc.tag === "PC_BIB" || parseTag(cc.tag)) { cc.cannotEdit = false; cc.cannotDelete = false; cc.delete(true); n++; }
      await ctx.sync();
      const d = getData(); d.cites = {}; d.items = {}; d.refEdit = {}; d.gone = {}; delete d.bibLines; await saveData(d);
      return n;
    });
  }

  async function goToBibliography() {
    return Word.run(async ctx => {
      const ccs = ctx.document.body.contentControls; ccs.load("items/tag"); await ctx.sync();
      const b = ccs.items.find(cc => cc.tag === "PC_BIB"); if (!b) return false;
      b.getRange("Start").select(); await ctx.sync(); return true;
    });
  }
  /* the document's paragraph styles (Word 2016 and later with WordApi 1.5), for "Word style of the list" */
  async function paragraphStyles() {
    try { if (!Office.context.requirements.isSetSupported("WordApi", "1.5")) return null; } catch (e) { return null; }
    return Word.run(async ctx => {
      const st = ctx.document.getStyles(); st.load("items/nameLocal,items/type,items/builtIn"); await ctx.sync();
      return st.items.filter(s => s.type === "Paragraph").map(s => ({ name: s.nameLocal, builtIn: !!s.builtIn }));
    }).catch(() => null);
  }
  async function resetCitation(cid) { return update({ force: true, reset: cid }); }
  async function rebuildBibliography() { return update({ force: true, resetBib: true }); }
  async function setLock(on) {
    return Word.run(async ctx => {
      const d = getData(); d.lock = !!on;
      const ccs = ctx.document.body.contentControls; ccs.load("items/tag"); await ctx.sync();
      for (const cc of ccs.items) if (cc.tag === "PC_BIB" || parseTag(cc.tag)) cc.cannotEdit = !!on;
      await ctx.sync(); await saveData(d);
    });
  }

  async function counts() {
    return Word.run(async ctx => {
      const ccs = ctx.document.body.contentControls; ccs.load("items/tag"); await ctx.sync();
      let c = 0, b = 0; for (const cc of ccs.items) { if (cc.tag === "PC_BIB") b++; else if (parseTag(cc.tag)) c++; }
      return { citations: c, bib: b };
    });
  }

  return { st, BUILD, api, loadLibrary, styleIndex, getData, saveData, update, insertCitation, selectedCitation, saveCitation, citationList, signature,
    getCitation, deleteCitation, goTo, goToBibliography, paragraphStyles, deleteSelectedCitation, bibliographyHere, resetCitation, rebuildBibliography, setLock, placeNotes, isNoteStyle,
    unlinkAll, counts, footnotesOK, runs, plain, transfer, engineFor, styleInfo, cslItem };
})();
