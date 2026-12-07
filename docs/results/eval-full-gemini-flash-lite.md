# Evaluation (full-gemini-flash-lite)

2026-12-06T00:54:36+00:00. Golden set: 20 reviewed, 131 AI-reviewed, 16 other; 151 used (AI-reviewed and human-reviewed; 124 answerable, 27 no-answer).
Embedder `BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181`, reranker `BAAI/bge-reranker-v2-m3@953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e+onnx-int8` (15 candidates, 256 tokens, 8 threads), top 5, refusal threshold 0.05, scope check e45244de1d30@0.5, answers: `gemini:gemini-3.5-flash-lite:v2`. Darija lexicon: 64 of 64 entries reviewed. Peak RAM 1,223 MiB. Answer model in this run: 18 Gemini calls (0 retries after a rate limit, 0 failed), 92 cache hits; tokens: 27764 prompt, 3711 output, 26336 thinking. Candidate cache: 151 reused, 0 computed.

## Retrieval (answerable questions)

| Retriever | Recall@5 |
|---|---|
| BM25 only | 35% |
| Dense only | 83% |
| Hybrid (RRF) | 71% |
| Hybrid + rerank | 89% |

MRR (final) 0.794; all expected articles in the top 5 for multi-article questions: 42% of 24.

## By language

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| ar | 67 | 88% | 34% | 80% | 0.780 | 100% | 20% | 81% | 78% |
| darija | 14 | 92% | 42% | 75% | 0.833 | 100% | 0% | 71% | 61% |
| fr | 70 | 89% | 34% | 88% | 0.799 | 100% | 30% | 82% | 72% |

## By type

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| multi_article | 24 | 83% | 33% | 79% | 0.731 | - | 33% | 72% | 54% |
| named_article | 14 | 100% | 57% | 71% | 1.000 | - | 0% | 100% | 62% |
| no_answer | 27 | - | - | - | - | 100% | - | - | - |
| single | 86 | 88% | 31% | 86% | 0.778 | - | 23% | 79% | 84% |

## By law (the law of the expected articles; none = no-answer)

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| code-de-la-famille | 21 | 76% | 14% | 71% | 0.668 | - | 33% | 68% | 50% |
| code-du-travail | 90 | 90% | 43% | 83% | 0.810 | - | 19% | 80% | 78% |
| decret-2-09-165 | 2 | 100% | 0% | 100% | 0.625 | - | 0% | 100% | 100% |
| loi-09-08 | 11 | 100% | 9% | 100% | 0.932 | - | 36% | 100% | 75% |
| none | 27 | - | - | - | - | 100% | - | - | - |

## Answers

Answerable questions (124): **90 correct answers** (an expected article cited), **6 wrong answers** (no expected article cited; 5%), 28 refused.
Correct refusal rate (no-answer questions refused): 100%. False refusal rate (answerable questions refused): 23%. Refusals by kind: model_refused 9, not_found 26, out_of_scope 19, uncited 1.
Citation accuracy (cited articles that are expected): 80%. Key-fact coverage (lexical proxy on the printed quotes): 74%.

The MockLLM cites one article, the top-1 reranked one, so citation accuracy here is the top-1 precision of retrieval. Of 123 cited articles, 98 are expected; 14 are not but the expected article is at rank 2-5 (a model choosing among the excerpts could cite it); 11 answer from a wrong top 5.

## False refusals

28 of 124 answerable questions refused.

| Cause | n |
|---|---|
| expected article in the top 5, refused after generation (citations) | 3 |
| expected article in the top 5, top rerank score below the threshold | 17 |
| expected article not in the top 5 (wrong article retrieved) | 8 |

By language: ar 11, fr 17. By type: multi_article 8, single 20. By language and cause: ar/generation 2, ar/low_score_correct 5, ar/wrong_article 4, fr/generation 1, fr/low_score_correct 12, fr/wrong_article 4.

Worst (lowest score of an expected article; '-' = not reranked):

| id | lang | question | expected (best score) | cause | top 3 reranked (article: score) |
|---|---|---|---|---|---|
| g045 | fr | J'ai signé ma fiche de paie en écrivant que je l'approuvais, mais il manque une prime. Ai-je perdu le droit de la réclamer ? | code-du-travail:370 (-) | wrong_article | code-du-travail:389: 0.003; code-du-travail:361: 0.003; code-du-travail:350: 0.002 |
| g046 | fr | J'ai quitté mon travail il y a trois ans et je n'ai jamais touché ma dernière paie. Puis-je encore la réclamer ? | code-du-travail:395 (-) | wrong_article | code-du-travail:270: 0.006; code-du-travail:41: 0.004; code-du-travail:351: 0.003 |
| g021 | fr | Mon employeur veut me faire signer un CDD pour un poste qui existe toute l'année. Il a le droit ? | code-du-travail:16 (-) | wrong_article | code-du-travail:17: 0.010; code-du-travail:83: 0.008; code-du-travail:19: 0.006 |
| g064 | ar | توفي والدي أمس. كم يوما يحق لي أن أتغيب عن العمل؟ | code-du-travail:274 (-) | wrong_article | code-du-travail:49: 0.183; code-du-travail:49: 0.098; code-du-travail:271: 0.069 |
| g098 | ar | كيف تقسم التركة بين الأبناء والبنات؟ | code-de-la-famille:351 (-) | wrong_article | code-de-la-famille:359: 0.579; code-de-la-famille:349: 0.248; code-de-la-famille:193: 0.218 |

