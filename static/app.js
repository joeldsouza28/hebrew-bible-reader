"use strict";

const $ = (id) => document.getElementById(id);
const DEFAULTS = {
  book: "Gen", ch: 1, formal: "bsb", thought: "fbv", showHebrew: true, showTranslit: true,
  interlinear: false, vowels: true, accents: true, size: 28, divine: "YHWH", allowOnline: false,
};
const settings = Object.assign({}, DEFAULTS, JSON.parse(localStorage.getItem("hbr-settings") || "{}"));
const save = () => localStorage.setItem("hbr-settings", JSON.stringify(settings));

let config = null;
let current = null;      // last chapter response
let loadSeq = 0;

const ACCENTS = /[֑-ֽ֯׀ׅׄ]/g;
const POINTS = /[ְ-ׇּֿׁׂ]/g;

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function showHe(text) {
  if (!settings.accents) text = text.replace(ACCENTS, "");
  if (!settings.vowels) text = text.replace(POINTS, "").replace(ACCENTS, "");
  return esc(text);
}

function showTr(tr) {
  return esc(tr).replace(/\{YHWH\}/g, `<span class="divine">${esc(settings.divine)}</span>`);
}

function wordTitle(w) {
  const bits = [];
  if (w.ketiv) bits.push(`Written (ketiv): ${w.ketiv} · read (qere): ${w.he}`);
  if (w.k_only) bits.push("Written but not read aloud (ketiv)");
  if (w.lemma) bits.push(`Strong's ${w.lemma}: click for the lexicon`);
  return bits.join("\n");
}

function wordTag(w, cls, inner) {
  const title = wordTitle(w);
  const t = title ? ` title="${esc(title)}"` : "";
  if (w.lemma) {
    const data = ` data-lemma="${esc(w.lemma)}" data-word="${esc(w.he)}" data-tr="${esc(w.tr)}"`;
    return `<span class="${cls} has-lex" role="button" tabindex="0"${data}${t}>${inner}</span>`;
  }
  return `<span class="${cls}"${t}>${inner}</span>`;
}

// ---- Strong's dictionary popup (served from the bundled data)
const lexCache = {};

async function openLexicon(id, word = null, tr = null) {
  const box = $("lex");
  box.hidden = false;
  $("lexBody").innerHTML = `<div class="loading">Loading…</div>`;
  try {
    if (!lexCache[id]) {
      const num = parseInt(id.replace(/\D/g, ""), 10);
      const r = await fetch(`/api/lexicon/${Math.floor(num / 100)}.json`);
      const entry = r.ok ? (await r.json())[id] : null;
      if (!entry) throw new Error("This word is not in Strong's dictionary.");
      lexCache[id] = { id, ...entry };
    }
    const e = lexCache[id];
    const link = (s) => esc(s).replace(/\bH(\d+)\b/g, '<a href="#" data-goto="H$1">H$1</a>');
    $("lexBody").innerHTML =
      (word ? `<div class="lex-word"><span lang="he">${showHe(word)}</span> <i>${showTr(tr || "")}</i></div>` : "") +
      `<div class="lex-head"><span class="lex-lemma" lang="he">${esc(e.lemma || "")}</span>` +
      `<span class="lex-id">Strong's ${esc(e.id)}</span></div>` +
      `<div class="lex-pron">${esc(e.xlit || "")}${e.pron ? ` · <i>${esc(e.pron)}</i>` : ""}</div>` +
      (e.def ? `<p><b>Meaning</b> ${link(e.def)}</p>` : "") +
      (e.kjv ? `<p><b>KJV renders it</b> ${link(e.kjv)}</p>` : "") +
      (e.deriv ? `<p><b>Origin</b> ${link(e.deriv)}</p>` : "");
  } catch (err) {
    $("lexBody").innerHTML = `<p>${esc(err.message)}</p>`;
  }
}

function closeLexicon() { $("lex").hidden = true; }

function hebrewLine(part) {
  const words = part.words.map((w) => {
    const ketiv = w.ketiv ? `<span class="ketiv" lang="he">${showHe(w.ketiv)}</span>` : "";
    return wordTag(w, "w" + (w.k_only ? " qere-only" : ""), showHe(w.he)) + ketiv;
  });
  let html = words.join(" ") + (part.words.length ? "׃" : "");
  if (part.para) html += `<span class="para">${part.para}</span>`;
  return html;
}

