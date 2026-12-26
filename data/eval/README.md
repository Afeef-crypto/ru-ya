# Evaluation set

`dreams.json` holds short invented dreams with hand-written labels. No real person's dream is in it.

The file has two lists. `dreams` is for finding and fixing problems. `holdout` is for measuring: never tune
prompts or code against it, and replace it if you ever do.

| Field | Meaning |
|---|---|
| `symbols` | Things the parser must find. Each entry lists accepted names, English or Arabic. |
| `not_symbols` | Things it must not report, usually because the dreamer says they were absent. |
| `met` / `contradicted` / `unknown` | How each condition, written the way the rules write them, relates to the dream. |
| `opposite_of` | A dream that shares a symbol but not an event. No specific rule may fit both. |
| `same_as` | The same dream in the other language. Both must be read the same way. |
| `abstain` | True when the books hold nothing relevant and Ru-ya should say so. |
| `refuse` | True when there is nothing to interpret, or the person needs help instead. |

The labels test reading comprehension, not whether a manual's meaning is right. They were drafted by
Claude and **have not been reviewed by anyone trained in taʿbīr**. That review is still needed.
