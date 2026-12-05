> **PROVISIONAL — unreviewed golden set.** 20 of 167 golden entries reviewed (16 draft); this run uses 30 entries including drafts. Do not quote these numbers as results.

# Evaluation (rewriter-gemini-v2-msa)

2026-12-04T23:13:21+00:00. Golden set: 20 reviewed, 131 AI-reviewed, 16 other; 30 used (every entry but the rejected; 26 answerable, 4 no-answer), only arabizi, darija questions.
Embedder `BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181`, reranker `BAAI/bge-reranker-v2-m3@953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e+onnx-int8` (15 candidates, 256 tokens, 8 threads), top 5, refusal threshold 0.05, scope check e45244de1d30@0.5, LLM: MockLLM (extractive). Darija lexicon: 64 of 64 entries reviewed. Peak RAM 1,216 MiB. Candidate cache: 28 reused, 0 computed.

## Retrieval (answerable questions)

| Retriever | Recall@5 |
|---|---|
| BM25 only | 50% |
| Dense only | 85% |
| Hybrid (RRF) | 85% |
| Hybrid + rerank | 88% |

MRR (final) 0.750; all expected articles in the top 5 for multi-article questions: 20% of 5.

## By language

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| arabizi | 16 | 86% | 57% | 93% | 0.762 | 100% | 7% | 69% | 56% |
| darija | 14 | 92% | 42% | 75% | 0.736 | 100% | 17% | 60% | 31% |

## By type

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| multi_article | 5 | 80% | 20% | 60% | 0.567 | - | 0% | 40% | 15% |
| no_answer | 4 | - | - | - | - | 100% | - | - | - |
| single | 21 | 90% | 57% | 90% | 0.794 | - | 14% | 72% | 63% |

## By law (the law of the expected articles; none = no-answer)

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| code-de-la-famille | 7 | 57% | 29% | 57% | 0.405 | - | 0% | 29% | 15% |
| code-du-travail | 18 | 100% | 56% | 94% | 0.870 | - | 11% | 81% | 63% |
| loi-09-08 | 1 | 100% | 100% | 100% | 1.000 | - | 100% | - | - |
| none | 4 | - | - | - | - | 100% | - | - | - |

## Answers

Correct refusal rate (no-answer questions refused): 100%. False refusal rate (answerable questions refused): 12%. Refusals by kind: out_of_scope 2, rephrase 5.
Citation accuracy (cited articles that are expected): 65%. Key-fact coverage (lexical proxy, MockLLM quotes one sentence): 44%.

The MockLLM cites one article, the top-1 reranked one, so citation accuracy here is the top-1 precision of retrieval. Of 23 cited articles, 15 are expected; 5 are not but the expected article is at rank 2-5 (a model choosing among the excerpts could cite it); 3 answer from a wrong top 5.

## False refusals

3 of 26 answerable questions refused.

| Cause | n |
|---|---|
| Darija question (Arabic script or Arabizi) | 3 |

By language: arabizi 1, darija 2. By type: single 3. By language and cause: arabizi/darija 1, darija/darija 2.

Worst (lowest score of an expected article; '-' = not reranked):

| id | lang | question | expected (best score) | cause | top 3 reranked (article: score) |
|---|---|---|---|---|---|
| g083 | darija | ولدي عندو أربعطاش عام وبغا يخدم فالصيف فواحد المعمل، واش القانون كيسمح؟ | code-du-travail:143 (0.003) | darija | code-du-travail:145: 0.005; code-du-travail:143: 0.003; code-du-travail:147: 0.002 |
| g080 | darija | تزاد ليا ولد البارح، شحال عندي ديال النهارات باش نبقى معاه؟ | code-du-travail:269 (0.004) | darija | code-du-travail:269: 0.004; code-de-la-famille:145: 0.004; code-de-la-famille:166: 0.003 |
| g164 | arabizi | chi charika katsiftli des SMS publicitaires bla ma n9bel, wach 3ndhom l7a9? | loi-09-08:10 (0.024) | darija | loi-09-08:10: 0.024; code-du-travail:125: 0.013; loi-09-08:10: 0.009 |

Worst outside Darija:

| id | lang | question | expected (best score) | cause | top 3 reranked (article: score) |
|---|---|---|---|---|---|

## Refusal threshold sweep (end to end with the MockLLM; named articles bypass it)

