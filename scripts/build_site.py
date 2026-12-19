"""Build the static site into site/: the page plus pre-generated JSON for every chapter.

    python3 scripts/build_site.py

Netlify runs this on every deploy (see netlify.toml). Locally, `python -m app` runs it if site/ is missing.
Uses only the standard library and the app's own modules, so it needs no pip install.

site/api/config.json                    books and translations
site/api/chapter/<Book>/<ch>.json       Hebrew rows, aligned to English verse numbers, with transliteration
site/api/en/<key>/<Book>/<ch>.json      {verse: text} for each bundled translation
site/api/lexicon/<n>.json               Strong's entries H<n*100> .. H<n*100+99>
site/api/hchap/<Book>/<ch>.json         per verse of a Hebrew (WLC) chapter, how long it is to read aloud
                                        (letters read), used to place verses in a recorded chapter
"""
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import texts  # noqa: E402
from app.books import BOOKS  # noqa: E402
from app.online import ONLINE  # noqa: E402
from app.versemap import align, wlc_chapters_for  # noqa: E402

SITE = ROOT / "site"
API = SITE / "api"


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def chapter_rows(b, ch: int) -> list[dict]:
    heb = {c: texts.hebrew_chapter(b, c) for c in wlc_chapters_for(b.osis, ch, b.wlc_chapters)}
    rows = []
    for n, refs in align(b.osis, ch, {c: len(v) for c, v in heb.items()}).items():
        parts = []
        for wc, wv, partial in refs:
            verses = heb.get(wc, [])
            if 1 <= wv <= len(verses):
                part = texts.render_hebrew_verse(verses[wv - 1])
                part["ref"] = f"{wc}:{wv}"
                if partial:
                    part["partial"] = True
                if (wc, wv) != (ch, n):
                    part["moved"] = True
                if not part["para"]:
                    del part["para"]
                parts.append(part)
        rows.append({"n": n, "hebrew": parts})
    return rows


LETTERS = re.compile(r"[\u05D0-\u05EA]")


def reading_weights(verses: list[dict]) -> list[int]:
    """Letters read aloud in each verse (qere, not ketiv-only words), to estimate verse times in a recording."""
    return [sum(len(LETTERS.findall(w["h"])) for w in v["w"] if not w.get("ko")) for v in verses]


def main():
    t = time.time()
    if SITE.exists():
        shutil.rmtree(SITE)
    shutil.copytree(ROOT / "static", SITE)
    (SITE / "static").mkdir()                      # keep /static/... URLs working
    for item in list(SITE.iterdir()):
        if item.name not in ("index.html", "static"):
            shutil.move(str(item), SITE / "static" / item.name)

    online_ready = {k: (needs is None or bool(os.environ.get(needs)))
                    for k, (_, _, _, needs, _, _) in ONLINE.items()}
    audio_base = os.environ.get("AUDIO_BASE_URL", "").strip().rstrip("/")
    dump(API / "config.json", {
        # where the recordings are served from: your own bucket if AUDIO_BASE_URL is set, else the Internet Archive
        "audio": {"shmuelof": f"{audio_base}/shmuelof/" if audio_base else None,
                  "timing": (ROOT / "data" / "audio_timing" / "shmuelof.json").exists(),
                  "beeri": (ROOT / "data" / "audio_timing" / "beeri.json").exists()},
        "books": [{"osis": b.osis, "name": b.name, "hebrew": b.hebrew, "chapters": b.kjv_ch} for b in BOOKS],
        "translations": [{"key": k, "label": label, "name": name, "kind": kind, "online": False,
                          "available": True, "copyright": credit}
                         for k, (label, name, kind, credit) in texts.TRANSLATIONS.items()]
        + [{"key": k, "label": label, "name": name, "kind": kind, "online": True, "provider": provider,
            "available": online_ready[k], "needs": needs, "copyright": credit}
           for k, (label, name, kind, needs, provider, credit) in ONLINE.items()],
    })

    for b in BOOKS:
        for ch in range(1, b.kjv_ch + 1):
            dump(API / "chapter" / b.osis / f"{ch}.json", {
                "book": b.osis, "name": b.name, "hebrew_name": b.hebrew, "ch": ch, "chapters": b.kjv_ch,
                "rows": chapter_rows(b, ch)})
            for key in texts.TRANSLATIONS:
                dump(API / "en" / key / b.osis / f"{ch}.json", texts.english_chapter(key, b, ch))

    for b in BOOKS:
        for c in range(1, b.wlc_chapters + 1):
            dump(API / "hchap" / b.osis / f"{c}.json", reading_weights(texts.hebrew_chapter(b, c)))

    # verse start times in the Shmuelof recordings (data/audio_timing/, made by audio_timing.py), split by book
    timing_file = ROOT / "data" / "audio_timing" / "shmuelof.json"
    has_timing = timing_file.exists()
    if has_timing:
        sys.path.insert(0, str(ROOT / "scripts"))
        from audio_mirror import shmuelof_index
        timing = json.loads(timing_file.read_text(encoding="utf-8"))
        by_book: dict[str, dict] = {}
        for name, book, ch in shmuelof_index():
            if name in timing:
                by_book.setdefault(book, {})[str(ch)] = timing[name]
        for book, chapters in by_book.items():
            dump(API / "timing" / "shmuelof" / f"{book}.json", chapters)

    beeri_file = ROOT / "data" / "audio_timing" / "beeri.json"
    if beeri_file.exists():
        for book, info in json.loads(beeri_file.read_text(encoding="utf-8")).items():
            dump(API / "timing" / "beeri" / f"{book}.json", info)

    chunks: dict[int, dict] = {}
    for sid, entry in texts._lexicon().items():
        n = int(re.sub(r"\D", "", sid))
        chunks.setdefault(n // 100, {})[sid] = entry
    for c, entries in chunks.items():
        dump(API / "lexicon" / f"{c}.json", entries)

    files = sum(1 for _ in SITE.rglob("*") if _.is_file())
    size = sum(p.stat().st_size for p in SITE.rglob("*") if p.is_file()) // (1024 * 1024)
    print(f"built site/ in {time.time() - t:.1f}s: {files} files, {size} MB")


if __name__ == "__main__":
    main()
