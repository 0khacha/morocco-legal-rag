# Evaluation log

> **Historical.** A dated log of the evaluation runs (3-5 December 2026) and the decisions
> they led to: refusal threshold, Darija lexicon, scope check, query rewriting, quotes. Early
> sections use draft questions, and later changes supersede some of their numbers. For the
> current figures see [`results/eval-full-default.md`](results/eval-full-default.md) and the
> [README](../README.md#results). "Phase" refers to the build steps in
> [CHANGELOG.md](../CHANGELOG.md).

## Recommendations after the first evaluation

3 December 2026. **Provisional** up to "Quotes through lists": those numbers come from the
draft golden questions; the last section, "Reviewed golden set", is the first run on the
AI-reviewed set. Below, the first sections use the 100 draft golden
questions (0 reviewed; 90 answerable, 10 no-answer) and the MockLLM. With 10 no-answer
questions, each one moves the correct-refusal rate by 10 points (20 points within a
language). Re-run on the reviewed set before quoting any of it.

Runs (int8 ONNX reranker, the default since `1607b81`; 15 candidates; cached candidates):

- `docs/results/provisional/eval-onnx-int8.md`: the default run.
- `docs/results/provisional/eval-onnx-int8-lexicon.md`: the same with
  `--include-unreviewed-lexicon`.

The threshold sweep is end to end. The recorded top rerank score decides the gate, and
each row also records whether generation (MockLLM plus the citation check) refuses once
past the gate. Named-article questions bypass the gate.

## 1. Refusal threshold: 0.05 (not applied yet)

Rule: the lowest false-refusal rate that keeps correct refusals at 90% or more.

| Threshold | Correct refusal | False refusal | False refusal (excl. Darija) | ar CR / FR | fr CR / FR | darija FR |
|---|---|---|---|---|---|---|
| 0.01 | 40% | 19% | 10% | 60% / 5% | 20% / 15% | 90% |
| 0.02 | 60% | 21% | 12% | 80% / 8% | 40% / 18% | 90% |
| **0.05** | **90%** | **27%** | **19%** | 80% / 10% | 100% / 28% | 90% |
| 0.1 | 90% | 33% | 26% | 80% / 18% | 100% / 35% | 90% |
| 0.2 (current) | 100% | 40% | 34% | 100% / 28% | 100% / 40% | 90% |
| 0.3 | 100% | 50% | 44% | 100% / 38% | 100% / 50% | 100% |

(CR = correct refusal on no-answer questions; FR = false refusal on answerable ones. There
are no Darija no-answer questions.)

- **Pick 0.05.** It is the lowest threshold with correct refusals at 90%. Compared with
  0.2, false refusals fall from 40% to 27% (34% to 19% outside Darija): 12 more questions
  answered, 11 of them with the expected article in the top 5.
- **The no-answer question 0.05 lets through is a scope question, not a score problem.**
  g096 ("أنا موظف في وزارة الصحة، كم يوما من العطلة السنوية يحق لي؟", annual leave for a
  civil servant) scores 0.166 on the Code du travail's annual-leave articles. The Code does
  not cover public servants, so the fix is a scope check (public sector → "not covered by
  the Code du travail"), not a higher threshold. With that check in place, 0.05 refuses
  10 of 10. This is also why Arabic correct refusal is 80% at 0.05: it is the same single
  question.
- **The cost of 0.05:** one more answer from the wrong article (g051, top score 0.110,
  expected 35 and 63, retrieved 67). g043 and g063 are wrong at 0.2 too.
- **Other no-answer scores:** 0.000–0.034, and they overlap the answerable questions'
  low scores (below). A score threshold alone cannot go much lower without answering
  out-of-scope questions. Add more no-answer questions, especially near-domain ones like
  g096, before fixing the value.

## 2. What the Darija lexicon fixes

`--include-unreviewed-lexicon` (all 46 entries; every Darija question gets rewritten):

| Darija (10 questions) | Without lexicon | With lexicon |
|---|---|---|
| Recall@5 | 50% | 80% |
| MRR | 0.383 | 0.517 |
| Dense recall@5 | 30% | 60% |
| Refused at 0.2 | 9 | 8 |
| Refused at 0.05 | 9 | 7 |
| Refused at 0.005 | 9 | 4 |

Overall recall@5 goes from 87% to 90%. The French and Arabic numbers do not change.

- **The lexicon fixes retrieval, not the score.** Three more questions get the expected
  article into the top 5 (g077, g081, g084) and g015 moves from rank 2 to 1; g078 drops
  from rank 1 to 4. Scores rise, but only g079 crosses 0.2 (0.001 → 0.340); the rest stay
  at 0.002–0.116. Word-for-word
  substitution leaves Darija syntax and the words outside the lexicon. The reranker
  scores the rewritten query, and it is still mostly Darija.
- **Not fixed:** g080 (paternity leave, "تزاد ليا ولد") and g083 (14-year-old working in a
  factory, "أربعطاش عام") still miss the article entirely, because their key terms are not
  in the lexicon.
- **Next step:** review the 46 entries ([REVIEW_TODO.md](REVIEW_TODO.md)); only reviewed entries are used
  outside provisional runs. Add the missing terms (births and paternity, spelled-out
  numbers such as أربعطاش). See fix 1 below for the score.

## 3. Remaining false refusals at 0.05, and the top fixes

24 of 90 answerable questions are still refused at 0.05 (22 with the lexicon):

| Cause | n | With lexicon |
|---|---|---|
| Darija question | 9 | 7 |
| Expected article in the top 5, top score below 0.05 | 10 | 10 |
| Expected article not in the top 5 | 4 | 4 |
| Refused after generation (citations) | 1 | 1 |

In order of expected gain:

1. **Rewrite Darija into MSA as a whole sentence before reranking** (with the LLM when one
   is configured, keeping the lexicon as the key-free fallback). Covers 7–9 questions.
   The lexicon run shows that retrieval is mostly there; what keeps the scores near zero
   is the Darija wording the reranker sees. Measure it as one more `--label` run.
2. **Condense long, scenario-style questions to the legal question before reranking.**
   Covers up to 10 questions. 7 of the 10 low-score questions already have the expected
   article at rank 1 (g005, g024, g028, g038, g059, g073, g075), but the reranker gives
   these situation-heavy questions ("Je suis RH et je prépare les plannings : …") 0.002–0.043.
   That is the same range as the no-answer questions, so no threshold can separate them.
   Two cheap things to measure first:
   - `RERANK_MAX_TOKENS=512` on these 10, since 256 tokens may cut the relevant part of
     the article.
   - Letting questions in a gray zone (about 0.005–0.05) through to the LLM, which can
     already refuse (`{"refuse": true}`). This can only be judged with a real model
     (phase 10), not the MockLLM.
3. **Review the golden labels of the 4 wrong-article questions before changing retrieval.**
   g021 (expected 16, retrieved 17: neighbouring CDD articles), g045 (370 vs 361), g046
   (395, prescription, vs 270) and g068 (362, payment in currency, vs 386). Some may have a
   second valid article. Where the label holds, the misses involve a legal concept the user
   doesn't name ("prescription" / التقادم, legal tender). A short legal-concept expansion
   in the lexicon is cheaper than retrieval changes.
4. **The one refusal after generation is a MockLLM artifact.** g001 (probation period,
   expected article 14 at rank 1, score 0.86) fails the citation check twice. Check which
   sentence the MockLLM quotes and why the check rejects it. It may be a citation-check
   bug that a real model would also hit.

Together, fixes 1 and 2 address 17–19 of the 24, if they work as the numbers suggest.
None of them changes the threshold, so the 0.05 choice stays valid. Re-run the sweep after
each fix, since better scores may allow a higher threshold for the same false-refusal rate.

## Not recommended

- **More reranked candidates.** 20 instead of 15 gives the same recall@5 (88%) and a
  slower rerank (median 7.9 s vs 7.1 s, p90 10.1 s vs 7.7 s; fp32 runs).
- **A per-language threshold.** With 5 no-answer questions per language there is not
  enough data to set one.

## Update: scope check, query rewriting, 115 questions (3 December 2026)

After the scope check (`8a9fb01`), the MockLLM quote fix for g001 (`7641cd0`), 15 more
no-answer close traps (g101–g115, so 25 no-answer questions in all) and query rewriting
(`4b920b3`). Reports in `docs/results/provisional/`: `eval-scope` (rewriting without
condensing), `eval-rewrite` (condensing on, the default) and `eval-rewrite-lexicon` (plus
all lexicon entries).

**Threshold: 0.05 is confirmed.** In all three runs it is the lowest threshold with correct
refusals at 90% or more. 0.02 gives 88%.

| Threshold | Correct refusal | False refusal (scope) | False refusal (rewrite) | ar CR / FR | fr CR / FR | darija CR / FR |
|---|---|---|---|---|---|---|
| 0.01 | 84% | 18% | 17% | 100% / 5% | 67% / 10% | 100% / 90% |
| 0.02 | 88% | 20% | 19% | 100% / 8% | 75% / 12% | 100% / 90% |
| **0.05** | **92%** | **26%** | **22%** | 100% / 10% | 83% / 18% | 100% / 90% |
| 0.1 | 92% | 32% | 26% | 100% / 10% | 83% / 25% | 100% / 90% |
| 0.2 | 92% | 39% | 33% | 100% / 20% | 83% / 32% | 100% / 90% |
| 0.3 | 92% | 49% | 44% | 100% / 28% | 83% / 48% | 100% / 100% |

(Per-language columns are from the rewrite run.)

- **The scope check does most of the work on the traps.** 15 of the 25 no-answer
  questions are refused by a strong out-of-scope match at any threshold (correct refusal
  is 60% even at threshold 0). Among them is g110 (top score 0.469), which no usable
  threshold would refuse. It caused no false refusal of an answerable question.
- **Two traps get through at every threshold up to 0.5:** g101 (maternity leave for a
  public-school teacher, 0.949 on article 152) and g111 (taxation of overtime, 0.517). They
  match the Code du travail on topic, and the scope terms miss them ("lycée public",
  "imposables"). The scope terms were written before g101–g115 and were not tuned on them.
  Adding terms now would tune them on the evaluation set, so new terms should be checked
  on a fresh set of traps.
- **g001 is fixed.** There are no refusals after generation any more.

**Query rewriting (mock).** Condensing long questions lowers false refusals at 0.05 from
26% to 22% (18% to 14% outside Darija), with correct refusals unchanged. The costs:
- the rerank p90 doubles (2.7 s to 5.5 s), because rewritten queries are reranked twice;
- Arabic MRR goes from 0.836 to 0.820;
- citation accuracy drops (ar 83% to 78%, fr 76% to 74%).

Condensing stays on by default (`REWRITE_CONDENSE`). The all-entries lexicon adds Darija
recall@5 50% to 80%, and Darija false refusals at 0.05 drop from 90% to 70%.

**Scope terms tuned for g101 and g111 (not held out).** I added "lycée public", "école
publique", "hôpital public" and similar terms (plus weak "enseignant"/"أستاذ") to
`fonction_publique`, and "imposable(s)", "imposition" and "exonéré(s)" to `fiscalite`. On the
`eval-scope` rows (condensing off, the default):

| | Correct refusal at 0.05 | g101–g115 | False refusal at 0.05 |
|---|---|---|---|
| Before (terms written before g101–g115) | 23/25 (92%) | 13/15 | 23/90 (26%) |
| After (tuned on g101 and g111) | 24/25 (96%) | 14/15 | 23/90 (26%) |

The "after" row is tuned on the evaluation set, so it is optimistic: the held-out figure is
the "before" one (13 of 15 new traps). g101 is now refused. g111 still gets through: it
scores 0.517 on the overtime articles, above `SCOPE_CONFIDENT_SCORE` (0.5), and the scope
check never overrides a confident in-scope hit. "imposé" was dropped because it matched the
verb in "m'impose" (g039, answerable).

## Update: four laws, deterministic int8 scores, 151 questions (3 December 2026)

After indexing law 09-08, decree 2-09-165 and the Code de la famille (2,218 chunks over
4 laws), with int8 pairs scored one at a time (batched scores varied by up to 0.126) and
27 no-answer questions. Report: `docs/results/provisional/eval-phase7.md`.

| Threshold | Correct refusal | False refusal | Excl. Darija | ar CR / FR | fr CR / FR | darija FR |
|---|---|---|---|---|---|---|
| 0.01 | 85% | 15% | 7% | 82% / 5% | 86% / 9% | 92% |
| 0.02 | 89% | 21% | 13% | 91% / 9% | 86% / 18% | 92% |
| **0.05** | **93%** | **26%** | **19%** | 91% / 11% | 93% / 27% | 92% |
| 0.1 | 93% | 35% | 29% | 91% / 21% | 93% / 38% | 92% |
| 0.2 | 93% | 44% | 39% | 91% / 32% | 93% / 46% | 92% |
| 0.3 | 93% | 52% | 47% | 91% / 39% | 93% / 55% | 100% |

**0.05 stays:** it is the lowest threshold with correct refusals at 90% or more (0.02 gives
89%). Recall@5 is 81% (ar 88%, fr 86%, Darija 25%); MRR 0.721; citation accuracy 73%.
The Code de la famille questions find their article in the top 5 for 13 of 21. The
remaining false refusals: Darija 11 (the family lexicon terms are unreviewed), a low score
on the correct article 17, the wrong article 4. Rerank median 2.7 s, p90 3.2 s.

## Retrieval-quality pass (3 December 2026)

**Rerank pool.** RRF buried chunks found by one retriever only (g149: dense rank 1, fused 22,
never reranked). Each BM25 and dense ranking's top 3 now also reach the reranker
(`RERANK_POOL_EXTRA=3`): recall@5 81% -> 82%, false refusals 26% -> 25%, correct refusals
unchanged, Code de la famille 67% -> 71%, rerank median +6%. Reports: `eval-phase7` (before)
and `eval-pool3` (after).

**Two-signal refusal: not kept.** Rule tested: refuse when the top rerank score < t1 AND
(top-1 dense cosine < t2 OR the top-1 BM25 and dense articles differ). Grid: t1 in
0.005-0.5, t2 in 0.30-0.90; the threshold pair is chosen for the lowest false-refusal rate
with correct refusals at 90% or more, then applied to held-out questions
(`scripts/analysis/two_signal_refusal.py`, cosines from `scripts/analysis/dense_cosines.py`).

| Rule | Fit on all 151 | Leave-one-out | 50/50 splits (153 of 200 feasible) |
|---|---|---|---|
| Rerank score only | t1 0.05: CR 93%, FR 25% | CR 89%, FR 25% | CR 82% (min 64%), FR 19% |
| Two signals | t1 0.05, t2 0.48: CR 93%, FR 25% | CR 85%, FR 25% | CR 79% (min 57%), FR 19% |

On all questions the grid finds the same operating point as the score alone; held out, the
extra signals lower correct refusals at the same false-refusal rate. The single threshold is
itself optimistic: expect about 82-89% correct refusals on new no-answer questions, not 93%.
More no-answer questions (27 today) would narrow that estimate.

**Citation accuracy (73-74%)** is the top-1 precision of retrieval: the MockLLM cites the
top-1 reranked article only. Of 92 citations, 67 are expected, 13 have the expected article
at rank 2-5 and 11 answer from a wrong top 5.

**Remaining Code de la famille misses** (6 of 21 after the pool change): vocabulary (g138
"se séparer à l'amiable" for divorce by consent; g142 أوصي read as guardianship), the
reranker preferring a neighbouring article (g131), g098 (dense rank 13, too deep for the
pool), and the two Darija questions (lexicon unreviewed).

## Quotes through lists (4 December 2026)

A quote whose lead sentence ends with a colon now runs through the list it announces
(article 14 used to stop at "est fixée à :", with no duration). Same settings and cached
candidates as `eval-pool3`; report `eval-quotes-list`. Only key-fact coverage moves:
41% -> 47% (ar 43% -> 49%, fr 38% -> 44%), on 7 questions (g001, g017, g020, g026, g072,
g085, g121). Recall@5, refusals and citation accuracy are unchanged, as expected: the
change is in what is quoted, not in what is retrieved or cited.

## Reviewed golden set (4 December 2026)

The golden set was AI-reviewed against the full text of every expected article (18 of 151
entries fixed, none rejected), and a human spot-checked 20 sampled entries (all 14 Darija
questions and 6 at random): 20/20 agreement, so those 20 are `reviewed` and the other 131
`ai-reviewed`. Details: [`results/review_report.md`](results/review_report.md). In the lexicon, a human decided the 7
uncertain terms (5 kept as reviewed, 2 deleted) and added الروتريت, the spelling of g108.

Run: `mlrag eval --min-status ai-reviewed`, same settings and cached candidates as
`eval-quotes-list`; report `docs/results/eval-ai-reviewed.md`, not provisional.

| | eval-quotes-list (drafts) | eval-ai-reviewed |
|---|---|---|
| Recall@5, hybrid + rerank | 82.3% (Darija 25%) | 83.1% (Darija 33%) |
| MRR | 0.731 | 0.745 |
| Multi-article questions, all articles in the top 5 | 41% of 22 | 42% of 24 |
| Correct refusals (fit / leave-one-out / 50-50 splits) | 93% / 89% / 82% | 93% / 89% / 82% |
| False refusals | 25% | 25% |
| Citation accuracy | 74.2% | 75.3% |
| Key-fact coverage | 47.2% | 46.8% |

Only one question retrieves differently: g084, whose Darija wording now names the employer
(الباطرون) instead of a line manager, finds article 40 (recall +1 question). The rest comes
from the corrected labels: 7 entries gained articles (g031 and g054 became multi-article),
so a few citations that were "wrong" now count as expected, and 17 entries have new or
reworded key facts (some now covered, such as g018 and g054; the new facts on g012, g020,
g031 and g139 are not yet quoted, hence the flat coverage). The refusal threshold (0.05)
and its held-out range are unchanged.

Next steps: human review of the remaining 131 golden entries and 58 lexicon terms (Darija
recall stays at 33% until more terms rewrite queries), and more no-answer questions to
narrow the 82-89% estimate.

## Gemini query rewriting: a near-threshold case (4 December 2026)

With Gemini rewriting Darija and Arabizi (provisional 30-question run, see `docs/RETRIEVAL.md`,
"Query rewriting"), one no-answer question gets through:

- **g103** (Darija: a municipal civil servant asks whether he may also work for a private
  company in the afternoons). The answer lies in the civil service statute, which is not in
  the corpus. The rewrite leads to labour code articles on working hours (195, 172, 208)
  with a top score of **0.059**, just over the 0.05 threshold. The lexicon rewriter scored
  it lower and refused it.

**Not acted on.** One question near the threshold is not a reason to move it: 0.05 was
chosen on 151 questions with a held-out check, and moving it for g103 would fit the
threshold to a single case. Keep g103 as a known near-threshold case.

The scope check should have caught it: the `fonction_publique` out-of-scope domain exists,
but it reads only the question as typed, and its terms miss the Darija wording
(`فالجماعة`, the commune; `كموظف`, "as an employee", where the prefix hides `موظف`).
Better fixes, in order: run the scope check on the MSA rewrite too (Gemini writes "الموظف
في الجماعة"), and only then consider new terms, keeping in mind that terms added after a
failing question are tuned on the evaluation set; re-run the threshold sweep once more
Darija and Arabizi no-answer questions exist.

## Gemini answers: prompt check on the sample questions (5 December 2026)

`LLM_PROVIDER=gemini GEMINI_ANSWER_MODEL=gemini-3.5-flash-lite mlrag samples`, answer
prompt v1, thinking budget 1024. `gemini-2.5-flash-lite` is closed to new API keys (HTTP 404
"no longer available to new users"); `gemini-3.5-flash-lite` is the replacement Google names.

- Five of the seven samples reach the model (the out-of-scope question is refused before,
  and the fault demo is answered by MockLLM). **5 calls, 5 accepted on the first attempt**,
  no retry and no refusal. Tokens: 6,004 prompt, 1,427 output, 6,128 thinking (about
  1,200 prompt and 1,300 thinking tokens per question).
- Every paragraph is a paraphrase backed by verbatim quotes of the excerpt that supports it:
  the paid-leave answer (4 paragraphs, articles 231, 232, 238, 240) cites a separate span for
  each figure (1.5 days, 2 days under 18, 30-day cap, 191 and 208 hours, 12 days minimum).
  On the article whose French text is outdated, each paragraph cites the Arabic and the
  French text, and the outdated-text warning is shown.
- Answer language followed the question (French, MSA for Arabic and Darija); no amount was
  computed.
- Fixed in the display, not in the answers: a paragraph citing one text twice showed
  `[1][1]`, and only the first quote of a text was printed. Key-fact coverage already read
  every quote. MockLLM output is unchanged (it cites each text once).

Faithfulness is checked by the judge (next step): citation enforcement proves each quote is
in the text, not that the paraphrase says what the quote says.

### Prompt v2 and the number check (5 December 2026)

Reading the v1 answers found two paragraphs saying more than their quotes, which citation
enforcement cannot see (every quote was in the text):

- Article 4: the paragraph also named the "secteurs à caractère traditionnel". The Arabic
  text does say it ("القطاعات التي تتميز بطابع تقليدي صرف"), but neither quote did.
- Article 240: "باتفاق الطرفين" (by agreement of the parties) was in no quote, and the
  quoted rule's condition "يتخللها يومان من أيام الراحة الأسبوعية" was dropped.

Changes: prompt v2 (every rule, condition, number and exception a paragraph states must be
in that paragraph's quotes, quoting longer spans when needed; with an outdated French text,
statements rest on the Arabic text), and a new enforcement rule: every number a paragraph
states, in digits or in French or Arabic words, must be stated by its quotes (or be an
article or law number), else the answer is retried with the reason.

Re-run of the five samples with v2: 5 calls, 5 accepted on the first attempt (6,409 prompt,
1,387 output, 5,082 thinking tokens). Article 4 is now answered from the Arabic text alone,
with three paragraphs each backed by a full quoted passage (including the list of the three
exclusion conditions). The paid-leave answer keeps two paragraphs (articles 231 and 232),
each quoting the whole rule with its conditions; the tangential articles 238 and 240 are no
longer used. One shortening remains in the paraphrase of article 232 ("five years", where the
text says "continuous or not"), which loosens nothing; the judge is there for such cases.
MockLLM answers are unchanged.

## Gemini answers on the full golden set (5 December 2026)

Flash-Lite (`gemini-3.5-flash-lite`, prompt v2) on all 151 questions, and a 20-question spot
check with `gemini-2.5-flash`: [compare-mock-gemini.md](results/compare-mock-gemini.md).
Same retrieval as MockLLM. Flash-Lite raises key-fact coverage from 38% to 56% and citation
accuracy from 74% to 79%, refuses all 27 no-answer questions (MockLLM 25), and refuses 9 more
answerable ones (29 against 20): 5 where the expected article was not retrieved (a correct
refusal of a wrong-article answer), 3 Arabic family-code questions to read with the judge,
and one citation failure. 114 calls, no daily limit reached. Two false catches of the number
check (g090, g138) were found in this run and fixed; the re-runs used the cache.

## Answer judge: prompt v1 to v2 (6 December 2026)

Judge: Groq `openai/gpt-oss-120b` (another family than the Gemini answers), on the MockLLM
and Flash-Lite answers of the full golden set and the v1 article 4 sample.

**What v1 got wrong.** v1 marked 10 MockLLM answers unfaithful (91% faithful). Every one is
a false catch: a MockLLM paragraph is "Selon l'article N … : «quote»", nothing but its own
quote. The judge's stated reasons were omissions or relevance, not additions: the quote stops
mid-sentence (g010, g022, g027: "does not state the 4-day entitlement"), misses a key fact
(g013, g037, g039, g048, g050, g051) or comes from the wrong article (g142, a minor's
property, for a question on bequests to an heir). v1 mixed faithfulness with completeness,
which it also judges separately.

**v2.** Support is about what a paragraph *says*: a paragraph that repeats or translates its
quotes is supported even when the quote is cut short, off the question, from the wrong
article or missing a key fact (those count against `complete`); naming the article is not a
statement; `unsupported` lists only things the paragraph says. The key facts are now shown
after the answer, so they are not read before the paragraphs.

**Trial set (prompt design).** v2 was written and checked on the 25 answers v1 marked
unfaithful (`data/eval/judge_v2_trial.txt`): 10 MockLLM, 14 Flash-Lite, the v1 article 4
sample.

| | v1 unfaithful | v2 unfaithful |
|---|---|---|
| MockLLM (all verbatim quotes) | 10 | 1 (g022, still a false catch) |
| Flash-Lite | 14 | 9 |
| v1 article 4 sample | 1 | 1 |

The flags v2 keeps name a statement, e.g. "sauf dispositions plus favorables" added (g087),
the six-month condition dropped (g081), "دون موافقة زوجها" added (g147), and, on the known
case, the "secteurs à caractère traditionnel" that no quote carried. Whether those are right
is what the human labels will say; this table only shows that the v1 failure mode is mostly
gone. Because v2 was tuned on these 25 answers, they are excluded from the calibration draw;
the article 4 sample is kept as a known case, flagged `known_case` in the key and scored
apart from the agreement figures.

**v2 run.** [judge.md](results/judge.md), all 203 answers judged, none failed. Groq's free
tier allows 200K tokens per rolling 24 hours, so the run was spread over the day: a partial report
(195/203, written from the cache with `mlrag judge --cache-only`) was used to draw the
calibration sample, and the last 8 Flash-Lite answers (g139 to g149) were judged on
6 December at 20:30 UTC, all faithful. The sample does not change: it was drawn from
answers that already had their v2 verdict.

| | Faithful v1 | Faithful v2 | Complete v1 | Complete v2 |
|---|---|---|---|---|
| MockLLM (106) | 96 (91%) | 105 (99%) | 39/104 | 40/104 |
| Flash-Lite (95 judged by v1, 96 by v2) | 81/95 (85%) | 83/96 (86%) | 68/95 | 68/96 |

On the 177 answers judged by both versions outside the trial set, v1 flagged none and v2
flags 3 Flash-Lite answers, all with a named addition; v2 also judges g014 (a v1 parse
failure) and flags it. Completeness is nearly unchanged (one answer each way), so moving
omissions out of `supported` did not move them into `complete` wholesale.

**Calibration sample.** `mlrag judge-calibration --known gemini-3.5-flash-lite-v1:sample-art4
--exclude-file data/eval/judge_v2_trial.txt`: 30 rows (Flash-Lite 16, MockLLM 13, the known
article 4 case 1), drawn only from answers with a v2 verdict, none from the trial set; at
least 3 of the 29 counted rows judged unfaithful. Agreement is to be computed on the 29;
the known case is reported on its own. To keep the labels blind, `docs/results/judge.md`
(which lists the unfaithful answers) should not be read before labelling.

## AI-labeled calibration (Claude annotator vs gpt-oss-120b judge) (6 December 2026)

**Not a human calibration.** The 30 rows were labelled by Claude (Opus 5.5) acting as an
annotator, with the rule: faithful only if every rule, number, condition, exception and
scope a paragraph states is in that paragraph's own quotes (a dropped condition that changes
how the rule reads is a no; a verbatim quote is faithful); complete only if every key fact is
stated in the answer (quotes included). Full article texts were read for the doubtful rows.
Report: [judge-calibration.md](results/judge-calibration.md) (`mlrag judge-agreement`).

| Label (29 counted rows) | Agreement | Cohen's kappa |
|---|---|---|
| faithful | 26/29 (90%) | 0.51 |
| complete | 28/29 (97%) | 0.93 |

Known case (v1 article 4 answer, not counted): annotator and judge both say unfaithful, for
the same addition ("secteurs à caractère traditionnel").

**Faithful.** The annotator marked 4 of 29 counted rows unfaithful, the judge 3; they agree
on 2 (a dropped 15-day deadline; a court ruling and its precondition not in the quote). All
3 disagreements are the same borderline pattern: a paragraph that restates an article's
unquoted introduction around a quoted list item or fragment. The annotator called it
unsupported when it carried a scope or basis ("pour un CDI", "per year or fraction of
effective work": g001, g082) and supported when it was framing only ("lors de la comparution
des parties": g138); the judge did the opposite on all three. So the judge is not consistent
on this pattern either, and the disagreement is as much about where the rule draws the line
as about the judge. With only 4 annotator "no" rows, kappa moves a lot with one row.

**Complete.** One disagreement, a judge error: for g119 (MockLLM, verbatim article 10 of
law 09-08 on direct marketing without consent), the judge says the quote "grants the right
to refuse processing for profiling", which it does not; the key fact (right to object) is
not stated.

**Caveats.** (1) The annotator is an AI model, and the same model wrote judge prompt v2, so
both may share framing; agreement may be inflated. (2) The annotator was not fully blind:
earlier in the session it had seen judge outputs, including the ids of the 4 answers v2
flags outside the trial set (not their questions; the CSV shows no ids). The key file, the
report and the cache were not opened before the 30 labels were saved. (3) 29 rows; no
confidence intervals.

**Decision.** The README gate (agreement at least 90% and kappa at least 0.6 on both
labels) is not met for faithful (kappa 0.51), so no judge figures go into the README.
Next: settle the annotation rule for unquoted introductions (the generator's prompt v2
already requires such content to be quoted, which argues for "unsupported"), state it in
the judge prompt, and have the sample labelled by a person.

## Unquoted article context: judge v3, answer prompt v3 (6 December 2026)

**Rule (decided after the AI-labeled calibration).** Context taken from an article but not
quoted (typically its opening sentence, when only a list item or a fragment is quoted) makes
a paragraph unsupported when it adds or changes who the rule applies to, when it applies, its
scope or a condition ("pour un CDI", "par année de travail effectif"); scene-setting that
changes no element of the rule is fine. Written into judge prompt v3 (one example of each)
and into the annotation rules in [EVAL.md](EVAL.md#annotation-rules).

**Labels re-applied to the 3 disagreement rows.**

| Row | Answer | Before | After | Why |
|---|---|---|---|---|
| 13 | g001 (Flash-Lite) | no | no | "pour un contrat à durée indéterminée": a scope |
| 15 | g138 (Flash-Lite) | yes (doubtful) | **no** | "lors de la comparution des parties": says when the conciliation measures apply |
| 19 | g082 (Flash-Lite) | no | no | "par année ou fraction d'année de travail effectif": the basis of the indemnity |

Not re-labelled, open for a decision: row 8 (`loi-09-08` article 19), whose paragraph names
the issuer ("la Commission nationale délivre") that the quoted fragment ("dans un délai de
24 heures … un récépissé") does not; it may count as "who".

**Judge v3 on the 30 calibration rows:** not run yet. Groq's daily token limit was used up
by the end of the v2 run; it frees about 14:00 UTC on 7 December. `mlrag judge --only
samples/judge_calibration.key.json --out docs/results/judge-v3-calibration`, then
`mlrag judge-agreement --verdicts docs/results/judge-v3-calibration.json`.

**Confirmation sample (drawn, not labelled).** Because v3 was written on the 30-row sample,
10 fresh answers were drawn (`samples/judge_confirm.csv`, 5 Flash-Lite, 5 MockLLM),
excluding the 30 rows, the v2 trial set and the 3 ids the annotator had seen flagged
(g012, g055, g014). Those were the only v2-flagged answers left, so no minimum of
unfaithful rows could be set for this draw. It is to be labelled by a fresh session given
only the annotation rules; pass bar on the 29 + 10 rows combined: agreement at least 90%
and kappa at least 0.6 on both labels. Only then: re-judge all 203 with v3 and update the
README with the label "AI-labeled calibration".

**Answer prompt v3 (generator side).** Rule 7 now says: when a paragraph uses the article's
opening sentence or another part of the excerpt to say who the rule applies to, when, its
scope or a condition, quote that sentence too (a second citation of the same excerpt when
the passages are not contiguous). Tested on `data/eval/samples.yaml` only with
Flash-Lite (6 Gemini calls):

- The paid-leave answer now quotes article 231 from its opening sentence through the list
  ("يستحق كل أجير، قضى ستة أشهر متصلة …" with the two items), as intended. Its paragraph
  still leaves out "في نفس المقاولة أو لدى نفس المشغل" and the "more favourable provisions"
  clause, and the article 232 paragraph drops "كاملة": dropped conditions the rule change
  does not address (the judge should catch them).
- Weekly hours (French, Darija) and the minimum working age: unchanged, accepted first try.
- **Regression: the article 4 question is now refused** (v2 answered it on the first
  attempt): attempt 1 invented an Arabic quote, attempt 2 cited the outdated French text
  alone. Temperature is 0 but thinking output is not fully deterministic, so one sample
  cannot tell noise from the prompt; to check on more questions before relying on v3.
- Out-of-scope and fault-mode samples: refused as before.

**Decisions (7 December 2026).** Row 8 re-labelled **no**: naming the issuer ("la Commission
nationale") is a "who" element the quoted fragment does not carry. Answer prompt v2 stays the
default; v3 is opt-in (`ANSWER_PROMPT=v3`) until it is tested on 15 to 20 new non-golden
questions.

## Judge v3 agreement: gate not met (7 December 2026)

Judge `groq:openai/gpt-oss-120b:v3` on the 30 calibration rows
([judge-v3-calibration](results/judge-v3-calibration.md)) and the 10 confirmation rows
([judge-v3-confirm](results/judge-v3-confirm.md)), scored against the AI labels (calibration
rows re-labelled under the 7 December rule). Reports:
[calibration](results/judge-v3-agreement-calibration.md),
[confirmation](results/judge-v3-agreement-confirm.md).

| Set | Rows | Faithful agreement | Faithful kappa | Complete agreement | Complete kappa |
|---|---|---|---|---|---|
| Calibration | 29 | 26/29 (89.7%) | 0.61 | 28/29 (96.6%) | 0.93 |
| Confirmation | 10 | 9/10 (90.0%) | 0.00 | 10/10 (100%) | 1.00 |
| **Combined** | **39** | **35/39 (89.7%)** | **0.54** | **38/39 (97.4%)** | **0.95** |

The CLI prints the calibration faithful agreement rounded to "90%"; it is 26/29 = 89.7%.
Confirmation faithful kappa is 0 because the annotator marked all 10 rows faithful (no
"no" rows), so a single judge "no" puts kappa at 0.

Known case (v1 article 4 answer, not counted): annotator and judge both say unfaithful
(judge: "les relations dans les secteurs à caractère traditionnel"); complete yes/yes.

**Disagreements (annotator / judge).**

| Set, row | Answer | Label | Annotator | Judge |
|---|---|---|---|---|
| Cal. 8 | g122 (Flash-Lite) | faithful | no: names the issuer "la Commission nationale", which the quoted fragment does not ("who") | yes: "reprend exactement la règle citée sans ajouter d'élément" |
| Cal. 15 | g138 (Flash-Lite) | faithful | no: "lors de la comparution des parties" (unquoted art. 82 opening) says when | yes: "faithfully reflect the quoted legal text" |
| Cal. 19 | g082 (Flash-Lite) | faithful | no: "عن كل سنة أو جزء من السنة من الشغل الفعلي" (unquoted art. 53 opening) is the basis of the indemnity | yes: "accurately reflect the quoted legal provisions" |
| Conf. 3 | g066 (Flash-Lite) | faithful | yes: narrows the quoted list to industrial firms, matching the question, adds no condition | no: "applies only to industrial companies; singular committee; … singular medical service" |
| Cal. 27 | g119 (MockLLM) | complete | no: verbatim art. 10 (no direct marketing without consent) does not state the right to object | yes: "prior consent … satisfying the key fact about the right to refuse" |

**Reading.** The 3 calibration faithful misses are the rows the v3 rule was written for:
judge v3 still accepts unquoted article context that sets who/when/basis, even with the rule
and examples in the prompt. Confirmation row 3 is the opposite direction: the judge flags a
scope narrowing the annotator accepted because the question asked about industrial firms.
The complete label is stable (the one miss is the g119 judge error already seen with v2).

**Decision.** The gate (agreement at least 90% and kappa at least 0.6 on both labels, 39
rows combined) is not met for faithful (89.7%, kappa 0.54). No re-judge of the 203 answers,
no README update. Same caveats as the v2 calibration (AI annotator; 39 rows; no confidence
intervals); the confirmation set has no annotator "no" row, so it cannot test the faithful
"no" side.

**Generator to-do.**

- Confirmation row 5 (`mock:g087`, art. 231 FR): the MockLLM quote is cut mid-sentence
  after "à" ("… chez le même employeur, à"). The sentence is exactly 40 words there, the cap
  in `first_sentence` (`generate/llm.py`), so the cap probably cuts the sentence before the
  list it announces. The answer then misses key fact 2 (un jour et demi par mois).

## Latency pass: thinking, rerank passes, parallel retrieval, script check (7 December 2026)

Goal: French/Arabic at most 5 s median and Darija/Arabizi at most 10 s, Gemini healthy.
Guard: the three-way outcome on the golden set (151 questions, AI-reviewed and up, Gemini
answers) may not get worse by more than one question. Each change has its own setting.
Reports were written to a scratch folder (not committed); the numbers are below.

Profile (cold caches, one FR and one Darija question, 3 runs; Gemini was returning 503s):
reranking 2.5 s (FR, 15+ chunks, one pass) and 6.5-7.5 s (Darija, two passes over a larger
pool); query embedding 0.15-0.3 s; BM25 and dense under 0.1 s; Gemini rewrite 1.3 s; Gemini
answer 5-23 s (8-11 s with thinking on).

| Change | Setting | Guard (correct / wrong / refused of 124; no-answer refused of 27) | Decision |
|---|---|---|---|
| Baseline (answer thinking 1024) | | 90 / 6 / 28; 27 | |
| Script check (rule 8 of citation enforcement) | always on | 90 / 6 / 28; 27 (g042 retried, still correct) | adopted |
| Answer thinking 0 | `GEMINI_ANSWER_THINKING_BUDGET=0` | HTTP 400: gemini-3.5-flash-lite refuses 0 | not possible |
| Answer thinking 256 (no check) | `GEMINI_ANSWER_THINKING_BUDGET=256` | 87 / 8 / 29; 27 | rejected |
| Rewriter thinking 0 | `GEMINI_REWRITE_THINKING_BUDGET=0` | 89 / 6 / 29; 27 (g083 Darija: correct to rephrase) | adopted (within the guard) |
| Rerank Darija once (8 Dec, with rewriter thinking 0) | `RERANK_QUERY=msa` | 88 / 7 / 29; 27 (g078 Darija: correct to wrong; g083 as above); Darija recall@5 92% to 83% | rejected (2 worse than the baseline) |
| Adaptive rerank (10 when BM25 and dense share the top 3) | `RERANK_CANDIDATES_AGREE=10` | never fires: 0 of 477 cached candidate sets share the top 3 (top 1: 43) | not adopted (off) |
| Parallel rewrite and first search | `PARALLEL_RETRIEVAL=true` | identical candidates (tested) | adopted |
| Articles found shown first | `SOURCES_FIRST=true` | no effect on answers | adopted |
| Answer timeout 30 to 15 s | `GEMINI_ANSWER_TIMEOUT=15` | 1 of 81 cached answer calls took over 15 s (p99 12 s) | adopted |

**Thinking.** With budget 1024, gemini-3.5-flash-lite thinks about 2,300 tokens and an
answer call takes 8-11 s; with any budget of 256 or less it reports 0 thinking tokens and
takes 1-9 s (overloaded API). Without thinking it cited the wrong excerpt more often (g069:
art. 392 instead of 385; g070: art. 552 instead of 551) and failed citations twice on g004,
g084 and g139. On samples.yaml it also wrote Thai letters into an Arabic answer ("قبل
أنบลبلغوا"). Answer thinking stays at 1024.

**Script check.** Outside its quotes, a French paragraph may use only Latin letters, an
Arabic one Arabic letters plus Latin (French names); digits, punctuation and symbols are free.
Anything else is a violation, retried once, then refused. On the baseline answers it flags
one paragraph of 143: g042, a French answer with Arabic words in its prose, which the retry
fixes.

**Adaptive rerank.** BM25 alone has 35% recall@5, so its top 3 never matches the dense top 3;
the rule would save nothing. Fewer candidates for every question was not tried (not in the
plan): the 10 and 12 candidate reports (`eval-full-space10`, `space12`) lose recall@5 (84%,
85% against 88%).

**Target.** French/Arabic at 5 s is out of reach with thinking on: reranking 15 chunks costs
about 2.5-3.3 s on this machine and a Gemini answer about 4 s (median of the cached answer
calls, 4.3 s). Darija gains come from the rerank (one pass) and the rewrite (no thinking, and
the first search runs meanwhile); both wait for the end-to-end measurement.

**End-to-end (8 December).** One rerank pass for Darija (`RERANK_QUERY=msa`) failed the
guard (table above), so Darija keeps two passes. Measured end to end
([results/latency-gemini.md](results/latency-gemini.md), 5 runs, Gemini overloaded again):
Darija and Arabizi answered 21.1 s to 14.2 s median (the rewrite wait is 0.8 s); French and
Arabic answered 9.3 s to 9.7 s, refused before the model 2.5 s to 3.4 s, within the run-to-run
spread of reranking on this machine (2.0-4.0 s median per run). The 5 s and 10 s targets are
not met on the full answer; the articles found are shown after 3.7 s (French, Arabic) and
9.9 s (Darija) with `SOURCES_FIRST`. `SOURCES_FIRST` and `PARALLEL_RETRIEVAL` off gave the
same reranking times (one run, 3.4 s median), so neither slows retrieval down.
