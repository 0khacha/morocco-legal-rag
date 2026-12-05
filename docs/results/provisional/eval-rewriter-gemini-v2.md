> **PROVISIONAL — unreviewed golden set.** 20 of 167 golden entries reviewed (16 draft); this run uses 30 entries including drafts. Do not quote these numbers as results.

# Evaluation (rewriter-gemini-v2)

2026-12-04T23:10:43+00:00. Golden set: 20 reviewed, 131 AI-reviewed, 16 other; 30 used (every entry but the rejected; 26 answerable, 4 no-answer), only arabizi, darija questions.
Embedder `BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181`, reranker `BAAI/bge-reranker-v2-m3@953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e+onnx-int8` (15 candidates, 256 tokens, 8 threads), top 5, refusal threshold 0.05, scope check e45244de1d30@0.5, LLM: MockLLM (extractive). Darija lexicon: 64 of 64 entries reviewed. Peak RAM 1,200 MiB. Candidate cache: 3 reused, 0 computed.

## Retrieval (answerable questions)

| Retriever | Recall@5 |
|---|---|
| BM25 only | 50% |
| Dense only | 85% |
| Hybrid (RRF) | 85% |
| Hybrid + rerank | 96% |

MRR (final) 0.795; all expected articles in the top 5 for multi-article questions: 20% of 5.

## By language

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| arabizi | 16 | 100% | 57% | 93% | 0.774 | 100% | 7% | 62% | 50% |
| darija | 14 | 92% | 42% | 75% | 0.819 | 100% | 8% | 64% | 35% |

## By type

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| multi_article | 5 | 80% | 20% | 60% | 0.700 | - | 0% | 40% | 15% |
| no_answer | 4 | - | - | - | - | 100% | - | - | - |
| single | 21 | 100% | 57% | 90% | 0.817 | - | 10% | 68% | 60% |

## By law (the law of the expected articles; none = no-answer)

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| code-de-la-famille | 7 | 86% | 29% | 57% | 0.607 | - | 0% | 29% | 15% |
| code-du-travail | 18 | 100% | 56% | 94% | 0.884 | - | 6% | 76% | 60% |
| loi-09-08 | 1 | 100% | 100% | 100% | 0.500 | - | 100% | - | - |
| none | 4 | - | - | - | - | 100% | - | - | - |

## Answers

Correct refusal rate (no-answer questions refused): 100%. False refusal rate (answerable questions refused): 8%. Refusals by kind: out_of_scope 2, rephrase 3, uncited 1.
Citation accuracy (cited articles that are expected): 62%. Key-fact coverage (lexical proxy, MockLLM quotes one sentence): 42%.

The MockLLM cites one article, the top-1 reranked one, so citation accuracy here is the top-1 precision of retrieval. Of 24 cited articles, 15 are expected; 8 are not but the expected article is at rank 2-5 (a model choosing among the excerpts could cite it); 1 answer from a wrong top 5.

## False refusals

2 of 26 answerable questions refused.

| Cause | n |
|---|---|
| Darija question (Arabic script or Arabizi) | 2 |

By language: arabizi 1, darija 1. By type: single 2. By language and cause: arabizi/darija 1, darija/darija 1.

Worst (lowest score of an expected article; '-' = not reranked):

| id | lang | question | expected (best score) | cause | top 3 reranked (article: score) |
|---|---|---|---|---|---|
| g083 | darija | ولدي عندو أربعطاش عام وبغا يخدم فالصيف فواحد المعمل، واش القانون كيسمح؟ | code-du-travail:143 (0.017) | darija | code-du-travail:143: 0.017; code-du-travail:481: 0.005; code-du-travail:145: 0.005 |
| g164 | arabizi | chi charika katsiftli des SMS publicitaires bla ma n9bel, wach 3ndhom l7a9? | loi-09-08:10 (0.175) | darija | loi-09-08:4: 0.453; loi-09-08:10: 0.175; loi-09-08:21: 0.166 |

Worst outside Darija:

| id | lang | question | expected (best score) | cause | top 3 reranked (article: score) |
|---|---|---|---|---|---|

## Refusal threshold sweep (end to end with the MockLLM; named articles bypass it)

