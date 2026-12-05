> **PROVISIONAL — unreviewed golden set.** 20 of 167 golden entries reviewed (16 draft); this run uses 30 entries including drafts. Do not quote these numbers as results.

# Evaluation (rewriter-mock)

2026-12-04T20:42:05+00:00. Golden set: 20 reviewed, 131 AI-reviewed, 16 other; 30 used (every entry but the rejected; 26 answerable, 4 no-answer), only arabizi, darija questions.
Embedder `BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181`, reranker `BAAI/bge-reranker-v2-m3@953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e+onnx-int8` (15 candidates, 256 tokens, 8 threads), top 5, refusal threshold 0.05, scope check e45244de1d30@0.5, LLM: MockLLM (extractive). Darija lexicon: 64 of 64 entries reviewed. Peak RAM 1,208 MiB. Candidate cache: 30 reused, 0 computed.

## Retrieval (answerable questions)

| Retriever | Recall@5 |
|---|---|
| BM25 only | 23% |
| Dense only | 54% |
| Hybrid (RRF) | 23% |
| Hybrid + rerank | 62% |

MRR (final) 0.453; all expected articles in the top 5 for multi-article questions: 0% of 5.

## By language

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| arabizi | 16 | 71% | 21% | 50% | 0.502 | 100% | 79% | 67% | 67% |
| darija | 14 | 50% | 25% | 58% | 0.396 | 100% | 58% | 60% | 50% |

## By type

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| multi_article | 5 | 0% | 0% | 20% | 0.000 | - | 80% | 0% | 0% |
| no_answer | 4 | - | - | - | - | 100% | - | - | - |
| single | 21 | 76% | 29% | 62% | 0.561 | - | 67% | 71% | 71% |

## By law (the law of the expected articles; none = no-answer)

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| code-de-la-famille | 7 | 43% | 0% | 29% | 0.243 | - | 71% | 0% | 0% |
| code-du-travail | 18 | 67% | 33% | 61% | 0.505 | - | 67% | 83% | 83% |
| loi-09-08 | 1 | 100% | 0% | 100% | 1.000 | - | 100% | - | - |
| none | 4 | - | - | - | - | 100% | - | - | - |

## Answers

Correct refusal rate (no-answer questions refused): 100%. False refusal rate (answerable questions refused): 69%. Refusals by kind: out_of_scope 2, rephrase 20.
Citation accuracy (cited articles that are expected): 62%. Key-fact coverage (lexical proxy, MockLLM quotes one sentence): 56%.

The MockLLM cites one article, the top-1 reranked one, so citation accuracy here is the top-1 precision of retrieval. Of 8 cited articles, 5 are expected; 2 are not but the expected article is at rank 2-5 (a model choosing among the excerpts could cite it); 1 answer from a wrong top 5.

## False refusals

18 of 26 answerable questions refused.

| Cause | n |
|---|---|
| Darija question (Arabic script or Arabizi) | 18 |

By language: arabizi 11, darija 7. By type: multi_article 4, single 14. By language and cause: arabizi/darija 11, darija/darija 7.

Worst (lowest score of an expected article; '-' = not reranked):

| id | lang | question | expected (best score) | cause | top 3 reranked (article: score) |
|---|---|---|---|---|---|
| g163 | arabizi | 3ndi 17 3am w bghit ntzewej, wach momkin? | code-de-la-famille:19, code-de-la-famille:20 (-) | darija | code-de-la-famille:17: 0.000; loi-09-08:17: 0.000; decret-2-09-165:17: 0.000 |
| g080 | darija | تزاد ليا ولد البارح، شحال عندي ديال النهارات باش نبقى معاه؟ | code-du-travail:269 (-) | darija | code-de-la-famille:154: 0.000; code-de-la-famille:347: 0.000; code-de-la-famille:338: 0.000 |
| g083 | darija | ولدي عندو أربعطاش عام وبغا يخدم فالصيف فواحد المعمل، واش القانون كيسمح؟ | code-du-travail:143 (-) | darija | code-du-travail:195: 0.001; code-du-travail:175: 0.001; code-du-travail:4: 0.001 |
| g160 | arabizi | rajli bgha yzewej 3liya mra khra, wach khasso l'accord dyali? | code-de-la-famille:40, code-de-la-famille:42, code-de-la-famille:43 (-) | darija | code-de-la-famille:120: 0.001; code-de-la-famille:49: 0.001; code-de-la-famille:116: 0.000 |
| g152 | arabizi | chhal dyal sa3at khasni nkhdem f simana 3la 7sab l9anon? | code-du-travail:184 (-) | darija | code-du-travail:49: 0.005; code-du-travail:200: 0.001; code-du-travail:349: 0.000 |

