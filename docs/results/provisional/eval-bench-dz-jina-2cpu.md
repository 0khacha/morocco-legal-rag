> **PROVISIONAL — unreviewed golden set.** 20 of 167 golden entries reviewed (16 draft); this run uses 30 entries including drafts. Do not quote these numbers as results.

# Evaluation (bench-dz-jina-2cpu)

2026-12-05T17:28:22+00:00. Golden set: 20 reviewed, 131 AI-reviewed, 16 other; 30 used (every entry but the rejected; 26 answerable, 4 no-answer), only arabizi, darija questions.
Embedder `BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181`, reranker `jinaai/jina-reranker-v2-base-multilingual@9cfeff2df7d40d1b78e75e5e9cebec92a99813c9+onnx/model_int8.onnx` (15 candidates, 256 tokens, 2 threads), top 5, refusal threshold 0.05, scope check e45244de1d30@0.5, LLM: MockLLM (extractive). Darija lexicon: 64 of 64 entries reviewed. Peak RAM 1,139 MiB. Candidate cache: 24 reused, 0 computed.

## Retrieval (answerable questions)

| Retriever | Recall@5 |
|---|---|
| BM25 only | 50% |
| Dense only | 85% |
| Hybrid (RRF) | 88% |
| Hybrid + rerank | 85% |

MRR (final) 0.684; all expected articles in the top 5 for multi-article questions: 20% of 5.

## By language

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| arabizi | 16 | 93% | 57% | 93% | 0.752 | 50% | 0% | 64% | 47% |
| darija | 14 | 75% | 42% | 75% | 0.604 | 100% | 0% | 42% | 33% |

## By type

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| multi_article | 5 | 80% | 20% | 60% | 0.550 | - | 0% | 40% | 15% |
| no_answer | 4 | - | - | - | - | 75% | - | - | - |
| single | 21 | 86% | 57% | 90% | 0.716 | - | 0% | 57% | 55% |

## By law (the law of the expected articles; none = no-answer)

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| code-de-la-famille | 7 | 71% | 14% | 57% | 0.421 | - | 0% | 43% | 23% |
| code-du-travail | 18 | 89% | 61% | 94% | 0.806 | - | 0% | 61% | 52% |
| loi-09-08 | 1 | 100% | 100% | 100% | 0.333 | - | 0% | 0% | 0% |
| none | 4 | - | - | - | - | 75% | - | - | - |

## Answers

Correct refusal rate (no-answer questions refused): 75%. False refusal rate (answerable questions refused): 0%. Refusals by kind: out_of_scope 3.
Citation accuracy (cited articles that are expected): 54%. Key-fact coverage (lexical proxy, MockLLM quotes one sentence): 40%.

The MockLLM cites one article, the top-1 reranked one, so citation accuracy here is the top-1 precision of retrieval. Of 26 cited articles, 14 are expected; 8 are not but the expected article is at rank 2-5 (a model choosing among the excerpts could cite it); 4 answer from a wrong top 5.

## False refusals

None.

## Refusal threshold sweep (end to end with the MockLLM; named articles bypass it)

| Threshold | Correct refusal | False refusal | False refusal (excl. Darija) | Darija refused |
|---|---|---|---|---|
| 0.0 | 75% | 0% | - | 0% |
| 0.005 | 75% | 0% | - | 0% |
| 0.01 | 75% | 0% | - | 0% |
| 0.02 | 75% | 0% | - | 0% |
| 0.05 | 75% | 0% | - | 0% |
| 0.1 | 100% | 0% | - | 0% |
| 0.15 | 100% | 0% | - | 0% |
| 0.2 | 100% | 0% | - | 0% |
| 0.3 | 100% | 4% | - | 4% |
| 0.4 | 100% | 19% | - | 19% |
| 0.5 | 100% | 50% | - | 50% |

By language (correct refusal / false refusal; '-' = no such questions):

