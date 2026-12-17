"""Find where each verse starts in the Shmuelof chapter recordings, from the pauses in the audio.

    python3 scripts/audio_timing.py AUDIO_DIR OUT.json [FILE ...] [--verbose]

For each recording: ffmpeg's silencedetect lists the pauses; the spoken part is split into the opening
announcement (book and chapter) plus one stretch per verse, each expected to last in proportion to its
letters, and every boundary is snapped to the most likely pause near where it is expected.
Writes {file: {"s": [start of verse 1, verse 2, ...], "e": end of reading}} in seconds.
Needs ffmpeg. Used by .github/workflows/audio-timing.yml.
"""
import json
import math
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from app import texts  # noqa: E402
from app.books import BOOKS  # noqa: E402
from audio_mirror import shmuelof_index  # noqa: E402

LETTERS = re.compile(r"[\u05D0-\u05EA]")
NOISE = "-35dB"      # quieter than this counts as a pause
MIN_PAUSE = 0.18     # seconds
INTRO = 14           # the announcement ("Bereshit, perek alef") is about as long as this many letters
BOOK = {b.osis: b for b in BOOKS}


def pauses(path: Path) -> tuple[float, list[tuple[float, float]]]:
    r = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
         "-af", f"silencedetect=noise={NOISE}:d={MIN_PAUSE}", "-f", "null", "-"],
        capture_output=True, text=True, check=True)
    err = r.stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    dur = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    if len(ends) < len(starts):
        ends.append(dur)
    return dur, [(max(0.0, s), e) for s, e in zip(starts, ends)]


def verse_weights(book: str, ch: int) -> list[int]:
    return [sum(len(LETTERS.findall(w["h"])) for w in v["w"] if not w.get("ko"))
            for v in texts.hebrew_chapter(BOOK[book], ch)]


def align(dur: float, sil: list[tuple[float, float]], weights: list[int], intro: bool = True):
    """Return (verse starts, end of reading, info)."""
    start = sil[0][1] if sil and sil[0][0] < 0.05 else 0.0
    end = sil[-1][0] if sil and sil[-1][1] > dur - 0.05 else dur
    inner = [(s, e) for s, e in sil if s > start + 0.05 and e < end - 0.05]
    segs = ([INTRO] if intro else []) + [max(1, w) for w in weights]
    bounds = []
    t = start
    for k in range(len(segs) - 1):
        left_time = end - t
        left_w = sum(segs[k:])
        pred = t + segs[k] * left_time / left_w
        win = max(1.2, 0.45 * (pred - t))
        best, score = None, 0.0
        for s, e in inner:
            mid = (s + e) / 2
            if mid <= t + 0.3 or abs(mid - pred) > win:
                continue
            sc = (e - s) * math.exp(-((mid - pred) / (0.6 * win)) ** 2)
            if sc > score:
                best, score = e, sc          # the verse starts where the pause ends
        t = best if best is not None else pred
        bounds.append(t)
    verse_starts = bounds if intro else [start] + bounds
    return verse_starts, end, {"start": start, "intro_end": bounds[0] if intro and bounds else None}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    verbose = "--verbose" in sys.argv
    if len(args) < 2:
        raise SystemExit(__doc__)
    src, out = Path(args[0]), Path(args[1])
    only = set(args[2:])
    result = {}
    for name, book, ch in shmuelof_index():
        if only and name not in only:
            continue
        path = src / name
        if not path.exists():
            print(f"missing {name}", flush=True)
            continue
        dur, sil = pauses(path)
        w = verse_weights(book, ch)
        starts, end, info = align(dur, sil, w)
        result[name] = {"s": [round(x, 2) for x in starts], "e": round(end, 2)}
        if verbose:
            print(f"\n{name}: {dur:.1f}s, {len(w)} verses, reading {info['start']:.2f}-{end:.2f}, "
                  f"announcement ends {info['intro_end']}")
            print("  pauses:", " ".join(f"{s:.2f}-{e:.2f}" for s, e in sil[:40]), "..." if len(sil) > 40 else "")
            print("  verse starts:", " ".join(f"{x:.2f}" for x in starts[:30]))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {len(result)} recordings to {out}")


if __name__ == "__main__":
    main()
