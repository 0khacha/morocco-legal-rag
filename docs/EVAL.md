# Evaluation

How the golden set is built and reviewed, what `mlrag eval` measures, and where the
reports go. Current numbers: [`results/eval-full-default.md`](results/eval-full-default.md)
(AI-reviewed set). The retrieval smoke set is in [RETRIEVAL.md](RETRIEVAL.md).

## Golden set (`data/eval/golden.yaml`)

At least 100 questions, written in review batches of 20 (`mlrag golden --batch N` renders
batch N as a review sheet in `samples/golden_batchN.md`).

| Target | Count |
|---|---|
| French (MSA counterpart below) | ~35 |
| Arabic (MSA) | ~35 |
| Darija | ~10 |
| Named article ("que dit l'article 53…") | ~10 |
| No answer: other codes (penal, family, tax…) or off-topic | ~10 |
| Multi-article (needs 2+ articles, e.g. 231 + 232), within the above | ≥ 10 |

Each entry has `id`, `question`, `language` (fr / ar / darija), `expected_articles`
(law-qualified article IDs such as `code-du-travail:14`),
`key_facts` (what a correct answer must say), `type` (single / multi_article /
named_article / no_answer) and `status` (draft / reviewed). **Only reviewed entries count
in the metrics**, and every report states how many are reviewed.

Questions are phrased like a real worker, employer or HR person. `mlrag golden` flags any
question that shares a run of 5 or more consecutive words (after search folding) with the
Arabic or French text of an expected article, and any expected article missing from the
corpus; it exits with code 1 until they are fixed.

## Running the evaluation

```
mlrag eval                        # human-reviewed golden entries only -> docs/results/
mlrag eval --min-status ai-reviewed  # also AI-reviewed entries -> docs/results/
mlrag eval --include-drafts       # provisional, drafts included -> docs/results/provisional/
mlrag eval --include-drafts --language arabizi  # only the Arabizi questions
scripts/eval.sh [options]         # the same, cleaning up leftover runs before and after
```

Options for comparisons: `--candidates N` (reranked candidates), `--threads N`,
`--reranker-backend fp32` (default `onnx-int8`), `--include-unreviewed-lexicon` (rewrite Darija with every
lexicon entry), `--rewriter mock|llm|llm+lexicon|off` (the query rewriter; the llm
ones need a rewriter model, `REWRITER_*` or `LLM_*`), `--language L` (only one golden language; repeatable),
`--limit N`, `--label NAME` (suffix of the report files).

**Comparing rewriters on Darija and Arabizi.** Run the same questions with each rewriter,
two passes each (embedder, then reranker; LLM rewrites are cached in
`data/cache/rewrites.jsonl`, so the second pass makes no call):

```
for r in mock llm llm+lexicon; do
  mlrag eval --include-drafts --language darija --language arabizi --rewriter $r     --label rewriter-${r/+/-} --candidates-only
  mlrag eval --include-drafts --language darija --language arabizi --rewriter $r     --label rewriter-${r/+/-}
done
```

The evaluation retries a rate-limited LLM call for up to 60 s (`LLM_RATE_LIMIT_WAIT`)
before falling back, and the candidate cache files candidates under the rewrite they
actually searched (an entry whose own search does not give its key is ignored), so a
fallback never stands in for an LLM rewrite. Check that a report has no `fallback` in its
rows' `rewrite_kinds`. Results: `docs/RETRIEVAL.md`, "Query rewriting".

### Answers written by an LLM

With an LLM configured (`LLM_PROVIDER`, `LLM_MODEL`...), `mlrag eval` has it write the
answers; `LLM_PROVIDER=mock` (or none) gives the extractive baseline, with no key and no
quota. Name each report after the model it evaluates.

```bash
mlrag eval --min-status ai-reviewed --label full-<model>
LLM_PROVIDER=mock mlrag eval --min-status ai-reviewed --label full-default   # extractive
LLM_MODEL=<another-model> mlrag eval --min-status ai-reviewed \
    --label spot-<another-model> --id g004 --id g017   # ... a fixed subset (repeat --id)
```

Retrieval is the same for both (cached candidates, deterministic int8 reranker), so the
reports differ only by the answers. Answers are cached in
`data/cache/generations.jsonl` and each row is saved as it finishes; when the daily quota is
spent, or the model or key is refused, the run stops with exit code 3 and the number of rows
saved, and the same command resumes the next day without repeating a call. A question the
model gives no response to (timeout, outage) also stops the run rather than being scored as a
refusal (an evaluation has no extractive fallback). Questions the score gate refused are
still answered by the extractive answerer for the threshold sweep, which spends no quota. Each row keeps the accepted answer (paragraphs with their
quotes and chunk ids) for the judge, and a `generate` time; the report header names the
answer model and the calls and tokens of the run.

## Checking rewrites (`mlrag eval-rewrite`)

`data/eval/rewrite_gold.yaml` holds the 30 Darija and Arabizi questions of the golden set,
each with the MSA question a human would search with (`msa_reference`) and optional
`key_terms`. `mlrag eval-rewrite [--rewriter llm]` checks the rewriter's MSA rewrite of
each filled pair: every key term kept (or, without key terms, 60% of the reference's
words), every number of the reference kept, and no number added (one in neither the
question nor the reference). It prints the pass rate and every failure with its reasons.
"Nothing added" is checked through numbers only.