Worst outside Darija:

| id | lang | question | expected (best score) | cause | top 3 reranked (article: score) |
|---|---|---|---|---|---|
| g045 | fr | J'ai signé ma fiche de paie en écrivant que je l'approuvais, mais il manque une prime. Ai-je perdu le droit de la réclamer ? | code-du-travail:370 (-) | wrong_article | code-du-travail:389: 0.003; code-du-travail:361: 0.003; code-du-travail:350: 0.002 |
| g046 | fr | J'ai quitté mon travail il y a trois ans et je n'ai jamais touché ma dernière paie. Puis-je encore la réclamer ? | code-du-travail:395 (-) | wrong_article | code-du-travail:270: 0.006; code-du-travail:41: 0.004; code-du-travail:351: 0.003 |
| g021 | fr | Mon employeur veut me faire signer un CDD pour un poste qui existe toute l'année. Il a le droit ? | code-du-travail:16 (-) | wrong_article | code-du-travail:17: 0.010; code-du-travail:83: 0.008; code-du-travail:19: 0.006 |
| g064 | ar | توفي والدي أمس. كم يوما يحق لي أن أتغيب عن العمل؟ | code-du-travail:274 (-) | wrong_article | code-du-travail:49: 0.183; code-du-travail:49: 0.098; code-du-travail:271: 0.069 |
| g098 | ar | كيف تقسم التركة بين الأبناء والبنات؟ | code-de-la-famille:351 (-) | wrong_article | code-de-la-famille:359: 0.579; code-de-la-famille:349: 0.248; code-de-la-famille:193: 0.218 |

## Refusal threshold sweep (questions the threshold refused are answered by MockLLM, the others by the answer model; named articles bypass it)

| Threshold | Correct refusal | False refusal | False refusal (excl. Darija) | Darija refused |
|---|---|---|---|---|
| 0.0 | 63% | 6% | 7% | 0% |
| 0.005 | 89% | 10% | 11% | 0% |
| 0.01 | 93% | 13% | 14% | 0% |
| 0.02 | 96% | 19% | 21% | 0% |
| 0.05 | 100% | 23% | 25% | 0% |
| 0.1 | 100% | 31% | 35% | 0% |
| 0.15 | 100% | 34% | 38% | 0% |
| 0.2 | 100% | 40% | 44% | 0% |
| 0.3 | 100% | 47% | 51% | 8% |
| 0.4 | 100% | 49% | 54% | 8% |
| 0.5 | 100% | 52% | 57% | 8% |

By language (correct refusal / false refusal; '-' = no such questions):

| Threshold | ar | darija | fr |
|---|---|---|---|
| 0.0 | 45% / 11% | 100% / 0% | 71% / 4% |
| 0.005 | 91% / 12% | 100% / 0% | 86% / 9% |
| 0.01 | 91% / 16% | 100% / 0% | 93% / 12% |
| 0.02 | 100% / 20% | 100% / 0% | 93% / 21% |
| 0.05 | 100% / 20% | 100% / 0% | 100% / 30% |
| 0.1 | 100% / 29% | 100% / 0% | 100% / 41% |
| 0.15 | 100% / 30% | 100% / 0% | 100% / 45% |
| 0.2 | 100% / 38% | 100% / 0% | 100% / 50% |
| 0.3 | 100% / 45% | 100% / 8% | 100% / 57% |
| 0.4 | 100% / 48% | 100% / 8% | 100% / 59% |
| 0.5 | 100% / 50% | 100% / 8% | 100% / 64% |

## Reranked candidates (Recall@5 if only the first N fused candidates were reranked)

| N | 5 | 10 | 15 |
|---|---|---|---|
| Recall@5 | 72% | 81% | 87% |

## Latency (ms; rerank over reranked questions only)

| Stage | Median | p90 |
|---|---|---|
| bm25 | 1 | 1 |
| dense | 174 | 292 |
| fusion | 0 | 0 |
| generate | 0 | 2605 |
| lookup | 0 | 0 |
| rerank | 1715 | 2334 |
| total | 1886 | 6295 |

## Questions

