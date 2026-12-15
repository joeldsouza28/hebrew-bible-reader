"""The 39 books of the Hebrew Bible, in English Bible order.

osis    key used by VerseMap.xml and the data files
usfm    standard book id (used when building the English data)
kjv_ch  chapters in English (KJV) numbering
heb_ch  chapters in Hebrew (WLC) numbering, where it differs
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Book:
    osis: str
    usfm: str
    name: str
    hebrew: str
    kjv_ch: int
    heb_ch: int = 0

    @property
    def wlc_chapters(self) -> int:
        return self.heb_ch or self.kjv_ch


BOOKS = [
    Book("Gen", "GEN", "Genesis", "בְּרֵאשִׁית", 50),
    Book("Exod", "EXO", "Exodus", "שְׁמוֹת", 40),
    Book("Lev", "LEV", "Leviticus", "וַיִּקְרָא", 27),
    Book("Num", "NUM", "Numbers", "בְּמִדְבַּר", 36),
    Book("Deut", "DEU", "Deuteronomy", "דְּבָרִים", 34),
    Book("Josh", "JOS", "Joshua", "יְהוֹשֻׁעַ", 24),
    Book("Judg", "JDG", "Judges", "שֹׁפְטִים", 21),
    Book("Ruth", "RUT", "Ruth", "רוּת", 4),
    Book("1Sam", "1SA", "1 Samuel", "שְׁמוּאֵל א", 31),
    Book("2Sam", "2SA", "2 Samuel", "שְׁמוּאֵל ב", 24),
    Book("1Kgs", "1KI", "1 Kings", "מְלָכִים א", 22),
    Book("2Kgs", "2KI", "2 Kings", "מְלָכִים ב", 25),
    Book("1Chr", "1CH", "1 Chronicles", "דִּבְרֵי הַיָּמִים א", 29),
    Book("2Chr", "2CH", "2 Chronicles", "דִּבְרֵי הַיָּמִים ב", 36),
    Book("Ezra", "EZR", "Ezra", "עֶזְרָא", 10),
    Book("Neh", "NEH", "Nehemiah", "נְחֶמְיָה", 13),
    Book("Esth", "EST", "Esther", "אֶסְתֵּר", 10),
    Book("Job", "JOB", "Job", "אִיּוֹב", 42),
    Book("Ps", "PSA", "Psalms", "תְּהִלִּים", 150),
    Book("Prov", "PRO", "Proverbs", "מִשְׁלֵי", 31),
    Book("Eccl", "ECC", "Ecclesiastes", "קֹהֶלֶת", 12),
    Book("Song", "SNG", "Song of Songs", "שִׁיר הַשִּׁירִים", 8),
    Book("Isa", "ISA", "Isaiah", "יְשַׁעְיָהוּ", 66),
    Book("Jer", "JER", "Jeremiah", "יִרְמְיָהוּ", 52),
    Book("Lam", "LAM", "Lamentations", "אֵיכָה", 5),
    Book("Ezek", "EZK", "Ezekiel", "יְחֶזְקֵאל", 48),
    Book("Dan", "DAN", "Daniel", "דָּנִיֵּאל", 12),
    Book("Hos", "HOS", "Hosea", "הוֹשֵׁעַ", 14),
    Book("Joel", "JOL", "Joel", "יוֹאֵל", 3, heb_ch=4),
    Book("Amos", "AMO", "Amos", "עָמוֹס", 9),
    Book("Obad", "OBA", "Obadiah", "עֹבַדְיָה", 1),
    Book("Jonah", "JON", "Jonah", "יוֹנָה", 4),
    Book("Mic", "MIC", "Micah", "מִיכָה", 7),
    Book("Nah", "NAM", "Nahum", "נַחוּם", 3),
    Book("Hab", "HAB", "Habakkuk", "חֲבַקּוּק", 3),
    Book("Zeph", "ZEP", "Zephaniah", "צְפַנְיָה", 3),
    Book("Hag", "HAG", "Haggai", "חַגַּי", 2),
    Book("Zech", "ZEC", "Zechariah", "זְכַרְיָה", 14),
    Book("Mal", "MAL", "Malachi", "מַלְאָכִי", 4, heb_ch=3),
]

BY_OSIS = {b.osis: b for b in BOOKS}
