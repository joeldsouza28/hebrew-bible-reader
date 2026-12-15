"""Line up Hebrew (WLC) verses with English (KJV-tradition) verse numbers.

English Bibles number some passages differently from the Hebrew text:
Psalm titles are verse 1 in Hebrew, Malachi 4 is Hebrew Malachi 3:19-24, Joel 2:28-32 is
Hebrew Joel 3, and so on. data/VerseMap.xml (Open Scriptures Hebrew Bible, CC BY 4.0) lists
every such difference; any verse it does not mention has the same number in both.
"""
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

MAP_FILE = Path(__file__).resolve().parent.parent / "data" / "VerseMap.xml"
REF = re.compile(r"^(\w+)\.(\d+)\.(\d+)(?:!([ab]))?$")


def _parse(ref):
    book, ch, v, part = REF.match(ref).groups()
    return book, int(ch), int(v), part is not None


def _load():
    # kjv[(book, ch)][verse] -> [(wlc_ch, wlc_v, partial)]
    kjv = defaultdict(lambda: defaultdict(list))
    moved = set()           # WLC verses that live wholly under another English number
    for el in ET.parse(MAP_FILE).getroot().iter():
        if not el.tag.endswith("verse"):
            continue
        wb, wc, wv, wpart = _parse(el.get("wlc"))
        kb, kc, kv, kpart = _parse(el.get("kjv"))
        partial = wpart or kpart or el.get("type") == "partial"
        entry = (wc, wv, partial)
        if entry not in kjv[(kb, kc)][kv]:
            kjv[(kb, kc)][kv].append(entry)
        if not wpart:
            moved.add((wb, wc, wv))
    return kjv, moved


_KJV, _MOVED = _load()


def wlc_chapters_for(book: str, ch: int, wlc_max: int) -> list[int]:
    """Which Hebrew chapters hold the verses of English chapter `ch`."""
    chapters = {wc for refs in _KJV.get((book, ch), {}).values() for wc, _, _ in refs}
    if ch <= wlc_max:
        chapters.add(ch)
    return sorted(chapters)


def align(book: str, ch: int, wlc_verse_counts: dict[int, int]) -> dict[int, list[tuple[int, int, bool]]]:
    """English verse -> Hebrew verses [(wlc_ch, wlc_v, partial)]. Verse 0 is a Psalm title."""
    rows: dict[int, list] = {v: list(refs) for v, refs in _KJV.get((book, ch), {}).items()}
    orphans = []
    for v in range(1, wlc_verse_counts.get(ch, 0) + 1):
        if (book, ch, v) in _MOVED:
            continue
        if v not in rows:
            rows[v] = [(ch, v, False)]
        elif not any(wc == ch and wv == v for wc, wv, _ in rows[v]):
            orphans.append((ch, v, False))       # its number is taken: a Psalm title
    if orphans:
        if book == "Ps":
            rows.setdefault(0, []).extend(orphans)
        else:
            for o in orphans:
                rows[o[1]].append((o[0], o[1], True))
    if book == "Ps" and len(rows.get(1, [])) > 1:
        # the map folds long titles (e.g. Ps 51:1-2 in Hebrew) into English verse 1
        *title, first = sorted(rows[1])
        rows[1] = [first]
        rows[0] = sorted(rows.get(0, []) + title)
    for v in rows:
        rows[v].sort()
    return dict(sorted(rows.items()))
