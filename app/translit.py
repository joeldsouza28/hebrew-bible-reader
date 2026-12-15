"""Pointed (vocalized) Hebrew -> readable, pronunciation-oriented transliteration.

Style: simple and readable rather than academic: ch = ח, kh = soft כ, ts = צ, ' = audible
aleph/ayin between vowels, vocal shva = e, no doubling of letters with dagesh forte.
    בְּרֵאשִׁית בָּרָא אֱלֹהִים  ->  bereshit bara elohim

The divine name יהוה is returned as the placeholder {YHWH} (with any prefix before it,
e.g. "la{YHWH}") so the page can show YHWH, Yahweh or Adonai as the reader prefers.
"""
import re

ACCENTS = re.compile("[֑-֯׀׃ׅׄ׆]")
METEG, RAFE = "ֽ", "ֿ"
SHVA, HSEGOL, HPATACH, HQAMATS = "ְ", "ֱ", "ֲ", "ֳ"
HIRIQ, TSERE, SEGOL, PATACH, QAMATS = "ִ", "ֵ", "ֶ", "ַ", "ָ"
HOLAM, HOLAM_HASER, QUBUTS, QAMATS_QATAN = "ֹ", "ֺ", "ֻ", "ׇ"
DAGESH, SHIN_DOT, SIN_DOT = "ּ", "ׁ", "ׂ"
MAQAF = "־"

VOWELS = {HSEGOL: "e", HPATACH: "a", HQAMATS: "o", HIRIQ: "i", TSERE: "e", SEGOL: "e",
          PATACH: "a", QAMATS: "a", HOLAM: "o", HOLAM_HASER: "o", QUBUTS: "u", QAMATS_QATAN: "o"}
FULL_VOWELS = set(VOWELS) - {HSEGOL, HPATACH, HQAMATS}

CONSONANTS = {
    "א": "", "ב": "v", "ג": "g", "ד": "d", "ה": "h", "ו": "v", "ז": "z", "ח": "ch", "ט": "t",
    "י": "y", "כ": "kh", "ך": "kh", "ל": "l", "מ": "m", "ם": "m", "נ": "n", "ן": "n", "ס": "s",
    "ע": "", "פ": "f", "ף": "f", "צ": "ts", "ץ": "ts", "ק": "k", "ר": "r", "ש": "sh", "ת": "t",
}
HARD = {"ב": "b", "כ": "k", "ך": "k", "פ": "p", "ף": "p"}
LETTER = re.compile("[א-ת]")
POINTS = re.compile("[ְ-ׇּׁׂ]")
PREFIXES = set("ובכלמה")


class Unit:
    __slots__ = ("ch", "marks", "accent", "vowel", "out", "mater")

    def __init__(self, ch):
        self.ch, self.marks, self.accent, self.vowel, self.out, self.mater = ch, set(), False, None, "", None

    @property
    def dagesh(self):
        return DAGESH in self.marks


def _units(word: str) -> list[Unit]:
    units: list[Unit] = []
    for c in word:
        if LETTER.match(c):
            units.append(Unit(c))
        elif units:
            if ACCENTS.match(c) or c == METEG:
                units[-1].accent = True
            else:
                units[-1].marks.add(c)
    for u in units:
        vs = [m for m in u.marks if m in VOWELS or m == SHVA]
        # a holam written on a vav that also carries another vowel belongs to that vav (מִצְוֹת)
        u.vowel = next((v for v in vs if v != HOLAM), vs[0] if vs else None)
    return units


def is_pointed(word: str) -> bool:
    return bool(POINTS.search(word))


def _shva_vocal(units: list[Unit], i: int, silent: dict[int, bool]) -> bool:
    if i == len(units) - 1:
        return False
    if i == 0:
        return True
    prev = units[i - 1]
    if prev.vowel == SHVA and silent.get(i - 1):
        return True                      # second of two shvas
    if units[i].dagesh and prev.vowel in FULL_VOWELS:
        return True                      # dagesh forte doubles the letter
    if i + 1 < len(units) and units[i + 1].ch == units[i].ch:
        return True                      # first of two identical consonants (הִנְנִי)
    return False


KOL = {"כל", "וכל", "בכל", "לכל", "מכל", "ככל", "הכל"}