| Threshold | arabizi | darija |
|---|---|---|
| 0.0 | 50% / 0% | 100% / 0% |
| 0.005 | 50% / 0% | 100% / 0% |
| 0.01 | 50% / 0% | 100% / 0% |
| 0.02 | 50% / 0% | 100% / 0% |
| 0.05 | 50% / 0% | 100% / 0% |
| 0.1 | 100% / 0% | 100% / 0% |
| 0.15 | 100% / 0% | 100% / 0% |
| 0.2 | 100% / 0% | 100% / 0% |
| 0.3 | 100% / 7% | 100% / 0% |
| 0.4 | 100% / 21% | 100% / 17% |
| 0.5 | 100% / 57% | 100% / 42% |

## Reranked candidates (Recall@5 if only the first N fused candidates were reranked)

| N | 5 | 10 | 15 |
|---|---|---|---|
| Recall@5 | 85% | 96% | 85% |

## Latency (ms; rerank over reranked questions only)

| Stage | Median | p90 |
|---|---|---|
| bm25 | 3 | 6 |
| dense | 370 | 2616 |
| fusion | 0 | 0 |
| lookup | 0 | 0 |
| rerank | 3443 | 3814 |
| total | 3890 | 5915 |

## Questions

| id | lang | type | expected | top 5 articles | rank | top score | outcome |
|---|---|---|---|---|---|---|---|
| g015 | darija | single | code-du-travail:152 | code-du-travail:269, code-du-travail:152, code-du-travail:154, code-du-travail:156 | 2 | 0.594 | cited code-du-travail:152 |
| g016 | darija | single | code-du-travail:72 | code-du-travail:72, code-du-travail:63, code-du-travail:513, code-du-travail:160 | 1 | 0.771 | cited code-du-travail:72 |
| g077 | darija | single | code-du-travail:184 | code-du-travail:205, code-du-travail:184, code-du-travail:200, code-du-travail:210 | 2 | 0.448 | cited code-du-travail:205 |
| g078 | darija | single | code-du-travail:363 | code-du-travail:369, code-du-travail:384, code-du-travail:347, code-du-travail:365 | - | 0.345 | cited code-du-travail:369 |
| g079 | darija | single | code-du-travail:62 | code-du-travail:62, code-du-travail:61, code-du-travail:70, code-du-travail:64 | 1 | 0.725 | cited code-du-travail:62 |
| g080 | darija | single | code-du-travail:269 | code-du-travail:269, code-de-la-famille:166, code-de-la-famille:176, code-de-la-famille:135 | 1 | 0.465 | cited code-de-la-famille:166 |
| g081 | darija | single | code-du-travail:231 | code-du-travail:253, code-du-travail:251, code-du-travail:232, code-du-travail:264, code-du-travail:238 | - | 0.516 | cited code-du-travail:232 |
| g082 | darija | multi_article | code-du-travail:52, code-du-travail:53, code-du-travail:41 | code-du-travail:53, code-du-travail:57, code-du-travail:52, code-du-travail:76 | 1 | 0.417 | cited code-du-travail:57 |
| g083 | darija | single | code-du-travail:143 | code-du-travail:143, code-du-travail:180, code-du-travail:145, code-du-travail:191, code-du-travail:147 | 1 | 0.301 | cited code-du-travail:143 |
| g084 | darija | single | code-du-travail:40 | code-du-travail:40, code-du-travail:39, code-du-travail:41, code-du-travail:62, code-du-travail:36 | 1 | 0.601 | cited code-du-travail:40 |
| g103 | darija | no_answer | - | code-du-travail:248, code-du-travail:210, code-du-travail:125, code-du-travail:174, code-du-travail:506 | - | 0.167 | refused (out_of_scope) |
| g108 | darija | no_answer | - | code-du-travail:529, code-du-travail:350, code-du-travail:526, code-du-travail:53 | - | 0.255 | refused (out_of_scope) |
| g146 | darija | multi_article | code-de-la-famille:202, code-de-la-famille:198 | code-de-la-famille:85, code-de-la-famille:119, code-de-la-famille:83 | - | 0.552 | cited code-de-la-famille:85 |
| g147 | darija | multi_article | code-de-la-famille:94, code-de-la-famille:97, code-de-la-famille:98 | code-de-la-famille:114, code-de-la-famille:120, code-de-la-famille:117, code-de-la-famille:98 | 4 | 0.532 | cited code-de-la-famille:114 |
| g152 | arabizi | single | code-du-travail:184 | code-du-travail:184, code-du-travail:200, code-du-travail:349, code-du-travail:187 | 1 | 0.421 | cited code-du-travail:184 |
| g153 | arabizi | single | code-du-travail:35 | code-du-travail:61, code-du-travail:35, code-du-travail:41, code-du-travail:40 | 2 | 0.534 | cited code-du-travail:61 |
| g154 | arabizi | single | code-du-travail:152 | code-du-travail:152, code-du-travail:269, code-du-travail:154, code-du-travail:156 | 1 | 0.567 | cited code-du-travail:152 |
| g155 | arabizi | single | code-du-travail:269 | code-du-travail:269, code-de-la-famille:166, code-de-la-famille:176, code-du-travail:152, code-du-travail:270 | 1 | 0.465 | cited code-de-la-famille:176 |
| g156 | arabizi | single | code-du-travail:231 | code-du-travail:231, code-du-travail:251, code-du-travail:237, code-du-travail:232 | 1 | 0.721 | cited code-du-travail:231 |
| g157 | arabizi | single | code-du-travail:72 | code-du-travail:72, code-du-travail:28, code-du-travail:513, code-du-travail:160 | 1 | 0.727 | cited code-du-travail:72 |
| g158 | arabizi | single | code-du-travail:201 | code-du-travail:201, code-du-travail:199, code-du-travail:174, code-du-travail:202 | 1 | 0.530 | cited code-du-travail:201 |
| g159 | arabizi | single | code-du-travail:43 | code-du-travail:43, code-du-travail:34, code-du-travail:51, code-du-travail:82 | 1 | 0.677 | cited code-du-travail:43 |
| g160 | arabizi | multi_article | code-de-la-famille:40, code-de-la-famille:42, code-de-la-famille:43 | code-de-la-famille:41, code-de-la-famille:42, code-de-la-famille:40, code-de-la-famille:44, code-de-la-famille:46 | 2 | 0.379 | cited code-de-la-famille:40 |
| g161 | arabizi | single | code-de-la-famille:171 | code-de-la-famille:167, code-de-la-famille:164, code-de-la-famille:85, code-de-la-famille:166 | - | 0.488 | cited code-de-la-famille:85 |
| g162 | arabizi | single | code-de-la-famille:202 | code-de-la-famille:202, code-du-travail:12, code-de-la-famille:200, code-de-la-famille:83 | 1 | 0.423 | cited code-de-la-famille:202 |
| g163 | arabizi | multi_article | code-de-la-famille:19, code-de-la-famille:20 | code-de-la-famille:19, code-de-la-famille:20, code-de-la-famille:17, code-de-la-famille:16 | 1 | 0.383 | cited code-de-la-famille:19 |
| g164 | arabizi | single | loi-09-08:10 | loi-09-08:57, decret-2-09-165:34, loi-09-08:10 | 3 | 0.269 | cited loi-09-08:57 |
| g165 | arabizi | single | code-de-la-famille:351 | code-de-la-famille:366, code-de-la-famille:370, code-de-la-famille:349, code-de-la-famille:369, code-de-la-famille:351 | 5 | 0.458 | cited code-de-la-famille:370 |
| g166 | arabizi | no_answer | - | code-du-travail:394, code-du-travail:171, code-du-travail:375, code-du-travail:391, code-du-travail:361 | - | 0.243 | refused (out_of_scope) |
| g167 | arabizi | no_answer | - | code-de-la-famille:179, decret-2-09-165:49, decret-2-09-165:46, code-de-la-famille:359 | - | 0.082 | cited decret-2-09-165:49 |
