"""Local server for the Hebrew Bible Reader.

The app is a static site (built into site/ by scripts/build_site.py) plus one dynamic route,
/api/online, for the opt-in NLT and NKJV. On Netlify that route is netlify/functions/online.mjs;
here it is served by app/online.py. Nothing else goes online.
"""
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from . import online
from .books import BY_OSIS

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
load_dotenv(ROOT / ".env")

app = FastAPI(title="Hebrew Bible Reader")


@app.get("/api/online")
def online_chapter(t: str, book: str, ch: int):
    b = BY_OSIS.get(book)
    if t not in online.ONLINE or not b or not 1 <= ch <= b.kjv_ch:
        return {"error": "bad request"}
    try:
        return {"verses": online.chapter(t, b, ch)}
    except online.OnlineError as e:
        return {"error": str(e)}


def mount_site():
    app.mount("/", StaticFiles(directory=SITE, html=True), name="site")