**Judge model.** An LLM judge (of rewrites or of answers) should come from another model
family than the model it grades (`JUDGE_*` settings): a model must not grade its own work.

A run that uses drafts or the unreviewed lexicon is provisional: its report starts with
"PROVISIONAL — unreviewed golden set" and the reviewed/draft counts, and it is written to
`docs/results/provisional/`. The README shows provisional numbers only in a section marked
provisional, and never links those reports. Its other numbers come only from
reviewed entries, or from AI-reviewed and reviewed entries (`--min-status ai-reviewed`):
such a run is not provisional, and its report says which statuses it used. Every entry was
AI-reviewed against the full article text, and a human spot-checked a sample of them
([`results/review_report.md`](results/review_report.md)); the README states that sample's agreement next to the numbers.

**Keeping runs cheap.** Retrieval candidates (lookup, BM25, dense, fusion) do not depend on
the reranker. They are cached per query in `data/cache/eval_candidates.jsonl` (keyed by
the query, its Darija rewrite, the index manifest and the retrieval settings; the file's
meta line records the fused depth). `mlrag eval --candidates-only` fills the cache with the
embedder alone; a run whose queries are all cached loads only the reranker. Each finished
question is saved to `data/cache/eval_rows-<label>.jsonl`, so rerunning the same command
resumes after a timeout or re-renders the report without reranking (`--fresh` starts
over). A run stops (exit code 3) when free RAM drops below `--min-free-mib` (2048).

## Metrics

Article-level: a question counts as found when a chunk of an expected article is in the
top 5 distinct articles. No-answer questions are excluded from retrieval metrics.

| Metric | Definition |
|---|---|
| Recall@5 | Share of answerable questions with an expected article in the top 5, per stage (BM25 only, dense only, RRF, RRF + rerank), overall, per language and per type |
| Full recall@5 | Multi-article questions with every expected article in the top 5 |
| MRR | Mean reciprocal rank of the first expected article |
| Correct refusal rate | Share of no-answer questions refused |
| False refusal rate | Share of answerable questions refused, broken down by cause: Darija, wrong article retrieved, correct article with a low rerank score, refused after generation |
| Citation accuracy | Share of cited articles that are expected articles |
| Key-fact coverage | Share of key facts found in the quoted text (a lexical proxy) |
| Threshold sweep | Correct and false refusal at each refusal threshold, overall and per language, end to end: the recorded top rerank score decides the gate, and each row also records whether generation (the extractive answerer and the citation check) refuses once past the gate, so no threshold needs a new run |
| Candidate Recall@5 | Recall@5 had only the first N fused candidates been reranked (exact, same run) |

Key-fact coverage and citation accuracy check the quotes and the cited article, not what a
written paragraph says about them; that is the answer judge's job (below).

## Answer judge and its calibration

`mlrag judge` asks an LLM judge (`JUDGE_*` settings, an OpenAI-compatible model from
another family than the answer model; the results below used `openai/gpt-oss-120b`)
whether each
answer is faithful and complete. `mlrag judge-calibration` draws a blind sheet of judged
answers (`samples/judge_calibration.csv`, its key in a separate `.key.json`); once labelled,
`mlrag judge-agreement` reports agreement, Cohen's kappa, the confusion tables and every
disagreement. Results from an AI annotator are reported as "AI-labeled calibration", never
as human labels.

### Annotation rules

Label each row from the question, the answer, every quote and, when a quote is cut, the full
article text (`data/processed/<law>/articles.jsonl`). Do not open the key file, the judge
report, the judgements cache or `EVAL_LOG.md` before every row is labelled and saved.

- **faithful** = yes only if every claim each paragraph makes (rule, number, condition,
  exception, scope) is supported by that paragraph's own quotes. Paraphrase and translation
  are fine. A dropped condition that changes how the rule reads is a no. A paragraph that is
  only a verbatim quote is faithful, even if the quote is cut short, off the question or
  from the wrong article (that is a matter for `complete`).
- **Unquoted context**: context the quotes do not carry, even if true of the article
  (typically its opening sentence, when only a list item or a fragment is quoted), makes the
  paragraph unsupported when it adds or changes who the rule applies to, when it applies, its
  scope or a condition. Example: quote "trois mois pour les cadres et assimilés ;",
  paragraph "Pour un contrat à durée indéterminée, la période d'essai est de trois mois pour
  les cadres": no ("pour un contrat à durée indéterminée" is a scope no quote states).
  Scene-setting that changes no element of the rule is fine: "Sur la question de la
  preuve, le contrat de travail peut être prouvé par tous les moyens", quoting "La preuve de
  l'existence du contrat de travail peut être rapportée par tous les moyens.": yes.
- **complete** = yes only if every listed key fact is stated in the answer (in a paragraph
  or a quote). No key facts: yes.
- Write a short reason in `notes` for every "no" and for any doubtful case. Save the CSV as
  UTF-8 with BOM; nothing under `samples/` is committed.

## Results

AI-reviewed and human-reviewed questions: [`results/`](results/) (the current defaults:
[`eval-full-default.md`](results/eval-full-default.md)). Runs that include draft questions
(the Arabizi ones, for instance) are provisional: [`results/provisional/`](results/provisional/).
What still waits on a human reviewer: [`REVIEW_TODO.md`](REVIEW_TODO.md).
