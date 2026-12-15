// Opt-in online translations (NLT, NKJV) on Netlify. Mirrors app/online.py, which serves the same
// URL when running locally. Keys come from the site's environment variables and never reach the browser:
//   NLT_API_KEY    optional; Tyndale's shared "TEST" key is used otherwise (rate limited)
//   API_BIBLE_KEY  required for the NKJV (free at api.bible; add the NKJV to your app there)
//   NKJV_BIBLE_ID  optional; looked up automatically

export const config = { path: "/api/online" };

const USFM = {
  Gen: "GEN", Exod: "EXO", Lev: "LEV", Num: "NUM", Deut: "DEU", Josh: "JOS", Judg: "JDG", Ruth: "RUT",
  "1Sam": "1SA", "2Sam": "2SA", "1Kgs": "1KI", "2Kgs": "2KI", "1Chr": "1CH", "2Chr": "2CH", Ezra: "EZR",
  Neh: "NEH", Esth: "EST", Job: "JOB", Ps: "PSA", Prov: "PRO", Eccl: "ECC", Song: "SNG", Isa: "ISA",
  Jer: "JER", Lam: "LAM", Ezek: "EZK", Dan: "DAN", Hos: "HOS", Joel: "JOL", Amos: "AMO", Obad: "OBA",
  Jonah: "JON", Mic: "MIC", Nah: "NAM", Hab: "HAB", Zeph: "ZEP", Hag: "HAG", Zech: "ZEC", Mal: "MAL",
};

const env = (k) => (globalThis.Netlify?.env?.get(k) ?? process.env[k]) || "";
const json = (obj, status = 200, cache = false) => new Response(JSON.stringify(obj), {
  status,
  headers: {
    "content-type": "application/json; charset=utf-8",
    // licensed text: let browsers keep it briefly, never shared caches
    "cache-control": cache ? "private, max-age=3600" : "no-store",
  },
});

class OnlineError extends Error {}

async function get(url, opts = {}) {
  let r;
  try {
    r = await fetch(url, { ...opts, headers: { "user-agent": "hebrew-reader/1.0", ...(opts.headers || {}) } });
  } catch (e) {
    throw new OnlineError(`could not reach ${new URL(url).host}`);
  }
  if (r.status === 401 || r.status === 403) throw new OnlineError("the API key was rejected");
  if (r.status === 429) throw new OnlineError("rate limited by the provider, try again in a minute");
  if (r.status >= 400) throw new OnlineError(`the provider returned an error (${r.status})`);
  return r;
}

const squash = (s) => s.replace(/\s+/g, " ").trim();

// ---------------------------------------------------------------- NKJV (API.Bible)
let nkjvId = null;

async function nkjv(book, ch) {
  const key = env("API_BIBLE_KEY");
  if (!key) throw new OnlineError("the NKJV needs API_BIBLE_KEY set in the Netlify site's environment variables");
  const base = (env("API_BIBLE_URL") || "https://rest.api.bible/v1").replace(/\/$/, "");
  const headers = { "api-key": key };
  nkjvId = nkjvId || env("NKJV_BIBLE_ID") || null;
  if (!nkjvId) {
    const found = (await (await get(`${base}/bibles?abbreviation=NKJV`, { headers })).json()).data || [];
    if (!found.length) throw new OnlineError("the NKJV is not enabled for your API.Bible key");
    nkjvId = found[0].id;
  }
  const q = new URLSearchParams({
    "content-type": "text", "include-notes": "false", "include-titles": "false",
    "include-chapter-numbers": "false", "include-verse-numbers": "true", "include-verse-spans": "false",
  });
  const data = (await (await get(`${base}/bibles/${nkjvId}/chapters/${USFM[book]}.${ch}?${q}`, { headers })).json()).data;
  const parts = (data.content || "").split(/\[(\d+)\]/);
  const out = {};
  for (let i = 1; i < parts.length; i += 2) out[+parts[i]] = squash(parts[i + 1]);
  return out;
}

