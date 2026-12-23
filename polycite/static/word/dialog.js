/* PolyCite windows (Insert Citation, Edit & Manage Citations, Style & Format) opened from Word's PolyCite tab.
   A window cannot reach the document; it sends its choices to the PolyCite tab (Office messageParent), which changes the
   document and hands back the new state through the PolyCite program (/api/word/session). */
"use strict";
const D = (function () {
  const T = new URLSearchParams(location.search).get("t");
  let seq = 0;
  const $ = s => document.querySelector(s);
  const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  async function api(url, body, method) {
    const r = await fetch(url, body === undefined && !method ? {} : { method: method || "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
    const ct = r.headers.get("content-type") || "";
    const j = ct.includes("json") ? await r.json() : await r.text();
    if (!r.ok) throw new Error((j && j.error) || ("HTTP " + r.status));
    return j;
  }
  async function state() { return (await api("/api/word/session/" + T)).data || {}; }
  /* send a choice to Word and wait for the document's new state */
  function send(action) {
    const id = ++seq;
    try { Office.context.ui.messageParent(JSON.stringify(Object.assign({ seq: id }, action))); }
    catch (e) { return Promise.reject(new Error("Word could not be reached. Close this window and click the button again.")); }
    if (action.action === "close") return Promise.resolve(null);
    return new Promise((res, rej) => {
      const t0 = Date.now();
      const tick = async () => {
        try {
          const s = await state();
          if (s.ack === id) { if (s.error) rej(new Error(s.error)); else res(s); return; }
          if (Date.now() - t0 > 90000) { rej(new Error("Word did not answer. Close this window and try again.")); return; }
        } catch (e) { rej(e); return; }
        setTimeout(tick, 200);
      };
      setTimeout(tick, 150);
    });
  }
  let toastT;
  function toast(m, bad, ms) { const t = $("#toast"); t.textContent = m; t.className = "toast show" + (bad ? " bad" : ""); clearTimeout(toastT); toastT = setTimeout(() => t.className = "toast", ms || 3200); }
  let chain = Promise.resolve();
  function busy(fn) {
    const job = async () => { document.body.classList.add("busy"); try { return await fn(); } catch (e) { toast((e && e.message) || String(e), true, 6000); } finally { document.body.classList.remove("busy"); } };
    const p = chain.then(job, job); chain = p.catch(() => {}); return p;
  }
  function authors(d, n) {
    const a = ((d && (d.author || d.editor)) || []).map(p => p.family || p.literal || "").filter(Boolean);
    if (!a.length) return "";
    n = n || 2; return a.length > n ? a[0] + " et al." : a.join(n === 2 ? " & " : ", ");
  }
  const fullNames = d => ((d && (d.author || d.editor)) || []).map(p => p.literal || [p.family, p.given].filter(Boolean).join(", "));
  const year = d => { const p = d && d.issued && d.issued["date-parts"]; return p && p[0] && p[0][0] ? String(p[0][0]) : (d && d.issued && d.issued.raw) || "n.d."; };
  const hay = d => [d.title, authors(d), (d.author || []).map(p => (p.given || "") + " " + (p.family || "")).join(" "), year(d), d["container-title"], d.DOI, d.ISBN,
    ((d._meta && d._meta.tags) || []).join(" "), d.publisher].join(" ").toLowerCase();
  const TYPES = { "article-journal": "Journal Article", book: "Book", chapter: "Book Section", "paper-conference": "Conference Paper", thesis: "Thesis",
    report: "Report", webpage: "Web Page", article: "Preprint", dataset: "Dataset", "entry-encyclopedia": "Encyclopedia Entry", document: "Document" };
  function details(d) {
    if (!d) return '<div class="empty">Select a reference to see its details.</div>';
    const rows = [["Reference Type", TYPES[d.type] || d.type || ""], ["Author", fullNames(d).map(esc).join("<br>")], ["Year", esc(year(d))], ["Title", esc(d.title)],
      [d.type === "chapter" ? "Book Title" : d.type === "paper-conference" ? "Conference" : "Journal", esc(d["container-title"])], ["Volume", esc(d.volume)], ["Issue", esc(d.issue)],
      ["Pages", esc(d.page)], ["Publisher", esc(d.publisher)], ["Edition", esc(d.edition)], ["ISBN", esc(d.ISBN)], ["ISSN", esc(d.ISSN)], ["DOI", esc(d.DOI)], ["URL", esc(d.URL)]]
      .filter(r => r[1]);
    return '<table>' + rows.map(r => `<tr><th>${r[0]}</th><td>${r[1]}</td></tr>`).join("") + "</table>" +
      (d.abstract ? `<p class="muted small" style="margin:8px 0 0;white-space:normal">${esc(String(d.abstract).slice(0, 900))}</p>` : "");
  }
  function ready(fn) {
    const go = () => fn().catch(e => { document.body.innerHTML = `<div class="empty"><b>PolyCite</b><br>${esc(e.message || e)}</div>`; });
    if (window.Office && Office.onReady) Office.onReady(() => go()); else go();
  }
  return { T, $, esc, api, state, send, toast, busy, authors, fullNames, year, hay, details, ready, TYPES };
})();
