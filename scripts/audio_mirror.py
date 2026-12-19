"""Download the audio recordings from the Internet Archive into a folder, ready to upload to your own storage.

    python3 scripts/audio_mirror.py shmuelof|beeri OUT_DIR [FILE ...]

Used by .github/workflows/audio-to-r2.yml, which then uploads OUT_DIR to a Cloudflare R2 bucket.
Files are kept exactly as published (same names, unmodified).
Standard library only; re-running skips files that are already complete.
"""
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.books import BOOKS  # noqa: E402

# Abraham Shmuelof's reading, one MP3 per Hebrew (WLC-numbered) chapter.
SHMUELOF_BASE = "https://archive.org/download/HebBible_AShmuelof/"
SHMUELOF_CODE = {
    "Gen": "Gen", "Exod": "Exo", "Lev": "Lev", "Num": "Num", "Deut": "Deu", "Josh": "Jos", "Judg": "Jdg",
    "Ruth": "Rut", "1Sam": "1Sa", "2Sam": "2Sa", "1Kgs": "1Ki", "2Kgs": "2Ki", "1Chr": "1Ch", "2Chr": "2Ch",
    "Ezra": "Ezr", "Neh": "Neh", "Esth": "Est", "Job": "Job", "Ps": "Psa", "Prov": "Pro", "Eccl": "Ecc",
    "Song": "Sng", "Isa": "Isa", "Jer": "Jer", "Lam": "Lam", "Ezek": "Ezk", "Dan": "Dan", "Hos": "Hos",
    "Joel": "Jol", "Amos": "Amo", "Obad": "Oba", "Jonah": "Jon", "Mic": "Mic", "Nah": "Nam", "Hab": "Hab",
    "Zeph": "Zep", "Hag": "Hag", "Zech": "Zec", "Mal": "Mal",
}


def shmuelof_index() -> list[tuple[str, str, int]]:
    """(file name, book, Hebrew chapter) for every chapter recording."""
    out = []
    for b in BOOKS:
        code = SHMUELOF_CODE[b.osis]
        if b.osis == "Obad":
            out.append((f"hbof{code}.mp3", b.osis, 1))
            continue
        width = 3 if b.osis == "Ps" else 2
        out += [(f"hbof{code}_{c:0{width}d}.mp3", b.osis, c) for c in range(1, b.wlc_chapters + 1)]
    return out


# Rabbi Dan Be'eri's reading (Sephardi Hebrew; CC BY-SA 3.0), one MP3 per book. The compiled set mixes his
# spoken and chanted (Aleppo cantillation) recordings; this is what each book is and which Hebrew chapters
# (and, for Nahum 1, verses) it covers, per the Internet Archive item's description.
BEERI_BASE = "https://archive.org/download/TanakhAudioRecordingByRabbiDanBeeri-BookByBook/"
ALL = None
BEERI = {
    # book: (file, "spoken" | "chanted", chapters or ALL, {chapter: first verse} where a chapter starts late)
    "Gen": ("01_genesis.mp3", "spoken", ALL, {}),
    "Exod": ("02_exodus.mp3", "spoken", ALL, {}),
    "Lev": ("03_leviticus.mp3", "spoken", ALL, {}),
    "Num": ("04_numbers.mp3", "spoken", ALL, {}),
    "Deut": ("05_deuteronomy.mp3", "spoken", ALL, {}),
    "Josh": ("06_joshua.mp3", "spoken", ALL, {}),
    "Judg": ("07_judges.mp3", "spoken", ALL, {}),
    "Ruth": ("08_ruth.mp3", "spoken", ALL, {}),
    "1Sam": ("09_1-samuel.mp3", "spoken", ALL, {}),
    "2Sam": ("10_2-samuel.mp3", "spoken", ALL, {}),
    "1Kgs": ("11_1-kings.mp3", "spoken", ALL, {}),
    "2Kgs": ("12_2-kings.mp3", "spoken", ALL, {}),
    "Ezra": ("15_ezra.mp3", "chanted", range(1, 8), {}),
    "Esth": ("17_esther.mp3", "spoken", ALL, {}),
    "Job": ("18_job.mp3", "spoken", ALL, {}),
    "Ps": ("19_psalms.mp3", "chanted", [*range(1, 50), *range(113, 151)], {}),
    "Prov": ("20_proverbs.mp3", "spoken", ALL, {}),
    "Eccl": ("21_ecclesiastes.mp3", "spoken", ALL, {}),
    "Song": ("22_songofsongs.mp3", "chanted", ALL, {}),
    "Isa": ("23_isaiah.mp3", "spoken", range(1, 38), {}),
    "Lam": ("25_lamentations.mp3", "spoken", ALL, {}),
    "Dan": ("27_daniel.mp3", "spoken", ALL, {}),
    "Obad": ("31_obadiah.mp3", "spoken", ALL, {}),
    "Jonah": ("32_jonah.mp3", "spoken", ALL, {}),
    "Nah": ("34_nahum.mp3", "chanted", ALL, {1: 10}),
    "Hab": ("35_habakkuk.mp3", "chanted", ALL, {}),
    "Zeph": ("36_zephaniah.mp3", "chanted", ALL, {}),
    "Hag": ("37_haggai.mp3", "spoken", ALL, {}),
    "Zech": ("38_zechariah.mp3", "chanted", ALL, {}),
    "Mal": ("39_malachi.mp3", "chanted", range(1, 3), {}),
}


def beeri_chapters(book: str) -> list[tuple[int, int]]:
    """(Hebrew chapter, first verse recorded) for each chapter in Be'eri's file for a book, in order."""
    b = next(x for x in BOOKS if x.osis == book)
    _, _, chapters, late = BEERI[book]
    chs = range(1, b.wlc_chapters + 1) if chapters is ALL else chapters
    return [(c, late.get(c, 1)) for c in chs]


def shmuelof_files() -> list[str]:
    return [n for n, _, _ in shmuelof_index()]


def fetch(url: str, dest: Path) -> int:
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "hebrew-bible-reader audio mirror"})
            with urllib.request.urlopen(req, timeout=120) as r:
                expected = int(r.headers.get("Content-Length") or 0)
                if dest.exists() and expected and dest.stat().st_size == expected:
                    return 0
                tmp = dest.with_suffix(".part")
                with open(tmp, "wb") as f:
                    while chunk := r.read(1 << 16):
                        f.write(chunk)
                if expected and tmp.stat().st_size != expected:
                    raise IOError(f"short read ({tmp.stat().st_size} of {expected})")
                tmp.replace(dest)
                return dest.stat().st_size
        except Exception as e:  # noqa: BLE001
            wait = 5 * (attempt + 1)
            print(f"  retry {url} in {wait}s: {e}", flush=True)
            time.sleep(wait)
    raise SystemExit(f"failed: {url}")


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("shmuelof", "beeri"):
        raise SystemExit(__doc__)
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    beeri = sys.argv[1] == "beeri"
    base = BEERI_BASE if beeri else SHMUELOF_BASE
    names = [v[0] for v in BEERI.values()] if beeri else shmuelof_files()
    if sys.argv[3:]:
        names = [n for n in names if n in sys.argv[3:]]
    total = 0
    for i, name in enumerate(names, 1):
        total += fetch(base + name, out / name)
        if i % 50 == 0 or i == len(names):
            print(f"{i}/{len(names)} files, {total / 1e6:.0f} MB downloaded", flush=True)


if __name__ == "__main__":
    main()