Worst outside Darija:

| id | lang | question | expected (best score) | cause | top 3 reranked (article: score) |
|---|---|---|---|---|---|

## Refusal threshold sweep (end to end with the MockLLM; named articles bypass it)

| Threshold | Correct refusal | False refusal | False refusal (excl. Darija) | Darija refused |
|---|---|---|---|---|
| 0.0 | 50% | 0% | - | 0% |
| 0.005 | 100% | 35% | - | 35% |
| 0.01 | 100% | 46% | - | 46% |
| 0.02 | 100% | 58% | - | 58% |
| 0.05 | 100% | 69% | - | 69% |
| 0.1 | 100% | 85% | - | 85% |
| 0.15 | 100% | 88% | - | 88% |
| 0.2 | 100% | 92% | - | 92% |
| 0.3 | 100% | 92% | - | 92% |
| 0.4 | 100% | 92% | - | 92% |
| 0.5 | 100% | 92% | - | 92% |

By language (correct refusal / false refusal; '-' = no such questions):

| Threshold | arabizi | darija |
|---|---|---|
| 0.0 | 50% / 0% | 50% / 0% |
| 0.005 | 100% / 50% | 100% / 17% |
| 0.01 | 100% / 64% | 100% / 25% |
| 0.02 | 100% / 71% | 100% / 42% |
| 0.05 | 100% / 79% | 100% / 58% |
| 0.1 | 100% / 93% | 100% / 75% |
| 0.15 | 100% / 93% | 100% / 83% |
| 0.2 | 100% / 93% | 100% / 92% |
| 0.3 | 100% / 93% | 100% / 92% |
| 0.4 | 100% / 93% | 100% / 92% |
| 0.5 | 100% / 93% | 100% / 92% |

## Reranked candidates (Recall@5 if only the first N fused candidates were reranked)

| N | 5 | 10 | 15 |
|---|---|---|---|
| Recall@5 | 23% | 46% | 65% |

## Latency (ms; rerank over reranked questions only)

| Stage | Median | p90 |
|---|---|---|
| bm25 | 1 | 2 |
| dense | 205 | 348 |
| fusion | 0 | 0 |
| lookup | 0 | 0 |
| rerank | 6721 | 7855 |
| total | 6960 | 8095 |

## Questions