def _word(word: str, proclitic: bool = False) -> str:
    units = _units(word)
    n = len(units)
    if not n:
        return ""

    # 1. vowel letters (matres lectionis)
    for i, u in enumerate(units):
        prev = units[i - 1] if i else None
        prev_bare = prev is None or (prev.vowel is None and prev.mater is None)
        if u.ch == "ו":
            if u.dagesh and u.vowel is None and (prev is None or prev.vowel is None):
                u.mater = "u"                                   # shuruq
            elif u.vowel == HOLAM and i and prev.vowel is None and prev.mater is None:
                u.mater = "o"                                   # holam male
        elif u.ch == "י" and u.vowel is None and not u.dagesh and i:
            nxt = units[i + 1] if i + 1 < n else None
            if nxt is not None and nxt.ch == "ו" and nxt.vowel in (None, HOLAM) and (nxt.dagesh or HOLAM in nxt.marks):
                pass                                            # consonant before shuruq/holam: הָיוּ -> hayu
            elif prev.vowel == HIRIQ:
                u.mater = ""
            elif prev.vowel == TSERE:
                u.mater = "i"                                   # בֵּית -> beit
            elif prev.vowel == SEGOL:
                u.mater = ""
            elif prev.vowel in (QAMATS, PATACH) and i == n - 2 and units[-1].ch == "ו" and units[-1].vowel is None and not units[-1].dagesh:
                u.mater = ""                                    # -ָיו -> -av
            elif not prev_bare:
                u.mater = "i"                                   # diphthong: ai, oi, ui

    # 2. silent vs vocal shva
    silent: dict[int, bool] = {}
    for i, u in enumerate(units):
        if u.vowel == SHVA:
            silent[i] = not _shva_vocal(units, i, silent)

    # 3. build output
    out = []
    for i, u in enumerate(units):
        last = i == n - 1
        prev = units[i - 1] if i else None
        if u.mater is not None:
            out.append(u.mater)
            continue

        c = u.ch
        if c in HARD and u.dagesh:
            cons = HARD[c]
        elif c == "ש":
            cons = "s" if SIN_DOT in u.marks else "sh"
        elif c in "אע":
            # glottal stop: mark it only between sounds, never at a word's edges
            nxt_mater = i + 1 < n and units[i + 1].mater in ("o", "u")
            sounded = (u.vowel is not None and (u.vowel != SHVA or (c == "ע" and not last))) or (u.vowel is None and nxt_mater)
            cons = "'" if i and sounded and "".join(out) else ""
        elif c == "ה" and last and not u.dagesh and u.vowel is None:
            cons = "" if prev is None or prev.vowel in (HOLAM, None) else "h"
        else:
            cons = CONSONANTS[c]

        v = u.vowel
        if v == SHVA:
            vow = "" if silent[i] else "e"
        elif v is None:
            vow = ""
        else:
            vow = VOWELS[v]
            if v == QAMATS and i + 1 < n and units[i + 1].vowel == HQAMATS:
                vow = "o"                                   # qamats qatan before hataf qamats (צָהֳרַיִם)
            elif v == QAMATS and i == n - 2 and units[-1].vowel is None and units[-1].mater is None and units[-1].ch not in "הא" and (
                    proclitic or "".join(x.ch for x in units) in KOL):
                vow = "o"                                   # unstressed before maqaf: כָּל־ -> kol
        if v == PATACH and last and (c in "חע" or (c == "ה" and u.dagesh)) and prev is not None:
            out.append(vow + ("" if c == "ע" else cons))                      # furtive patach: רוּחַ -> ruach
        else:
            out.append(cons + vow)
    text = "".join(out)
    return text


def _divine(word: str) -> str | None:
    letters = "".join(LETTER.findall(word))
    if not letters.endswith("יהוה"):
        return None
    pre = letters[:-4]
    if len(pre) > 2 or any(c not in PREFIXES for c in pre):
        return None
    if not pre:
        return "{YHWH}"
    # transliterate only the prefix letters (and their points)
    cut, seen = 0, 0
    for j, c in enumerate(word):
        if LETTER.match(c):
            if seen == len(pre):
                cut = j
                break
            seen += 1
    head = _word(word[:cut] + "א")  # dummy final letter so the prefix's shva is read as vocal
    return head + "{YHWH}"


def transliterate(word: str) -> str:
    """Transliterate one word; maqaf-joined words are joined with '-'."""
    word = ACCENTS.sub("", word)
    parts = [p for p in word.split(MAQAF) if p]
    res = []
    for j, p in enumerate(parts):
        res.append(_divine(p) or _word(p, proclitic=j < len(parts) - 1))
    return "-".join(res)
