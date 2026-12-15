"""All text is bundled in data/ (built by scripts/build_data.py); nothing is fetched at runtime.

data/hebrew/<book>.json.gz   Westminster Leningrad Codex with Strong's numbers (Open Scriptures Hebrew Bible)
data/en/<key>.json.gz        English translations, English (KJV-tradition) verse numbers
data/strongs-hebrew.json.gz  Strong's Hebrew dictionary
"""
import gzip
import json
from functools import lru_cache
from pathlib import Path

from .books import Book
from .translit import transliterate

DATA = Path(__file__).resolve().parent.parent / "data"

# key: (label, full name, kind, credit)
TRANSLATIONS = {
    "bsb": ("BSB", "Berean Standard Bible", "formal",
            "Berean Standard Bible (BSB), public domain."),
    "web": ("WEB", "World English Bible", "formal",
            "World English Bible (WEB), public domain."),
    "kjv": ("KJV", "King James Version", "formal",
            "King James Version (KJV), public domain."),
    "fbv": ("FBV", "Free Bible Version", "thought",
            "Free Bible Version (FBV) © 2018 Dr. Jonathan Gallagher, CC BY-SA 4.0."),
    "t4t": ("T4T", "Translation for Translators", "thought",
            "Translation for Translators (T4T) © 2008–2017 Ellis W. Deibler Jr., CC BY-SA 4.0."),
    "bbe": ("BBE", "Bible in Basic English", "thought",
            "Bible in Basic English (BBE), public domain."),
}


def _load(path: Path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=None)
def _hebrew_book(osis: str) -> dict:
    return _load(DATA / "hebrew" / f"{osis}.json.gz")


@lru_cache(maxsize=None)
def _english(key: str) -> dict:
    return _load(DATA / "en" / f"{key}.json.gz")


@lru_cache(maxsize=1)
def _lexicon() -> dict:
    return _load(DATA / "strongs-hebrew.json.gz")


def hebrew_chapter(book: Book, ch: int) -> list[dict]:
    return _hebrew_book(book.osis).get(str(ch), [])


def english_chapter(key: str, book: Book, ch: int) -> dict[int, str]:
    verses = _english(key).get(book.osis, {}).get(str(ch), {})
    return {int(v): t for v, t in verses.items()}


def render_hebrew_verse(verse: dict) -> dict:
    """Expand the compact stored form and add the transliteration of each word."""
    words = []
    for w in verse["w"]:
        out = {"he": w["h"], "tr": "" if w.get("ko") else " ".join(transliterate(x) for x in w["h"].split())}
        if "l" in w:
            out["lemma"] = w["l"]
        if "k" in w:
            out["ketiv"] = w["k"]
        if w.get("ko"):
            out["k_only"] = True
        words.append(out)
    return {"words": words, "para": verse.get("p")}


def lexicon(strongs: str) -> dict | None:
    return _lexicon().get(strongs)