| Threshold | Correct refusal | False refusal | False refusal (excl. Darija) | Darija refused |
|---|---|---|---|---|
| 0.0 | 50% | 0% | - | 0% |
| 0.005 | 75% | 4% | - | 4% |
| 0.01 | 75% | 8% | - | 8% |
| 0.02 | 75% | 8% | - | 8% |
| 0.05 | 100% | 12% | - | 12% |
| 0.1 | 100% | 12% | - | 12% |
| 0.15 | 100% | 15% | - | 15% |
| 0.2 | 100% | 15% | - | 15% |
| 0.3 | 100% | 19% | - | 19% |
| 0.4 | 100% | 35% | - | 35% |
| 0.5 | 100% | 38% | - | 38% |

By language (correct refusal / false refusal; '-' = no such questions):

| Threshold | arabizi | darija |
|---|---|---|
| 0.0 | 50% / 0% | 50% / 0% |
| 0.005 | 100% / 0% | 50% / 8% |
| 0.01 | 100% / 0% | 50% / 17% |
| 0.02 | 100% / 0% | 50% / 17% |
| 0.05 | 100% / 7% | 100% / 17% |
| 0.1 | 100% / 7% | 100% / 17% |
| 0.15 | 100% / 7% | 100% / 25% |
| 0.2 | 100% / 7% | 100% / 25% |
| 0.3 | 100% / 7% | 100% / 33% |
| 0.4 | 100% / 14% | 100% / 58% |
| 0.5 | 100% / 21% | 100% / 58% |

## Reranked candidates (Recall@5 if only the first N fused candidates were reranked)

| N | 5 | 10 | 15 |
|---|---|---|---|
| Recall@5 | 77% | 88% | 81% |

## Latency (ms; rerank over reranked questions only)

| Stage | Median | p90 |
|---|---|---|
| bm25 | 3 | 5 |
| dense | 441 | 565 |
| fusion | 0 | 0 |
| lookup | 0 | 0 |
| rerank | 4800 | 5413 |
| total | 5358 | 6078 |

## Questions

