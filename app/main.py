"""Hebrew Bible reader: Hebrew text, transliteration, a word-for-word and a thought-for-thought translation.

Everything is served from the bundled data/ folder. The only outside requests are the opt-in online
translations (NLT, NKJV), made only when the reader has turned them on and picked one (see online.py).
"""
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import online, texts
from .books import BOOKS, BY_OSIS
from .versemap import align, wlc_chapters_for

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
load_dotenv(ROOT / ".env")

app = FastAPI(title="Hebrew Bible Reader")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/api/config")
def config():
    return {
        "books": [{"osis": b.osis, "name": b.name, "hebrew": b.hebrew, "chapters": b.kjv_ch} for b in BOOKS],
        "translations": [{"key": k, "label": label, "name": name, "kind": kind, "online": False, "available": True}
                         for k, (label, name, kind, _) in texts.TRANSLATIONS.items()]
        + [{"key": k, "label": label, "name": name, "kind": kind, "online": True, "provider": provider,
            "available": online.available(k), "needs": needs}
           for k, (label, name, kind, needs, provider, _) in online.ONLINE.items()],
    }


def _translation(key: str, book, ch: int):
    if not key or key == "none":
        return None
    if key in online.ONLINE:
        label, name, kind, _, provider, credit = online.ONLINE[key]
        meta = {"key": key, "label": label, "kind": kind, "copyright": credit, "online": True}
        try:
            return {**meta, "verses": online.chapter(key, book, ch)}
        except online.OnlineError as e:
            return {**meta, "error": str(e), "verses": {}}
    if key not in texts.TRANSLATIONS:
        raise HTTPException(400, f"unknown translation {key}")
    label, name, kind, credit = texts.TRANSLATIONS[key]
    return {"key": key, "label": label, "kind": kind, "copyright": credit,
            "verses": texts.english_chapter(key, book, ch)}


@app.get("/api/chapter")
def chapter(book: str, ch: int, formal: str = "bsb", thought: str = "none"):
    b = BY_OSIS.get(book)
    if not b or not 1 <= ch <= b.kjv_ch:
        raise HTTPException(404, "no such chapter")

    heb = {c: texts.hebrew_chapter(b, c) for c in wlc_chapters_for(b.osis, ch, b.wlc_chapters)}
    formal_res, thought_res = _translation(formal, b, ch), _translation(thought, b, ch)

    mapping = align(b.osis, ch, {c: len(v) for c, v in heb.items()})
    english = set()
    for r in (formal_res, thought_res):
        if r:
            english |= set(r["verses"])

    rows = []
    for n in sorted(set(mapping) | english):
        parts = []
        for wc, wv, partial in mapping.get(n, []):
            verses = heb.get(wc, [])
            if 1 <= wv <= len(verses):
                part = texts.render_hebrew_verse(verses[wv - 1])
                part.update(ref=f"{wc}:{wv}", partial=partial, moved=(wc, wv) != (ch, n))
                parts.append(part)
        row = {"n": n, "hebrew": parts}
        for slot, r in (("formal", formal_res), ("thought", thought_res)):
            if r:
                row[slot] = r["verses"].get(n)
        rows.append(row)

    def meta(r):
        return {k: v for k, v in r.items() if k != "verses"} if r else None

    return {"book": b.osis, "name": b.name, "hebrew_name": b.hebrew, "ch": ch, "chapters": b.kjv_ch,
            "hebrew_error": None, "formal": meta(formal_res), "thought": meta(thought_res), "rows": rows}


@app.get("/api/lexicon/{strongs}")
def lexicon(strongs: str):
    entry = texts.lexicon(strongs.upper())
    if not entry:
        raise HTTPException(404, "not in the dictionary")
    return {"id": strongs.upper(), **entry}
