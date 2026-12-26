# Ru-ya

Compares a dream with the Qur'an, authentic hadith, the scholars and, last, the classical dream manuals, condition
by condition. Every interpretation is filed under its scholar and school and shown with the exact Arabic, an English
translation and the page. If nothing fits, it says so.

A private, non-commercial research project.

It reports what the sources say. It is not a prediction and not a fatwa. The rules are machine-made and
**have not been reviewed by anyone trained in taʿbīr**.

## How it works

```
books ──> clauses ──> rules ──> second reading ──> rule store        (once, scripts/build_rules.py)

dream ──> facts ──> matching rules ──> questions ──> reading         (every session)
```

1. **Rules.** Each book is cut into numbered clauses. A language model turns them into rules
   ("IF the dreamer kills the snake THEN triumph over an enemy") and cites clauses by number, so
   quotations are copied from the book and never retyped. A second pass checks every rule against its Arabic.
2. **Facts.** The dream becomes short statements, each tied to the dreamer's own words, including what
   was *not* there.
3. **Matching.** Every condition is met, contradicted or unknown. "Met" needs a fact behind it and has to
   survive a second check. A rule with one contradicted condition is dropped.
4. **Questions.** Only questions whose answer would change which rules apply are asked.
   "I don't remember" is always an option.
5. **Reading.** Every sentence cites a rule and is checked against it, or it is removed. Books that copy the
   same passage count as one source. Meanings about death or illness are folded away, not hidden.

There is deliberately no percentage score. Match, source agreement and detail are rated separately,
because no single number has been shown to be accurate.

## Source ranking

| Rank | School | Source |
|---|---|---|
| 1 | Revelation | Qur'an; Ṣaḥīḥ al-Bukhārī and Ṣaḥīḥ Muslim |
| 2 | Salafi (Athari) | al-Baghawī, *Sharḥ al-Sunna*; Ibn al-Qayyim, *Iʿlām al-Muwaqqiʿīn* and *Zād al-Maʿād* |
| 3 | Other Sunni | Ibn Ḥajar, *Fatḥ al-Bārī*; al-Shihāb al-ʿĀbir; Ibn Ghannām |
| 4 | Other Sunni | Ibn Shāhīn |
| 5 | Sufi | al-Nābulsī; reports from Abū Saʿd al-Kharkūshī in any book |
| 6 | Not verified | The manual printed under Ibn Sīrīn's name; uploaded books |

The basis of each classification is in `src/ru_ya/knowledge/books.py`. The speaker is read from the Arabic
(`knowledge/scholars.py`), so "al-Kirmānī said" inside Ibn Shāhīn is labelled as a report from al-Kirmānī. A famous
name never raises the rank, because these books give no verified chain.

