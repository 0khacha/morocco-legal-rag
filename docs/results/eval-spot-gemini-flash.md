# Evaluation (spot-gemini-flash)

2026-12-05T21:43:17+00:00. Golden set: 20 reviewed, 131 AI-reviewed, 16 other; 20 used (AI-reviewed and human-reviewed; 19 answerable, 1 no-answer).
Embedder `BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181`, reranker `BAAI/bge-reranker-v2-m3@953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e+onnx-int8` (15 candidates, 256 tokens, 8 threads), top 5, refusal threshold 0.05, scope check e45244de1d30@0.5, answers: `gemini:gemini-2.5-flash:v2`. Darija lexicon: 64 of 64 entries reviewed. Peak RAM 1,210 MiB. Answer model in this run: 20 Gemini calls (0 retries after a rate limit, 0 failed), 0 cache hits; tokens: 27012 prompt, 3375 output, 0 thinking. Candidate cache: 20 reused, 0 computed.

## Retrieval (answerable questions)

| Retriever | Recall@5 |
|---|---|
| BM25 only | 42% |
| Dense only | 74% |
| Hybrid (RRF) | 79% |
| Hybrid + rerank | 89% |

MRR (final) 0.853; all expected articles in the top 5 for multi-article questions: 100% of 1.

## By language

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| ar | 10 | 89% | 33% | 44% | 0.800 | 100% | 11% | 89% | 75% |
| darija | 2 | 100% | 50% | 100% | 1.000 | - | 0% | 100% | 67% |
| fr | 8 | 88% | 50% | 100% | 0.875 | - | 0% | 88% | 53% |

## By type

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| multi_article | 1 | 100% | 0% | 100% | 1.000 | - | 0% | 100% | 33% |
| named_article | 3 | 100% | 100% | 33% | 1.000 | - | 0% | 100% | 60% |
| no_answer | 1 | - | - | - | - | 100% | - | - | - |
| single | 15 | 87% | 33% | 80% | 0.813 | - | 7% | 87% | 69% |

## By law (the law of the expected articles; none = no-answer)

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| code-de-la-famille | 3 | 33% | 0% | 67% | 0.333 | - | 33% | 50% | 33% |
| code-du-travail | 13 | 100% | 62% | 69% | 0.938 | - | 0% | 100% | 69% |
| decret-2-09-165 | 1 | 100% | 0% | 100% | 1.000 | - | 0% | 100% | 67% |
| loi-09-08 | 2 | 100% | 0% | 100% | 1.000 | - | 0% | 67% | 50% |
| none | 1 | - | - | - | - | 100% | - | - | - |

## Answers

Correct refusal rate (no-answer questions refused): 100%. False refusal rate (answerable questions refused): 5%. Refusals by kind: model_refused 2.
Citation accuracy (cited articles that are expected): 89%. Key-fact coverage (lexical proxy on the printed quotes): 65%.

The MockLLM cites one article, the top-1 reranked one, so citation accuracy here is the top-1 precision of retrieval. Of 19 cited articles, 17 are expected; 1 are not but the expected article is at rank 2-5 (a model choosing among the excerpts could cite it); 1 answer from a wrong top 5.

## False refusals

1 of 19 answerable questions refused.

| Cause | n |
|---|---|
| expected article not in the top 5 (wrong article retrieved) | 1 |

By language: ar 1. By type: single 1. By language and cause: ar/wrong_article 1.

Worst (lowest score of an expected article; '-' = not reranked):

| id | lang | question | expected (best score) | cause | top 3 reranked (article: score) |
|---|---|---|---|---|---|
| g142 | ar | هل يجوز لي أن أوصي لابني الأكبر بجزء من أملاكي؟ | code-de-la-famille:280 (0.015) | wrong_article | code-de-la-famille:226: 0.064; code-de-la-famille:237: 0.059; code-de-la-famille:238: 0.056 |

Worst outside Darija:

| id | lang | question | expected (best score) | cause | top 3 reranked (article: score) |
|---|---|---|---|---|---|
| g142 | ar | هل يجوز لي أن أوصي لابني الأكبر بجزء من أملاكي؟ | code-de-la-famille:280 (0.015) | wrong_article | code-de-la-famille:226: 0.064; code-de-la-famille:237: 0.059; code-de-la-famille:238: 0.056 |

## Refusal threshold sweep (questions the threshold refused are answered by MockLLM, the others by the answer model; named articles bypass it)

| Threshold | Correct refusal | False refusal | False refusal (excl. Darija) | Darija refused |
|---|---|---|---|---|
| 0.0 | 100% | 5% | 6% | 0% |
| 0.005 | 100% | 5% | 6% | 0% |
| 0.01 | 100% | 5% | 6% | 0% |
| 0.02 | 100% | 5% | 6% | 0% |
| 0.05 | 100% | 5% | 6% | 0% |
| 0.1 | 100% | 21% | 24% | 0% |
| 0.15 | 100% | 26% | 29% | 0% |
| 0.2 | 100% | 37% | 41% | 0% |
| 0.3 | 100% | 42% | 47% | 0% |
| 0.4 | 100% | 42% | 47% | 0% |
| 0.5 | 100% | 42% | 47% | 0% |

By language (correct refusal / false refusal; '-' = no such questions):

