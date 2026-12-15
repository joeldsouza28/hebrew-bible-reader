"""Opt-in online translations. These are copyrighted and can't be bundled, so they are fetched live.

Nothing here runs unless the reader turns on "Allow online translations" and picks one of them.

NLT   Tyndale's api.nlt.to. Uses NLT_API_KEY from .env, or the shared "TEST" key (rate limited).
NKJV  API.Bible. Needs API_BIBLE_KEY in .env (free for non-commercial use; add the NKJV to your app
      on api.bible). NKJV_BIBLE_ID is optional and looked up automatically.

Text is kept only in memory, a few chapters at a time, as the providers' terms expect.
"""
import os
import re
import threading
from collections import OrderedDict
from html.parser import HTMLParser

from .books import Book

# key: (label, full name, kind, env var it needs or None, provider, credit)
ONLINE = {
    "nkjv": ("NKJV", "New King James Version", "formal", "API_BIBLE_KEY", "API.Bible",
             "Scripture taken from the New King James Version®. Copyright © 1982 by Thomas Nelson. "
             "Used by permission. All rights reserved."),
    "nlt": ("NLT", "New Living Translation", "thought", None, "Tyndale (api.nlt.to)",
            "Scripture quotations are taken from the Holy Bible, New Living Translation, copyright © 1996, 2004, "
            "2015 by Tyndale House Foundation. Used by permission of Tyndale House Publishers, Carol Stream, "
            "Illinois 60188. All rights reserved."),
}

SPACES = re.compile(r"\s+")
VERSE_MARK = re.compile(r"\[(\d+)\]")


class OnlineError(Exception):
    pass


class _Memory:
    def __init__(self, size=60):
        self.size, self.data, self.lock = size, OrderedDict(), threading.Lock()

    def get(self, key):
        with self.lock:
            if key in self.data:
                self.data.move_to_end(key)
                return self.data[key]

    def put(self, key, value):
        with self.lock:
            self.data[key] = value
            while len(self.data) > self.size:
                self.data.popitem(last=False)


_mem = _Memory()
_http = None


def _client():
    global _http
    if _http is None:
        import httpx  # only needed when an online translation is actually used
        _http = httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": "hebrew-reader/1.0"})
    return _http


def available(key: str) -> bool:
    needs = ONLINE[key][3]
    return needs is None or bool(os.environ.get(needs))


def _get(url, **kw):
    import httpx
    try:
        r = _client().get(url, **kw)
    except httpx.HTTPError as e:
        raise OnlineError(f"could not reach {url.split('/')[2]} ({type(e).__name__})")
    if r.status_code in (401, 403):
        raise OnlineError("the API key was rejected")
    if r.status_code == 429:
        raise OnlineError("rate limited by the provider, try again in a minute")
    if r.status_code >= 400:
        raise OnlineError(f"the provider returned an error ({r.status_code})")
    return r


# ---------------------------------------------------------------- NKJV (API.Bible)

_nkjv_id: str | None = None


def nkjv(book: Book, ch: int) -> dict[int, str]:
    global _nkjv_id
    key = os.environ.get("API_BIBLE_KEY")
    if not key:
        raise OnlineError("add API_BIBLE_KEY to .env (free at api.bible, then add the NKJV to your app there)")
    base = os.environ.get("API_BIBLE_URL", "https://rest.api.bible/v1").rstrip("/")
    headers = {"api-key": key}
    if not _nkjv_id:
        _nkjv_id = os.environ.get("NKJV_BIBLE_ID")
    if not _nkjv_id:
        found = _get(f"{base}/bibles", headers=headers, params={"abbreviation": "NKJV"}).json().get("data") or []
        if not found:
            raise OnlineError("the NKJV is not enabled for your API.Bible key")
        _nkjv_id = found[0]["id"]
    data = _get(f"{base}/bibles/{_nkjv_id}/chapters/{book.usfm}.{ch}", headers=headers, params={
        "content-type": "text", "include-notes": "false", "include-titles": "false",
        "include-chapter-numbers": "false", "include-verse-numbers": "true", "include-verse-spans": "false",
    }).json()["data"]
    parts = VERSE_MARK.split(data.get("content", ""))
    return {int(parts[i]): SPACES.sub(" ", parts[i + 1]).strip() for i in range(1, len(parts), 2)}


# ---------------------------------------------------------------- NLT (Tyndale)

class _NLTParser(HTMLParser):
    SKIP = {"tn", "a-tn", "chapter-number", "subhead", "bk_ch_vs_header", "cw", "cw_ch", "sos-speaker"}
    BLOCK = {"p", "br", "h2", "h3", "h4", "div", "tr", "td"}

    def __init__(self, ch):
        super().__init__()
        self.ch, self.verse, self.out, self.stack = str(ch), None, {}, []

    def _mode(self):
        for _, m in reversed(self.stack):
            if m in ("skip", "vn"):
                return m
        return None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "verse_export":
            self.verse = int(a["vn"]) if a.get("ch") == self.ch and a.get("vn", "").isdigit() else None
            return
        cls = set((a.get("class") or "").split())
        mode = "skip" if cls & self.SKIP else "vn" if "vn" in cls else "sc" if "sc" in cls else None
        if tag in self.BLOCK:
            self._add(" ")
        if tag != "br":
            self.stack.append((tag, mode))

    def handle_endtag(self, tag):
        if tag == "verse_export":
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        if tag in self.BLOCK:
            self._add(" ")

    def _add(self, text):
        if self.verse is not None:
            self.out[self.verse] = self.out.get(self.verse, "") + text

    def handle_data(self, data):
        mode = self._mode()
        if mode == "skip" or self.verse is None:
            return
        if mode == "vn":
            if "-" in data:                                 # combined verses, e.g. "1-2"
                nums = [int(x) for x in re.findall(r"\d+", data)[:2]]
                if len(nums) == 2:
                    for v in range(nums[0] + 1, nums[1] + 1):
                        self.out[v] = f"(see verse {nums[0]})"
            return
        if any(m == "sc" for _, m in self.stack):
            data = data.upper()                             # small caps: LORD
        self._add(data)


def nlt(book: Book, ch: int) -> dict[int, str]:
    r = _get("https://api.nlt.to/api/passages",
             params={"ref": f"{book.osis}.{ch}", "version": "NLT", "key": os.environ.get("NLT_API_KEY") or "TEST"})
    if "verse_export" not in r.text:
        raise OnlineError("the NLT service did not return this chapter")
    p = _NLTParser(ch)
    p.feed(r.text)
    return {v: t for v, t in ((v, SPACES.sub(" ", t).strip()) for v, t in p.out.items()) if t}


FETCH = {"nkjv": nkjv, "nlt": nlt}


def chapter(key: str, book: Book, ch: int) -> dict[int, str]:
    if (hit := _mem.get((key, book.osis, ch))) is not None:
        return hit
    verses = FETCH[key](book, ch)
    if not verses:
        raise OnlineError("no text returned")
    _mem.put((key, book.osis, ch), verses)
    return verses