function interlinear(part) {
  return part.words.map((w) => {
    const ketiv = w.ketiv ? `<span class="ketiv" lang="he">${showHe(w.ketiv)}</span>` : "";
    return wordTag(w, "w" + (w.k_only ? " qere-only" : ""),
      `<span class="he" lang="he">${showHe(w.he)}${ketiv}</span>` +
      `<span class="tr">${showTr(w.tr) || "&nbsp;"}</span>`);
  }).join("");
}

function refNote(part, row) {
  if (!part.moved && !part.partial) return "";
  const bits = [];
  if (part.moved) bits.push(`Hebrew ${part.ref}`);
  if (part.partial) bits.push("part");
  return `<div class="part-ref">${bits.join(", ")}</div>`;
}

function render() {
  const d = current;
  if (!d) return;
  document.documentElement.style.setProperty("--he-size", settings.size + "px");
  $("title").innerHTML = `${esc(d.name)} ${d.ch} <span class="he" lang="he">${esc(d.hebrew_name)}</span>`;
  document.title = `${d.name} ${d.ch} · Hebrew Bible Reader`;

  const notices = [];
  if (d.hebrew_error) notices.push(d.hebrew_error);
  for (const t of [d.formal, d.thought]) if (t && t.error) notices.push(`${t.label}: ${t.error}`);
  $("notices").innerHTML = notices.map((n) => `<div class="notice">${esc(n)}</div>`).join("");

  const rows = d.rows.map((row) => {
    const parts = row.hebrew;
    let body = "";
    if (settings.showHebrew && parts.length) {
      if (settings.interlinear) {
        body += parts.map((p) => `${refNote(p, row)}<div class="inter" lang="he">${interlinear(p)}</div>`).join("");
      } else {
        body += parts.map((p) => `${refNote(p, row)}<div class="hebrew" lang="he">${hebrewLine(p)}</div>`).join("");
      }
    }
    if (settings.showHebrew && !parts.length && row.n > 0) {
      body += `<div class="part-ref">This verse is not in the Hebrew (Leningrad) text.</div>`;
    }
    if (settings.showTranslit && parts.length && !(settings.showHebrew && settings.interlinear)) {
      const tr = parts.map((p) => p.words.map((w) => w.tr).filter(Boolean).join(" ")).join(" · ");
      body += `<div class="translit">${showTr(tr)}</div>`;
    }
    const en = [];
    for (const slot of ["formal", "thought"]) {
      const meta = d[slot];
      if (!meta || meta.error) continue;
      const text = row[slot];
      if (text) en.push(`<p class="en ${slot}"><span class="tag">${esc(meta.label)}</span>${esc(text)}</p>`);
      else if (row.n > 0) en.push(`<p class="en ${slot} missing"><span class="tag">${esc(meta.label)}</span>(no separate verse here)</p>`);
    }
    if (en.length) body += `<div class="english">${en.join("")}</div>`;
    const label = row.n === 0 ? "Title" : row.n;
    return `<article class="verse${row.n === 0 ? " title-row" : ""}" id="v${row.n}">` +
      `<div class="num">${label}</div><div class="body">${body}</div></article>`;
  });
  $("verses").innerHTML = rows.join("");

  const credits = [];
  for (const t of [d.formal, d.thought]) if (t && t.copyright) credits.push(`<p>${esc(t.copyright)}</p>`);
  const live = [d.formal, d.thought].filter((t) => t && t.online && !t.error).map((t) => t.label);
  if (live.length) credits.push(`<p>${esc(live.join(" and "))} text was fetched online from the publisher's service for this chapter.</p>`);
  credits.push(`<p>Hebrew: Westminster Leningrad Codex (public domain), with Strong's numbers and verse alignment from the
    Open Scriptures Hebrew Bible (CC BY 4.0). Dictionary: Strong's Hebrew Dictionary (1894), Open Scriptures edition (CC BY-SA).
    Transliteration is generated automatically and is approximate. Click a Hebrew word for its dictionary entry.</p>`);
  credits.push(`<p class="disclaimer-note"><b>Why BSB and FBV instead of the ESV, NKJV or NLT?</b> Those translations are
    copyrighted by their publishers (Crossway, Thomas Nelson and Tyndale), who allow apps to use them only through their own
    online services, so their text can't be stored in this app. The Berean Standard Bible (word-for-word, in the style of the
    ESV and NKJV) and the Free Bible Version (thought-for-thought, like the NLT) are free to include, so the app works offline.
    The NLT and NKJV can be turned on under Display → "Allow online translations".</p>`);
  $("footer").innerHTML = credits.join("");
  updatePager();
  document.dispatchEvent(new CustomEvent("hbr:rendered"));
}

