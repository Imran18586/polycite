/* PolyCite for Word: task pane interface. */
"use strict";
(function () {
  const $ = s => document.querySelector(s);
  const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const S = { sel: [], data: null, note: false, busy: false, selCite: null, edit: null, sig: null, cites: [] };
  let toastT;
  function toast(m, bad, ms) { const t = $("#toast"); t.textContent = m; t.className = "toast show" + (bad ? " bad" : ""); clearTimeout(toastT); toastT = setTimeout(() => t.className = "toast", ms || 3500); }
  /* one job at a time: a click while PolyCite is working waits for its turn instead of being lost */
  let chain = Promise.resolve();
  function busy(fn, quiet) {
    const job = async () => {
      S.busy = true; if (!quiet) $("#main").classList.add("busy");
      try { return await fn(); } catch (e) { if (!quiet) toast(msg(e), true, 6000); } finally { S.busy = false; $("#main").classList.remove("busy"); }
    };
    const p = chain.then(job, job); chain = p.catch(() => {}); return p;
  }
  const msg = e => (e && (e.message || e.toString())) || "Something went wrong.";

  /* ---------- library list ---------- */
  function authors(d) {
    const a = (d.author || d.editor || []).map(p => p.family || p.literal || "").filter(Boolean);
    if (!a.length) return "";
    return a.length > 2 ? a[0] + " et al." : a.join(" & ");
  }
  const year = d => { const p = d.issued && d.issued["date-parts"]; return p && p[0] && p[0][0] ? String(p[0][0]) : (d.issued && d.issued.raw) || "n.d."; };
  const refOf = id => PCW.st.lib.get(String(id)) || (S.data && S.data.items[String(id)]) || {};
  function hay(d) {
    return [d.title, authors(d), (d.author || []).map(p => (p.given || "") + " " + (p.family || "")).join(" "), year(d), d["container-title"], d.DOI, d.ISBN,
      ((d._meta && d._meta.tags) || []).join(" ")].join(" ").toLowerCase();
  }
  function renderList() {
    const q = $("#q").value.trim().toLowerCase(), words = q.split(/\s+/).filter(Boolean), fol = $("#folder").value;
    let arr = [...PCW.st.lib.values()];
    if (fol) arr = arr.filter(d => ((d._meta && d._meta.collections) || []).map(String).includes(fol));
    if (words.length) arr = arr.filter(d => { const h = hay(d); return words.every(w => h.includes(w)); });
    const s = $("#sort").value;
    arr.sort((a, b) => s === "year" ? (year(b) > year(a) ? 1 : year(b) < year(a) ? -1 : 0)
      : s === "added" ? String((b._meta || {}).added || "").localeCompare(String((a._meta || {}).added || ""))
      : (authors(a) || a.title || "").localeCompare(authors(b) || b.title || ""));
    const L = $("#list");
    if (!PCW.st.lib.size) { L.innerHTML = '<div class="empty">Your PolyCite library is empty. Add references in PolyCite, or below by DOI.</div>'; return; }
    if (!arr.length) { L.innerHTML = '<div class="empty">No references match.</div>'; return; }
    L.innerHTML = arr.slice(0, 150).map(d => {
      const on = S.sel.includes(String(d.id));
      return `<div class="it${on ? " on" : ""}" role="option" aria-selected="${on}" data-id="${d.id}"><input type="checkbox" tabindex="-1" ${on ? "checked" : ""}>
        <div><span class="t">${esc(authors(d) || "(no author)")} (${esc(year(d))})</span><span class="m">${esc((d.title || "").slice(0, 140))}${d["container-title"] ? " · " + esc(d["container-title"]) : ""}</span></div></div>`;
    }).join("") + (arr.length > 150 ? `<div class="empty">${arr.length - 150} more: refine the search.</div>` : "");
  }
  function toggle(id) { const i = S.sel.indexOf(id); if (i >= 0) S.sel.splice(i, 1); else S.sel.push(id); renderList(); renderChips(); }
  function renderChips() {
    $("#chips").innerHTML = S.sel.map(id => { const d = PCW.st.lib.get(id); return d ? `<span class="chip">${esc(authors(d) || d.title)} ${esc(year(d))}<button data-x="${id}" aria-label="Remove">×</button></span>` : ""; }).join("");
    $("#insertBtn").disabled = !S.sel.length;
    $("#insertBtn").textContent = S.selCite ? `Add to the selected citation` : (S.sel.length > 1 ? `Insert citation (${S.sel.length} references)` : "Insert citation");
    $("#page").disabled = S.sel.length > 1; if (S.sel.length > 1) $("#page").value = "";
    preview();
  }
  async function preview() {
    const P = $("#preview");
    if (!S.sel.length || !S.data) { P.style.display = "none"; return; }
    try {
      const items = {}; S.sel.forEach(id => { const d = PCW.st.lib.get(id); if (d) items[id] = PCW.cslItem(d); });
      const eng = await PCW.engineFor(S.data, items);
      const page = $("#page").value.trim();
      const c = { citationID: "p", citationItems: S.sel.map((id, k) => Object.assign({ id }, page && k === 0 ? { locator: page, label: "page" } : {})), properties: { noteIndex: S.note && $("#asNote").checked ? 1 : 0 } };
      if ($("#form").value) c.properties.mode = $("#form").value;
      const r = eng.rebuildProcessorState([c], "html", []);
      P.innerHTML = "Preview: " + (r[0] ? r[0][2] : ""); P.style.display = "block";
    } catch (e) { P.style.display = "none"; }
  }

  /* ---------- style ---------- */
  async function showStyle() {
    S.data = PCW.getData();
    const idx = await PCW.styleIndex();
    const info = idx.find(s => s.id === S.data.style) || { title: S.data.style };
    $("#styleName").textContent = info.title;
    try { await PCW.engineFor(S.data, {}); S.note = /class="note"/.test(PCW.st.style.xml.slice(0, 2000)); } catch (e) { S.note = false; }
    $("#noteWrap").style.display = S.note && PCW.footnotesOK() ? "flex" : "none";
    fillFmt(); loadStyles().catch(() => {});
  }
  async function openStyles() {
    $("#stylePanel").classList.add("show"); $("#sq").value = ""; $("#sq").focus(); await listStyles();
  }
  async function listStyles() {
    const idx = await PCW.styleIndex(); const q = $("#sq").value.trim().toLowerCase();
    const recent = (PCW.st.settings.recent_styles || []).filter(Boolean);
    let arr;
    if (!q) {
      const pop = ["apa", "harvard-cite-them-right", "modern-language-association", "chicago-author-date", "chicago-notes-bibliography", "ieee", "nlm-citation-sequence", "american-medical-association", "nature", "elsevier-harvard"];
      const ids = [...new Set([S.data.style, ...recent, ...pop])];
      arr = ids.map(id => idx.find(s => s.id === id)).filter(Boolean);
    } else {
      const words = q.split(/\s+/);
      arr = idx.filter(s => { const h = (s.title + " " + s.id + " " + (s.short || "")).toLowerCase(); return words.every(w => h.includes(w)); })
        .sort((a, b) => rank(a, q) - rank(b, q) || a.title.length - b.title.length).slice(0, 120);
    }
    $("#sList").innerHTML = (q ? "" : '<div class="status" style="margin:2px 0 6px">Current, recent and popular styles. Type to search all styles.</div>') +
      arr.map(s => `<div class="st${s.id === S.data.style ? " cur" : ""}" data-sid="${esc(s.id)}">${esc(s.title)}<small>${esc(s.fmt || "")}</small></div>`).join("") ||
      '<div class="empty">No style found.</div>';
  }
  function rank(s, q) {  // exact name first, then main (independent) styles, then journal variants
    const t = s.title.toLowerCase(), id = s.id.toLowerCase(), qq = q.replace(/\s+/g, "-");
    if (id === qq || t === q || (s.short || "").toLowerCase() === q) return 0;
    if (!s.parent && (t.startsWith(q) || id.startsWith(qq))) return 1;
    if (!s.parent) return 2;
    if (t.startsWith(q)) return 3;
    return 4;
  }
  async function chooseStyle(id) {
    $("#stylePanel").classList.remove("show");
    await busy(async () => {
      const d = PCW.getData(); d.style = id; await PCW.saveData(d);
      try { const rec = [id, ...(PCW.st.settings.recent_styles || []).filter(x => x !== id)].slice(0, 8); PCW.st.settings.recent_styles = rec; await PCW.api("/api/settings", { recent_styles: rec }); } catch (e) { /* not important */ }
      await showStyle();
      const moved = await PCW.placeNotes();
      const r = await PCW.update({ force: true }); report(r);
      await afterChange();
      if (moved) toast(PCW.isNoteStyle() ? `${moved} citation(s) moved into footnotes.` : `${moved} citation(s) moved from footnotes into the text.`, false, 5000);
      else toast("Style changed to " + (r.style ? r.style.title : id) + "." + (r.refreshed ? ` ${r.refreshed} hand-edited citation(s) or reference(s) were rewritten in the new style.` : ""), false, r.refreshed ? 6000 : 3500);
    });
  }

  /* ---------- font, size and other formatting ---------- */
  const FONTS = [...document.querySelectorAll("#fFont option")].map(o => o.value).filter(v => v && v !== "*");
  function fillFmt() {
    const F = S.data.fmt || {};
    const known = !F.font || FONTS.includes(F.font);
    $("#fFont").value = known ? (F.font || "") : "*"; $("#fFontOther").value = known ? "" : F.font; $("#fFontOtherRow").style.display = known ? "none" : "flex";
    const sz = String(F.size || 0); if (![...$("#fSize").options].some(o => o.value === sz)) $("#fSize").append(new Option(sz, sz)); $("#fSize").value = sz;
    $("#fSpacing").value = String(F.spacing || 0); $("#fAfter").value = String(F.after == null ? -1 : F.after);
    $("#fHang").value = F.hang || "style"; $("#fHead").value = S.data.bibHeading === false ? "none" : (F.heading || "Heading1");
    const ps = F.pstyle || ""; const psKnown = ps === "" || [...$("#fPStyle").options].some(o => o.value === ps);
    $("#fPStyle").value = psKnown ? ps : "*"; $("#fPStyleOther").value = psKnown ? "" : ps; $("#fPStyleOther").style.display = psKnown ? "none" : "block";
    $("#headFontBox").checked = F.headFont !== false;
    $("#bibTitle").value = S.data.bibTitle || "References"; $("#lockBox").checked = !!S.data.lock; $("#autoBox").checked = S.data.auto !== false;
    fmtNote();
  }
  /* the Word style list: every paragraph style of this document (Word 2016 and later) */
  async function loadStyles() {
    const sel = $("#fPStyle"), cur = (S.data && S.data.fmt && S.data.fmt.pstyle) || "";
    const list = await PCW.paragraphStyles();
    if (!list || !list.length) return;
    const names = [...new Set(list.map(s => s.name))].filter(n => n && !/^heading \d|^toc \d|^title$|^subtitle$/i.test(n)).sort((a, b) => a.localeCompare(b));
    const first = ["Bibliography"].filter(n => names.includes(n) || n === "Bibliography");
    sel.innerHTML = '<option value="">Normal</option>' + [...first, ...names.filter(n => n !== "Normal" && !first.includes(n))].map(n => `<option value="${esc(n)}">${esc(n)}</option>`).join("") + '<option value="*">Type a style name…</option>';
    sel.value = cur && [...sel.options].some(o => o.value === cur) ? cur : (cur ? "*" : "");
    $("#fPStyleOther").style.display = sel.value === "*" ? "block" : "none"; if (sel.value === "*") $("#fPStyleOther").value = cur;
    $("#fPStyleNote").textContent = `${names.length} styles of this document. The list uses the style's font and spacing unless you choose a font above.`;
  }
  function fmtNote() {
    const F = (S.data && S.data.fmt) || {};
    $("#fmtNote").textContent = (F.font || F.size) ? `Citations and the reference list use ${F.font || "the font of your text"}${F.size ? ", " + F.size + " pt" : ""}.` : "Citations and the reference list use the font of your text.";
  }
  async function applyFmt(silent) {
    await busy(async () => {
      const d = PCW.getData();
      const font = $("#fFont").value === "*" ? $("#fFontOther").value.trim() : $("#fFont").value;
      const pstyle = $("#fPStyle").value === "*" ? $("#fPStyleOther").value.trim() : $("#fPStyle").value;
      d.fmt = { font, size: +$("#fSize").value || 0, spacing: +$("#fSpacing").value || 0, after: +$("#fAfter").value, hang: $("#fHang").value, heading: $("#fHead").value,
        pstyle, headFont: $("#headFontBox").checked };
      d.bibHeading = $("#fHead").value !== "none"; d.bibTitle = $("#bibTitle").value.trim() || "References";
      const lockChanged = !!d.lock !== $("#lockBox").checked; d.lock = $("#lockBox").checked;
      await PCW.saveData(d); S.data = d; fmtNote();
      if (lockChanged) await PCW.setLock(d.lock);
      const r = await PCW.update({ fmt: true }); report(r); await renderCites();
      if (!silent || r.citations) toast(r.citations ? `Applied: ${font || "font of your text"}${d.fmt.size ? ", " + d.fmt.size + " pt" : ""}.` : "Saved. It is used for the citations you insert.");
    });
  }

  /* ---------- document ---------- */
  function report(r) {
    const el = $("#docStatus");
    if (!r) return;
    let t = r.citations ? `${r.citations} citation${r.citations > 1 ? "s" : ""} · ${r.references} reference${r.references === 1 ? "" : "s"} in the list.` : "No citations yet. Put the cursor in your text, choose references above and click Insert citation.";
    if (r.missing) t += ` ${r.missing} reference(s) are not in your library: their saved copy is used.`;
    if (r.edited) t += ` ${r.edited} citation(s) with your own wording.`;
    if (r.refEdits) t += ` ${r.refEdits} reference(s) with your own wording.`;
    $("#bibNote").style.display = r.bibEdited ? "block" : "none";
    el.textContent = t; el.className = "status" + (r.missing ? " warn" : r.citations ? " ok" : "");
  }
  async function renderCites() {
    let list = [];
    try { list = await PCW.citationList(); } catch (e) { list = []; }
    S.cites = list;
    $("#citeSum").textContent = list.length ? `Citations in this document (${list.length})` : "Citations in this document";
    $("#clist").innerHTML = list.length ? list.map(c => `<div class="cr" data-cid="${esc(c.cid)}"><span class="n">${c.n}</span>
      <div class="tx">${esc((c.text || "").trim() || "(empty)")}<small>${c.items} reference${c.items > 1 ? "s" : ""}${c.note ? " · footnote " + c.note : ""}${c.custom ? " · your wording" : ""}</small></div>
      <span class="ac"><button class="lnk" data-go="${esc(c.cid)}" title="Show in the document">Go to</button><button class="lnk" data-edit="${esc(c.cid)}">Edit</button><button class="lnk red" data-del="${esc(c.cid)}" title="Delete the citation; the reference list is updated">Delete</button></span></div>`).join("")
      : '<div class="empty">No citations yet.</div>';
  }
  async function afterChange() { await renderCites(); await checkSelection(); try { S.sig = await PCW.signature(); } catch (e) { /* ignore */ } }
  async function doInsert() {
    if (!S.sel.length) return;
    await busy(doInsertNow);
  }
  async function doInsertNow() {
    {
      const page = $("#page").value.trim();
      const items = S.sel.map((id, k) => Object.assign({ id }, page && k === 0 ? { locator: page } : {}));
      const r = await PCW.insertCitation(items, { mode: $("#form").value, note: S.note && $("#asNote").checked });
      const u = await PCW.update(); report(u);
      toast(r.added ? "Added to the citation." : "Citation inserted.");
      S.sel = []; $("#page").value = ""; $("#form").value = ""; renderList(); renderChips();
      await afterChange();
    }
  }
  async function doUpdate() {
    await busy(async () => {
      const r = await PCW.update({ reloadLibrary: true }); report(r); await afterChange();
      toast(r.changed || r.removed ? `Updated ${r.changed} citation(s) and the reference list.` : "Everything is up to date.");
    });
  }
  async function delCite(cid) {
    await busy(async () => {
      await PCW.deleteCitation(cid); const r = await PCW.update(); report(r); $("#citePanel").classList.remove("show"); await afterChange();
      toast(`Citation deleted. The reference list now has ${r.references} reference${r.references === 1 ? "" : "s"}.`);
    });
  }

  /* ---------- automatic update: follow deletions, undo, cut and paste in Word ---------- */
  async function watch() {
    if (S.busy || !S.data || S.data.auto === false || document.hidden) return;
    let sig; try { sig = await PCW.signature(); } catch (e) { return; }
    if (S.sig === null) { S.sig = sig; return; }
    if (sig === S.sig) return;
    S.sig = sig;
    await busy(async () => {
      const before = S.cites.length;
      const r = await PCW.update(); report(r); await renderCites(); S.sig = await PCW.signature();
      if (r.citations < before || r.removed) toast(`Reference list updated: ${r.references} reference${r.references === 1 ? "" : "s"}.`);
    }, true);
  }

  /* ---------- selected citation (cursor in a citation) ---------- */
  async function checkSelection() {
    let s = null; try { s = await PCW.selectedCitation(); } catch (e) { s = null; }
    S.selCite = s && s.cid ? s : null;
    const C = $("#selCard");
    if (!S.selCite) { C.style.display = "none"; renderChips(); return; }
    C.innerHTML = `<div class="row" style="justify-content:space-between;align-items:flex-start"><b style="flex:none">Selected citation</b><span class="status" style="margin:0;text-align:right">${esc(s.text || "")}</span></div>
      <div class="grid2" style="margin-top:6px"><button class="btn pri" id="selEdit">Edit citation</button><button class="btn danger" id="selDel">Delete citation</button></div>
      <p class="status">To add references to it, select them below and click <b>Add to the selected citation</b>.</p>`;
    C.style.display = "block"; renderChips();
  }

  /* ---------- citation editor ---------- */
  async function openEditor(cid) {
    const c = await PCW.getCitation(cid);
    if (!c) { toast("This citation is no longer in the document.", true); return; }
    const row = S.cites.find(x => x.cid === cid);
    S.edit = { cid, c, text: row ? (row.text || "").trim() : (S.selCite && S.selCite.cid === cid ? (S.selCite.text || "").trim() : "") };
    drawEditor(); $("#citePanel").classList.add("show");
  }
  function drawEditor() {
    const E = S.edit, c = E.c;
    const add = S.sel.filter(id => !c.items.some(it => String(it.id) === id));
    $("#cBody").innerHTML = `<div class="status" style="margin:0 0 4px">In the document</div><div class="preview" style="margin:0 0 8px">${esc(E.text || "…")}</div>
      <h2 style="margin-top:4px">References</h2>` +
      c.items.map((it, k) => { const d = refOf(it.id); return `<div class="ci"><div class="r"><b>${esc(authors(d) || d.title || "Reference " + it.id)} (${esc(year(d))})</b>
        <span style="white-space:nowrap">${k ? `<button class="lnk" data-up="${k}" title="Move up">▲</button>` : ""}<button class="lnk" data-ed="${k}">Details</button><button class="lnk red" data-rm="${k}">Remove</button></span></div>
        <div class="status" style="margin:2px 0 0">${esc((d.title || "").slice(0, 110))}</div>
        <div class="mini" style="grid-template-columns:repeat(3,minmax(0,1fr))"><input type="text" data-f="locator" data-k="${k}" value="${esc(it.locator || "")}" placeholder="Page(s)" aria-label="Pages">
          <input type="text" data-f="prefix" data-k="${k}" value="${esc(it.prefix || "")}" placeholder="Before: see" aria-label="Text before">
          <input type="text" data-f="suffix" data-k="${k}" value="${esc(it.suffix || "")}" placeholder="After: for a review" aria-label="Text after"></div></div>`; }).join("") +
      (add.length ? `<button class="btn" id="cAdd" style="margin-top:6px;width:100%">Add the ${add.length} selected reference${add.length > 1 ? "s" : ""} from the list</button>`
        : "") +
      `<label class="lbl" for="cSearch" style="margin-top:8px">Add a reference</label><input type="search" id="cSearch" placeholder="Type an author, title or year" autocomplete="off"><div class="list" id="cHits" style="display:none;max-height:180px"></div>` +
      `<label class="lbl" for="cForm" style="margin-top:8px">Form</label><select id="cForm"><option value="">Standard (Smith, 2020)</option><option value="composite">Narrative: Smith (2020)</option><option value="suppress-author">Year only (2020)</option></select>
      <label class="lbl" for="cText" style="margin-top:8px">Wording in the document (optional)</label>
      <textarea id="cText" rows="2" placeholder="Leave empty to let PolyCite write it">${esc(c.custom !== undefined ? String(c.custom).trim() : "")}</textarea>
      <p class="status" style="margin-top:3px">Type your own wording, for example <i>(Henseler and colleagues, 2015)</i>. It is kept until you change the references or the style.${c.custom !== undefined ? ' <button class="lnk" id="cAuto">Use PolyCite’s wording again</button>' : ""}</p>
      <div class="grid2" style="margin-top:8px"><button class="btn pri" id="cSave">Save changes</button><button class="btn danger" id="cDel">Delete citation</button></div>`;
    $("#cForm").value = c.mode || "";
    $("#cSearch").addEventListener("input", () => {
      const q = $("#cSearch").value.trim().toLowerCase(), H = $("#cHits");
      if (!q) { H.style.display = "none"; return; }
      const words = q.split(/\s+/);
      const arr = [...PCW.st.lib.values()].filter(d => !c.items.some(it => String(it.id) === String(d.id)) && words.every(w => hay(d).includes(w))).slice(0, 8);
      H.innerHTML = arr.length ? arr.map(d => `<div class="it" data-addid="${d.id}"><div><span class="t">${esc(authors(d) || "(no author)")} (${esc(year(d))})</span><span class="m">${esc((d.title || "").slice(0, 100))}</span></div></div>`).join("") : '<div class="empty">No references match.</div>';
      H.style.display = "block";
    });
  }
  function readEditor() {
    const c = S.edit.c;
    document.querySelectorAll("#cBody input[data-f]").forEach(i => { const it = c.items[+i.dataset.k]; if (it) { const v = i.value.trim(); if (v) it[i.dataset.f] = v; else delete it[i.dataset.f]; if (i.dataset.f === "locator") { if (v) it.label = "page"; else delete it.label; } } });
    c.mode = $("#cForm").value;
    const t = $("#cText").value.replace(/\s+/g, " ").trim();
    c.custom = t || null;
    return c;
  }
  async function saveEditor() {
    const E = S.edit, c = readEditor();
    const orig = await PCW.getCitation(E.cid) || {};
    const refsChanged = JSON.stringify(orig.items) !== JSON.stringify(c.items) || (orig.mode || "") !== (c.mode || "");
    const typed = c.custom, same = orig.custom !== undefined && typed !== null && norm(orig.custom) === norm(typed);
    if (typed === null) c.custom = null;                                   // PolyCite writes the citation
    else if (same && !refsChanged) { c.custom = orig.custom; c.base = orig.base; }  // unchanged
    else if (same && refsChanged) c.custom = null;                         // the old wording no longer fits the new references
    else { c.custom = typed; c.base = "__next"; }                          // new wording typed here
    await busy(async () => {
      await PCW.saveCitation(E.cid, c);
      const r = await PCW.update(); report(r); $("#citePanel").classList.remove("show"); await afterChange();
      toast(c.items.length ? "Citation updated." : "Citation deleted.");
    });
  }
  const norm = t => String(t || "").replace(/\s+/g, "");

  /* ---------- events ---------- */
  function wire() {
    let qT; $("#q").addEventListener("input", () => { clearTimeout(qT); qT = setTimeout(renderList, 120); });
    $("#q").addEventListener("keydown", e => { if (e.key === "Enter") { const f = document.querySelector("#list .it"); if (f && !S.sel.length) toggle(f.dataset.id); if (S.sel.length) doInsert(); } });
    $("#folder").onchange = renderList; $("#sort").onchange = renderList;
    $("#list").addEventListener("click", e => { const it = e.target.closest(".it"); if (it) toggle(it.dataset.id); });
    $("#list").addEventListener("dblclick", e => { const it = e.target.closest(".it"); if (it) { if (!S.sel.includes(it.dataset.id)) toggle(it.dataset.id); doInsert(); } });
    $("#chips").addEventListener("click", e => { const x = e.target.dataset.x; if (x) toggle(x); });
    $("#page").addEventListener("input", preview); $("#form").onchange = preview; $("#asNote").onchange = preview;
    $("#insertBtn").onclick = doInsert;
    $("#updBtn").onclick = doUpdate;
    $("#bibHere").onclick = () => busy(async () => { await PCW.bibliographyHere(); const r = await PCW.update({ force: true }); report(r); await afterChange(); toast("The reference list is now at the cursor."); });
    // font and size apply at once
    $("#fFont").onchange = () => { const other = $("#fFont").value === "*"; $("#fFontOtherRow").style.display = other ? "flex" : "none"; if (other) $("#fFontOther").focus(); else applyFmt(); };
    $("#fFontOtherOk").onclick = () => { if ($("#fFontOther").value.trim()) applyFmt(); };
    $("#fFontOther").addEventListener("keydown", e => { if (e.key === "Enter" && $("#fFontOther").value.trim()) applyFmt(); });
    $("#fSize").onchange = () => applyFmt();
    $("#fPStyle").onchange = () => { const o = $("#fPStyle").value === "*"; $("#fPStyleOther").style.display = o ? "block" : "none"; if (o) $("#fPStyleOther").focus(); else applyFmt(); };
    $("#fPStyleOther").addEventListener("keydown", e => { if (e.key === "Enter" && $("#fPStyleOther").value.trim()) applyFmt(); });
    ["#fSpacing", "#fAfter", "#fHang", "#fHead"].forEach(id => { $(id).onchange = () => applyFmt(); });
    $("#headFontBox").onchange = () => applyFmt();
    $("#fmtBox").addEventListener("toggle", () => { if ($("#fmtBox").open) loadStyles(); });
    $("#fmtApply").onclick = () => applyFmt();
    $("#autoBox").onchange = async () => { const d = PCW.getData(); d.auto = $("#autoBox").checked; await PCW.saveData(d); S.data = d; if (d.auto) { S.sig = null; watch(); } };
    $("#bibRebuild").onclick = () => busy(async () => { const r = await PCW.rebuildBibliography(); report(r); toast("Reference list rebuilt."); });
    $("#rClose").onclick = () => $("#refPanel").classList.remove("show");
    $("#cClose").onclick = () => $("#citePanel").classList.remove("show");
    $("#unlinkAsk").onclick = () => $("#unlinkConfirm").classList.add("show");
    $("#unlinkNo").onclick = () => $("#unlinkConfirm").classList.remove("show");
    $("#unlinkYes").onclick = () => busy(async () => { $("#unlinkConfirm").classList.remove("show"); const n = await PCW.unlinkAll(); report({ citations: 0, references: 0 }); await afterChange(); toast(`${n} field(s) converted to plain text.`); });
    $("#styleBtn").onclick = openStyles; $("#sClose").onclick = () => $("#stylePanel").classList.remove("show");
    let sT; $("#sq").addEventListener("input", () => { clearTimeout(sT); sT = setTimeout(listStyles, 120); });
    $("#sList").addEventListener("click", e => { const s = e.target.closest(".st"); if (s) chooseStyle(s.dataset.sid); });
    $("#selCard").addEventListener("click", e => {
      if (e.target.id === "selEdit") openEditor(S.selCite.cid);
      if (e.target.id === "selDel") delCite(S.selCite.cid);
    });
    $("#clist").addEventListener("click", e => {
      const t = e.target;
      if (t.dataset.edit) openEditor(t.dataset.edit);
      if (t.dataset.del) delCite(t.dataset.del);
      if (t.dataset.go) busy(async () => { await PCW.goTo(t.dataset.go); await checkSelection(); });
    });
    $("#cBody").addEventListener("click", e => {
      const t = e.target, c = S.edit && S.edit.c; if (!c) return;
      if (t.dataset.rm !== undefined) { readEditor(); if (c.custom === null) delete c.custom; c.items.splice(+t.dataset.rm, 1); drawEditor(); if (!c.items.length) toast("No references left: Save deletes the citation.", false, 4000); }
      if (t.dataset.up !== undefined) { readEditor(); if (c.custom === null) delete c.custom; const k = +t.dataset.up; [c.items[k - 1], c.items[k]] = [c.items[k], c.items[k - 1]]; drawEditor(); }
      if (t.dataset.ed !== undefined) editRef(String(c.items[+t.dataset.ed].id));
      if (t.id === "cAdd") { readEditor(); if (c.custom === null) delete c.custom; S.sel.forEach(id => { if (!c.items.some(it => String(it.id) === id)) c.items.push({ id }); }); S.sel = []; renderList(); renderChips(); drawEditor(); }
      const hit = t.closest && t.closest("[data-addid]");
      if (hit) { readEditor(); if (c.custom === null) delete c.custom; c.items.push({ id: String(hit.dataset.addid) }); drawEditor(); toast("Reference added. Click Save changes.", false, 2500); }
      if (t.id === "cAuto") { $("#cText").value = ""; }
      if (t.id === "cSave") saveEditor();
      if (t.id === "cDel") delCite(S.edit.cid);
    });
    // search Semantic Scholar and OpenAlex from the panel; Add puts the result in the library, Add & cite inserts it
    const olGo = () => busy(async () => {
      const q = $("#olq").value.trim(); if (q.length < 2) return;
      const L = $("#olList"), I = $("#olInfo"); L.style.display = "block"; L.innerHTML = '<div class="empty">Searching…</div>';
      let j; try { j = await PCW.api("/api/online/search", { q, where: (PCW.st.settings.online_where || "all"), limit: 15 }); }
      catch (e) { L.innerHTML = `<div class="empty">${esc(msg(e))}</div>`; return; }
      S.ol = j.results;
      I.style.display = j.messages && j.messages.length ? "block" : "none"; I.textContent = (j.messages || []).join(" ") + (/OpenAlex/.test((j.messages || []).join(" ")) ? " Add a free OpenAlex key in PolyCite: Search Online \u2192 API keys." : "");
      L.innerHTML = S.ol.length ? S.ol.map((r, k) => { const c = r.csl, au = (c.author || []).map(a => a.family || a.literal || "").filter(Boolean);
        const yr = c.issued && c.issued["date-parts"] ? c.issued["date-parts"][0][0] : "";
        return `<div class="olr"><span class="t">${esc(c.title)}</span><span class="m">${esc([au.length > 2 ? au[0] + " et al." : au.join(" & "), yr].filter(Boolean).join(" · "))}${c["container-title"] ? " · <i>" + esc(c["container-title"]) + "</i>" : ""}</span>
          <span class="a">${r.in_library ? `<span class="tag">In your library</span><button class="btn" data-olsel="${k}">Select</button>` : `<button class="btn pri" data-olcite="${k}">Add &amp; cite</button><button class="btn" data-oladd="${k}">Add</button>`}${r.cites != null ? `<span class="m">cited by ${Number(r.cites).toLocaleString()}</span>` : ""}</span></div>`; }).join("")
        : '<div class="empty">Nothing found. Try other words.</div>';
    });
    $("#olBtn").onclick = olGo;
    $("#olq").addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); olGo(); } });
    const olAdd = async (k, cite) => {
      const r = S.ol[k]; let id = r.in_library;
      if (!id) { const j = await PCW.api("/api/online/add", { items: [r.csl] }); id = j.ids[0] || j.existing[0]; r.in_library = id; }
      await PCW.loadLibrary(true); const sid = String(id);
      if (!S.sel.includes(sid)) S.sel.push(sid); renderList(); renderChips();
      if (cite) await doInsertNow(); else toast("Added to your library and selected. Click Insert citation.");
      olGo();
    };
    $("#olList").addEventListener("click", e => {
      const t = e.target;
      if (t.dataset.oladd) busy(() => olAdd(+t.dataset.oladd, false));
      if (t.dataset.olsel) busy(() => olAdd(+t.dataset.olsel, false));
      if (t.dataset.olcite) busy(() => olAdd(+t.dataset.olcite, true));
    });
    $("#reload").onclick = e => { e.preventDefault(); busy(async () => { await PCW.loadLibrary(true); fillFolders(); renderList(); toast("Library reloaded."); }); };
    try { Office.context.document.addHandlerAsync(Office.EventType.DocumentSelectionChanged, () => { clearTimeout(S.selT); S.selT = setTimeout(checkSelection, 250); }); } catch (e) { /* older Word */ }
  }
  /* ---------- edit a reference (changes it in the library, then everywhere it is cited) ---------- */
  function editRef(id) {
    const d = PCW.st.lib.get(id);
    if (!d) { toast("This reference is not in your PolyCite library on this computer, so it cannot be edited here.", true, 6000); return; }
    const names = a => (a || []).map(p => p.literal || [p.family, p.given].filter(Boolean).join(", ")).join("\n");
    const yr = (d.issued && d.issued["date-parts"] && d.issued["date-parts"][0] && d.issued["date-parts"][0][0]) || "";
    const F = [["title", "Title", d.title], ["author", "Authors (one per line: Family, Given)", names(d.author), 1], ["year", "Year", yr],
      ["container-title", "Journal, book or website", d["container-title"]], ["publisher", "Publisher", d.publisher], ["volume", "Volume", d.volume],
      ["issue", "Issue", d.issue], ["page", "Pages", d.page], ["DOI", "DOI", d.DOI], ["URL", "URL", d.URL]];
    $("#rBody").innerHTML = F.map(([k, l, v, multi]) => `<label class="lbl">${l}</label>` + (multi ? `<textarea data-k="${k}" rows="4">${esc(v || "")}</textarea>` : `<input type="text" data-k="${k}" value="${esc(v || "")}">`)).join("") +
      `<button class="btn pri wide" id="rSave" style="margin-top:10px">Save in PolyCite and update the document</button><p class="status">The change is saved in your PolyCite library, so every document that cites this reference shows it after the next update.</p>`;
    $("#refPanel").classList.add("show");
    $("#rSave").onclick = () => busy(async () => {
      const it = PCW.cslItem(d); delete it.id;
      $("#rBody").querySelectorAll("[data-k]").forEach(i => {
        const k = i.dataset.k, v = i.value.trim();
        if (k === "author") { it.author = v ? v.split(/\n+/).map(x => x.trim()).filter(Boolean).map(x => x.includes(",") ? { family: x.split(",")[0].trim(), given: x.split(",").slice(1).join(",").trim() } : { literal: x }) : undefined; if (!it.author) delete it.author; }
        else if (k === "year") { if (v) it.issued = { "date-parts": [[+v || v]] }; else delete it.issued; }
        else if (v) it[k] = v; else delete it[k];
      });
      const r = await fetch("/api/items/" + id, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ item: it }) });
      if (!r.ok) throw new Error("PolyCite could not save the reference.");
      await PCW.loadLibrary(true); $("#refPanel").classList.remove("show");
      const u = await PCW.update({ force: true }); report(u); toast("Reference updated."); await afterChange(); renderList();
      if (S.edit && $("#citePanel").classList.contains("show")) drawEditor();
    });
  }
  function fillFolders() {
    const f = $("#folder"), cur = f.value;
    const byParent = {}; PCW.st.cols.forEach(c => { (byParent[c.parent || 0] = byParent[c.parent || 0] || []).push(c); });
    const opts = ['<option value="">All references</option>'];
    (function add(p, depth) { (byParent[p] || []).sort((a, b) => a.name.localeCompare(b.name)).forEach(c => { opts.push(`<option value="${c.id}">${" ".repeat(depth)}${esc(c.name)}</option>`); add(c.id, depth + 1); }); })(0, 0);
    f.innerHTML = opts.join(""); f.value = cur;
  }

  /* ---------- start ---------- */
  async function start() {
    wire();
    $("#build").textContent = "PolyCite " + PCW.BUILD.split(" ")[0];
    $("#build").title = "Word panel " + PCW.BUILD;
    try { await PCW.loadLibrary(true); }
    catch (e) { const o = $("#offline"); o.style.display = "block"; o.innerHTML = "<b>PolyCite is not responding.</b> Open the PolyCite program on this computer, then click <a href='#' onclick='location.reload()'>Try again</a>."; return; }
    fillFolders(); renderList(); renderChips();
    await showStyle();
    try { const c = await PCW.counts(); report({ citations: c.citations, references: 0 }); if (c.citations) { const r = await PCW.update(); report(r); } } catch (e) { $("#docStatus").textContent = msg(e); }
    await afterChange();
    setInterval(watch, 1500);
    $("#q").focus();
  }
  if (window.Office && Office.onReady) {
    Office.onReady(info => {
      if (info.host && info.host !== Office.HostType.Word && info.host !== "Word") { document.body.innerHTML = "<p style='padding:16px'>PolyCite works in Microsoft Word.</p>"; return; }
      if (!info.host) { const o = $("#offline"); o.style.display = "block"; o.textContent = "This page is the PolyCite panel for Microsoft Word. Open it from Word: Home tab → Insert Citation."; return; }
      start();
    });
  } else {
    const o = $("#offline"); o.style.display = "block"; o.textContent = "Microsoft Office could not be reached. Word needs an internet connection the first time it opens the PolyCite panel.";
  }
})();
