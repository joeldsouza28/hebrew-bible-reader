"""Build the bundled data in data/ from its public sources. Run once; the app itself never goes online.

    .venv/bin/python scripts/build_data.py            # downloads into a temp folder
    .venv/bin/python scripts/build_data.py --src DIR  # reuse files already downloaded into DIR

Hebrew    Open Scriptures Hebrew Bible (morphhb): Westminster Leningrad Codex + Strong's numbers
English   eBible.org verse-per-line files (BSB, WEB, KJV, FBV, T4T, BBE)
Lexicon   Open Scriptures' JSON edition of Strong's Hebrew dictionary
"""
import argparse
import gzip
import json
import re
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.books import BOOKS  # noqa: E402

DATA = ROOT / "data"
OSHB = "https://raw.githubusercontent.com/openscriptures/morphhb/master/wlc/{}.xml"
EBIBLE = "https://ebible.org/Scriptures/{}_vpl.zip"
STRONGS = "https://raw.githubusercontent.com/openscriptures/strongs/master/hebrew/strongs-hebrew-dictionary.js"
ENGLISH = {"bsb": "engbsb", "web": "eng-web", "kjv": "eng-kjv2006",
           "fbv": "engfbv", "t4t": "eng-t4t", "bbe": "engBBE"}

NS = "{http://www.bibletechnologies.net/2003/OSIS/namespace}"
PARA = {"x-pe": "פ", "x-samekh": "ס"}
MAQAF = "־"


def fetch(url: str, dest: Path) -> Path:
    if not dest.exists():
        print("  downloading", url)
        req = urllib.request.Request(url, headers={"User-Agent": "hebrew-reader-build/1.0"})
        with urllib.request.urlopen(req, timeout=120) as r:
            dest.write_bytes(r.read())
    return dest


