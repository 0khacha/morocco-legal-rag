> **PROVISIONAL — unreviewed golden set.** 20 of 167 golden entries reviewed (16 draft); this run uses 30 entries including drafts. Do not quote these numbers as results.

# Evaluation (bench-dz-msa-2cpu)

2026-12-05T17:19:36+00:00. Golden set: 20 reviewed, 131 AI-reviewed, 16 other; 30 used (every entry but the rejected; 26 answerable, 4 no-answer), only arabizi, darija questions.
Embedder `BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181`, reranker `BAAI/bge-reranker-v2-m3@953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e+onnx-int8` (15 candidates, 256 tokens, 2 threads), top 5, refusal threshold 0.05, scope check e45244de1d30@0.5, LLM: MockLLM (extractive). Darija lexicon: 64 of 64 entries reviewed. Peak RAM 1,191 MiB. Candidate cache: 30 reused, 0 computed.

## Retrieval (answerable questions)

| Retriever | Recall@5 |
|---|---|
| BM25 only | 50% |
| Dense only | 85% |
| Hybrid (RRF) | 88% |
| Hybrid + rerank | 85% |

MRR (final) 0.808; all expected articles in the top 5 for multi-article questions: 40% of 5.

## By language

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| arabizi | 16 | 86% | 57% | 93% | 0.821 | 100% | 0% | 79% | 59% |
| darija | 14 | 83% | 42% | 75% | 0.792 | 100% | 0% | 67% | 33% |

## By type

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| multi_article | 5 | 80% | 20% | 60% | 0.700 | - | 0% | 60% | 23% |
| no_answer | 4 | - | - | - | - | 100% | - | - | - |
| single | 21 | 86% | 57% | 90% | 0.833 | - | 0% | 76% | 59% |

## By law (the law of the expected articles; none = no-answer)

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| code-de-la-famille | 7 | 57% | 14% | 57% | 0.500 | - | 0% | 43% | 23% |
| code-du-travail | 18 | 94% | 61% | 94% | 0.917 | - | 0% | 83% | 62% |
| loi-09-08 | 1 | 100% | 100% | 100% | 1.000 | - | 0% | 100% | 0% |
| none | 4 | - | - | - | - | 100% | - | - | - |

## Answers

Correct refusal rate (no-answer questions refused): 100%. False refusal rate (answerable questions refused): 0%. Refusals by kind: out_of_scope 3, rephrase 1.
Citation accuracy (cited articles that are expected): 73%. Key-fact coverage (lexical proxy, MockLLM quotes one sentence): 46%.

The MockLLM cites one article, the top-1 reranked one, so citation accuracy here is the top-1 precision of retrieval. Of 26 cited articles, 19 are expected; 3 are not but the expected article is at rank 2-5 (a model choosing among the excerpts could cite it); 4 answer from a wrong top 5.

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
| 0.1 | 100% | 8% | - | 8% |
| 0.15 | 100% | 8% | - | 8% |
| 0.2 | 100% | 19% | - | 19% |
| 0.3 | 100% | 27% | - | 27% |
| 0.4 | 100% | 46% | - | 46% |
| 0.5 | 100% | 46% | - | 46% |

By language (correct refusal / false refusal; '-' = no such questions):

| Threshold | arabizi | darija |
|---|---|---|
| 0.0 | 50% / 0% | 100% / 0% |
| 0.005 | 100% / 0% | 100% / 0% |
| 0.01 | 100% / 0% | 100% / 0% |
| 0.02 | 100% / 0% | 100% / 0% |
| 0.05 | 100% / 0% | 100% / 0% |
| 0.1 | 100% / 7% | 100% / 8% |
| 0.15 | 100% / 7% | 100% / 8% |
| 0.2 | 100% / 14% | 100% / 25% |
| 0.3 | 100% / 21% | 100% / 33% |
| 0.4 | 100% / 36% | 100% / 58% |
| 0.5 | 100% / 36% | 100% / 58% |

## Reranked candidates (Recall@5 if only the first N fused candidates were reranked)

| N | 5 | 10 | 15 |
|---|---|---|---|
| Recall@5 | 85% | 88% | 85% |

## Latency (ms; rerank over reranked questions only)

| Stage | Median | p90 |
|---|---|---|
| bm25 | 3 | 6 |
| dense | 370 | 2616 |
| fusion | 0 | 0 |
| lookup | 0 | 0 |
| rerank | 3991 | 4533 |
| total | 4582 | 6551 |

## Questions