| Threshold | ar | darija | fr |
|---|---|---|---|
| 0.0 | 100% / 11% | - / 0% | - / 0% |
| 0.005 | 100% / 11% | - / 0% | - / 0% |
| 0.01 | 100% / 11% | - / 0% | - / 0% |
| 0.02 | 100% / 11% | - / 0% | - / 0% |
| 0.05 | 100% / 11% | - / 0% | - / 0% |
| 0.1 | 100% / 22% | - / 0% | - / 25% |
| 0.15 | 100% / 22% | - / 0% | - / 38% |
| 0.2 | 100% / 44% | - / 0% | - / 38% |
| 0.3 | 100% / 56% | - / 0% | - / 38% |
| 0.4 | 100% / 56% | - / 0% | - / 38% |
| 0.5 | 100% / 56% | - / 0% | - / 38% |

## Reranked candidates (Recall@5 if only the first N fused candidates were reranked)

| N | 5 | 10 | 15 |
|---|---|---|---|
| Recall@5 | 79% | 89% | 89% |

## Latency (ms; rerank over reranked questions only)

| Stage | Median | p90 |
|---|---|---|
| bm25 | 1 | 2 |
| dense | 178 | 428 |
| fusion | 0 | 0 |
| generate | 1098 | 1867 |
| lookup | 0 | 0 |
| rerank | 3108 | 5714 |
| total | 4205 | 9756 |

## Questions

| id | lang | type | expected | top 5 articles | rank | top score | outcome |
|---|---|---|---|---|---|---|---|
| g001 | fr | single | code-du-travail:14 | code-du-travail:14, code-du-travail:502, code-du-travail:13, code-du-travail:80 | 1 | 0.886 | cited code-du-travail:14 |
| g007 | fr | single | code-du-travail:72 | code-du-travail:72, code-du-travail:271, code-du-travail:141, code-du-travail:160 | 1 | 0.847 | cited code-du-travail:72 |
| g014 | ar | single | code-du-travail:364 | code-du-travail:364, code-du-travail:367, code-du-travail:354, code-du-travail:369, code-du-travail:219 | 1 | 0.203 | cited code-du-travail:364 |
| g018 | ar | named_article | code-du-travail:205 | code-du-travail:205 | 1 | - | cited code-du-travail:205 |
| g022 | fr | single | code-du-travail:17 | code-du-travail:17, code-du-travail:14, code-du-travail:16, code-du-travail:34, code-du-travail:119 | 1 | 0.116 | cited code-du-travail:17 |
| g035 | fr | single | code-du-travail:154 | code-du-travail:154, code-du-travail:156, code-du-travail:159, code-du-travail:153 | 1 | 0.861 | cited code-du-travail:154 |
| g054 | ar | multi_article | code-du-travail:32, code-du-travail:272, code-du-travail:271 | code-du-travail:272, code-du-travail:271, code-du-travail:159, code-du-travail:32 | 1 | 0.164 | cited code-du-travail:272 |
| g061 | ar | single | code-du-travail:233 | code-du-travail:33, code-du-travail:17, code-du-travail:16, code-du-travail:83, code-du-travail:233 | 5 | 0.196 | cited code-du-travail:233 |
| g076 | ar | single | code-du-travail:526 | code-du-travail:526, code-du-travail:528, code-du-travail:60, code-du-travail:17 | 1 | 0.895 | cited code-du-travail:526 |
| g081 | darija | single | code-du-travail:231 | code-du-travail:231, code-du-travail:251, code-du-travail:253, code-du-travail:264 | 1 | 0.996 | cited code-du-travail:231 |
| g084 | darija | single | code-du-travail:40 | code-du-travail:40, code-du-travail:41, code-du-travail:62, code-du-travail:39 | 1 | 0.934 | cited code-du-travail:40 |
| g089 | fr | named_article | code-du-travail:526 | code-du-travail:526 | 1 | - | cited code-du-travail:526 |
| g090 | ar | named_article | code-du-travail:363 | code-du-travail:363 | 1 | - | cited code-du-travail:363 |
| g110 | ar | no_answer | - | code-du-travail:76, code-du-travail:389, code-du-travail:57, code-du-travail:382, code-du-travail:19 | - | 0.506 | refused (model_refused) |
| g119 | ar | single | loi-09-08:9 | loi-09-08:9, loi-09-08:10 | 1 | 0.076 | cited loi-09-08:10, loi-09-08:9 |
| g122 | fr | single | loi-09-08:19 | loi-09-08:19, loi-09-08:51, loi-09-08:27, loi-09-08:28 | 1 | 0.995 | cited loi-09-08:19 |
| g123 | ar | single | decret-2-09-165:28 | decret-2-09-165:28, decret-2-09-165:25, loi-09-08:19, loi-09-08:28, decret-2-09-165:19 | 1 | 0.828 | cited decret-2-09-165:28 |
| g134 | fr | single | code-de-la-famille:171 | code-de-la-famille:171, code-de-la-famille:193, code-de-la-famille:350, code-de-la-famille:349, code-de-la-famille:175 | 1 | 0.094 | cited code-de-la-famille:171 |
| g138 | fr | single | code-de-la-famille:114 | code-de-la-famille:82, code-de-la-famille:120, code-de-la-famille:79, code-de-la-famille:121 | - | 0.085 | cited code-de-la-famille:79 |
| g142 | ar | single | code-de-la-famille:280 | code-de-la-famille:226, code-de-la-famille:237, code-de-la-famille:238, code-de-la-famille:371, code-de-la-famille:393 | - | 0.064 | refused (model_refused) |
