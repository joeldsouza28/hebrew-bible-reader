# Hebrew Bible Reader

Read the Hebrew Bible verse by verse with four layers, each of which you can turn on or off:

1. **Hebrew text**: the Westminster Leningrad Codex, with optional vowel points and cantillation marks.
   Click any word for its Strong's dictionary entry.
2. **Transliteration**: generated from the pointed Hebrew, either as a line under the verse or word by
   word under each Hebrew word.
3. **Word-for-word translation**: BSB, WEB or KJV.
4. **Thought-for-thought translation**: FBV, T4T or BBE.

**Listen** reads the Hebrew aloud: the verse being read is highlighted, tapping a verse number starts from
there, and it can continue into the next chapter. Two sources, under Display → Audio:

- **Abraham Shmuelof** (default): a human reading of the whole Tanakh (ebible.org, CC BY-NC-ND 4.0), streamed
  chapter by chapter from the Internet Archive when you press Listen. Verse positions in the recording are
  estimated from each verse's length (`site/api/hchap/`), so highlighting is approximate.
- **Device voice**: the device's own Hebrew text-to-speech, offline. The divine name is read as Adonai by
  default (HaShem or Yahweh selectable). If a device has no Hebrew voice, the settings say how to add one.

If the recording can't load (offline), playback falls back to the device voice.

A word pointer highlights each Hebrew word as it's read (Display → Audio to turn it off). With the device
voice it follows the voice's word-boundary events where the browser sends them; otherwise, and for the
recording, each word's position is estimated from its length, so it can run slightly ahead or behind.

### Serving the recordings from your own storage (Cloudflare R2)

By default the recordings stream from the Internet Archive. To serve them yourself:

1. In Cloudflare, create an R2 bucket (e.g. `hebrew-bible-audio`) and give it a public address: a custom
   domain such as `audio.joeldsouza.space` (Settings → Custom Domains) or the bucket's `r2.dev` URL.
2. Create an R2 API token with **Object Read & Write** on that bucket.
3. In GitHub, *Settings → Secrets and variables → Actions*, add `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`,
   `R2_SECRET_ACCESS_KEY` and `R2_BUCKET`.
4. Run *Actions → Audio to R2 → Run workflow*. It copies all 929 chapter files (about 1 GB, unmodified)
   into `<bucket>/shmuelof/`. Re-running only uploads what's missing.
5. In Netlify, set `AUDIO_BASE_URL` to the bucket's public address (e.g. `https://audio.joeldsouza.space`)
   and redeploy. The app then plays `AUDIO_BASE_URL/shmuelof/…`.

Everything is bundled in this folder (texts, dictionary, fonts). Apart from the Shmuelof recording (fetched only when you press
Listen), the app makes **no requests to other websites**, needs no API keys, and works offline. The NLT and NKJV are available as an opt-in
(see below).

## Run it

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m app       # http://127.0.0.1:8100   (--port, --host to change)
```

The app is a static site. `scripts/build_site.py` pre-generates every chapter (Hebrew, transliteration,
verse alignment), every translation and the dictionary as JSON in `site/`. `python -m app` builds it the
first time; pass `--build` after changing `static/`, `data/` or the Python code.

## Deploy to Netlify

`netlify.toml` has everything: Netlify runs `python3 scripts/build_site.py` (standard library only),
publishes `site/`, and deploys `netlify/functions/online.mjs` as `/api/online` for the opt-in NLT and NKJV.

Live at https://hebrew-bible.joeldsouza.space (also https://hebrew-bible-reader.netlify.app).

- **Automatic:** every push to `main` triggers a Netlify build (GitHub webhook + read-only deploy key).
- **By hand:** `npx netlify-cli deploy --build --prod` deploys the local folder straight away.

For the NKJV, set `API_BIBLE_KEY` under *Site configuration → Environment variables* and redeploy.
`NLT_API_KEY` is optional. Without keys, everything except the NKJV works.

Links work per chapter or verse: `http://127.0.0.1:8100/#Ps.23` or `#Isa.53.5`. The ← and → keys
change chapter. Display settings are remembered in the browser.

## Translations

