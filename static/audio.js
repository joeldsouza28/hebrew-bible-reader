"use strict";
// Read the Hebrew aloud, verse by verse. Two sources:
//  - recording: Abraham Shmuelof's reading of the Tanakh (CC BY-NC-ND 4.0), streamed chapter by chapter
//    from the Internet Archive. Verse positions are estimated from the length of each verse.
//  - device: the device's own Hebrew speech voice (Web Speech API), works offline. A few browser voices
//    marked "online" (e.g. Chrome's "Google עברית" on desktop) send the text to the browser maker's service.
(() => {
  const btn = $("listenBtn");
  const synth = window.speechSynthesis;
  const canSpeak = !!synth && typeof SpeechSynthesisUtterance !== "undefined";

  const A = Object.assign({ source: "recording", voice: "", rate: 1, divine: "adonai", autoNext: true }, settings.audio || {});
  if (!canSpeak) A.source = "recording";
  settings.audio = A;

  let playing = false;
  let advancing = false;           // true while moving to the next chapter on our own
  let queue = [];                  // [{n, chunks, seg, hv}] one entry per verse row with Hebrew
  let vi = 0;                      // index into queue of the verse being read
  let engine = null;               // the source actually in use for this chapter

  // ---------------------------------------------------------------- recording (Abraham Shmuelof)
  // The site's own copy (AUDIO_BASE_URL at build time) if set up, else the Internet Archive.
  const own = () => config?.audio?.shmuelof || "";
  const recBase = () => own() || "https://archive.org/download/HebBible_AShmuelof/";
  const REC_CREDIT = "Hebrew audio: Abraham Shmuelof's reading of the Hebrew Bible (ebible.org, Internet Archive), " +
    "CC BY-NC-ND 4.0. Verse highlighting during the recording is approximate.";
  const REC_CODE = {
    Gen: "Gen", Exod: "Exo", Lev: "Lev", Num: "Num", Deut: "Deu", Josh: "Jos", Judg: "Jdg", Ruth: "Rut",
    "1Sam": "1Sa", "2Sam": "2Sa", "1Kgs": "1Ki", "2Kgs": "2Ki", "1Chr": "1Ch", "2Chr": "2Ch", Ezra: "Ezr",
    Neh: "Neh", Esth: "Est", Job: "Job", Ps: "Psa", Prov: "Pro", Eccl: "Ecc", Song: "Sng", Isa: "Isa",
    Jer: "Jer", Lam: "Lam", Ezek: "Ezk", Dan: "Dan", Hos: "Hos", Joel: "Jol", Amos: "Amo", Obad: "Oba",
    Jonah: "Jon", Mic: "Mic", Nah: "Nam", Hab: "Hab", Zeph: "Zep", Hag: "Hag", Zech: "Zec", Mal: "Mal",
  };
  const PAUSE = 12;                // a verse break costs about as long as reading this many letters

  function recUrl(book, hch) {
    const code = REC_CODE[book];
    if (book === "Obad") return `${recBase()}hbof${code}.mp3`;
    return `${recBase()}hbof${code}_${String(hch).padStart(book === "Ps" ? 3 : 2, "0")}.mp3`;
  }

  const rec = new Audio();
  rec.preload = "auto";
  let segs = [];                   // Hebrew chapters this English chapter needs: [{hch, url, cum, first, last}]
  let seg = -1;                    // segment loaded in rec
  let recToken = 0;
  let recLive = false;             // false while a chapter is loading/seeking: ignore events from the old one

  // Hebrew chapter(s) behind the rows on screen. Usually one; Joel and Malachi, for example, differ.
  async function planRecording() {
    segs = [];
    for (const q of queue) {
      for (const p of q.parts) {
        const [c, v] = p.ref.split(":").map(Number);
        let s = segs.findIndex((x) => x.hch === c);
        if (s < 0) { segs.push({ hch: c, first: v, last: v }); s = segs.length - 1; }
        segs[s].first = Math.min(segs[s].first, v);
        segs[s].last = Math.max(segs[s].last, v);
        if (q.seg === undefined) { q.seg = s; q.hv = v; }
      }
    }
    const book = current.book;
    await Promise.all(segs.map(async (s) => {
      s.url = recUrl(book, s.hch);
      const r = await fetch(`/api/hchap/${book}/${s.hch}.json`);
      if (!r.ok) throw new Error("no verse lengths");
      const w = await r.json();
      s.cum = [0];
      for (const x of w) s.cum.push(s.cum[s.cum.length - 1] + x + PAUSE);
    }));
  }

  // Estimated start of Hebrew verse v (1-based) in the recording, in seconds.
  function vtime(s, v) {
    const d = rec.duration;
    if (!isFinite(d) || !d) return 0;
    const c = s.cum;
    return d * c[Math.min(v - 1, c.length - 1)] / c[c.length - 1];
  }
  const segEnd = (s) => (s.last < s.cum.length - 1 ? vtime(s, s.last + 1) : rec.duration);

  function loadSeg(s) {
    return new Promise((resolve, reject) => {
      if (seg === s && rec.readyState >= 1) return resolve();
      seg = s;
      const ok = () => { off(); resolve(); };
      const bad = () => { off(); reject(new Error("could not load the recording")); };
      const off = () => { rec.removeEventListener("loadedmetadata", ok); rec.removeEventListener("error", bad); };
      rec.addEventListener("loadedmetadata", ok);
      rec.addEventListener("error", bad);
      rec.src = segs[s].url;
      rec.load();
    });
  }

  async function recPlay() {
    const tok = ++recToken;
    recLive = false;
    const q = queue[vi];
    if (!q) return finished();
    try {
      const p = loadSeg(q.seg);
      rec.playbackRate = A.rate;
      if (rec.readyState < 1) { rec.muted = true; rec.play().catch(() => {}); }   // start inside the tap (iOS)
      await p;
      if (tok !== recToken) return;
      rec.currentTime = vtime(segs[q.seg], q.hv);
      rec.muted = false;
      rec.playbackRate = A.rate;
      await rec.play();
      if (tok !== recToken) return;
      recLive = true;
      showPlayer(); mark(true);
    } catch (e) {
      if (tok !== recToken || e.name === "AbortError") return;
      fallBack(e.name === "NotAllowedError" ? "Tap play to start the recording." : null);
    }
  }

  function recPause() { recToken++; recLive = false; rec.pause(); }

  rec.addEventListener("timeupdate", () => {
    if (!playing || engine !== "recording" || seg < 0 || !recLive) return;
    const s = segs[seg];
    const t = rec.currentTime + 0.15;
    if (t >= segEnd(s)) return nextSeg();
    let i = vi;
    while (i + 1 < queue.length && queue[i + 1].seg === seg && vtime(s, queue[i + 1].hv) <= t) i++;
    if (i !== vi) { vi = i; showPlayer(); mark(true); }
  });
  rec.addEventListener("ended", () => { if (playing && engine === "recording" && recLive) nextSeg(); });

  function nextSeg() {
    const i = queue.findIndex((q, k) => k > vi && q.seg !== seg);
    if (i < 0) { recPause(); return finished(); }
    vi = i;
    recPlay();
  }

  function fallBack(msg) {
    if (canSpeak) {
      engine = "device";
      status(msg || "Recording unavailable (offline?): using the device voice.");
      setTimeout(speak, 400);
    } else {
      pause();
      status(msg || "Could not load the recording. Check your connection.");
    }
  }

  // ---------------------------------------------------------------- device voice
  const DIVINE = {                 // יְהוִה (with hiriq, after אֲדֹנָי) is traditionally read Elohim
    adonai: ["אֲדֹנָי", "אֱלֹהִים"],
    hashem: ["הַשֵּׁם", "הַשֵּׁם"],
    yahweh: ["יַהְוֶה", "יַהְוֶה"],
  };
  const YHWH = /י[\u0591-\u05C7]*ה[\u0591-\u05C7]*ו[\u0591-\u05C7]*ה[\u0591-\u05C7]*/;
  // Cantillation, meteg, rafe, upper/lower dots, inverted nun, paseq: not pronounced, and they confuse voices.
  const SILENT = /[\u0591-\u05AF\u05BD\u05BF\u05C0\u05C4-\u05C6]/g;
  const ATNACH = "\u0591";
  const MINOR = /[\u0592\u0594\u0595\u0596\u0597]/;
  const LONG = 18;                 // longer verses are spoken in parts (Chrome cuts off long utterances)

  let ci = 0, token = 0, utter = null;

  function spokenWord(w) {
    let he = w.he;
    if (w.tr && w.tr.includes("{YHWH}")) he = he.replace(YHWH, (m) => DIVINE[A.divine][m.includes("\u05B4") ? 1 : 0]);
    return he.replace(SILENT, "").replace(/\u05BE/g, " ");
  }

  function chunksFor(row) {
    const words = row.hebrew.flatMap((p) => p.words).filter((w) => !w.k_only);
    const out = [[]];
    words.forEach((w, i) => {
      const left = words.length - 1 - i;
      const pause = w.he.includes(ATNACH) && left > 0;
      const chunk = out[out.length - 1];
      chunk.push(spokenWord(w) + (pause ? "," : ""));
      if (words.length > LONG && left >= 4 && (pause || (chunk.length >= 14 && MINOR.test(w.he)))) out.push([]);
    });
    return out.filter((c) => c.length).map((c) => c.join(" ") + ".");
  }

  const hebrewVoices = () => (canSpeak ? synth.getVoices().filter((v) => /^(he|iw)\b/i.test(v.lang)) : []);
  function pickVoice() {
    const list = hebrewVoices();
    return list.find((v) => v.voiceURI === A.voice) || list.find((v) => v.localService) || list[0] || null;
  }

  function cancelSpeech() { token++; if (canSpeak) synth.cancel(); }

  function speak() {
    const q = queue[vi];
    if (!q) return finished();
    showPlayer(); mark(true);
    const tok = token;
    const u = new SpeechSynthesisUtterance(q.chunks[ci]);
    const voice = pickVoice();
    if (voice) u.voice = voice;
    u.lang = voice ? voice.lang : "he-IL";
    u.rate = A.rate;
    u.onend = () => {
      if (tok !== token) return;
      if (++ci >= queue[vi].chunks.length) { vi++; ci = 0; }
      speak();
    };
    u.onerror = (e) => {
      if (tok !== token || e.error === "interrupted" || e.error === "canceled") return;
      status(`Could not play (${e.error}).`);
      pause();
    };
    utter = u;
    synth.speak(u);
  }

  // ---------------------------------------------------------------- playback, shared
  function buildQueue() {
    queue = (current?.rows || []).filter((r) => r.hebrew.length)
      .map((r) => ({ n: r.n, parts: r.hebrew, chunks: chunksFor(r) }));
  }

  function halt() { cancelSpeech(); recPause(); }

  async function start(n = null) {
    const resume = n === null && !playing && engine && queue.length && !$("player").hidden;
    if (!resume) {
      buildQueue();
      if (!queue.length) return;
      const at = n === null ? -1 : queue.findIndex((q) => q.n >= n);
      if (at >= 0) vi = at; else if (n !== null || vi >= queue.length) vi = 0;
      engine = A.source;
      seg = -1;
    }
    halt();
    ci = 0;
    playing = true;
    showPlayer(); mark(true);
    if (engine === "recording") {
      if (!resume || !segs.length) {
        try { await planRecording(); } catch { return fallBack(); }
        if (!playing) return;
      }
      if (resume && seg >= 0 && rec.src) {
        const tok = ++recToken;
        rec.playbackRate = A.rate;
        rec.play().then(() => { if (tok === recToken) recLive = true; }).catch(() => fallBack());
        return;
      }
      return recPlay();
    }
    if (!hebrewVoices().length) status("No Hebrew voice found: trying the device default. See Display → Audio.");
    speak();
  }

  function pause() {
    halt();
    playing = false;
    showPlayer();
  }

  function stop() {
    halt();
    playing = false;
    advancing = false;
    engine = null;
    vi = 0; ci = 0; seg = -1;
    $("player").hidden = true;
    document.body.classList.remove("playing");
    btn.setAttribute("aria-pressed", "false");
    mark(false);
  }

  function jump(d) {
    if (!queue.length) return;
    vi = Math.min(Math.max(0, vi + d), queue.length - 1);
    ci = 0;
    if (!playing) { showPlayer(); mark(true); return; }
    if (engine === "recording") {
      const q = queue[vi];
      if (q.seg === seg && rec.readyState >= 1) { rec.currentTime = vtime(segs[seg], q.hv); showPlayer(); mark(true); }
      else recPlay();
    } else { cancelSpeech(); setTimeout(speak, 60); }
  }

  function finished() {
    const i = bookIndex();
    const last = i === config.books.length - 1 && settings.ch === config.books[i].chapters;
    if (A.autoNext && !last) { advancing = true; status("Next chapter…"); step(1); return; }
    stop();
  }

  // ---------------------------------------------------------------- display
  function status(text) { $("aStatus").textContent = text; }

  function showPlayer() {
    $("player").hidden = false;
    document.body.classList.add("playing");
    btn.setAttribute("aria-pressed", "true");
    $("aPlay").textContent = playing ? "⏸\uFE0E" : "▶\uFE0E";
    $("aPlay").setAttribute("aria-label", playing ? "Pause" : "Play");
    const q = queue[vi];
    if (!q) return;
    const who = engine === "recording" ? "Shmuelof" : "device voice";
    status(`${current.ch}:${q.n === 0 ? "title" : q.n} · ${who}`);
  }

  function mark(scroll) {
    document.querySelectorAll(".verse.speaking").forEach((el) => el.classList.remove("speaking"));
    const q = queue[vi];
    if (!q || $("player").hidden) return;
    const el = document.getElementById(`v${q.n}`);
    if (!el) return;
    el.classList.add("speaking");
    if (scroll) {
      const r = el.getBoundingClientRect();
      if (r.top < 70 || r.bottom > window.innerHeight - 80) el.scrollIntoView({ block: "center", behavior: "smooth" });
    }
  }

  function credit() {
    if (A.source !== "recording") return;
    const f = $("footer");
    if (f && !f.querySelector(".rec-credit")) f.insertAdjacentHTML("beforeend", `<p class="rec-credit">${esc(REC_CREDIT)}</p>`);
  }

  // ---------------------------------------------------------------- settings
  function fillVoices() {
    const sel = $("aVoice");
    const list = hebrewVoices();
    sel.innerHTML = list.length
      ? list.map((v) => `<option value="${esc(v.voiceURI)}">${esc(v.name)}${v.localService ? "" : " (online)"}</option>`).join("")
      : `<option value="">Device default</option>`;
    sel.value = pickVoice()?.voiceURI || "";
    sourceHint();
  }

  function sourceHint() {
    const rec = A.source === "recording";
    for (const id of ["aVoice", "aDivine"]) $(id).closest("label").hidden = rec;
    if (rec) {
      $("audioHint").textContent = "A human reading of the whole Tanakh by Abraham Shmuelof, streamed " +
        (own() ? "from this site's audio server" : "from the Internet Archive") + " when you press Listen " +
        "(needs a connection; falls back to the device voice offline). " +
        "Tap a verse number to listen from there.";
    } else if (!hebrewVoices().length) {
      $("audioHint").innerHTML = `<b>No Hebrew voice found on this device.</b> Add one, then reload: on Android,
        Settings → Text-to-speech → Google → Install voice data → Hebrew; on iPhone, Settings → Accessibility →
        Spoken Content → Voices → Hebrew; on Windows, Settings → Time &amp; language → Speech → Add voices → Hebrew.`;
    } else {
      $("audioHint").textContent = "Uses your device's Hebrew voice (modern Israeli pronunciation), offline. " +
        "Tap a verse number to listen from there.";
    }
  }

  // ---------------------------------------------------------------- wiring
  btn.addEventListener("click", () => (playing ? pause() : start()));
  $("aPlay").addEventListener("click", () => (playing ? pause() : start()));
  $("aPrev").addEventListener("click", () => jump(-1));
  $("aNext").addEventListener("click", () => jump(1));
  $("aStop").addEventListener("click", stop);
  $("aRate").value = String(A.rate);
  if ($("aRate").value !== String(A.rate)) { A.rate = 1; $("aRate").value = "1"; }
  $("aRate").addEventListener("change", () => {
    A.rate = +$("aRate").value; save();
    if (!playing) return;
    if (engine === "recording") rec.playbackRate = A.rate;
    else { ci = 0; cancelSpeech(); setTimeout(speak, 60); }
  });
  $("aSource").value = A.source;
  if (!canSpeak) $("aSource").querySelector('[value="device"]').disabled = true;
  $("aSource").addEventListener("change", () => {
    A.source = $("aSource").value; save(); sourceHint();
    const f = $("footer").querySelector(".rec-credit"); if (f) f.remove();
    credit();
    if (!$("player").hidden) { const n = queue[vi]?.n ?? null; const was = playing; stop(); if (was) start(n); }
  });
  $("aVoice").addEventListener("change", () => { A.voice = $("aVoice").value; save(); });
  $("aDivine").value = A.divine;
  $("aDivine").addEventListener("change", () => { A.divine = $("aDivine").value; save(); if (current) buildQueue(); });
  $("aAutoNext").checked = A.autoNext;
  $("aAutoNext").addEventListener("change", () => { A.autoNext = $("aAutoNext").checked; save(); });

  $("verses").addEventListener("click", (e) => {
    const num = e.target.closest(".num");
    if (num) start(+num.parentElement.id.slice(1));
  });

  document.addEventListener("hbr:navigate", () => { if (!advancing && !$("player").hidden) stop(); });
  document.addEventListener("hbr:rendered", () => {
    credit();
    sourceHint();
    if (advancing) { advancing = false; vi = 0; engine = null; start(); return; }
    if (!$("player").hidden && engine !== "recording") {
      buildQueue(); vi = Math.min(vi, Math.max(0, queue.length - 1)); mark(false);
    } else if (!$("player").hidden) mark(false);
  });

  fillVoices();
  if (canSpeak) synth.addEventListener?.("voiceschanged", fillVoices);
  window.addEventListener("pagehide", () => { if (canSpeak) synth.cancel(); });
})();
