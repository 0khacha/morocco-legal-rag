> **PROVISIONAL — unreviewed golden set.** 20 of 167 golden entries reviewed (16 draft); this run uses 30 entries including drafts. Do not quote these numbers as results.

# Evaluation (rewriter-gemini-space)

2026-12-05T00:24:18+00:00. Golden set: 20 reviewed, 131 AI-reviewed, 16 other; 30 used (every entry but the rejected; 26 answerable, 4 no-answer), only arabizi, darija questions.
Embedder `BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181`, reranker `BAAI/bge-reranker-v2-m3@953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e+onnx-int8` (10 candidates, 256 tokens, 8 threads), top 5, refusal threshold 0.05, scope check e45244de1d30@0.5, LLM: MockLLM (extractive). Darija lexicon: 64 of 64 entries reviewed. Peak RAM 1,190 MiB. Candidate cache: 30 reused, 0 computed.

## Retrieval (answerable questions)

| Retriever | Recall@5 |
|---|---|
| BM25 only | 50% |
| Dense only | 85% |
| Hybrid (RRF) | 88% |
| Hybrid + rerank | 92% |

MRR (final) 0.830; all expected articles in the top 5 for multi-article questions: 0% of 5.

## By language

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| arabizi | 16 | 100% | 57% | 93% | 0.875 | 100% | 0% | 64% | 53% |
| darija | 14 | 83% | 42% | 75% | 0.778 | 100% | 0% | 75% | 39% |

## By type

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| multi_article | 5 | 80% | 20% | 60% | 0.700 | - | 0% | 60% | 23% |
| no_answer | 4 | - | - | - | - | 100% | - | - | - |
| single | 21 | 95% | 57% | 90% | 0.861 | - | 0% | 71% | 59% |

## By law (the law of the expected articles; none = no-answer)

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| code-de-la-famille | 7 | 86% | 14% | 57% | 0.679 | - | 0% | 43% | 23% |
| code-du-travail | 18 | 94% | 61% | 94% | 0.907 | - | 0% | 78% | 62% |
| loi-09-08 | 1 | 100% | 100% | 100% | 0.500 | - | 0% | 100% | 0% |
| none | 4 | - | - | - | - | 100% | - | - | - |

## Answers

Correct refusal rate (no-answer questions refused): 100%. False refusal rate (answerable questions refused): 0%. Refusals by kind: out_of_scope 3, rephrase 1.
Citation accuracy (cited articles that are expected): 69%. Key-fact coverage (lexical proxy, MockLLM quotes one sentence): 46%.

The MockLLM cites one article, the top-1 reranked one, so citation accuracy here is the top-1 precision of retrieval. Of 26 cited articles, 18 are expected; 6 are not but the expected article is at rank 2-5 (a model choosing among the excerpts could cite it); 2 answer from a wrong top 5.

## False refusals

None.

## Refusal threshold sweep (end to end with the MockLLM; named articles bypass it)

| Threshold | Correct refusal | False refusal | False refusal (excl. Darija) | Darija refused |
|---|---|---|---|---|
| 0.0 | 75% | 0% | - | 0% |
| 0.005 | 100% | 0% | - | 0% |
| 0.01 | 100% | 0% | - | 0% |
| 0.02 | 100% | 0% | - | 0% |
| 0.05 | 100% | 0% | - | 0% |
| 0.1 | 100% | 0% | - | 0% |
| 0.15 | 100% | 4% | - | 4% |
| 0.2 | 100% | 4% | - | 4% |
| 0.3 | 100% | 12% | - | 12% |
| 0.4 | 100% | 15% | - | 15% |
| 0.5 | 100% | 15% | - | 15% |

By language (correct refusal / false refusal; '-' = no such questions):

