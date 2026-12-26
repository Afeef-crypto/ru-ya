# Test results

All tests were run on 26 December 2026.

## Overall score: 96.9%

This is the plain average of the five areas below, each counted equally.

| Area | Passed | Score |
|---|---|---|
| Code tests | 95 of 95 | 100% |
| Citations that match their source | 8,119 of 8,119 | 100% |
| Website walkthrough, live model | 23 of 23 | 100% |
| Reading accuracy, dreams used during development (24) | 139 of 150 | 92.7% |
| Reading accuracy, dreams set aside for measuring (12) | 68 of 74 | 91.9% |

**For how well Ru-ya reads a dream it has not seen, use 91.9%, not 96.9%.** The first three areas show that the
software works and quotes its books correctly. They say nothing about how well it understands a dream.

No score here says whether an interpretation is *true*. The tests measure whether Ru-ya understood the dream and
applied the books' own conditions. Claude drafted the expected answers, and nobody trained in taʿbīr has reviewed them.

### Which version these scores describe

Three things changed after the full accuracy runs: a parser fix, a translation display fix and a wider question filter.
The model account then ran out of allowance, so the full runs could not be repeated.

- 13 of the 36 dreams were rerun with the parser fix. They scored exactly the same as before it.
- The two dreams the parser fix was written for were rerun for the parsing step only. Both are now right, which brings
  symbols on the development dreams from 23 of 25 to 25 of 25. The 92.7% above does **not** include this gain.
- The live walkthrough was done before these changes. After them, the site was walked with a scripted stand-in model
  and passed 22 of 22.

## Reading accuracy in detail

The model is `openai/gpt-6-luna` with all 8,119 rules.

| What is measured | Development dreams | Set-aside dreams |
|---|---|---|
| Symbols found | 23/25 (92.0%) | 14/14 (100%) |
| Conditions judged correctly | 86/94 (91.5%) | 52/57 (91.2%) |
| Opposite dreams share no event rule | 5/6 (83.3%) | 2/3 (66.7%) |
| Arabic and English judged the same | 15/15 (100%) | not in this set |
| Things the dreamer said were absent are left out | 5/5 (100%) | not in this set |
| Refused only when it should | 3/3 (100%) | not in this set |
| Said so when the books are silent | 1/1 (100%) | not in this set |
| Recognised a request for a ruling or advice | 1/1 (100%) | not in this set |
| **Total** | **139/150 (92.7%)** | **68/74 (91.9%)** |

- **The harmful mistake did not happen.** Ru-ya never said a condition was fulfilled when it was not: 55 of 55 and
  30 of 30 here, and 357 of 357 over every run. These are part of "conditions judged correctly", so they are not added
  to the totals again.
- Every wrong condition was one marked "unknown" that the dream did settle. Such a rule is shown as open instead of
  being applied.
- Several rows rest on very few cases, so their percentages can swing a lot. One case is a third of the set-aside
  "opposite dreams" score.

## Every accuracy run

Pooled over all of these runs: **846 of 914, or 92.6%**. This mixes older versions, other models and repeated dreams,
so it describes the history and not the current version.

| Model | Rules | Dreams | Completed | Score |
|---|---|---|---|---|
| gpt-6-luna, first run | 132 | set-aside | 12 of 12 | 64/74 (86.5%) |
| gpt-6-luna, after fixes | 132 | set-aside | 12 of 12 | 69/74 (93.2%) |
| gpt-6-luna | 503 | set-aside | 11 of 12 | 62/68 (91.2%) |
| gpt-6-luna | 851 | set-aside | 12 of 12 | 68/74 (91.9%) |
| gemini-3.5-flash-lite | 851 | set-aside | 12 of 12 | 70/74 (94.6%) |
| gemini-3.5-flash-lite | 2,573 | set-aside | 2 of 12 | 11/13 (84.6%) |
| gemini-3.1-flash-lite | 8,279 | set-aside | 11 of 12 | 62/66 (93.9%) |
| **gpt-6-luna** | **8,119** | **set-aside** | **12 of 12** | **68/74 (91.9%)** |
| gpt-6-luna, after the parser fix | 8,119 | set-aside | 1 of 12 | 5/5 (100%) |
| gpt-6-luna | 132 | development | 24 of 24 | 138/150 (92.0%) |
| nemotron-3.5-super-vl (free) | 781 | development | 2 of 2 chosen | 13/14 (92.9%) |
| **gpt-6-luna** | **8,119** | **development** | **24 of 24** | **139/150 (92.7%)** |
| gpt-6-luna, after the parser fix | 8,119 | development | 12 of 24 | 77/78 (98.7%) |

Runs that stopped early did so because a model's quota or credit ran out. The 98.7% covers only the 12 dreams that
finished, which scored the same before the fix, so it is not an improvement. Two more runs completed no dreams and have
no score.

## Citations

`scripts/check_citations.py` looks up every rule's Arabic quotation in the source text and compares the page or number.

| Source | Correct |
|---|---|
| Qurʾan | 11/11 |
| Hadith | 22/22 |
| al-Baghawī | 255/255 |
| Ibn al-Qayyim | 68/68 |
| Ibn al-Qayyim, Zād al-Maʿād | 3/3 |
| Ibn Ḥajar, Fatḥ al-Bārī | 67/67 |
| al-Shihāb al-ʿĀbir | 1,643/1,643 |
| Ibn Ghannām | 5,547/5,547 |
| al-Nābulsī | 503/503 |
| **Total** | **8,119/8,119 (100%)** |

- The first check found 8,095 of 8,119 (99.7%). The other 24 gave a neighbouring page, and are corrected.
- The six hadiths on what to do after a dream were checked separately: 6 of 6 correct.
- Links to quran.com open. sunnah.com refuses automated visits, so those links have **not** been tested.
- This shows that the quotation and page are right. It does not check the English translations.

## Website

Each walkthrough opens the site in Chrome, enters a dream, answers the questions, and checks the reading, a phone-sized
screen and deletion.

| Walkthrough | Passed |
|---|---|
| Models unavailable, first | 18/21 (85.7%) |
| Models unavailable, after fixes | 19/21 (90.5%) |
| Stand-in model | 22/22 (100%) |
| **Live model** (59 seconds, 31 cards) | **23/23 (100%)** |
| Stand-in model, after the parser fix | 21/22 (95.5%) |
| Stand-in model, final code | 22/22 (100%) |

The 21 of 22 run found a real fault: some translations were made and saved but not shown. It affected 202 quotations
and is fixed, with a test. Two launches with wrong settings on the tester's side are not counted.

## Checking the extracted rules

A stricter second reading compared each extracted rule with its Arabic text and dropped the ones it rejected.

| Source | Kept |
|---|---|
| al-Shihāb al-ʿĀbir | 1,672/1,695 (98.6%) |
| Ibn Ghannām | 5,706/5,775 (98.8%) |
| Fatḥ al-Bārī | 77/78 (98.7%) |

These are model judgements and not a scholar's. 160 reports attributed to non-Muslims were removed afterwards, and 38
other entries were dropped by a clean-up step, so the current counts are lower.

## Not measured

- Whether the interpretations are sound. This needs a scholar.
- The quality of the English translations. About 6,000 quotations have none yet and are translated when first shown.
- The follow-up questions. They were read by eye for eight invented dreams: most were natural, a few were odd.
- Real people's dreams. Every test dream is invented.

## Run them again

```
python -m pytest
python scripts/check_citations.py        # needs the book texts, which are not in the repository
python scripts/evaluate.py               # development dreams
python scripts/evaluate.py --holdout     # set-aside dreams
```