function bookIndex() { return config.books.findIndex((b) => b.osis === settings.book); }

function updatePager() {
  const i = bookIndex();
  const first = i === 0 && settings.ch === 1;
  const last = i === config.books.length - 1 && settings.ch === config.books[i].chapters;
  for (const id of ["prev", "prev2"]) $(id).disabled = first;
  for (const id of ["next", "next2"]) $(id).disabled = last;
}

function step(delta) {
  let i = bookIndex();
  let ch = settings.ch + delta;
  if (ch < 1) { if (i === 0) return; i -= 1; ch = config.books[i].chapters; }
  else if (ch > config.books[i].chapters) { if (i === config.books.length - 1) return; i += 1; ch = 1; }
  go(config.books[i].osis, ch);
}

function fillChapters() {
  const b = config.books[bookIndex()];
  $("chapter").innerHTML = Array.from({ length: b.chapters }, (_, k) =>
    `<option value="${k + 1}">${k + 1}</option>`).join("");
  $("chapter").value = settings.ch;
}

function go(book, ch, { push = true, verse = null } = {}) {
  document.dispatchEvent(new CustomEvent("hbr:navigate"));
  settings.book = book; settings.ch = ch; save();
  $("book").value = book; fillChapters();
  if (push) history.replaceState(null, "", `#${book}.${ch}`);
  load(verse);
}

// Fetch one translation's verses for a chapter: a bundled static file, or the opt-in online function.
async function translation(key, book, ch) {
  const t = config.translations.find((x) => x.key === key);
  if (!t) return null;
  const meta = { key, label: t.label, kind: t.kind, copyright: t.copyright, online: t.online };
  try {
    if (t.online) {
      const q = new URLSearchParams({ t: key, book, ch });
      const r = await fetch(`/api/online?${q}`);
      const j = await r.json();
      if (j.error) return { ...meta, error: j.error, verses: {} };
      return { ...meta, verses: j.verses };
    }
    const r = await fetch(`/api/en/${key}/${book}/${ch}.json`);
    if (!r.ok) throw new Error(r.statusText);
    return { ...meta, verses: await r.json() };
  } catch (e) {
    return { ...meta, error: `could not load (${e.message})`, verses: {} };
  }
}

// Combine the Hebrew rows with the chosen translations. Rows follow English verse numbers;
// an English verse with no Hebrew (e.g. Neh 7:68) still gets a row.
function merge(chapter, formal, thought) {
  const byN = new Map(chapter.rows.map((r) => [r.n, { ...r }]));
  for (const t of [formal, thought]) {
    if (!t) continue;
    for (const v of Object.keys(t.verses)) {
      const n = +v;
      if (!byN.has(n)) byN.set(n, { n, hebrew: [] });
    }
  }
  const rows = [...byN.values()].sort((a, b) => a.n - b.n);
  for (const row of rows) {
    if (formal) row.formal = formal.verses[row.n];
    if (thought) row.thought = thought.verses[row.n];
  }
  const strip = (t) => t && Object.fromEntries(Object.entries(t).filter(([k]) => k !== "verses"));
  return { ...chapter, rows, formal: strip(formal), thought: strip(thought) };
}

async function load(verse = null) {
  const seq = ++loadSeq;
  $("verses").innerHTML = `<div class="loading">Loading…</div>`;
  const { book, ch } = settings;
  const pick = (key) => (key && key !== "none" ? translation(key, book, ch) : Promise.resolve(null));
  try {
    const [r, formal, thought] = await Promise.all([fetch(`/api/chapter/${book}/${ch}.json`), pick(settings.formal), pick(settings.thought)]);
    if (!r.ok) throw new Error(r.statusText);
    const d = merge(await r.json(), formal, thought);
    if (seq !== loadSeq) return;
    current = d;
    render();
    if (verse !== null) document.getElementById(`v${verse}`)?.scrollIntoView({ block: "start" });
    else window.scrollTo({ top: 0 });
  } catch (e) {
    if (seq === loadSeq) $("verses").innerHTML = `<div class="notice">Could not load this chapter: ${esc(e.message)}</div>`;
  }
}

function usable(t) { return !t.online || (settings.allowOnline && t.available); }