| Threshold | arabizi | darija |
|---|---|---|
| 0.0 | 50% / 0% | 100% / 0% |
| 0.005 | 100% / 0% | 100% / 0% |
| 0.01 | 100% / 0% | 100% / 0% |
| 0.02 | 100% / 0% | 100% / 0% |
| 0.05 | 100% / 0% | 100% / 0% |
| 0.1 | 100% / 0% | 100% / 0% |
| 0.15 | 100% / 7% | 100% / 0% |
| 0.2 | 100% / 7% | 100% / 0% |
| 0.3 | 100% / 7% | 100% / 17% |
| 0.4 | 100% / 14% | 100% / 17% |
| 0.5 | 100% / 14% | 100% / 17% |

## Reranked candidates (Recall@5 if only the first N fused candidates were reranked)

| N | 5 | 10 |
|---|---|---|
| Recall@5 | 85% | 96% |

## Latency (ms; rerank over reranked questions only)

| Stage | Median | p90 |
|---|---|---|
| bm25 | 3 | 6 |
| dense | 370 | 2616 |
| fusion | 0 | 0 |
| lookup | 0 | 0 |
| rerank | 3950 | 4485 |
| total | 4572 | 6428 |

## Questions

| id | lang | type | expected | top 5 articles | rank | top score | outcome |
|---|---|---|---|---|---|---|---|
| g015 | darija | single | code-du-travail:152 | code-du-travail:152, code-du-travail:156, code-du-travail:269 | 1 | 0.966 | cited code-du-travail:269 |
| g016 | darija | single | code-du-travail:72 | code-du-travail:72, code-du-travail:159, code-du-travail:160, code-du-travail:53 | 1 | 0.999 | cited code-du-travail:72 |
| g077 | darija | single | code-du-travail:184 | code-du-travail:184, code-du-travail:200, code-du-travail:205, code-du-travail:188 | 1 | 0.986 | cited code-du-travail:184 |
| g078 | darija | single | code-du-travail:363 | code-du-travail:369, code-du-travail:366, code-du-travail:367, code-du-travail:347 | - | 0.825 | cited code-du-travail:369 |
| g079 | darija | single | code-du-travail:62 | code-du-travail:62, code-du-travail:61, code-du-travail:41, code-du-travail:13, code-du-travail:293 | 1 | 0.996 | cited code-du-travail:62 |
| g080 | darija | single | code-du-travail:269 | code-du-travail:269, code-du-travail:156, code-du-travail:152 | 1 | 0.988 | cited code-du-travail:269 |
| g081 | darija | single | code-du-travail:231 | code-du-travail:251, code-du-travail:264, code-du-travail:231, code-du-travail:232, code-du-travail:238 | 3 | 0.949 | cited code-du-travail:231 |
| g082 | darija | multi_article | code-du-travail:52, code-du-travail:53, code-du-travail:41 | code-du-travail:52, code-du-travail:53, code-du-travail:57, code-du-travail:70, code-du-travail:251 | 1 | 0.259 | cited code-du-travail:52 |
| g083 | darija | single | code-du-travail:143 | code-du-travail:143, code-du-travail:145, code-du-travail:172 | 1 | 0.272 | cited code-du-travail:143 |
| g084 | darija | single | code-du-travail:40 | code-du-travail:40, code-du-travail:41, code-du-travail:62, code-du-travail:39 | 1 | 0.934 | cited code-du-travail:40 |
| g103 | darija | no_answer | - | code-du-travail:195, code-du-travail:176, code-du-travail:481, code-du-travail:173, code-du-travail:111 | - | 0.059 | refused (out_of_scope) |
| g108 | darija | no_answer | - | code-du-travail:526, code-du-travail:350, code-du-travail:53, code-du-travail:529 | - | 0.043 | refused (out_of_scope) |
| g146 | darija | multi_article | code-de-la-famille:202, code-de-la-famille:198 | code-de-la-famille:85, code-de-la-famille:119, code-de-la-famille:102 | - | 0.786 | cited code-de-la-famille:85 |
| g147 | darija | multi_article | code-de-la-famille:94, code-de-la-famille:97, code-de-la-famille:98 | code-de-la-famille:98, code-de-la-famille:120, code-de-la-famille:89, code-de-la-famille:114, code-de-la-famille:102 | 1 | 0.590 | cited code-de-la-famille:98 |
| g152 | arabizi | single | code-du-travail:184 | code-du-travail:184, code-du-travail:349, code-du-travail:200, code-du-travail:14 | 1 | 0.986 | cited code-du-travail:184 |
| g153 | arabizi | single | code-du-travail:35 | code-du-travail:35, code-du-travail:41, code-du-travail:61, code-du-travail:64, code-du-travail:77 | 1 | 0.995 | cited code-du-travail:41 |
| g154 | arabizi | single | code-du-travail:152 | code-du-travail:152, code-du-travail:154, code-du-travail:156, code-du-travail:269 | 1 | 0.963 | cited code-du-travail:152 |
| g155 | arabizi | single | code-du-travail:269 | code-du-travail:269, code-du-travail:156, code-du-travail:270, code-du-travail:274 | 1 | 0.988 | cited code-du-travail:269 |
| g156 | arabizi | single | code-du-travail:231 | code-du-travail:231, code-du-travail:251, code-du-travail:232, code-du-travail:245, code-du-travail:244 | 1 | 0.997 | cited code-du-travail:231 |
| g157 | arabizi | single | code-du-travail:72 | code-du-travail:72, code-du-travail:160, code-du-travail:23, code-du-travail:77 | 1 | 0.999 | cited code-du-travail:72 |
| g158 | arabizi | single | code-du-travail:201 | code-du-travail:201, code-du-travail:202, code-du-travail:198, code-du-travail:197 | 1 | 0.886 | cited code-du-travail:201 |
| g159 | arabizi | single | code-du-travail:43 | code-du-travail:43, code-du-travail:34, code-du-travail:51, code-du-travail:44 | 1 | 0.995 | cited code-du-travail:34 |
| g160 | arabizi | multi_article | code-de-la-famille:40, code-de-la-famille:42, code-de-la-famille:43 | code-de-la-famille:44, code-de-la-famille:42, code-de-la-famille:40, code-de-la-famille:45 | 2 | 0.919 | cited code-de-la-famille:45 |
| g161 | arabizi | single | code-de-la-famille:171 | code-de-la-famille:167, code-de-la-famille:166, code-de-la-famille:54, code-de-la-famille:171, code-de-la-famille:88 | 4 | 0.907 | cited code-de-la-famille:88 |
| g162 | arabizi | single | code-de-la-famille:202 | code-de-la-famille:202, code-de-la-famille:200, code-de-la-famille:83, code-de-la-famille:199 | 1 | 0.727 | cited code-de-la-famille:202 |
| g163 | arabizi | multi_article | code-de-la-famille:19, code-de-la-famille:20 | code-de-la-famille:19, code-de-la-famille:17, code-de-la-famille:175 | 1 | 0.344 | cited code-de-la-famille:19 |
| g164 | arabizi | single | loi-09-08:10 | loi-09-08:4, loi-09-08:10, loi-09-08:21 | 2 | 0.105 | cited loi-09-08:10 |
| g165 | arabizi | single | code-de-la-famille:351 | code-de-la-famille:351, code-de-la-famille:359, code-de-la-famille:353, code-de-la-famille:347, code-de-la-famille:349 | 1 | 0.953 | cited code-de-la-famille:359 |
| g166 | arabizi | no_answer | - | code-du-travail:394, code-du-travail:361, code-du-travail:381, code-du-travail:375 | - | 0.014 | refused (out_of_scope) |
| g167 | arabizi | no_answer | - | code-de-la-famille:179, loi-09-08:8, decret-2-09-165:49, decret-2-09-165:46 | - | 0.003 | refused (rephrase) |