| Threshold | Correct refusal | False refusal | False refusal (excl. Darija) | Darija refused |
|---|---|---|---|---|
| 0.0 | 50% | 4% | - | 4% |
| 0.005 | 75% | 4% | - | 4% |
| 0.01 | 75% | 4% | - | 4% |
| 0.02 | 75% | 8% | - | 8% |
| 0.05 | 100% | 8% | - | 8% |
| 0.1 | 100% | 8% | - | 8% |
| 0.15 | 100% | 12% | - | 12% |
| 0.2 | 100% | 12% | - | 12% |
| 0.3 | 100% | 12% | - | 12% |
| 0.4 | 100% | 12% | - | 12% |
| 0.5 | 100% | 15% | - | 15% |

By language (correct refusal / false refusal; '-' = no such questions):

| Threshold | arabizi | darija |
|---|---|---|
| 0.0 | 50% / 7% | 50% / 0% |
| 0.005 | 100% / 7% | 50% / 0% |
| 0.01 | 100% / 7% | 50% / 0% |
| 0.02 | 100% / 7% | 50% / 8% |
| 0.05 | 100% / 7% | 100% / 8% |
| 0.1 | 100% / 7% | 100% / 8% |
| 0.15 | 100% / 7% | 100% / 17% |
| 0.2 | 100% / 7% | 100% / 17% |
| 0.3 | 100% / 7% | 100% / 17% |
| 0.4 | 100% / 7% | 100% / 17% |
| 0.5 | 100% / 14% | 100% / 17% |

## Reranked candidates (Recall@5 if only the first N fused candidates were reranked)

| N | 5 | 10 | 15 |
|---|---|---|---|
| Recall@5 | 77% | 88% | 88% |

## Latency (ms; rerank over reranked questions only)

| Stage | Median | p90 |
|---|---|---|
| bm25 | 3 | 5 |
| dense | 441 | 565 |
| fusion | 0 | 0 |
| lookup | 0 | 0 |
| rerank | 14689 | 16516 |
| total | 15267 | 17119 |

## Questions

