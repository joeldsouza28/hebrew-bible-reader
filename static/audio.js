"use strict";
// Read the Hebrew aloud, verse by verse, with the device's own speech voices (Web Speech API).
// No audio files and no API keys. The app's server is never involved; note that a few browser voices
// marked "online" (e.g. Chrome's "Google עברית" on desktop) send the text to the browser maker's service.
(() => {
  const synth = window.speechSynthesis;
  const btn = $("listenBtn");
  if (!synth || typeof SpeechSynthesisUtterance === "undefined") { btn.hidden = true; return; }

  const A = Object.assign({ voice: "", rate: 0.9, divine: "adonai", autoNext: true }, settings.audio || {});
  settings.audio = A;

  // What the divine name is read as. יְהוִה (with hiriq, after אֲדֹנָי) is traditionally read Elohim.
  const DIVINE = {
    adonai: ["אֲדֹנָי", "אֱלֹהִים"],
    hashem: ["הַשֵּׁם", "הַשֵּׁם"],
    yahweh: ["יַהְוֶה", "יַהְוֶה"],
  };
  const YHWH = /י[\u0591-\u05C7]*ה[\u0591-\u05C7]*ו[\u0591-\u05C7]*ה[\u0591-\u05C7]*/;
  // Cantillation, meteg, rafe, upper/lower dots, inverted nun, paseq: not pronounced, and they confuse voices.
  const SILENT = /[\u0591-\u05AF\u05BD\u05BF\u05C0\u05C4-\u05C6]/g;
  const ATNACH = "\u0591";          // the main pause in a verse
  const MINOR = /[\u0592\u0594\u0595\u0596\u0597]/;
  const LONG = 18;                  // verses with more words are spoken in two halves (Chrome cuts off long utterances)

  let playing = false;
  let queue = [];                   // [{n, chunks: [text, ...]}]
  let vi = 0, ci = 0;               // verse index, chunk index
  let token = 0;                    // bumps on every cancel, so stale onend callbacks are ignored
  let utter = null;                 // keep a reference: Chrome drops callbacks of collected utterances
  let advancing = false;            // true while moving to the next chapter on our own

  // ---- text
  function spokenWord(w) {
    let he = w.he;
    if (w.tr && w.tr.includes("{YHWH}")) {
      he = he.replace(YHWH, (m) => DIVINE[A.divine][m.includes("\u05B4") ? 1 : 0]);
    }
    return he.replace(SILENT, "").replace(/\u05BE/g, " ");   // maqaf → space
  }

  function chunksFor(row) {
    const words = row.hebrew.flatMap((p) => p.words).filter((w) => !w.k_only);
    const out = [[]];
    words.forEach((w, i) => {
      const left = words.length - 1 - i;
      const pause = w.he.includes(ATNACH) && left > 0;
      const chunk = out[out.length - 1];
      chunk.push(spokenWord(w) + (pause ? "," : ""));
      // Long verses: break at the atnach, or at a lesser pause (segolta, zaqef, revia, tipcha) in a long half.
      if (words.length > LONG && left >= 4 && (pause || (chunk.length >= 14 && MINOR.test(w.he)))) out.push([]);
    });
    return out.filter((c) => c.length).map((c) => c.join(" ") + ".");
  }

  function buildQueue() {
    queue = (current?.rows || []).filter((r) => r.hebrew.length).map((r) => ({ n: r.n, chunks: chunksFor(r) }));
  }

  // ---- voices
  const hebrewVoices = () => synth.getVoices().filter((v) => /^(he|iw)\b/i.test(v.lang));
  function pickVoice() {
    const list = hebrewVoices();
    return list.find((v) => v.voiceURI === A.voice) || list.find((v) => v.localService) || list[0] || null;
  }

  function fillVoices() {
    const list = hebrewVoices();
    const sel = $("aVoice");
    if (!list.length) {
      sel.innerHTML = `<option value="">Device default</option>`;
      $("audioHint").innerHTML = `<b>No Hebrew voice found on this device.</b> Add one, then reload: on Android,
        Settings → Text-to-speech → Google → Install voice data → Hebrew; on iPhone, Settings → Accessibility →
        Spoken Content → Voices → Hebrew; on Windows, Settings → Time &amp; language → Speech → Add voices → Hebrew.`;
      return;
    }
    sel.innerHTML = list.map((v) => `<option value="${esc(v.voiceURI)}">${esc(v.name)}${v.localService ? "" : " (online)"}</option>`).join("");
    sel.value = pickVoice()?.voiceURI || "";
    $("audioHint").textContent = "Uses your device's Hebrew voice (modern Israeli pronunciation). Tap a verse number to listen from there.";
  }

  // ---- playback
  function cancel() { token++; synth.cancel(); }

  function speak() {
    const v = queue[vi];
    if (!v) return finished();
    showPlayer();
    mark(true);
    const tok = token;
    const u = new SpeechSynthesisUtterance(v.chunks[ci]);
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

  function finished() {
    const i = bookIndex();
    const last = i === config.books.length - 1 && settings.ch === config.books[i].chapters;
    if (A.autoNext && !last) { advancing = true; status("Next chapter…"); step(1); return; }
    stop();
  }

  function start(n = null) {
    buildQueue();
    if (!queue.length) return;
    const at = n === null ? -1 : queue.findIndex((v) => v.n >= n);
    if (at >= 0) vi = at;
    else if (n !== null || vi >= queue.length) vi = 0;
    ci = 0;
    cancel();
    playing = true;
    if (!hebrewVoices().length) status("No Hebrew voice found: trying the device default. See Display → Audio.");
    showPlayer();
    speak();
  }

  function pause() {
    cancel();
    playing = false;
    ci = 0;                        // resume from the start of the verse
    showPlayer();
  }

  function stop() {
    cancel();
    playing = false;
    advancing = false;
    vi = 0; ci = 0;
    $("player").hidden = true;
    document.body.classList.remove("playing");
    btn.setAttribute("aria-pressed", "false");
    mark(false);
  }

  function jump(d) {
    if (!queue.length) return;
    vi = Math.min(Math.max(0, vi + d), queue.length - 1);
    ci = 0;
    if (playing) { cancel(); setTimeout(speak, 60); } else { mark(true); showPlayer(); }
  }

  // ---- display
  function status(text) { $("aStatus").textContent = text; }

  function showPlayer() {
    $("player").hidden = false;
    document.body.classList.add("playing");
    btn.setAttribute("aria-pressed", "true");
    $("aPlay").textContent = playing ? "⏸\uFE0E" : "▶\uFE0E";
    $("aPlay").setAttribute("aria-label", playing ? "Pause" : "Play");
    const v = queue[vi];
    if (v) status(`${current.name} ${current.ch}:${v.n === 0 ? "title" : v.n}`);
  }

  function mark(scroll) {
    document.querySelectorAll(".verse.speaking").forEach((el) => el.classList.remove("speaking"));
    const v = queue[vi];
    if (!v || $("player").hidden) return;
    const el = document.getElementById(`v${v.n}`);
    if (!el) return;
    el.classList.add("speaking");
    if (scroll) {
      const r = el.getBoundingClientRect();
      if (r.top < 70 || r.bottom > window.innerHeight - 80) el.scrollIntoView({ block: "center", behavior: "smooth" });
    }
  }

  // ---- wiring
  btn.addEventListener("click", () => (playing ? pause() : start()));
  $("aPlay").addEventListener("click", () => (playing ? pause() : start(queue[vi]?.n ?? null)));
  $("aPrev").addEventListener("click", () => jump(-1));
  $("aNext").addEventListener("click", () => jump(1));
  $("aStop").addEventListener("click", stop);
  $("aRate").value = String(A.rate);
  $("aRate").addEventListener("change", () => {
    A.rate = +$("aRate").value; save();
    if (playing) { ci = 0; cancel(); setTimeout(speak, 60); }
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
    if (advancing) { advancing = false; vi = 0; start(); return; }
    if (!$("player").hidden) { buildQueue(); vi = Math.min(vi, Math.max(0, queue.length - 1)); mark(false); }
  });

  fillVoices();
  synth.addEventListener?.("voiceschanged", fillVoices);
  window.addEventListener("pagehide", () => synth.cancel());
})();