What these books report from non-Muslim interpreters (Artemidorus, "the Christians said" and the like) is left out, both
when rules are built and when they are loaded. An answer an interpreter gave one person ("a man told me he saw..., I
said...") is listed as an example, but never told as the reading or counted as support: al-Shihāb al-ʿĀbir gave different
people different answers for the same dream.

The principle is [Ibn Bāz's](https://binbaz.org.sa/fatwas/14507/%D8%AD%D9%83%D9%85-%D9%82%D8%B1%D8%A7%D8%A1%D8%A9-%D9%83%D8%AA%D8%A8-%D8%AA%D9%81%D8%B3%D9%8A%D8%B1-%D8%A7%D9%84%D8%A7%D8%AD%D9%84%D8%A7%D9%85): dream books may be read
but are not relied on; the evidences are. The order among the manuals is this project's own judgement. Every school
that fits is shown, but the overview tells a lower rank only if it fits more of the dream than those above it. `RUYA_USE_MANUALS=false` leaves the manuals out.

Every reference names the edition, volume and page, or the verse or hadith number with a link.
`scripts/check_citations.py` checks all of them against the downloaded editions. The `/sources` page lists every source
with its rank, edition and number of interpretations.

Ranks 1 and 2 are in `data/authentic`, written as notes and built by `scripts/build_authentic.py`, which stops
if a quotation is not found word for word in its source. Weakly graded hadith were left out. The rank 2 notes quote
editions licensed for non-commercial use, so they stay out of this public repository, and a fresh clone runs without them.

## Set up

```bash
python -m venv .venv && .venv\Scripts\activate
pip install -e ".[dev]"
copy .env.example .env                 # add an OpenRouter key that has credit
python scripts/build_rules.py --dry-run
python scripts/build_rules.py --max-cost 10
python scripts/translate.py
python scripts/check_setup.py
uvicorn ru_ya.api.main:app --app-dir src

cd web && npm ci && npm run dev        # http://localhost:3000
```

A database is optional. To use one, set `DATABASE_URL`, run `python scripts/migrate_db.py`, then
`python scripts/build_rules.py --to-db`. On Supabase, use the *Session pooler* connection string.

## Scripts

| Script | Does |
|---|---|
| `build_authentic.py` | Checks and builds the Qur'an, hadith and scholar rules. No model, no cost |
| `build_rules.py` | Downloads the books and extracts rules. Resumable, with a spending limit |
| `translate.py` | Translates the Arabic quotations into English. Resumable |
| `check_citations.py` | Checks that every quotation is in its book, on the page cited. No model, no cost |
| `export_rules.py` | Writes every interpretation, by school and scholar, to one table |
| `evaluate.py` | Measures accuracy on `data/eval/dreams.json` |
| `read_dream.py "..."` | Reads one dream and shows every rule considered |
| `check_setup.py` | Checks rules, model and database |
| `migrate_db.py` | Creates the two tables. Safe to repeat |

Tests: `pytest`. They use a scripted model, so they are free and cover the logic, not model accuracy. All measured
results are in [docs/TEST_RESULTS.md](docs/TEST_RESULTS.md).

## Privacy

Dreams are kept in memory only and deleted after 24 hours or on request. Dream text is sent to the language
model through OpenRouter, restricted to providers that do not collect prompts. `--free` lifts that
restriction for book text and invented test dreams, and must never be used on real ones.

If `RUYA_FALLBACK_API_KEY` is set, a dream goes to that provider (Google Gemini by default) whenever OpenRouter
fails. On Google's free tier, reviewers may read prompts and Google may use them to improve its products. Before
real people use Ru-ya, enable billing for that key or leave it empty. `build_rules.py --fallback` and `translate.py --fallback` send only book text to it.

## Sources and licence

| Book | Attributed to |
|---|---|
| al-Badr al-Munīr fī ʿIlm al-Taʿbīr | al-Shihāb al-ʿĀbir |
| Taʿbīr al-Ruʾyā | Ibn Ghannām (uncorrected manuscript transcript) |
| Fatḥ al-Bārī, Book of Dream Interpretation | Ibn Ḥajar al-ʿAsqalānī |
| Taʿṭīr al-Anām fī Taʿbīr al-Manām | ʿAbd al-Ghanī al-Nābulsī |
| al-Ishārāt fī ʿIlm al-ʿIbārāt | Ibn Shāhīn |
| Muntakhab al-Kalām fī Tafsīr al-Aḥlām | Printed under Ibn Sīrīn's name, but not his work |

Texts come from [OpenITI](https://openiti.org) under CC BY-NC-SA 4.0, which **does not allow commercial
use**. The texts, and every rule drawn from them (al-Baghawī's and Ibn al-Qayyim's included), are not in
this repository; it holds only the Qur'an and hadith rules. Qur'an text and translation (Ṣaḥīḥ International) come
from [alquran.cloud](https://alquran.cloud), hadith from [hadith-api](https://github.com/fawazahmed0/hadith-api). Other books can be added
as PDFs through `/ingest`.