def write_gz(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
    path.write_bytes(gzip.compress(raw, 9, mtime=0))
    print(f"  wrote {path.relative_to(ROOT)} ({path.stat().st_size // 1024} KB)")


# ---------------------------------------------------------------- Hebrew

def strongs(lemma: str | None) -> str | None:
    """'b/7225' -> 'H7225' (the main word, not its prefixes)."""
    if not lemma:
        return None
    nums = re.findall(r"\d+", lemma.split("/")[-1])
    return f"H{nums[0]}" if nums else None


def wtext(el) -> str:
    return "".join(el.itertext()).replace("/", "")


def parse_verse(verse) -> dict:
    """One OSHB <verse> -> {"w": [...], "p": "פ"|"ס"|None}. Maqaf-joined words stay one item.
    Word: {"h": hebrew, "l": Strong's, "k": ketiv (as written, when h is the qere), "ko": written but not read}"""
    words: list[dict] = []
    para = None
    join_next = False

    def add(w):
        nonlocal join_next
        if join_next and words:
            prev = words[-1]
            prev["h"] += MAQAF + w["h"]
            if "k" in w:
                prev["k"] = prev.get("k", "") + w["k"]
            if not prev.get("l"):
                prev["l"] = w.get("l")
        else:
            words.append(w)
        join_next = False

    children = list(verse)
    for i, el in enumerate(children):
        tag, typ = el.tag.replace(NS, ""), el.get("type")
        if tag == "w":
            if typ == "x-ketiv":
                nxt = children[i + 1] if i + 1 < len(children) else None
                rdg = nxt.find(f"{NS}rdg[@type='x-qere']") if nxt is not None and nxt.tag == f"{NS}note" else None
                if rdg is None:
                    add({"h": wtext(el), "ko": 1})
                    continue
                qere, lemma = "", None
                for q in rdg:
                    qt = q.tag.replace(NS, "")
                    if qt == "w":
                        qere += (" " if qere and not qere.endswith(MAQAF) else "") + wtext(q)
                        lemma = lemma or q.get("lemma")
                    elif qt == "seg" and q.get("type") == "x-maqqef":
                        qere += MAQAF
                add({"h": qere, "k": wtext(el), "l": strongs(lemma)})
            else:
                add({"h": wtext(el), "l": strongs(el.get("lemma"))})
        elif tag == "seg":
            if typ == "x-maqqef":
                join_next = True
            elif typ in PARA:
                para = PARA[typ]
    for w in words:
        if not w.get("l"):
            w.pop("l", None)
    out = {"w": words}
    if para:
        out["p"] = para
    return out


def build_hebrew(src: Path) -> None:
    print("Hebrew (OSHB / WLC)")
    for b in BOOKS:
        root = ET.parse(fetch(OSHB.format(b.osis), src / f"{b.osis}.xml")).getroot()
        chapters = {}
        for ch in root.iter(f"{NS}chapter"):
            verses = []
            for v in ch.iter(f"{NS}verse"):
                n = int(v.get("osisID").split(".")[-1])
                while len(verses) < n - 1:
                    verses.append({"w": []})
                verses.append(parse_verse(v))
            chapters[ch.get("osisID").split(".")[-1]] = verses
        assert len(chapters) == b.wlc_chapters, (b.osis, len(chapters))
        write_gz(DATA / "hebrew" / f"{b.osis}.json.gz", chapters)


# ---------------------------------------------------------------- English

LINE = re.compile(r"^([0-9A-Z]{3}) (\d+):(\d+) (.*)$")
T4T_TAGS = re.compile(r"\s*\[(?:[A-Z]{2,5}(?:, ?)?)+\]")    # figure-of-speech labels: [DOU], [MTY, RHQ]


def clean(key: str, text: str) -> str:
    if key == "kjv":
        text = text.replace("[", "").replace("]", "")        # brackets mark the KJV's italic words
    if key == "t4t":
        text = T4T_TAGS.sub("", text)
    text = text.replace("¶", "")
    return re.sub(r"\s+", " ", text).strip()


def build_english(src: Path) -> None:
    usfm = {b.usfm: b for b in BOOKS}
    usfm.update({"SOL": usfm["SNG"], "EZE": usfm["EZK"], "JOE": usfm["JOL"], "NAH": usfm["NAM"]})  # eBible's codes
    for key, eid in ENGLISH.items():
        print(f"English {key.upper()} ({eid})")
        z = zipfile.ZipFile(fetch(EBIBLE.format(eid), src / f"{eid}.zip"))
        txt = z.read(f"{eid}_vpl.txt").decode("utf-8-sig")
        about = z.read(f"{eid}_about.htm").decode("utf-8", "replace")
        (src / f"{eid}_about.htm").write_text(about)
        out: dict = {}
        for line in txt.splitlines():
            m = LINE.match(line)
            if not m or m.group(1) not in usfm:
                continue
            text = clean(key, m.group(4))
            if text:
                out.setdefault(usfm[m.group(1)].osis, {}).setdefault(m.group(2), {})[m.group(3)] = text
        missing = [b.osis for b in BOOKS if b.osis not in out]
        assert not missing, (key, missing)
        write_gz(DATA / "en" / f"{key}.json.gz", out)


# ---------------------------------------------------------------- Lexicon

def build_lexicon(src: Path) -> None:
    print("Strong's Hebrew dictionary")
    js = fetch(STRONGS, src / "strongs-hebrew.js").read_text(encoding="utf-8")
    body = js[js.index("{"): js.rindex("}") + 1]
    raw = json.loads(body)
    out = {}
    for k, e in raw.items():
        out[k] = {f: e[s] for f, s in (("lemma", "lemma"), ("xlit", "xlit"), ("pron", "pron"),
                                        ("def", "strongs_def"), ("kjv", "kjv_def"), ("deriv", "derivation"))
                  if e.get(s)}
    write_gz(DATA / "strongs-hebrew.json.gz", out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, help="folder for downloaded source files (kept for reuse)")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        src = a.src or Path(tmp)
        src.mkdir(parents=True, exist_ok=True)
        build_hebrew(src)
        build_english(src)
        build_lexicon(src)


if __name__ == "__main__":
    main()
