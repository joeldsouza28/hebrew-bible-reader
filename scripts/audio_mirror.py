"""Download the audio recordings from the Internet Archive into a folder, ready to upload to your own storage.

    python3 scripts/audio_mirror.py shmuelof OUT_DIR [FILE ...]

Used by .github/workflows/audio-to-r2.yml, which then uploads OUT_DIR to a Cloudflare R2 bucket.
Files are kept exactly as published (same names, unmodified), as the CC BY-NC-ND licence requires.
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
    if len(sys.argv) < 3 or sys.argv[1] != "shmuelof":
        raise SystemExit(__doc__)
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    names = shmuelof_files()
    if sys.argv[3:]:
        names = [n for n in names if n in sys.argv[3:]]
    total = 0
    for i, name in enumerate(names, 1):
        total += fetch(SHMUELOF_BASE + name, out / name)
        if i % 50 == 0 or i == len(names):
            print(f"{i}/{len(names)} files, {total / 1e6:.0f} MB downloaded", flush=True)


if __name__ == "__main__":
    main()