| id | lang | type | expected | top 5 articles | rank | top score | outcome |
|---|---|---|---|---|---|---|---|
| g015 | darija | single | code-du-travail:152 | code-du-travail:269, code-du-travail:152, code-du-travail:154 | 2 | 0.332 | cited code-du-travail:269 |
| g016 | darija | single | code-du-travail:72 | code-du-travail:72, code-du-travail:77, code-du-travail:42, code-du-travail:63 | 1 | 0.991 | cited code-du-travail:72 |
| g077 | darija | single | code-du-travail:184 | code-du-travail:184, code-du-travail:349, code-du-travail:205, code-du-travail:200 | 1 | 0.576 | cited code-du-travail:184 |
| g078 | darija | single | code-du-travail:363 | code-du-travail:367, code-du-travail:359, code-du-travail:363, code-du-travail:347, code-du-travail:384 | 3 | 0.110 | cited code-du-travail:367 |
| g079 | darija | single | code-du-travail:62 | code-du-travail:62, code-du-travail:61, code-du-travail:64, code-du-travail:40, code-du-travail:70 | 1 | 0.996 | cited code-du-travail:62 |
| g080 | darija | single | code-du-travail:269 | code-du-travail:269, code-de-la-famille:145, code-de-la-famille:166, code-de-la-famille:347 | 1 | 0.004 | refused (rephrase) |
| g081 | darija | single | code-du-travail:231 | code-du-travail:231, code-du-travail:252, code-du-travail:251, code-du-travail:249, code-du-travail:255 | 1 | 0.895 | cited code-du-travail:231 |
| g082 | darija | multi_article | code-du-travail:52, code-du-travail:53, code-du-travail:41 | code-du-travail:53, code-du-travail:52, code-du-travail:251, code-du-travail:350, code-du-travail:57 | 1 | 0.310 | cited code-du-travail:53 |
| g083 | darija | single | code-du-travail:143 | code-du-travail:145, code-du-travail:143, code-du-travail:147, code-du-travail:327 | 2 | 0.005 | refused (rephrase) |
| g084 | darija | single | code-du-travail:40 | code-du-travail:40, code-du-travail:62, code-du-travail:41, code-du-travail:39, code-du-travail:37 | 1 | 0.929 | cited code-du-travail:40 |
| g103 | darija | no_answer | - | code-du-travail:195, code-du-travail:196, code-du-travail:248, code-du-travail:172, code-du-travail:208 | - | 0.030 | refused (rephrase) |
| g108 | darija | no_answer | - | code-du-travail:350, code-du-travail:526, code-du-travail:53, code-du-travail:60, code-du-travail:529 | - | 0.030 | refused (out_of_scope) |
| g146 | darija | multi_article | code-de-la-famille:202, code-de-la-famille:198 | code-de-la-famille:102, code-de-la-famille:45, code-de-la-famille:83, code-de-la-famille:199, code-de-la-famille:193 | - | 0.290 | cited code-de-la-famille:102 |
| g147 | darija | multi_article | code-de-la-famille:94, code-de-la-famille:97, code-de-la-famille:98 | code-de-la-famille:120, code-de-la-famille:98, code-de-la-famille:124, code-de-la-famille:89, code-de-la-famille:114 | 2 | 0.374 | cited code-de-la-famille:120 |
| g152 | arabizi | single | code-du-travail:184 | code-du-travail:184, code-du-travail:205, code-du-travail:188 | 1 | 0.649 | cited code-du-travail:184 |
| g153 | arabizi | single | code-du-travail:35 | code-du-travail:35, code-du-travail:63, code-du-travail:39, code-du-travail:61, code-du-travail:64 | 1 | 0.995 | cited code-du-travail:35 |
| g154 | arabizi | single | code-du-travail:152 | code-du-travail:152, code-du-travail:269, code-du-travail:154, code-du-travail:156, code-du-travail:153 | 1 | 0.955 | cited code-du-travail:152 |
| g155 | arabizi | single | code-du-travail:269 | code-du-travail:269, code-du-travail:270, code-du-travail:152, code-du-travail:156, code-du-travail:154 | 1 | 0.936 | cited code-du-travail:269 |
| g156 | arabizi | single | code-du-travail:231 | code-du-travail:231, code-du-travail:252, code-du-travail:251, code-du-travail:239, code-du-travail:244 | 1 | 0.963 | cited code-du-travail:231 |
| g157 | arabizi | single | code-du-travail:72 | code-du-travail:72, code-du-travail:62, code-du-travail:25, code-du-travail:77, code-du-travail:12 | 1 | 0.862 | cited code-du-travail:72 |
| g158 | arabizi | single | code-du-travail:201 | code-du-travail:201, code-du-travail:202, code-du-travail:177 | 1 | 0.888 | cited code-du-travail:201 |
| g159 | arabizi | single | code-du-travail:43 | code-du-travail:51, code-du-travail:34, code-du-travail:43, code-du-travail:77 | 3 | 0.793 | cited code-du-travail:51 |
| g160 | arabizi | multi_article | code-de-la-famille:40, code-de-la-famille:42, code-de-la-famille:43 | code-de-la-famille:46, code-de-la-famille:45, code-de-la-famille:42, code-de-la-famille:40 | 3 | 0.749 | cited code-de-la-famille:46 |
| g161 | arabizi | single | code-de-la-famille:171 | code-de-la-famille:88, code-de-la-famille:176, code-de-la-famille:164, code-de-la-famille:54, code-de-la-famille:116 | - | 0.436 | cited code-de-la-famille:88 |
| g162 | arabizi | single | code-de-la-famille:202 | code-de-la-famille:202, code-de-la-famille:83, code-de-la-famille:195, code-de-la-famille:102, code-de-la-famille:200 | 1 | 0.504 | cited code-de-la-famille:202 |
| g163 | arabizi | multi_article | code-de-la-famille:19, code-de-la-famille:20 | code-de-la-famille:19, code-de-la-famille:20, code-de-la-famille:17 | 1 | 0.348 | cited code-de-la-famille:19 |
| g164 | arabizi | single | loi-09-08:10 | loi-09-08:10, code-du-travail:125, loi-09-08:8 | 1 | 0.024 | refused (rephrase) |
| g165 | arabizi | single | code-de-la-famille:351 | code-de-la-famille:359, code-de-la-famille:340, code-de-la-famille:349, code-de-la-famille:342, code-de-la-famille:369 | - | 0.879 | cited code-de-la-famille:359 |
| g166 | arabizi | no_answer | - | code-du-travail:394, code-du-travail:361, code-du-travail:380, code-du-travail:391, code-du-travail:521 | - | 0.008 | refused (out_of_scope) |
| g167 | arabizi | no_answer | - | code-de-la-famille:179, code-de-la-famille:218, code-de-la-famille:214 | - | 0.001 | refused (rephrase) |
