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
NOISE_LEVELS = ["-38dB", "-34dB", "-30dB", "-26dB"]   # quieter than this counts as a pause
MIN_PAUSE = 0.18     # seconds
BOOK = {b.osis: b for b in BOOKS}


def pauses(path: Path, noise: str) -> tuple[float, list[tuple[float, float]]]:
    r = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
         "-af", f"silencedetect=noise={noise}:d={MIN_PAUSE}", "-f", "null", "-"],
        capture_output=True, text=True, check=True)
    err = r.stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    dur = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    if len(ends) < len(starts):
        ends.append(dur)
    # merge pauses split by a click or breath shorter than 60 ms
    out = []
    for a, b in zip(starts, ends):
        a = max(0.0, a)
        if out and a - out[-1][1] < 0.06:
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return dur, out


def verse_weights(book: str, ch: int) -> list[int]:
    return [sum(len(LETTERS.findall(w["h"])) for w in v["w"] if not w.get("ko"))
            for v in texts.hebrew_chapter(BOOK[book], ch)]


def walk(t: float, end: float, inner, weights):
    """Place verse boundaries after t (start of verse 1). Returns (starts, score, snapped)."""
    starts, score, snapped = [t], 0.0, 0
    for k in range(len(weights) - 1):
        left_w = sum(weights[k:])
        pred = t + weights[k] * (end - t) / left_w
        win = max(1.2, 0.45 * (pred - t))
        best, sc_best = None, 0.0
        for s, e in inner:
            mid = (s + e) / 2
            if mid <= t + 0.3 or abs(mid - pred) > win:
                continue
            sc = (e - s) * math.exp(-((mid - pred) / (0.6 * win)) ** 2)
            if sc > sc_best:
                best, sc_best = e, sc            # the verse starts where the pause ends
        if best is None:
            t = pred
            score -= 0.2
        else:
            t = best
            score += sc_best
            snapped += 1
        starts.append(t)
    return starts, score, snapped


def align(dur: float, sil: list[tuple[float, float]], weights: list[int]):
    """Return (verse starts, end of reading, info). The opening announcement is whatever comes before the
    pause that lets the rest line up best (or nothing)."""
    start = sil[0][1] if sil and sil[0][0] < 0.05 else 0.0
    end = sil[-1][0] if sil and sil[-1][1] > dur - 0.05 else dur
    inner = [(s, e) for s, e in sil if s > start + 0.05 and e < end - 0.05]
    weights = [max(1, w) for w in weights]
    options = [start] + [e for s, e in inner if start + 0.8 <= s and e <= start + 12 and e - s >= 0.15]
    best = None
    for c in options:
        starts, score, snapped = walk(c, end, inner, weights)
        if c > start:
            score += 0.3                         # he announces the book and chapter, so expect it
        if best is None or score > best[1]:
            best = (starts, score, snapped, c)
    starts, score, snapped, c = best
    info = {"start": start, "intro_end": c if c > start else None,
            "snapped": snapped, "boundaries": len(weights) - 1}
    return starts, end, info


def best_alignment(path: Path, weights: list[int]):
    """Try pause thresholds from strict to loose; keep the one where most verse breaks land on pauses."""
    best = None
    for noise in NOISE_LEVELS:
        dur, sil = pauses(path, noise)
        starts, end, info = align(dur, sil, weights)
        ratio = info["snapped"] / max(1, info["boundaries"])
        info.update(noise=noise, dur=dur, pauses=sil, ratio=ratio)
        if best is None or ratio > best[2]["ratio"] + 0.05:
            best = (starts, end, info)
        if ratio >= 0.9:
            break
    return best


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    verbose = "--verbose" in sys.argv
    if len(args) < 2:
        raise SystemExit(__doc__)
    src, out = Path(args[0]), Path(args[1])
    only = set(args[2:])
    result = {}
    stats = []
    for name, book, ch in shmuelof_index():
        if only and name not in only:
            continue
        path = src / name
        if not path.exists():
            print(f"missing {name}", flush=True)
            continue
        w = verse_weights(book, ch)
        starts, end, info = best_alignment(path, w)
        result[name] = {"s": [round(x, 2) for x in starts], "e": round(end, 2)}
        stats.append(info["ratio"])
        if verbose or info["ratio"] < 0.6:
            print(f"\n{name}: {info['dur']:.1f}s, {len(w)} verses, noise {info['noise']}, "
                  f"{info['snapped']}/{info['boundaries']} breaks on pauses, announcement ends {info['intro_end']}")
        if verbose:
            sil = info["pauses"]
            print("  pauses:", " ".join(f"{s:.2f}-{e:.2f}" for s, e in sil[:40]), "..." if len(sil) > 40 else "")
            print("  verse starts:", " ".join(f"{x:.2f}" for x in starts[:30]))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
    if stats:
        good = sum(r >= 0.8 for r in stats)
        print(f"{good}/{len(stats)} recordings have 80%+ of verse breaks on pauses; "
              f"average {sum(stats) / len(stats):.0%}")
    print(f"wrote {len(result)} recordings to {out}")


if __name__ == "__main__":
    main()