| id | lang | type | expected | top 5 articles | rank | top score | outcome |
|---|---|---|---|---|---|---|---|
| g015 | darija | single | code-du-travail:152 | code-du-travail:152, code-du-travail:154, code-du-travail:156, code-du-travail:269 | 1 | 0.960 | cited code-du-travail:269 |
| g016 | darija | single | code-du-travail:72 | code-du-travail:72, code-du-travail:77, code-du-travail:42, code-du-travail:63 | 1 | 0.998 | cited code-du-travail:72 |
| g077 | darija | single | code-du-travail:184 | code-du-travail:184, code-du-travail:200, code-du-travail:349, code-du-travail:205 | 1 | 0.977 | cited code-du-travail:184 |
| g078 | darija | single | code-du-travail:363 | code-du-travail:367, code-du-travail:359, code-du-travail:363, code-du-travail:347, code-du-travail:384 | 3 | 0.110 | cited code-du-travail:367 |
| g079 | darija | single | code-du-travail:62 | code-du-travail:62, code-du-travail:61, code-du-travail:64 | 1 | 0.996 | cited code-du-travail:62 |
| g080 | darija | single | code-du-travail:269 | code-du-travail:269, code-de-la-famille:166, code-du-travail:270, code-du-travail:156 | 1 | 0.853 | cited code-du-travail:269 |
| g081 | darija | single | code-du-travail:231 | code-du-travail:231, code-du-travail:251, code-du-travail:253, code-du-travail:261 | 1 | 0.994 | cited code-du-travail:231 |
| g082 | darija | multi_article | code-du-travail:52, code-du-travail:53, code-du-travail:41 | code-du-travail:52, code-du-travail:53, code-du-travail:251 | 1 | 0.639 | cited code-du-travail:53 |
| g083 | darija | single | code-du-travail:143 | code-du-travail:143, code-du-travail:481, code-du-travail:145, code-du-travail:162 | 1 | 0.017 | refused (rephrase) |
| g084 | darija | single | code-du-travail:40 | code-du-travail:40, code-du-travail:62, code-du-travail:41, code-du-travail:39 | 1 | 0.929 | cited code-du-travail:40 |
| g103 | darija | no_answer | - | code-du-travail:195, code-du-travail:172, code-du-travail:208, code-du-travail:196, code-du-travail:248 | - | 0.030 | refused (rephrase) |
| g108 | darija | no_answer | - | code-du-travail:350, code-du-travail:526, code-du-travail:53 | - | 0.047 | refused (out_of_scope) |
| g146 | darija | multi_article | code-de-la-famille:202, code-de-la-famille:198 | code-de-la-famille:102, code-de-la-famille:119, code-de-la-famille:45, code-de-la-famille:83 | - | 0.685 | cited code-de-la-famille:102 |
| g147 | darija | multi_article | code-de-la-famille:94, code-de-la-famille:97, code-de-la-famille:98 | code-de-la-famille:114, code-de-la-famille:98, code-de-la-famille:120, code-de-la-famille:124, code-de-la-famille:89 | 2 | 0.696 | cited code-de-la-famille:120 |
| g152 | arabizi | single | code-du-travail:184 | code-du-travail:205, code-du-travail:206, code-du-travail:227, code-du-travail:184, code-du-travail:215 | 4 | 0.839 | cited code-du-travail:205 |
| g153 | arabizi | single | code-du-travail:35 | code-du-travail:35, code-du-travail:63, code-du-travail:39, code-du-travail:61 | 1 | 0.995 | cited code-du-travail:35 |
| g154 | arabizi | single | code-du-travail:152 | code-du-travail:152, code-du-travail:269, code-du-travail:154, code-du-travail:156 | 1 | 0.955 | cited code-du-travail:152 |
| g155 | arabizi | single | code-du-travail:269 | code-du-travail:269, code-du-travail:152, code-du-travail:270, code-du-travail:156 | 1 | 0.998 | cited code-du-travail:269 |
| g156 | arabizi | single | code-du-travail:231 | code-du-travail:231, code-du-travail:232, code-du-travail:251, code-du-travail:252 | 1 | 0.995 | cited code-du-travail:231 |
| g157 | arabizi | single | code-du-travail:72 | code-du-travail:72, code-du-travail:62, code-du-travail:25 | 1 | 0.862 | cited code-du-travail:72 |
| g158 | arabizi | single | code-du-travail:201 | code-du-travail:201, code-du-travail:197, code-du-travail:202, code-du-travail:172 | 1 | 0.909 | cited code-du-travail:201 |
| g159 | arabizi | single | code-du-travail:43 | code-du-travail:34, code-du-travail:51, code-du-travail:43 | 3 | 0.954 | cited code-du-travail:51 |
| g160 | arabizi | multi_article | code-de-la-famille:40, code-de-la-famille:42, code-de-la-famille:43 | code-de-la-famille:42, code-de-la-famille:46, code-de-la-famille:45, code-de-la-famille:40 | 1 | 0.765 | cited code-de-la-famille:46 |
| g161 | arabizi | single | code-de-la-famille:171 | code-de-la-famille:167, code-de-la-famille:166, code-de-la-famille:54, code-de-la-famille:171, code-de-la-famille:164 | 4 | 0.907 | cited code-de-la-famille:167 |
| g162 | arabizi | single | code-de-la-famille:202 | code-de-la-famille:202, code-de-la-famille:102, code-de-la-famille:119, code-de-la-famille:193 | 1 | 0.504 | cited code-de-la-famille:202 |
| g163 | arabizi | multi_article | code-de-la-famille:19, code-de-la-famille:20 | code-de-la-famille:20, code-de-la-famille:19, code-de-la-famille:17 | 1 | 0.436 | cited code-de-la-famille:19 |
| g164 | arabizi | single | loi-09-08:10 | loi-09-08:4, loi-09-08:10, loi-09-08:21, loi-09-08:9 | 2 | 0.453 | refused (uncited) |
| g165 | arabizi | single | code-de-la-famille:351 | code-de-la-famille:359, code-de-la-famille:351, code-de-la-famille:345, code-de-la-famille:369, code-de-la-famille:352 | 2 | 0.879 | cited code-de-la-famille:359 |
| g166 | arabizi | no_answer | - | code-du-travail:394, code-du-travail:361, code-du-travail:381, code-du-travail:375, code-du-travail:203 | - | 0.020 | refused (out_of_scope) |
| g167 | arabizi | no_answer | - | code-de-la-famille:179, code-de-la-famille:166, code-de-la-famille:218, code-de-la-famille:214 | - | 0.003 | refused (rephrase) |