| id | lang | type | expected | top 5 articles | rank | top score | outcome |
|---|---|---|---|---|---|---|---|
| g001 | fr | single | code-du-travail:14 | code-du-travail:14, code-du-travail:502, code-du-travail:13, code-du-travail:80 | 1 | 0.886 | cited code-du-travail:14 |
| g002 | fr | single | code-du-travail:13 | code-du-travail:13, code-du-travail:14, code-du-travail:502, code-du-travail:51 | 1 | 0.281 | cited code-du-travail:13 |
| g003 | fr | multi_article | code-du-travail:52, code-du-travail:53 | code-du-travail:55, code-du-travail:52, code-du-travail:53, code-du-travail:351, code-du-travail:264 | 2 | 0.456 | cited code-du-travail:52, code-du-travail:55, code-du-travail:53 |
| g004 | fr | single | code-du-travail:201 | code-du-travail:201, code-du-travail:202, code-du-travail:197, code-du-travail:203 | 1 | 0.703 | cited code-du-travail:201 |
| g005 | fr | single | code-du-travail:205 | code-du-travail:213, code-du-travail:205, code-du-travail:216, code-du-travail:206 | 2 | 0.048 | refused (not_found) |
| g006 | fr | single | code-du-travail:159 | code-du-travail:160, code-du-travail:159, code-du-travail:158, code-du-travail:152, code-du-travail:154 | 2 | 0.984 | cited code-du-travail:159 |
| g007 | fr | single | code-du-travail:72 | code-du-travail:72, code-du-travail:271, code-du-travail:141, code-du-travail:160 | 1 | 0.847 | cited code-du-travail:72 |
| g008 | ar | multi_article | code-du-travail:231, code-du-travail:232 | code-du-travail:231, code-du-travail:253, code-du-travail:232, code-du-travail:238, code-du-travail:240 | 1 | 0.697 | cited code-du-travail:231, code-du-travail:232 |
| g009 | ar | single | code-du-travail:161 | code-du-travail:161, code-du-travail:165, code-du-travail:162, code-du-travail:156 | 1 | 0.930 | cited code-du-travail:161 |
| g010 | ar | single | code-du-travail:274 | code-du-travail:274, code-du-travail:276, code-du-travail:49 | 1 | 0.287 | cited code-du-travail:274 |
| g011 | ar | single | code-du-travail:152 | code-du-travail:152, code-du-travail:156, code-du-travail:154, code-du-travail:161 | 1 | 0.462 | cited code-du-travail:152 |
| g012 | ar | single | code-du-travail:41 | code-du-travail:41, code-du-travail:61, code-du-travail:59, code-du-travail:82, code-du-travail:301 | 1 | 0.589 | cited code-du-travail:41 |
| g013 | ar | single | code-du-travail:43 | code-du-travail:246, code-du-travail:51, code-du-travail:34, code-du-travail:17, code-du-travail:16 | - | 0.299 | cited code-du-travail:34 |
| g014 | ar | single | code-du-travail:364 | code-du-travail:364, code-du-travail:367, code-du-travail:354, code-du-travail:369, code-du-travail:219 | 1 | 0.203 | cited code-du-travail:364 |
| g015 | darija | single | code-du-travail:152 | code-du-travail:152, code-du-travail:154, code-du-travail:156, code-du-travail:269 | 1 | 0.966 | cited code-du-travail:152, code-du-travail:154 |
| g016 | darija | single | code-du-travail:72 | code-du-travail:72, code-du-travail:77, code-du-travail:63, code-du-travail:159 | 1 | 0.999 | cited code-du-travail:72 |
| g017 | fr | named_article | code-du-travail:53 | code-du-travail:53 | 1 | - | cited code-du-travail:53 |
| g018 | ar | named_article | code-du-travail:205 | code-du-travail:205 | 1 | - | cited code-du-travail:205 |
| g019 | fr | no_answer | - | code-du-travail:31, loi-09-08:52, code-du-travail:438, code-du-travail:481 | - | 0.003 | refused (out_of_scope) |
| g020 | ar | multi_article | code-de-la-famille:136, code-de-la-famille:133, code-de-la-famille:130 | code-de-la-famille:132, code-de-la-famille:135, code-de-la-famille:136 | 3 | 0.176 | refused (model_refused) |
| g021 | fr | single | code-du-travail:16 | code-du-travail:17, code-du-travail:83, code-du-travail:19, code-du-travail:41, code-du-travail:508 | - | 0.010 | refused (not_found) |
| g022 | fr | single | code-du-travail:17 | code-du-travail:17, code-du-travail:14, code-du-travail:16, code-du-travail:34, code-du-travail:119 | 1 | 0.116 | cited code-du-travail:17 |
| g023 | fr | single | code-du-travail:18 | code-du-travail:18, code-du-travail:15, code-du-travail:501, code-du-travail:80 | 1 | 0.067 | cited code-du-travail:18 |
| g024 | fr | single | code-du-travail:19 | code-du-travail:19, code-du-travail:15, code-du-travail:17, code-de-la-famille:398 | 1 | 0.038 | refused (not_found) |
| g025 | fr | multi_article | code-du-travail:34, code-du-travail:43 | code-du-travail:43, code-du-travail:34, code-du-travail:47, code-du-travail:97, code-du-travail:45 | 1 | 0.042 | refused (not_found) |
| g026 | fr | single | code-du-travail:37 | code-du-travail:37, code-du-travail:38, code-du-travail:63, loi-09-08:63, code-du-travail:77 | 1 | 0.183 | cited code-du-travail:38, code-du-travail:37 |
| g027 | fr | multi_article | code-du-travail:62, code-du-travail:63 | code-du-travail:62, code-du-travail:40, code-du-travail:39, code-du-travail:66, code-du-travail:63 | 1 | 0.241 | cited code-du-travail:62, code-du-travail:63 |
| g028 | fr | single | code-du-travail:40 | code-du-travail:40, code-du-travail:39, code-du-travail:75, code-du-travail:41 | 1 | 0.031 | refused (not_found) |
| g029 | fr | single | code-du-travail:51 | code-du-travail:51, code-du-travail:13, code-du-travail:61, code-du-travail:293, code-du-travail:255 | 1 | 0.296 | cited code-du-travail:51, code-du-travail:13 |
| g030 | fr | multi_article | code-du-travail:66, code-du-travail:67 | code-du-travail:66, code-du-travail:62, code-du-travail:67, code-du-travail:498, code-du-travail:71 | 1 | 0.387 | cited code-du-travail:66, code-du-travail:67 |
| g031 | fr | multi_article | code-du-travail:73, code-du-travail:75 | code-du-travail:73, code-du-travail:245, code-du-travail:74, code-du-travail:72 | 1 | 0.002 | refused (not_found) |
| g032 | fr | single | code-du-travail:86 | code-du-travail:191, code-du-travail:86, code-du-travail:281, code-du-travail:321, code-du-travail:169 | 2 | 0.006 | refused (not_found) |
| g033 | fr | single | code-du-travail:104 | code-du-travail:92, code-du-travail:97, code-du-travail:112, code-du-travail:108, code-du-travail:101 | - | 0.487 | cited code-du-travail:92, code-du-travail:108 |
| g034 | fr | single | code-du-travail:138 | code-du-travail:138, code-du-travail:140, code-du-travail:139, code-du-travail:141 | 1 | 0.745 | cited code-du-travail:138 |
| g035 | fr | single | code-du-travail:154 | code-du-travail:154, code-du-travail:156, code-du-travail:159, code-du-travail:153 | 1 | 0.861 | cited code-du-travail:154 |
| g036 | fr | single | code-du-travail:172 | code-du-travail:172, code-du-travail:174, code-du-travail:177, code-du-travail:173 | 1 | 0.638 | refused (uncited) |
| g037 | fr | single | code-du-travail:185 | code-du-travail:199, code-du-travail:185, code-du-travail:184, code-du-travail:349 | 2 | 0.622 | cited code-du-travail:185 |
| g038 | fr | single | code-du-travail:198 | code-du-travail:198, code-du-travail:197, code-du-travail:202, code-du-travail:201 | 1 | 0.017 | refused (not_found) |
| g039 | fr | single | code-du-travail:206 | code-du-travail:224, code-du-travail:210, code-du-travail:206, code-du-travail:222, code-du-travail:227 | 3 | 0.279 | cited code-du-travail:206 |
| g040 | fr | single | code-du-travail:217 | code-du-travail:223, code-du-travail:226, code-du-travail:217, code-du-travail:224, code-du-travail:225 | 3 | 0.156 | cited code-du-travail:217, code-du-travail:223 |
| g041 | fr | single | code-du-travail:240 | code-du-travail:240, code-du-travail:208, code-du-travail:275, code-du-travail:269, code-du-travail:274 | 1 | 0.060 | cited code-du-travail:240 |
| g042 | fr | single | code-du-travail:269 | code-du-travail:269, code-du-travail:270, code-du-travail:156, code-du-travail:272 | 1 | 0.824 | cited code-du-travail:269 |
| g043 | fr | single | code-du-travail:304 | code-du-travail:305, code-du-travail:306, code-du-travail:327, code-du-travail:323, code-du-travail:326 | - | 0.774 | refused (model_refused) |
| g044 | fr | single | code-du-travail:363 | code-du-travail:363, code-du-travail:14, code-du-travail:366, code-du-travail:359, code-du-travail:387 | 1 | 0.076 | cited code-du-travail:363 |
| g045 | fr | single | code-du-travail:370 | code-du-travail:389, code-du-travail:361, code-du-travail:350, code-du-travail:402, code-du-travail:353 | - | 0.003 | refused (not_found) |
| g046 | fr | single | code-du-travail:395 | code-du-travail:270, code-du-travail:41, code-du-travail:351, code-du-travail:402, code-du-travail:373 | - | 0.006 | refused (not_found) |
| g047 | fr | single | code-du-travail:430 | code-du-travail:430, code-du-travail:431, code-du-travail:434, code-du-travail:447, code-du-travail:451 | 1 | 0.742 | cited code-du-travail:430 |
| g048 | fr | single | code-du-travail:457 | code-du-travail:67, code-du-travail:70, code-du-travail:457, code-du-travail:459, code-du-travail:62 | 3 | 0.695 | cited code-du-travail:457, code-du-travail:459 |
| g049 | ar | multi_article | code-du-travail:6, code-du-travail:18 | code-du-travail:6, code-du-travail:379, code-du-travail:350, code-du-travail:438, code-du-travail:145 | 1 | 0.066 | cited code-du-travail:6 |
| g050 | ar | single | code-du-travail:36 | code-du-travail:36, code-du-travail:35, code-du-travail:426, code-du-travail:417, code-du-travail:427 | 1 | 0.373 | cited code-du-travail:36 |
| g051 | ar | multi_article | code-du-travail:35, code-du-travail:63 | code-du-travail:67, code-du-travail:66, code-du-travail:64, code-du-travail:160, code-du-travail:70 | - | 0.137 | cited code-du-travail:64, code-du-travail:67 |
| g052 | ar | single | code-du-travail:61 | code-du-travail:61, code-du-travail:13, code-du-travail:293, code-du-travail:51, code-du-travail:43 | 1 | 0.957 | cited code-du-travail:61 |
| g053 | ar | single | code-du-travail:24 | code-du-travail:24, code-du-travail:337, code-du-travail:336, code-du-travail:323 | 1 | 0.655 | cited code-du-travail:24, code-du-travail:336 |
| g054 | ar | multi_article | code-du-travail:32, code-du-travail:272, code-du-travail:271 | code-du-travail:272, code-du-travail:271, code-du-travail:159, code-du-travail:32 | 1 | 0.164 | cited code-du-travail:272 |
| g055 | ar | single | code-du-travail:59 | code-du-travail:59, code-du-travail:41, code-du-travail:57, code-du-travail:53, code-du-travail:301 | 1 | 0.827 | cited code-du-travail:59, code-du-travail:41 |
| g056 | ar | single | code-du-travail:145 | code-du-travail:145, code-de-la-famille:272, code-du-travail:149, code-du-travail:147 | 1 | 0.077 | cited code-du-travail:145 |
| g057 | ar | single | code-du-travail:147 | code-du-travail:147, code-du-travail:289, code-du-travail:181, code-du-travail:144 | 1 | 0.604 | cited code-du-travail:147 |
| g058 | ar | single | code-du-travail:158 | code-du-travail:158, code-du-travail:157, code-du-travail:43, code-du-travail:51, code-du-travail:45 | 1 | 0.767 | cited code-du-travail:158, code-du-travail:157 |
| g059 | ar | single | code-du-travail:166 | code-du-travail:166, code-du-travail:265, code-du-travail:266, code-de-la-famille:23 | 1 | 0.005 | refused (not_found) |
| g060 | ar | single | code-du-travail:189 | code-du-travail:196, code-du-travail:189, code-du-travail:348, code-du-travail:227, code-du-travail:198 | 2 | 0.052 | cited code-du-travail:189 |
| g061 | ar | single | code-du-travail:233 | code-du-travail:33, code-du-travail:17, code-du-travail:16, code-du-travail:83, code-du-travail:233 | 5 | 0.196 | cited code-du-travail:233 |
| g062 | ar | single | code-du-travail:245 | code-du-travail:245, code-du-travail:244, code-du-travail:248, code-du-travail:253 | 1 | 0.969 | cited code-du-travail:245 |
| g063 | ar | multi_article | code-du-travail:184, code-du-travail:201 | code-du-travail:197, code-du-travail:200, code-du-travail:199, code-du-travail:202 | - | 0.668 | cited code-du-travail:197, code-du-travail:202 |
| g064 | ar | single | code-du-travail:274 | code-du-travail:49, code-du-travail:271, code-du-travail:272 | - | 0.183 | refused (model_refused) |
| g065 | ar | single | code-du-travail:281 | code-du-travail:281, code-du-travail:169, code-du-travail:282 | 1 | 0.732 | cited code-du-travail:281 |
| g066 | ar | multi_article | code-du-travail:304, code-du-travail:336 | code-du-travail:336, code-du-travail:304, code-du-travail:305, code-du-travail:337 | 1 | 0.806 | cited code-du-travail:336, code-du-travail:304 |
| g067 | ar | multi_article | code-du-travail:356, code-du-travail:360 | code-du-travail:360, code-du-travail:15, code-du-travail:56, code-du-travail:378 | 1 | 0.179 | cited code-du-travail:360 |
| g068 | ar | single | code-du-travail:362 | code-du-travail:375, code-du-travail:362, code-du-travail:387, code-du-travail:378, code-du-travail:361 | 2 | 0.013 | refused (not_found) |
| g069 | ar | single | code-du-travail:385 | code-du-travail:386, code-du-travail:376, code-du-travail:393, code-du-travail:392, code-du-travail:385 | 5 | 0.258 | cited code-du-travail:392, code-du-travail:385 |
| g070 | ar | single | code-du-travail:551 | code-du-travail:551, code-du-travail:552, code-du-travail:554, code-du-travail:553 | 1 | 0.989 | cited code-du-travail:551, code-du-travail:552 |
| g071 | ar | single | code-du-travail:464 | code-du-travail:464, code-du-travail:398, code-du-travail:186, code-du-travail:496, code-du-travail:465 | 1 | 0.549 | cited code-du-travail:464 |
| g072 | ar | single | code-du-travail:432 | code-du-travail:432, code-du-travail:460, code-du-travail:456, code-du-travail:433, code-du-travail:457 | 1 | 0.919 | cited code-du-travail:432 |
| g073 | ar | single | code-du-travail:477 | code-du-travail:477, code-du-travail:481, code-du-travail:483, code-du-travail:135 | 1 | 0.018 | refused (not_found) |
| g074 | ar | single | code-du-travail:495 | code-du-travail:495, code-du-travail:496, code-du-travail:503, code-du-travail:501, code-du-travail:19 | 1 | 0.944 | cited code-du-travail:495 |
| g075 | ar | single | code-du-travail:516 | code-du-travail:516, code-du-travail:512, code-du-travail:133, code-du-travail:513, code-du-travail:520 | 1 | 0.004 | refused (not_found) |
| g076 | ar | single | code-du-travail:526 | code-du-travail:526, code-du-travail:528, code-du-travail:60, code-du-travail:17 | 1 | 0.895 | cited code-du-travail:526 |
| g077 | darija | single | code-du-travail:184 | code-du-travail:184, code-du-travail:200, code-du-travail:205, code-du-travail:188 | 1 | 0.986 | cited code-du-travail:184 |
| g078 | darija | single | code-du-travail:363 | code-du-travail:369, code-du-travail:363, code-du-travail:366, code-du-travail:364 | 2 | 0.825 | cited code-du-travail:363 |
| g079 | darija | single | code-du-travail:62 | code-du-travail:62, code-du-travail:61, code-du-travail:64, code-du-travail:41 | 1 | 0.996 | cited code-du-travail:62 |
| g080 | darija | single | code-du-travail:269 | code-du-travail:269, code-du-travail:156, code-de-la-famille:166 | 1 | 0.988 | cited code-du-travail:269 |
| g081 | darija | single | code-du-travail:231 | code-du-travail:231, code-du-travail:251, code-du-travail:253, code-du-travail:264 | 1 | 0.996 | cited code-du-travail:231 |
| g082 | darija | multi_article | code-du-travail:52, code-du-travail:53, code-du-travail:41 | code-du-travail:53, code-du-travail:52, code-du-travail:60 | 1 | 0.872 | cited code-du-travail:52, code-du-travail:53 |
| g083 | darija | single | code-du-travail:143 | code-du-travail:180, code-du-travail:143, code-du-travail:191, code-du-travail:176, code-du-travail:147 | 2 | 0.283 | cited code-du-travail:143 |
| g084 | darija | single | code-du-travail:40 | code-du-travail:40, code-du-travail:41, code-du-travail:62, code-du-travail:39 | 1 | 0.934 | cited code-du-travail:40, code-du-travail:41 |
| g085 | fr | named_article | code-du-travail:39 | code-du-travail:39 | 1 | - | cited code-du-travail:39 |
| g086 | ar | named_article | code-du-travail:16 | code-du-travail:16 | 1 | 0.998 | cited code-du-travail:16 |
| g087 | fr | named_article | code-du-travail:231 | code-du-travail:231 | 1 | 0.980 | cited code-du-travail:231 |
| g088 | ar | named_article | code-du-travail:152 | code-du-travail:152 | 1 | 0.930 | cited code-du-travail:152 |
| g089 | fr | named_article | code-du-travail:526 | code-du-travail:526 | 1 | - | cited code-du-travail:526 |
| g090 | ar | named_article | code-du-travail:363 | code-du-travail:363 | 1 | - | cited code-du-travail:363 |
| g091 | fr | named_article | code-du-travail:184 | code-du-travail:184 | 1 | - | cited code-du-travail:184 |
| g092 | ar | named_article | code-du-travail:430 | code-du-travail:430 | 1 | - | cited code-du-travail:430 |
| g093 | fr | no_answer | - | code-du-travail:387, code-du-travail:350, code-du-travail:226, code-du-travail:201, code-du-travail:348 | - | 0.024 | refused (out_of_scope) |
| g094 | ar | no_answer | - | code-du-travail:387, code-du-travail:493, code-du-travail:390, code-du-travail:386, code-du-travail:350 | - | 0.008 | refused (out_of_scope) |
| g095 | fr | no_answer | - | code-du-travail:266, code-du-travail:265, code-du-travail:272, code-du-travail:54 | - | 0.035 | refused (out_of_scope) |
| g096 | ar | no_answer | - | code-du-travail:238, code-du-travail:232, code-du-travail:240, code-du-travail:231, code-du-travail:235 | - | 0.107 | refused (out_of_scope) |
| g097 | fr | no_answer | - | code-du-travail:97, code-du-travail:13, code-du-travail:44, code-du-travail:51, code-du-travail:47 | - | 0.026 | refused (out_of_scope) |
| g098 | ar | single | code-de-la-famille:351 | code-de-la-famille:359, code-de-la-famille:349, code-de-la-famille:193, code-de-la-famille:389, code-de-la-famille:375 | - | 0.579 | refused (model_refused) |
| g099 | fr | no_answer | - | code-du-travail:481, code-du-travail:138, code-du-travail:416, code-du-travail:482, code-du-travail:358 | - | 0.018 | refused (out_of_scope) |
| g100 | ar | no_answer | - | code-du-travail:14, code-du-travail:13, code-du-travail:123, code-du-travail:502, code-du-travail:52 | - | 0.000 | refused (not_found) |
| g101 | fr | no_answer | - | code-du-travail:152, code-du-travail:154, code-du-travail:156, code-du-travail:269 | - | 0.379 | refused (out_of_scope) |
| g102 | ar | no_answer | - | code-de-la-famille:179, loi-09-08:44, code-du-travail:514, code-du-travail:320, code-du-travail:271 | - | 0.013 | refused (out_of_scope) |
| g103 | darija | no_answer | - | code-du-travail:195, code-du-travail:172, code-du-travail:208, code-du-travail:176 | - | 0.059 | refused (out_of_scope) |
| g104 | fr | no_answer | - | code-du-travail:270, code-du-travail:277, code-du-travail:461, code-du-travail:253, code-du-travail:252 | - | 0.006 | refused (out_of_scope) |
| g105 | ar | no_answer | - | code-du-travail:308, code-du-travail:54, code-du-travail:389, code-du-travail:271 | - | 0.001 | refused (out_of_scope) |
| g106 | fr | no_answer | - | code-de-la-famille:189, code-du-travail:526, code-du-travail:354, code-du-travail:85, code-du-travail:390 | - | 0.002 | refused (out_of_scope) |
| g107 | ar | no_answer | - | code-du-travail:53, code-du-travail:526, code-du-travail:60, code-du-travail:439, code-du-travail:235 | - | 0.003 | refused (out_of_scope) |
| g108 | darija | no_answer | - | code-du-travail:350, code-du-travail:526, code-du-travail:53 | - | 0.047 | refused (out_of_scope) |
| g109 | fr | no_answer | - | code-du-travail:361, code-du-travail:375, code-du-travail:394, code-du-travail:381, code-du-travail:391 | - | 0.009 | refused (out_of_scope) |
| g110 | ar | no_answer | - | code-du-travail:76, code-du-travail:389, code-du-travail:57, code-du-travail:382, code-du-travail:19 | - | 0.506 | refused (model_refused) |
| g111 | fr | no_answer | - | code-du-travail:202, code-du-travail:198, code-du-travail:201, code-du-travail:197, code-du-travail:353 | - | 0.577 | refused (model_refused) |
| g112 | fr | no_answer | - | code-du-travail:381, code-de-la-famille:241, code-du-travail:129, code-du-travail:150, code-du-travail:361 | - | 0.008 | refused (not_found) |
| g113 | ar | no_answer | - | code-de-la-famille:272, code-de-la-famille:107, code-du-travail:13, code-du-travail:39, code-de-la-famille:128 | - | 0.000 | refused (out_of_scope) |
| g114 | fr | no_answer | - | code-de-la-famille:270, code-de-la-famille:271, code-du-travail:482, code-du-travail:488 | - | 0.005 | refused (out_of_scope) |
| g115 | ar | no_answer | - | loi-09-08:41, code-du-travail:481, code-du-travail:9, code-du-travail:139, code-du-travail:495 | - | 0.017 | refused (not_found) |
| g116 | fr | single | loi-09-08:10 | loi-09-08:10, code-du-travail:393, code-du-travail:81 | 1 | 0.049 | refused (not_found) |
| g117 | ar | single | loi-09-08:7 | loi-09-08:5, decret-2-09-165:39, decret-2-09-165:38, loi-09-08:7 | 4 | 0.006 | refused (not_found) |
| g118 | fr | single | loi-09-08:8 | loi-09-08:8, loi-09-08:15, decret-2-09-165:40, loi-09-08:7 | 1 | 0.013 | refused (not_found) |
| g119 | ar | single | loi-09-08:9 | loi-09-08:9, loi-09-08:10 | 1 | 0.076 | cited loi-09-08:9 |
| g120 | fr | multi_article | loi-09-08:43, loi-09-08:44 | loi-09-08:43, loi-09-08:44, loi-09-08:27, decret-2-09-165:50, code-du-travail:376 | 1 | 0.001 | refused (not_found) |
| g121 | ar | multi_article | loi-09-08:32, decret-2-09-165:2 | loi-09-08:32, decret-2-09-165:2, decret-2-09-165:3, decret-2-09-165:4 | 1 | 0.971 | cited loi-09-08:32, decret-2-09-165:2 |
| g122 | fr | single | loi-09-08:19 | loi-09-08:19, loi-09-08:51, loi-09-08:27, loi-09-08:28 | 1 | 0.995 | cited loi-09-08:19 |
| g123 | ar | single | decret-2-09-165:28 | decret-2-09-165:28, decret-2-09-165:25, loi-09-08:19, loi-09-08:28, decret-2-09-165:19 | 1 | 0.828 | cited decret-2-09-165:28 |
| g124 | fr | single | decret-2-09-165:19 | loi-09-08:30, loi-09-08:66, code-du-travail:533, decret-2-09-165:19, loi-09-08:36 | 4 | 0.153 | cited decret-2-09-165:19 |
| g125 | ar | named_article | loi-09-08:4 | loi-09-08:4 | 1 | - | cited loi-09-08:4 |
| g126 | fr | named_article | loi-09-08:45 | loi-09-08:45 | 1 | - | cited loi-09-08:45 |
| g127 | fr | single | loi-09-08:53 | loi-09-08:53, loi-09-08:63, loi-09-08:52, loi-09-08:62 | 1 | 0.803 | cited loi-09-08:53 |
| g128 | ar | single | loi-09-08:65 | loi-09-08:65, loi-09-08:61, loi-09-08:53, loi-09-08:64, code-du-travail:12 | 1 | 0.594 | cited loi-09-08:65 |
| g129 | fr | no_answer | - | code-du-travail:395, code-de-la-famille:327, loi-09-08:50, loi-09-08:67, code-de-la-famille:323 | - | 0.001 | refused (not_found) |
| g130 | ar | no_answer | - | code-du-travail:521, loi-09-08:12, code-du-travail:25, loi-09-08:53, code-du-travail:178 | - | 0.000 | refused (out_of_scope) |
| g131 | ar | multi_article | code-de-la-famille:344, code-de-la-famille:351 | code-de-la-famille:369, code-de-la-famille:393, code-de-la-famille:368, code-de-la-famille:394, code-de-la-famille:328 | - | 0.788 | refused (model_refused) |
| g132 | fr | multi_article | code-de-la-famille:19, code-de-la-famille:20 | code-de-la-famille:20, code-de-la-famille:17, code-de-la-famille:21 | 1 | 0.011 | refused (not_found) |
| g133 | ar | multi_article | code-de-la-famille:40, code-de-la-famille:42, code-de-la-famille:43 | code-de-la-famille:46, code-de-la-famille:42, code-de-la-famille:51, code-de-la-famille:36 | 2 | 0.704 | refused (model_refused) |
| g134 | fr | single | code-de-la-famille:171 | code-de-la-famille:171, code-de-la-famille:193, code-de-la-famille:350, code-de-la-famille:349, code-de-la-famille:175 | 1 | 0.094 | cited code-de-la-famille:171 |
| g135 | ar | single | code-de-la-famille:175 | code-de-la-famille:175, code-de-la-famille:173, code-de-la-famille:170, code-de-la-famille:167, code-de-la-famille:39 | 1 | 0.346 | cited code-de-la-famille:173, code-de-la-famille:175 |
| g136 | fr | single | code-de-la-famille:198 | code-de-la-famille:198, code-de-la-famille:193, code-de-la-famille:168, code-de-la-famille:188 | 1 | 0.057 | cited code-de-la-famille:198 |
| g137 | ar | single | code-de-la-famille:189 | code-de-la-famille:189, code-de-la-famille:191, code-de-la-famille:200, code-de-la-famille:190, code-de-la-famille:85 | 1 | 0.519 | cited code-de-la-famille:189 |
| g138 | fr | single | code-de-la-famille:114 | code-de-la-famille:82, code-de-la-famille:120, code-de-la-famille:79, code-de-la-famille:121 | - | 0.085 | cited code-de-la-famille:79, code-de-la-famille:82 |
| g139 | ar | multi_article | code-de-la-famille:98, code-de-la-famille:99, code-de-la-famille:100 | code-de-la-famille:114, code-de-la-famille:79, code-de-la-famille:107, code-de-la-famille:89, code-de-la-famille:98 | 5 | 0.197 | cited code-de-la-famille:98 |
| g140 | fr | single | code-de-la-famille:53 | code-de-la-famille:53, code-de-la-famille:121, code-de-la-famille:43 | 1 | 0.137 | cited code-de-la-famille:53 |
| g141 | fr | single | code-de-la-famille:332 | code-de-la-famille:332, code-de-la-famille:39, code-de-la-famille:316, code-de-la-famille:342 | 1 | 0.494 | cited code-de-la-famille:332 |
| g142 | ar | single | code-de-la-famille:280 | code-de-la-famille:226, code-de-la-famille:237, code-de-la-famille:238, code-de-la-famille:371, code-de-la-famille:393 | - | 0.064 | refused (model_refused) |
| g143 | fr | multi_article | code-de-la-famille:277, code-de-la-famille:301, code-de-la-famille:281 | code-de-la-famille:281, code-de-la-famille:280, code-de-la-famille:299, code-de-la-famille:286, code-de-la-famille:295 | 1 | 0.019 | refused (not_found) |
| g144 | ar | named_article | code-de-la-famille:19 | code-de-la-famille:19 | 1 | - | cited code-de-la-famille:19 |
| g145 | fr | named_article | code-de-la-famille:171 | code-de-la-famille:171 | 1 | - | cited code-de-la-famille:171 |
| g146 | darija | multi_article | code-de-la-famille:202, code-de-la-famille:198 | code-de-la-famille:85, code-de-la-famille:119, code-de-la-famille:102 | - | 0.786 | cited code-de-la-famille:85, code-de-la-famille:119 |
| g147 | darija | multi_article | code-de-la-famille:94, code-de-la-famille:97, code-de-la-famille:98 | code-de-la-famille:98, code-de-la-famille:114, code-de-la-famille:120, code-de-la-famille:89 | 1 | 0.962 | cited code-de-la-famille:98, code-de-la-famille:120 |
| g148 | ar | multi_article | code-de-la-famille:129, code-de-la-famille:132 | code-de-la-famille:129, code-de-la-famille:132, code-du-travail:274, code-de-la-famille:196 | 1 | 0.068 | cited code-de-la-famille:129, code-de-la-famille:132 |
| g149 | fr | single | code-de-la-famille:164 | code-de-la-famille:164, code-de-la-famille:174, code-de-la-famille:175, code-de-la-famille:54, code-de-la-famille:166 | 1 | 0.883 | cited code-de-la-famille:164 |
| g150 | fr | no_answer | - | code-de-la-famille:54, code-de-la-famille:68, code-du-travail:270, code-de-la-famille:65, code-du-travail:31 | - | 0.003 | refused (not_found) |
| g151 | ar | no_answer | - | code-de-la-famille:20, code-de-la-famille:218, code-de-la-famille:374, code-de-la-famille:21, code-de-la-famille:229 | - | 0.002 | refused (not_found) |