| id | lang | type | expected | top 5 articles | rank | top score | outcome |
|---|---|---|---|---|---|---|---|
| g015 | darija | single | code-du-travail:152 | code-du-travail:269, code-du-travail:152, code-du-travail:154 | 2 | 0.386 | cited code-du-travail:269 |
| g016 | darija | single | code-du-travail:72 | code-du-travail:72, code-du-travail:63, code-du-travail:159, code-du-travail:160 | 1 | 0.991 | cited code-du-travail:72 |
| g077 | darija | single | code-du-travail:184 | code-du-travail:184, code-du-travail:200, code-du-travail:205, code-du-travail:206 | 1 | 0.357 | cited code-du-travail:205 |
| g078 | darija | single | code-du-travail:363 | code-du-travail:369, code-du-travail:366, code-du-travail:52, code-du-travail:347, code-du-travail:367 | - | 0.825 | cited code-du-travail:369 |
| g079 | darija | single | code-du-travail:62 | code-du-travail:62, code-du-travail:61, code-du-travail:64, code-du-travail:41, code-du-travail:13 | 1 | 0.996 | cited code-du-travail:62 |
| g080 | darija | single | code-du-travail:269 | code-du-travail:269, code-de-la-famille:166, code-du-travail:152, code-de-la-famille:176, code-du-travail:156 | 1 | 0.178 | cited code-du-travail:269 |
| g081 | darija | single | code-du-travail:231 | code-du-travail:231, code-du-travail:232, code-du-travail:238, code-du-travail:239, code-du-travail:240 | 1 | 0.361 | cited code-du-travail:231 |
| g082 | darija | multi_article | code-du-travail:52, code-du-travail:53, code-du-travail:41 | code-du-travail:52, code-du-travail:53, code-du-travail:57, code-du-travail:41, code-du-travail:70 | 1 | 0.259 | cited code-du-travail:52 |
| g083 | darija | single | code-du-travail:143 | code-du-travail:143, code-du-travail:180, code-du-travail:145, code-du-travail:191 | 1 | 0.052 | cited code-du-travail:143 |
| g084 | darija | single | code-du-travail:40 | code-du-travail:40, code-du-travail:41, code-du-travail:62, code-du-travail:39, code-du-travail:77 | 1 | 0.934 | cited code-du-travail:40 |
| g103 | darija | no_answer | - | code-du-travail:195, code-du-travail:176, code-du-travail:248, code-du-travail:210, code-du-travail:208 | - | 0.059 | refused (out_of_scope) |
| g108 | darija | no_answer | - | code-du-travail:350, code-du-travail:526, code-du-travail:53, code-du-travail:184, code-du-travail:387 | - | 0.017 | refused (out_of_scope) |
| g146 | darija | multi_article | code-de-la-famille:202, code-de-la-famille:198 | code-de-la-famille:85, code-de-la-famille:119, code-de-la-famille:83, code-de-la-famille:88, code-de-la-famille:102 | - | 0.151 | cited code-de-la-famille:85 |
| g147 | darija | multi_article | code-de-la-famille:94, code-de-la-famille:97, code-de-la-famille:98 | code-de-la-famille:98, code-de-la-famille:120, code-de-la-famille:89, code-de-la-famille:114 | 1 | 0.590 | cited code-de-la-famille:98 |
| g152 | arabizi | single | code-du-travail:184 | code-du-travail:184, code-du-travail:200, code-du-travail:349 | 1 | 0.914 | cited code-du-travail:184 |
| g153 | arabizi | single | code-du-travail:35 | code-du-travail:35, code-du-travail:41, code-du-travail:61, code-du-travail:64, code-du-travail:77 | 1 | 0.977 | cited code-du-travail:35 |
| g154 | arabizi | single | code-du-travail:152 | code-du-travail:152, code-du-travail:269, code-du-travail:154, code-du-travail:156, code-du-travail:165 | 1 | 0.892 | cited code-du-travail:152 |
| g155 | arabizi | single | code-du-travail:269 | code-du-travail:269, code-du-travail:152, code-de-la-famille:176, code-du-travail:154, code-du-travail:270 | 1 | 0.178 | cited code-du-travail:269 |
| g156 | arabizi | single | code-du-travail:231 | code-du-travail:231, code-du-travail:245, code-du-travail:244, code-du-travail:232 | 1 | 0.765 | cited code-du-travail:231 |
| g157 | arabizi | single | code-du-travail:72 | code-du-travail:72, code-du-travail:513, code-du-travail:271, code-du-travail:77 | 1 | 0.993 | cited code-du-travail:72 |
| g158 | arabizi | single | code-du-travail:201 | code-du-travail:201, code-du-travail:202, code-du-travail:199, code-du-travail:203 | 1 | 0.886 | cited code-du-travail:201 |
| g159 | arabizi | single | code-du-travail:43 | code-du-travail:43, code-du-travail:34, code-du-travail:51, code-du-travail:83 | 1 | 0.694 | cited code-du-travail:43 |
| g160 | arabizi | multi_article | code-de-la-famille:40, code-de-la-famille:42, code-de-la-famille:43 | code-de-la-famille:45, code-de-la-famille:40, code-de-la-famille:46, code-de-la-famille:44, code-de-la-famille:42 | 2 | 0.275 | cited code-de-la-famille:45 |
| g161 | arabizi | single | code-de-la-famille:171 | code-de-la-famille:88, code-de-la-famille:85, code-de-la-famille:54, code-de-la-famille:164, code-de-la-famille:167 | - | 0.360 | cited code-de-la-famille:88 |
| g162 | arabizi | single | code-de-la-famille:202 | code-de-la-famille:202, code-de-la-famille:200, code-de-la-famille:83, code-du-travail:12, code-de-la-famille:136 | 1 | 0.727 | cited code-de-la-famille:202 |
| g163 | arabizi | multi_article | code-de-la-famille:19, code-de-la-famille:20 | code-de-la-famille:19, code-de-la-famille:20, code-de-la-famille:17, code-de-la-famille:16 | 1 | 0.344 | cited code-de-la-famille:19 |
| g164 | arabizi | single | loi-09-08:10 | loi-09-08:10, loi-09-08:4, loi-09-08:57 | 1 | 0.061 | cited loi-09-08:10 |
| g165 | arabizi | single | code-de-la-famille:351 | code-de-la-famille:359, code-de-la-famille:349, code-de-la-famille:393, code-de-la-famille:370, code-de-la-famille:369 | - | 0.908 | cited code-de-la-famille:359 |
| g166 | arabizi | no_answer | - | code-du-travail:394, code-du-travail:361, code-du-travail:521, code-du-travail:375 | - | 0.010 | refused (out_of_scope) |
| g167 | arabizi | no_answer | - | code-de-la-famille:179, code-de-la-famille:166, decret-2-09-165:49, decret-2-09-165:46 | - | 0.001 | refused (rephrase) |