| Key | Translation | Kind | License |
|---|---|---|---|
| BSB | Berean Standard Bible | word-for-word (modern) | public domain |
| WEB | World English Bible | word-for-word (modern, uses "Yahweh") | public domain |
| KJV | King James Version | word-for-word | public domain |
| FBV | Free Bible Version | thought-for-thought (readable, modern) | CC BY-SA 4.0, © 2018 Dr. Jonathan Gallagher |
| T4T | Translation for Translators | thought-for-thought (spells out implied meaning) | CC BY-SA 4.0, © 2008–2017 Ellis W. Deibler Jr. |
| BBE | Bible in Basic English | thought-for-thought (simple vocabulary) | public domain |

### Why BSB and FBV instead of the ESV, NKJV or NLT?

The ESV (Crossway), NKJV (Thomas Nelson) and NLT (Tyndale) are copyrighted. Their publishers let apps
use them only through their own online services, so their text cannot be stored in this repository.
The bundled defaults are the closest translations that are free to include:

- **BSB** in place of the ESV/NKJV: a modern word-for-word translation in the same style.
- **FBV** in place of the NLT: a modern, readable thought-for-thought translation.

The app shows this explanation in its footer and in the Display panel.

### Opt-in online translations (NLT, NKJV)

Under **Display → Allow online translations** (off by default), two more choices appear. They are
fetched live from the publisher's service for each chapter you read and kept only in memory:

| Translation | Service | Setup in `.env` (copy `.env.example`) |
|---|---|---|
| NLT (thought-for-thought) | Tyndale, api.nlt.to | none needed; `NLT_API_KEY` (free) avoids the shared key's rate limit |
| NKJV (word-for-word) | API.Bible | `API_BIBLE_KEY` (free, non-commercial), then add the NKJV to your app on api.bible |

While the setting is off, the server never contacts these services. Their free keys are for
non-commercial use; check the providers' terms before hosting the app publicly.

## How verses line up

English Bibles number some passages differently from the Hebrew. Most Psalm titles are verse 1 in
Hebrew, Malachi 4 is Hebrew Malachi 3:19–24, and Joel 2:28–32 is Hebrew Joel 3. Navigation follows
the English numbering. Each row shows the Hebrew verse(s) that match it, labelled with the Hebrew
reference when it differs (`data/VerseMap.xml`). English Nehemiah 7:68 has no Hebrew because it is
not in the Leningrad Codex.

Where the written Hebrew (ketiv) differs from the traditional reading (qere), the reading is shown and
transliterated, with the written form in small grey type; hover a word for details.

## Transliteration

`app/translit.py` uses a simple pronunciation style (*bereshit bara elohim*, *shema yisra'el*,
*ruach*, *barukh*), not academic SBL style. It is rule-based, so a few words come out slightly off.
The usual cause is a qamats that should be read "o" (*chakhmah* for חָכְמָה, which is usually
written *chokhmah*). The divine name יהוה can be shown as YHWH, Yahweh, Adonai or HaShem.

## Data

```
data/hebrew/<Book>.json.gz    WLC text + Strong's numbers, per book
data/en/<key>.json.gz         the six English translations (Old Testament only)
data/strongs-hebrew.json.gz   Strong's Hebrew dictionary
data/VerseMap.xml             Hebrew <-> English verse numbering
static/fonts/                 Noto Serif Hebrew and Source Serif 4 (SIL Open Font License)
```

`scripts/build_data.py` rebuilds `data/` from the original sources. It is the only part that goes
online, and you only run it by hand to refresh the data.

Sources and credits:
- Hebrew text: Westminster Leningrad Codex (public domain), from the
  [Open Scriptures Hebrew Bible](https://github.com/openscriptures/morphhb). Its Strong's numbers and
  verse map are CC BY 4.0.
- Dictionary: Strong's *Concise Dictionary of the Words in the Hebrew Bible* (1894), in the
  [Open Scriptures](https://github.com/openscriptures/strongs) JSON edition (CC BY-SA).
- English texts: verse-per-line editions from [eBible.org](https://ebible.org).
- Fonts: Noto Serif Hebrew and Source Serif 4, both under the SIL Open Font License 1.1.

## Code

```
app/books.py      the 39 books
app/translit.py   Hebrew -> transliteration
app/versemap.py   Hebrew <-> English verse numbering
app/texts.py      reads the bundled data
app/online.py     opt-in NLT and NKJV (live fetch)
app/main.py       local server: serves site/ and /api/online
static/           the page (plain HTML/CSS/JS); it merges chapters and translations in the browser
scripts/build_site.py         builds the static site into site/
netlify/functions/online.mjs  /api/online on Netlify (same job as app/online.py)
```
