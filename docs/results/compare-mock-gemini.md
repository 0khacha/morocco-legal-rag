# MockLLM vs Gemini answers (5 December 2026)

Same 151 golden questions (AI-reviewed and human-reviewed; 124 answerable, 27 no-answer),
same retrieval: cached candidates and the deterministic int8 reranker, so Recall@5 (110/124)
and MRR (0.794) are identical and only the answers differ. 106 questions reach the answer
model; the other 45 are refused before it (score gate, scope check).

- MockLLM: [eval-full-default.md](eval-full-default.md), extractive (quotes the first sentence
  of the best excerpt).
- Gemini `gemini-3.5-flash-lite`, answer prompt v2, thinking budget 1024, with the
  answer-language text of articles retrieved only in the other language (6 December; before
  it: 88 correct, 7 wrong, 29 refused):
  [eval-full-gemini-flash-lite.md](eval-full-gemini-flash-lite.md).
- Spot check, 20 of the 106 questions (8 French, 10 Arabic, 2 Darija; drawn with a fixed
  seed, stratified by language, before looking at any answer) with `gemini-2.5-flash`:
  [eval-spot-gemini-flash.md](eval-spot-gemini-flash.md).

Judge verdicts (faithfulness, completeness): [judge.md](judge.md), **not calibrated yet**
(human labels pending), so not quoted here. Key-fact coverage
below is the lexical proxy on the printed quotes, and citation accuracy checks the cited
article, not what the paragraph says about it.

## All 151 questions

| | MockLLM | Flash-Lite |
|---|---|---|
| **Wrong answers** (answer citing no expected article, of 124) | **27 (22%)** | **6 (5%)** |
| Correct answers (an expected article cited) | 77 | 90 |
| False refusals (of 124 answerable) | 20 (16%) | 28 (23%) |
| - before the model (`not_found`) | 20 | 20 |
| - the model refused (`model_refused`) | - | 7 |
| - citations rejected twice (`uncited`) | - | 1 |
| Correct refusals (of 27 no-answer) | 25 | **27** |
| Citation accuracy (cited articles expected) | 77/104 (74%) | **98/123 (80%)** |
| Key-fact coverage, answered questions (report metric) | 45% | **74%** |
| Key-fact coverage, all answerable (refused = 0) | 86/224 (38%) | **129/224 (58%)** |
| Accepted on the first attempt | 106/106 | 101/106 (5 retried) |
| Generation time, median / p90 | ~0 | 3.96 s / 6.79 s |

By language (answerable questions):

| | French (n=56) | Arabic (n=56) | Darija + Arabizi (n=12) |
|---|---|---|---|
| False refusals, Mock / Lite | 15 / 17 | 5 / 11 | 0 / 0 |
| Citation accuracy, Mock / Lite | 76% / 82% | 75% / 81% | 67% / 71% |
| Key-fact coverage (all answerable), Mock / Lite | 34% / 50% | 44% / 64% | 33% / 61% |
| Wrong answers, Mock / Lite | 10 / 2 | 13 / 3 | 4 / 1 |

### The 8 questions MockLLM answered and Flash-Lite refused

- **5 with the expected article not in the top 5** (g043, g064, g098, g131, g142). The model
  saw no excerpt that answers and refused; MockLLM quoted a wrong article. These refusals
  are the intended behaviour: the gap is in retrieval (inheritance shares, family leave,
  works council thresholds).
- **2 model refusals with the expected article retrieved** (g020 waiting period after
  divorce: art. 136 states the rule without naming the divorced woman; g133 second
  marriage: art. 42 came only in French, and its Arabic text, now added, did not change the
  refusal). A third, g139 (divorce for harm), had art. 98 only in French; with its Arabic
  text added it is answered correctly. The fix was tested on non-golden questions
  (`data/eval/samples_counterparts.yaml`) before this run; nothing was tuned on these.
- **1 citation failure** (g036): the model reordered the clauses of article 172 into one
  quote, then on the retry introduced a typo ("étre"). Enforcement rejected both, as it should.

### The 5 retries

Three first attempts had quotes the model garbled (HTML entities such as `&agrave;`, broken
Arabic letters; g004, g136, g145), accepted on the retry; one stated "huit semaines" without
quoting it (g035, a correct catch of the number check), accepted on the retry; and g036,
refused (above). Two false catches of the number check were fixed during this run and now
pass on the first attempt: g090 ("مرة واحدة", once, read as 1) and g138 ("deux tentatives",
backed by the Arabic dual "بمحاولتين"). The re-runs used the cached answers, with no new call.

## Spot check: Flash-Lite vs Flash (same 20 questions)

| | MockLLM | Flash-Lite | Flash |
|---|---|---|---|
| Refused (of 19 answerable) | 0 | 1 | 1 (the same question) |
| Citation accuracy | 15/19 (79%) | 16/20 (80%) | **17/19 (89%)** |
| Key-fact coverage (all answerable) | 15/35 (43%) | **23/35 (66%)** | 22/35 (63%) |
| Accepted on the first attempt | 20/20 | 19/20 | 20/20 |
| Generation time, median | ~0 | 3.96 s (whole run) | 1.10 s |

Flash reported no thinking tokens with the same budget, which may explain its speed. On 20
questions, the two Gemini models are within one or two counts of each other: no case for
spending the scarcer Flash quota on the full run.

## Free-tier quota used

| Model | Calls | Tokens (prompt / output / thinking) |
|---|---|---|
| `gemini-3.5-flash-lite`, full run | 114 (1 retry after a rate limit) | 144,928 / 27,787 / 150,987 |
| `gemini-3.5-flash-lite`, sample checks (v1, v2) | 10 | about 12,400 / 2,800 / 11,200 |
| `gemini-2.5-flash`, spot check | 20 | 27,012 / 3,375 / 0 |

No daily limit was reached. Re-runs from the cache cost no call (the fixes above were
measured that way). Query rewrites for Darija and Arabizi were all cached.