function translationOptions(kind) {
  const list = config.translations.filter((t) => t.kind === kind && (!t.online || settings.allowOnline));
  const opts = list.map((t) => {
    const note = t.online ? (t.available ? " (online)" : ` (online, needs ${t.needs})`) : "";
    return `<option value="${t.key}"${usable(t) ? "" : " disabled"}>${esc(t.label)} · ${esc(t.name)}${esc(note)}</option>`;
  });
  opts.push(`<option value="none">Off</option>`);
  return opts.join("");
}

function pickAvailable(key, kind, fallback) {
  const t = config.translations.find((x) => x.key === key);
  return key === "none" || (t && t.kind === kind && usable(t)) ? key : fallback;
}

function fillTranslations() {
  $("formal").innerHTML = translationOptions("formal");
  $("thought").innerHTML = translationOptions("thought");
  settings.formal = pickAvailable(settings.formal, "formal", DEFAULTS.formal);
  settings.thought = pickAvailable(settings.thought, "thought", DEFAULTS.thought);
  $("formal").value = settings.formal;
  $("thought").value = settings.thought;
  const providers = config.translations.filter((t) => t.online).map((t) => `${t.label}: ${t.provider}`).join("; ");
  $("onlineHint").textContent = settings.allowOnline
    ? `These are fetched live for each chapter (${providers}).`
    : "Off: no translation is fetched from other websites.";
}

function bindSettings() {
  fillTranslations();
  $("allowOnline").checked = settings.allowOnline;
  $("allowOnline").addEventListener("change", () => {
    const before = settings.formal + settings.thought;
    settings.allowOnline = $("allowOnline").checked;
    fillTranslations(); save();
    if (settings.formal + settings.thought !== before) load();
  });

  for (const id of ["showHebrew", "showTranslit", "interlinear", "vowels", "accents"]) {
    $(id).checked = settings[id];
    $(id).addEventListener("change", () => { settings[id] = $(id).checked; save(); render(); });
  }
  for (const id of ["formal", "thought"]) {
    $(id).addEventListener("change", () => { settings[id] = $(id).value; save(); load(); });
  }
  $("divine").value = settings.divine;
  $("divine").addEventListener("change", () => { settings.divine = $("divine").value; save(); render(); });
  $("size").value = settings.size;
  $("size").addEventListener("input", () => { settings.size = +$("size").value; save(); render(); });

  $("settingsBtn").addEventListener("click", () => {
    const open = $("settings").hidden;
    $("settings").hidden = !open;
    $("settingsBtn").setAttribute("aria-expanded", String(open));
  });
}

function fromHash() {
  const m = location.hash.match(/^#([1-2]?[A-Za-z]+)\.(\d+)(?:\.(\d+))?$/);
  if (!m) return null;
  const b = config.books.find((x) => x.osis.toLowerCase() === m[1].toLowerCase());
  if (!b) return null;
  return { book: b.osis, ch: Math.min(Math.max(1, +m[2]), b.chapters), verse: m[3] ? +m[3] : null };
}

async function init() {
  config = await (await fetch("/api/config.json")).json();
  $("book").innerHTML = config.books.map((b) => `<option value="${b.osis}">${esc(b.name)}</option>`).join("");
  bindSettings();

  $("book").addEventListener("change", () => go($("book").value, 1));
  $("chapter").addEventListener("change", () => go(settings.book, +$("chapter").value));
  for (const id of ["prev", "prev2"]) $(id).addEventListener("click", () => step(-1));
  for (const id of ["next", "next2"]) $(id).addEventListener("click", () => step(1));
  $("verses").addEventListener("click", (e) => {
    const w = e.target.closest(".has-lex");
    if (w) openLexicon(w.dataset.lemma, w.dataset.word, w.dataset.tr);
  });
  $("lex").addEventListener("click", (e) => {
    const a = e.target.closest("[data-goto]");
    if (a) { e.preventDefault(); openLexicon(a.dataset.goto); }
  });
  $("lexClose").addEventListener("click", closeLexicon);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") return closeLexicon();
    if (e.key === "Enter" && e.target.classList?.contains("has-lex")) return e.target.click();
    if (e.target.closest("input, select, textarea") || e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.key === "ArrowLeft") step(-1);
    if (e.key === "ArrowRight") step(1);
  });
  window.addEventListener("hashchange", () => {
    const h = fromHash();
    if (h) go(h.book, h.ch, { push: false, verse: h.verse });
  });

  const h = fromHash();
  if (h) go(h.book, h.ch, { verse: h.verse });
  else go(config.books.some((b) => b.osis === settings.book) ? settings.book : "Gen", settings.ch || 1);
}

init();