// ---------------------------------------------------------------- NLT (Tyndale)
const SKIP = new Set(["tn", "a-tn", "chapter-number", "subhead", "bk_ch_vs_header", "cw", "cw_ch", "sos-speaker"]);
const BLOCK = new Set(["p", "br", "h2", "h3", "h4", "div", "tr", "td"]);
const ENTITIES = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " " };
const decode = (s) => s.replace(/&(#x?[0-9a-f]+|\w+);/gi, (m, e) => {
  if (e[0] === "#") return String.fromCodePoint(e[1].toLowerCase() === "x" ? parseInt(e.slice(2), 16) : +e.slice(1));
  return ENTITIES[e.toLowerCase()] ?? m;
});

function parseNLT(html, ch) {
  const out = {};
  const stack = [];
  let verse = null;
  const add = (t) => { if (verse !== null) out[verse] = (out[verse] || "") + t; };
  const mode = () => {
    for (let i = stack.length - 1; i >= 0; i--) if (stack[i][1] === "skip" || stack[i][1] === "vn") return stack[i][1];
    return null;
  };
  const re = /<(\/?)([a-zA-Z0-9_]+)([^>]*)>|([^<]+)/g;
  let m;
  while ((m = re.exec(html))) {
    const [, close, tagRaw, attrs, text] = m;
    if (text !== undefined) {
      const md = mode();
      if (md === "skip" || verse === null) continue;
      const data = decode(text);
      if (md === "vn") {
        const nums = data.match(/\d+/g);
        if (data.includes("-") && nums && nums.length >= 2) {
          for (let v = +nums[0] + 1; v <= +nums[1]; v++) out[v] = `(see verse ${nums[0]})`;
        }
        continue;
      }
      add(stack.some(([, x]) => x === "sc") ? data.toUpperCase() : data);
      continue;
    }
    const tag = tagRaw.toLowerCase();
    if (tag === "verse_export") {
      if (!close) {
        const a = Object.fromEntries([...attrs.matchAll(/(\w+)="([^"]*)"/g)].map((x) => [x[1], x[2]]));
        verse = a.ch === String(ch) && /^\d+$/.test(a.vn || "") ? +a.vn : null;
      }
      continue;
    }
    if (close) {
      for (let i = stack.length - 1; i >= 0; i--) if (stack[i][0] === tag) { stack.splice(i); break; }
      if (BLOCK.has(tag)) add(" ");
      continue;
    }
    const cls = new Set(((attrs.match(/class="([^"]*)"/) || [])[1] || "").split(/\s+/));
    const md = [...cls].some((c) => SKIP.has(c)) ? "skip" : cls.has("vn") ? "vn" : cls.has("sc") ? "sc" : null;
    if (BLOCK.has(tag)) add(" ");
    if (tag !== "br" && !attrs.trim().endsWith("/")) stack.push([tag, md]);
  }
  const verses = {};
  for (const [v, t] of Object.entries(out)) if (squash(t)) verses[v] = squash(t);
  return verses;
}

async function nlt(book, ch) {
  const q = new URLSearchParams({ ref: `${book}.${ch}`, version: "NLT", key: env("NLT_API_KEY") || "TEST" });
  const html = await (await get(`https://api.nlt.to/api/passages?${q}`)).text();
  if (!html.includes("verse_export")) throw new OnlineError("the NLT service did not return this chapter");
  return parseNLT(html, ch);
}

const FETCH = { nkjv, nlt };

export default async (req) => {
  const u = new URL(req.url);
  const t = u.searchParams.get("t");
  const book = u.searchParams.get("book");
  const ch = parseInt(u.searchParams.get("ch"), 10);
  if (!FETCH[t] || !USFM[book] || !(ch >= 1 && ch <= 150)) return json({ error: "bad request" }, 400);
  try {
    const verses = await FETCH[t](book, ch);
    if (!Object.keys(verses).length) throw new OnlineError("no text returned");
    return json({ verses }, 200, true);
  } catch (e) {
    return json({ error: e instanceof OnlineError ? e.message : "could not load this chapter" }, 200);
  }
};
