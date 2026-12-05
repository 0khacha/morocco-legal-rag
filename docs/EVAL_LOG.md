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