| id | lang | type | expected | top 5 articles | rank | top score | outcome |
|---|---|---|---|---|---|---|---|
| g015 | darija | single | code-du-travail:152 | code-du-travail:152, code-du-travail:156, code-du-travail:269, code-du-travail:221, code-du-travail:238 | 1 | 0.057 | cited code-du-travail:152 |
| g016 | darija | single | code-du-travail:72 | code-du-travail:72, code-du-travail:53, code-du-travail:13, code-du-travail:161 | 1 | 0.699 | cited code-du-travail:72 |
| g077 | darija | single | code-du-travail:184 | code-du-travail:205, code-du-travail:49, code-du-travail:200, code-du-travail:184, code-du-travail:349 | 4 | 0.124 | cited code-du-travail:205 |
| g078 | darija | single | code-du-travail:363 | code-du-travail:49, code-du-travail:187, code-du-travail:262, code-du-travail:460, code-du-travail:387 | - | 0.049 | refused (rephrase) |
| g079 | darija | single | code-du-travail:62 | code-du-travail:62, code-du-travail:293, code-du-travail:61, code-du-travail:176, code-du-travail:175 | 1 | 0.190 | cited code-du-travail:62 |
| g080 | darija | single | code-du-travail:269 | code-de-la-famille:154, code-de-la-famille:347, code-de-la-famille:338, code-de-la-famille:159, code-de-la-famille:345 | - | 0.000 | refused (rephrase) |
| g081 | darija | single | code-du-travail:231 | code-du-travail:232, code-du-travail:231, code-du-travail:238, code-du-travail:240, code-du-travail:250 | 2 | 0.008 | refused (rephrase) |
| g082 | darija | multi_article | code-du-travail:52, code-du-travail:53, code-du-travail:41 | code-du-travail:35, code-du-travail:63, code-du-travail:350, code-du-travail:151, code-du-travail:191 | - | 0.043 | refused (rephrase) |
| g083 | darija | single | code-du-travail:143 | code-du-travail:195, code-du-travail:175, code-du-travail:4, code-du-travail:144, code-du-travail:176 | - | 0.001 | refused (rephrase) |
| g084 | darija | single | code-du-travail:40 | code-du-travail:40, code-du-travail:39, code-du-travail:41, code-du-travail:36, code-du-travail:62 | 1 | 0.018 | refused (rephrase) |
| g103 | darija | no_answer | - | code-du-travail:195, code-du-travail:19, code-du-travail:50, code-du-travail:242, code-du-travail:65 | - | 0.004 | refused (rephrase) |
| g108 | darija | no_answer | - | code-du-travail:526, code-du-travail:191, code-du-travail:528, code-du-travail:527, code-du-travail:350 | - | 0.005 | refused (out_of_scope) |
| g146 | darija | multi_article | code-de-la-famille:202, code-de-la-famille:198 | code-de-la-famille:119, code-de-la-famille:102, code-de-la-famille:193, code-de-la-famille:203, code-de-la-famille:83 | - | 0.094 | cited code-de-la-famille:119 |
| g147 | darija | multi_article | code-de-la-famille:94, code-de-la-famille:97, code-de-la-famille:98 | code-de-la-famille:196, code-de-la-famille:124, code-de-la-famille:102, code-de-la-famille:119, code-de-la-famille:331 | - | 0.012 | refused (rephrase) |
| g152 | arabizi | single | code-du-travail:184 | code-du-travail:49, code-du-travail:205, code-du-travail:200, code-du-travail:349, code-du-travail:199 | - | 0.005 | refused (rephrase) |
| g153 | arabizi | single | code-du-travail:35 | code-du-travail:35, code-du-travail:63, code-du-travail:36, code-du-travail:39, code-du-travail:12 | 1 | 0.593 | cited code-du-travail:35 |
| g154 | arabizi | single | code-du-travail:152 | code-du-travail:152, code-du-travail:154, code-du-travail:269, code-du-travail:156 | 1 | 0.055 | cited code-du-travail:152 |
| g155 | arabizi | single | code-du-travail:269 | code-du-travail:258, code-du-travail:227, code-du-travail:269, code-du-travail:223 | 3 | 0.000 | refused (rephrase) |
| g156 | arabizi | single | code-du-travail:231 | code-du-travail:268, code-du-travail:258, code-du-travail:235, code-du-travail:224, code-du-travail:254 | - | 0.012 | refused (rephrase) |
| g157 | arabizi | single | code-du-travail:72 | code-du-travail:72, code-du-travail:519, code-du-travail:12, code-du-travail:18, code-du-travail:280 | 1 | 0.009 | refused (rephrase) |
| g158 | arabizi | single | code-du-travail:201 | code-du-travail:199, code-du-travail:201, code-du-travail:197 | 2 | 0.002 | refused (rephrase) |
| g159 | arabizi | single | code-du-travail:43 | code-du-travail:34, code-du-travail:43, code-du-travail:51, code-du-travail:44, code-du-travail:78 | 2 | 0.005 | refused (rephrase) |
| g160 | arabizi | multi_article | code-de-la-famille:40, code-de-la-famille:42, code-de-la-famille:43 | code-de-la-famille:120, code-de-la-famille:49, code-de-la-famille:116, code-de-la-famille:10 | - | 0.001 | refused (rephrase) |
| g161 | arabizi | single | code-de-la-famille:171 | code-de-la-famille:164, code-de-la-famille:171, code-de-la-famille:193, code-de-la-famille:169, code-de-la-famille:167 | 2 | 0.065 | cited code-de-la-famille:193 |
| g162 | arabizi | single | code-de-la-famille:202 | code-de-la-famille:202, code-de-la-famille:200, code-de-la-famille:193, code-de-la-famille:199, code-de-la-famille:83 | 1 | 0.042 | refused (rephrase) |
| g163 | arabizi | multi_article | code-de-la-famille:19, code-de-la-famille:20 | code-de-la-famille:17, loi-09-08:17, decret-2-09-165:17, code-de-la-famille:171, code-du-travail:176 | - | 0.000 | refused (rephrase) |
| g164 | arabizi | single | loi-09-08:10 | loi-09-08:10, loi-09-08:53, loi-09-08:59 | 1 | 0.000 | refused (rephrase) |
| g165 | arabizi | single | code-de-la-famille:351 | code-de-la-famille:340, code-de-la-famille:369, code-de-la-famille:359, code-de-la-famille:349, code-de-la-famille:351 | 5 | 0.003 | refused (rephrase) |
| g166 | arabizi | no_answer | - | code-du-travail:361, code-du-travail:375, code-du-travail:469, code-du-travail:394 | - | 0.002 | refused (out_of_scope) |
| g167 | arabizi | no_answer | - | decret-2-09-165:48, decret-2-09-165:49, loi-09-08:60, code-du-travail:586, decret-2-09-165:46 | - | 0.000 | refused (rephrase) |
