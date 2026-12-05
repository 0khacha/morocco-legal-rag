# Evaluation (bench-jina-2cpu)

2026-12-05T17:26:48+00:00. Golden set: 20 reviewed, 131 AI-reviewed, 16 other; 151 used (AI-reviewed and human-reviewed; 124 answerable, 27 no-answer).
Embedder `BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181`, reranker `jinaai/jina-reranker-v2-base-multilingual@9cfeff2df7d40d1b78e75e5e9cebec92a99813c9+onnx/model_int8.onnx` (15 candidates, 256 tokens, 2 threads), top 5, refusal threshold 0.05, scope check e45244de1d30@0.5, LLM: MockLLM (extractive). Darija lexicon: 64 of 64 entries reviewed. Peak RAM 1,138 MiB. Candidate cache: 70 reused, 0 computed.

## Retrieval (answerable questions)

| Retriever | Recall@5 |
|---|---|
| BM25 only | 35% |
| Dense only | 83% |
| Hybrid (RRF) | 71% |
| Hybrid + rerank | 86% |

MRR (final) 0.687; all expected articles in the top 5 for multi-article questions: 42% of 24.

## By language

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| ar | 67 | 86% | 34% | 80% | 0.681 | 45% | 0% | 55% | 36% |
| darija | 14 | 75% | 42% | 75% | 0.604 | 100% | 0% | 42% | 33% |
| fr | 70 | 89% | 34% | 88% | 0.710 | 71% | 0% | 57% | 33% |

## By type

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| multi_article | 24 | 79% | 33% | 79% | 0.564 | - | 0% | 38% | 13% |
| named_article | 14 | 100% | 57% | 71% | 1.000 | - | 0% | 100% | 76% |
| no_answer | 27 | - | - | - | - | 63% | - | - | - |
| single | 86 | 86% | 31% | 86% | 0.670 | - | 0% | 52% | 37% |

## By law (the law of the expected articles; none = no-answer)

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| code-de-la-famille | 21 | 86% | 14% | 71% | 0.605 | - | 0% | 48% | 28% |
| code-du-travail | 90 | 86% | 43% | 83% | 0.707 | - | 0% | 56% | 35% |
| decret-2-09-165 | 2 | 50% | 0% | 100% | 0.500 | - | 0% | 50% | 25% |
| loi-09-08 | 11 | 100% | 9% | 100% | 0.708 | - | 0% | 64% | 54% |
| none | 27 | - | - | - | - | 63% | - | - | - |

## Answers

Correct refusal rate (no-answer questions refused): 63%. False refusal rate (answerable questions refused): 0%. Refusals by kind: out_of_scope 17.
Citation accuracy (cited articles that are expected): 55%. Key-fact coverage (lexical proxy, MockLLM quotes one sentence): 34%.

The MockLLM cites one article, the top-1 reranked one, so citation accuracy here is the top-1 precision of retrieval. Of 124 cited articles, 68 are expected; 39 are not but the expected article is at rank 2-5 (a model choosing among the excerpts could cite it); 17 answer from a wrong top 5.

## False refusals

None.

## Refusal threshold sweep (end to end with the MockLLM; named articles bypass it)

| Threshold | Correct refusal | False refusal | False refusal (excl. Darija) | Darija refused |
|---|---|---|---|---|
| 0.0 | 63% | 0% | 0% | 0% |
| 0.005 | 63% | 0% | 0% | 0% |
| 0.01 | 63% | 0% | 0% | 0% |
| 0.02 | 63% | 0% | 0% | 0% |
| 0.05 | 63% | 0% | 0% | 0% |
| 0.1 | 74% | 0% | 0% | 0% |
| 0.15 | 93% | 9% | 10% | 0% |
| 0.2 | 96% | 15% | 17% | 0% |
| 0.3 | 100% | 37% | 41% | 0% |
| 0.4 | 100% | 57% | 62% | 17% |
| 0.5 | 100% | 72% | 75% | 42% |

By language (correct refusal / false refusal; '-' = no such questions):

| Threshold | ar | darija | fr |
|---|---|---|---|
| 0.0 | 45% / 0% | 100% / 0% | 71% / 0% |
| 0.005 | 45% / 0% | 100% / 0% | 71% / 0% |
| 0.01 | 45% / 0% | 100% / 0% | 71% / 0% |
| 0.02 | 45% / 0% | 100% / 0% | 71% / 0% |
| 0.05 | 45% / 0% | 100% / 0% | 71% / 0% |
| 0.1 | 64% / 0% | 100% / 0% | 79% / 0% |
| 0.15 | 91% / 7% | 100% / 0% | 93% / 12% |
| 0.2 | 91% / 12% | 100% / 0% | 100% / 21% |
| 0.3 | 100% / 30% | 100% / 0% | 100% / 52% |
| 0.4 | 100% / 54% | 100% / 17% | 100% / 70% |
| 0.5 | 100% / 71% | 100% / 42% | 100% / 79% |

## Reranked candidates (Recall@5 if only the first N fused candidates were reranked)

| N | 5 | 10 | 15 |
|---|---|---|---|
| Recall@5 | 72% | 80% | 85% |

## Latency (ms; rerank over reranked questions only)

| Stage | Median | p90 |
|---|---|---|
| bm25 | 1 | 1 |
| dense | 174 | 292 |
| fusion | 0 | 0 |
| lookup | 0 | 0 |
| rerank | 1501 | 1975 |
| total | 1661 | 2177 |

## Questions

| id | lang | type | expected | top 5 articles | rank | top score | outcome |
|---|---|---|---|---|---|---|---|
| g001 | fr | single | code-du-travail:14 | code-du-travail:502, code-du-travail:13, code-du-travail:14 | 3 | 0.303 | cited code-du-travail:14 |
| g002 | fr | single | code-du-travail:13 | code-du-travail:13, code-du-travail:51, code-du-travail:14, code-du-travail:77 | 1 | 0.284 | cited code-du-travail:13 |
| g003 | fr | multi_article | code-du-travail:52, code-du-travail:53 | code-du-travail:351, code-du-travail:52, code-du-travail:53, code-du-travail:55, code-du-travail:252 | 2 | 0.259 | cited code-du-travail:351 |
| g004 | fr | single | code-du-travail:201 | code-du-travail:201, code-du-travail:197, code-du-travail:199, code-du-travail:202, code-du-travail:193 | 1 | 0.331 | cited code-du-travail:201 |
| g005 | fr | single | code-du-travail:205 | code-du-travail:205, code-du-travail:216, code-du-travail:456, code-du-travail:213, code-du-travail:211 | 1 | 0.224 | cited code-du-travail:205 |
| g006 | fr | single | code-du-travail:159 | code-du-travail:160, code-du-travail:159, code-du-travail:158 | 2 | 0.589 | cited code-du-travail:160 |
| g007 | fr | single | code-du-travail:72 | code-du-travail:72, code-du-travail:141, code-du-travail:28, code-du-travail:510 | 1 | 0.428 | cited code-du-travail:72 |
| g008 | ar | multi_article | code-du-travail:231, code-du-travail:232 | code-du-travail:238, code-du-travail:231, code-du-travail:232, code-du-travail:253, code-du-travail:252 | 2 | 0.477 | cited code-du-travail:238 |
| g009 | ar | single | code-du-travail:161 | code-du-travail:161, code-du-travail:165, code-du-travail:162, code-de-la-famille:54 | 1 | 0.528 | cited code-du-travail:161 |
| g010 | ar | single | code-du-travail:274 | code-du-travail:274, code-du-travail:276, code-du-travail:271, code-du-travail:49 | 1 | 0.372 | cited code-du-travail:274 |
| g011 | ar | single | code-du-travail:152 | code-du-travail:152, code-du-travail:269, code-du-travail:156, code-du-travail:278, code-du-travail:165 | 1 | 0.310 | cited code-du-travail:152 |
| g012 | ar | single | code-du-travail:41 | code-du-travail:41, code-du-travail:61, code-du-travail:82, code-du-travail:301, code-du-travail:59 | 1 | 0.299 | cited code-du-travail:41 |
| g013 | ar | single | code-du-travail:43 | code-du-travail:34, code-du-travail:51, code-du-travail:52, code-du-travail:32, code-du-travail:16 | - | 0.454 | cited code-du-travail:34 |
| g014 | ar | single | code-du-travail:364 | code-du-travail:364, code-du-travail:371, code-du-travail:354, code-du-travail:367, code-du-travail:377 | 1 | 0.227 | cited code-du-travail:364 |
| g015 | darija | single | code-du-travail:152 | code-du-travail:269, code-du-travail:152, code-du-travail:154, code-du-travail:156 | 2 | 0.594 | cited code-du-travail:152 |
| g016 | darija | single | code-du-travail:72 | code-du-travail:72, code-du-travail:63, code-du-travail:513, code-du-travail:160 | 1 | 0.771 | cited code-du-travail:72 |
| g017 | fr | named_article | code-du-travail:53 | code-du-travail:53 | 1 | - | cited code-du-travail:53 |
| g018 | ar | named_article | code-du-travail:205 | code-du-travail:205 | 1 | - | cited code-du-travail:205 |
| g019 | fr | no_answer | - | code-du-travail:31, code-de-la-famille:270, code-du-travail:462, code-du-travail:463 | - | 0.223 | refused (out_of_scope) |
| g020 | ar | multi_article | code-de-la-famille:136, code-de-la-famille:133, code-de-la-famille:130 | code-de-la-famille:136, code-de-la-famille:131, code-de-la-famille:132, code-de-la-famille:135, code-de-la-famille:196 | 1 | 0.322 | cited code-de-la-famille:136 |
| g021 | fr | single | code-du-travail:16 | code-du-travail:253, code-du-travail:508, code-du-travail:262, code-du-travail:510, code-du-travail:83 | - | 0.147 | cited code-du-travail:253 |
| g022 | fr | single | code-du-travail:17 | code-du-travail:17, code-du-travail:119, code-du-travail:34, code-du-travail:233, code-du-travail:14 | 1 | 0.311 | cited code-du-travail:17 |
| g023 | fr | single | code-du-travail:18 | code-du-travail:18, code-du-travail:15, code-du-travail:439 | 1 | 0.181 | cited code-du-travail:18 |
| g024 | fr | single | code-du-travail:19 | code-du-travail:19, code-de-la-famille:398, code-du-travail:490, code-du-travail:15 | 1 | 0.147 | cited code-de-la-famille:398 |
| g025 | fr | multi_article | code-du-travail:34, code-du-travail:43 | code-du-travail:34, code-du-travail:158, code-du-travail:61, code-du-travail:13, code-du-travail:48 | 1 | 0.171 | cited code-du-travail:34 |
| g026 | fr | single | code-du-travail:37 | code-du-travail:37, code-du-travail:78, code-du-travail:38, loi-09-08:63 | 1 | 0.303 | cited code-du-travail:38 |
| g027 | fr | multi_article | code-du-travail:62, code-du-travail:63 | code-du-travail:66, code-du-travail:459, code-du-travail:64, code-du-travail:40, code-du-travail:61 | - | 0.407 | cited code-du-travail:66 |
| g028 | fr | single | code-du-travail:40 | code-du-travail:40, code-du-travail:39, loi-09-08:5, code-du-travail:42, code-du-travail:41 | 1 | 0.138 | cited code-du-travail:40 |
| g029 | fr | single | code-du-travail:51 | code-du-travail:51, code-du-travail:61, code-du-travail:13, code-du-travail:44, code-du-travail:255 | 1 | 0.326 | cited code-du-travail:51 |
| g030 | fr | multi_article | code-du-travail:66, code-du-travail:67 | code-du-travail:66, code-du-travail:186, code-du-travail:67, code-du-travail:498 | 1 | 0.224 | cited code-du-travail:66 |
| g031 | fr | multi_article | code-du-travail:73, code-du-travail:75 | code-du-travail:22, code-du-travail:73, code-du-travail:42, code-du-travail:74 | 2 | 0.135 | cited code-du-travail:22 |
| g032 | fr | single | code-du-travail:86 | code-du-travail:86, code-du-travail:281, code-du-travail:191 | 1 | 0.137 | cited code-du-travail:86 |
| g033 | fr | single | code-du-travail:104 | code-du-travail:108, code-du-travail:126, code-du-travail:109, code-du-travail:112, code-du-travail:104 | 5 | 0.414 | cited code-du-travail:108 |
| g034 | fr | single | code-du-travail:138 | code-du-travail:138, code-du-travail:139, code-du-travail:140 | 1 | 0.374 | cited code-du-travail:138 |
| g035 | fr | single | code-du-travail:154 | code-du-travail:156, code-du-travail:154, code-du-travail:159 | 2 | 0.459 | cited code-du-travail:156 |
| g036 | fr | single | code-du-travail:172 | code-du-travail:174, code-du-travail:172, code-du-travail:173, code-du-travail:175 | 2 | 0.351 | cited code-du-travail:174 |
| g037 | fr | single | code-du-travail:185 | code-du-travail:199, code-du-travail:184, code-du-travail:185 | 3 | 0.247 | cited code-du-travail:199 |
| g038 | fr | single | code-du-travail:198 | code-du-travail:198, code-du-travail:197, code-du-travail:201, code-du-travail:200, code-du-travail:348 | 1 | 0.220 | cited code-du-travail:198 |
| g039 | fr | single | code-du-travail:206 | code-du-travail:213, code-du-travail:206, code-du-travail:210, code-du-travail:227, code-du-travail:222 | 2 | 0.264 | cited code-du-travail:213 |
| g040 | fr | single | code-du-travail:217 | code-du-travail:224, code-du-travail:217, code-du-travail:226, code-du-travail:219, code-du-travail:221 | 2 | 0.223 | cited code-du-travail:224 |
| g041 | fr | single | code-du-travail:240 | code-du-travail:275, code-du-travail:240, code-du-travail:277, code-du-travail:269 | 2 | 0.329 | cited code-du-travail:275 |
| g042 | fr | single | code-du-travail:269 | code-du-travail:269, code-du-travail:272, code-du-travail:270, code-du-travail:276, code-du-travail:232 | 1 | 0.368 | cited code-du-travail:269 |
| g043 | fr | single | code-du-travail:304 | code-du-travail:323, code-du-travail:326, code-du-travail:318, code-du-travail:319, code-du-travail:306 | - | 0.271 | cited code-du-travail:323 |
| g044 | fr | single | code-du-travail:363 | code-du-travail:366, code-du-travail:363, code-du-travail:359, code-du-travail:14, code-du-travail:52 | 2 | 0.284 | cited code-du-travail:366 |
| g045 | fr | single | code-du-travail:370 | code-du-travail:361, code-du-travail:353, code-de-la-famille:7, code-du-travail:350, code-du-travail:352 | - | 0.113 | cited code-du-travail:361 |
| g046 | fr | single | code-du-travail:395 | code-du-travail:402, code-du-travail:254, code-du-travail:351, code-du-travail:252, code-du-travail:227 | - | 0.208 | cited code-du-travail:402 |
| g047 | fr | single | code-du-travail:430 | code-du-travail:430, code-du-travail:431, code-du-travail:433, code-du-travail:451, code-du-travail:434 | 1 | 0.714 | cited code-du-travail:430 |
| g048 | fr | single | code-du-travail:457 | code-du-travail:67, code-du-travail:457, code-du-travail:70, code-du-travail:459, code-du-travail:456 | 2 | 0.477 | cited code-du-travail:67 |
| g049 | ar | multi_article | code-du-travail:6, code-du-travail:18 | code-du-travail:6, code-du-travail:379, code-du-travail:350, code-du-travail:119, code-du-travail:166 | 1 | 0.239 | cited code-du-travail:6 |
| g050 | ar | single | code-du-travail:36 | code-du-travail:36, code-du-travail:402, code-du-travail:417, code-du-travail:410, code-du-travail:404 | 1 | 0.444 | cited code-du-travail:36 |
| g051 | ar | multi_article | code-du-travail:35, code-du-travail:63 | code-du-travail:66, code-du-travail:67, code-du-travail:70, code-du-travail:64, code-du-travail:160 | - | 0.258 | cited code-du-travail:66 |
| g052 | ar | single | code-du-travail:61 | code-du-travail:293, code-du-travail:61, code-du-travail:13, code-du-travail:51, code-du-travail:70 | 2 | 0.523 | cited code-du-travail:293 |
| g053 | ar | single | code-du-travail:24 | code-du-travail:24, code-du-travail:306, code-du-travail:291, code-du-travail:337, code-du-travail:308 | 1 | 0.252 | cited code-du-travail:24 |
| g054 | ar | multi_article | code-du-travail:32, code-du-travail:272, code-du-travail:271 | code-du-travail:159, code-du-travail:32, code-du-travail:272, code-du-travail:72, code-du-travail:271 | 2 | 0.306 | cited code-du-travail:159 |
| g055 | ar | single | code-du-travail:59 | code-du-travail:59, code-du-travail:57, code-du-travail:41, code-du-travail:301, code-du-travail:55 | 1 | 0.381 | cited code-du-travail:59 |
| g056 | ar | single | code-du-travail:145 | code-de-la-famille:272, code-du-travail:147, code-du-travail:145, code-du-travail:149 | 3 | 0.333 | cited code-de-la-famille:272 |
| g057 | ar | single | code-du-travail:147 | code-du-travail:147, code-du-travail:181, code-du-travail:180 | 1 | 0.404 | cited code-du-travail:147 |
| g058 | ar | single | code-du-travail:158 | code-du-travail:157, code-du-travail:158, code-du-travail:51, code-du-travail:45, code-du-travail:43 | 2 | 0.467 | cited code-du-travail:157 |
| g059 | ar | single | code-du-travail:166 | code-du-travail:166, loi-09-08:7, code-du-travail:90, code-du-travail:266 | 1 | 0.162 | cited code-du-travail:166 |
| g060 | ar | single | code-du-travail:189 | code-du-travail:230, code-du-travail:227, code-du-travail:196, code-du-travail:198, code-du-travail:348 | - | 0.215 | cited code-du-travail:230 |
| g061 | ar | single | code-du-travail:233 | code-du-travail:33, code-du-travail:233, code-du-travail:251, code-du-travail:256, code-du-travail:17 | 2 | 0.362 | cited code-du-travail:33 |
| g062 | ar | single | code-du-travail:245 | code-du-travail:245, code-du-travail:231, code-du-travail:248, code-du-travail:258, code-du-travail:244 | 1 | 0.636 | cited code-du-travail:245 |
| g063 | ar | multi_article | code-du-travail:184, code-du-travail:201 | code-du-travail:197, code-du-travail:349, code-du-travail:198, code-du-travail:200, code-du-travail:199 | - | 0.310 | cited code-du-travail:197 |
| g064 | ar | single | code-du-travail:274 | code-du-travail:272, code-du-travail:271, code-du-travail:49, code-du-travail:257, code-du-travail:157 | - | 0.378 | cited code-du-travail:272 |
| g065 | ar | single | code-du-travail:281 | code-du-travail:281, code-du-travail:169, code-du-travail:282, code-du-travail:511 | 1 | 0.279 | cited code-du-travail:169 |
| g066 | ar | multi_article | code-du-travail:304, code-du-travail:336 | code-du-travail:336, code-du-travail:305, code-du-travail:304, code-du-travail:337, code-du-travail:342 | 1 | 0.408 | cited code-du-travail:336 |
| g067 | ar | multi_article | code-du-travail:356, code-du-travail:360 | code-du-travail:360, code-du-travail:356, code-du-travail:56, code-du-travail:359 | 1 | 0.387 | cited code-du-travail:360 |
| g068 | ar | single | code-du-travail:362 | code-du-travail:378, code-du-travail:226, code-du-travail:354, code-du-travail:387, code-du-travail:384 | - | 0.149 | cited code-du-travail:378 |
| g069 | ar | single | code-du-travail:385 | code-du-travail:385, code-du-travail:386, code-du-travail:392, code-du-travail:376, code-du-travail:393 | 1 | 0.424 | cited code-du-travail:385 |
| g070 | ar | single | code-du-travail:551 | code-du-travail:552, code-du-travail:551, code-du-travail:554, code-du-travail:553 | 2 | 0.613 | cited code-du-travail:552 |
| g071 | ar | single | code-du-travail:464 | code-du-travail:464, code-du-travail:465, code-du-travail:398, code-du-travail:467, code-du-travail:468 | 1 | 0.402 | cited code-du-travail:464 |
| g072 | ar | single | code-du-travail:432 | code-du-travail:432, code-du-travail:460, code-du-travail:457, code-du-travail:431, code-du-travail:433 | 1 | 0.658 | cited code-du-travail:432 |
| g073 | ar | single | code-du-travail:477 | code-du-travail:209, code-du-travail:481, code-du-travail:135, code-du-travail:489, code-du-travail:477 | 5 | 0.104 | cited code-du-travail:209 |
| g074 | ar | single | code-du-travail:495 | code-du-travail:495, code-du-travail:496, code-du-travail:503, code-du-travail:504, code-du-travail:498 | 1 | 0.586 | cited code-du-travail:495 |
| g075 | ar | single | code-du-travail:516 | code-du-travail:520, code-du-travail:513, code-du-travail:512, code-du-travail:516, code-du-travail:133 | 4 | 0.121 | cited code-du-travail:520 |
| g076 | ar | single | code-du-travail:526 | code-du-travail:526, code-du-travail:528, code-du-travail:60, code-du-travail:272 | 1 | 0.511 | cited code-du-travail:526 |
| g077 | darija | single | code-du-travail:184 | code-du-travail:205, code-du-travail:184, code-du-travail:200, code-du-travail:210 | 2 | 0.448 | cited code-du-travail:205 |
| g078 | darija | single | code-du-travail:363 | code-du-travail:369, code-du-travail:384, code-du-travail:347, code-du-travail:365 | - | 0.345 | cited code-du-travail:369 |
| g079 | darija | single | code-du-travail:62 | code-du-travail:62, code-du-travail:61, code-du-travail:70, code-du-travail:64 | 1 | 0.725 | cited code-du-travail:62 |
| g080 | darija | single | code-du-travail:269 | code-du-travail:269, code-de-la-famille:166, code-de-la-famille:176, code-de-la-famille:135 | 1 | 0.465 | cited code-de-la-famille:166 |
| g081 | darija | single | code-du-travail:231 | code-du-travail:253, code-du-travail:251, code-du-travail:232, code-du-travail:264, code-du-travail:238 | - | 0.516 | cited code-du-travail:232 |
| g082 | darija | multi_article | code-du-travail:52, code-du-travail:53, code-du-travail:41 | code-du-travail:53, code-du-travail:57, code-du-travail:52, code-du-travail:76 | 1 | 0.417 | cited code-du-travail:57 |
| g083 | darija | single | code-du-travail:143 | code-du-travail:143, code-du-travail:180, code-du-travail:145, code-du-travail:191, code-du-travail:147 | 1 | 0.301 | cited code-du-travail:143 |
| g084 | darija | single | code-du-travail:40 | code-du-travail:40, code-du-travail:39, code-du-travail:41, code-du-travail:62, code-du-travail:36 | 1 | 0.601 | cited code-du-travail:40 |
| g085 | fr | named_article | code-du-travail:39 | code-du-travail:39 | 1 | - | cited code-du-travail:39 |
| g086 | ar | named_article | code-du-travail:16 | code-du-travail:16 | 1 | 0.654 | cited code-du-travail:16 |
| g087 | fr | named_article | code-du-travail:231 | code-du-travail:231 | 1 | 0.707 | cited code-du-travail:231 |
| g088 | ar | named_article | code-du-travail:152 | code-du-travail:152 | 1 | 0.567 | cited code-du-travail:152 |
| g089 | fr | named_article | code-du-travail:526 | code-du-travail:526 | 1 | - | cited code-du-travail:526 |
| g090 | ar | named_article | code-du-travail:363 | code-du-travail:363 | 1 | - | cited code-du-travail:363 |
| g091 | fr | named_article | code-du-travail:184 | code-du-travail:184 | 1 | - | cited code-du-travail:184 |
| g092 | ar | named_article | code-du-travail:430 | code-du-travail:430 | 1 | - | cited code-du-travail:430 |
| g093 | fr | no_answer | - | code-du-travail:350, code-du-travail:387, code-du-travail:348, code-du-travail:226, code-du-travail:251 | - | 0.209 | refused (out_of_scope) |
| g094 | ar | no_answer | - | code-du-travail:350, code-du-travail:390, code-du-travail:493, code-du-travail:375, code-du-travail:354 | - | 0.157 | refused (out_of_scope) |
| g095 | fr | no_answer | - | code-du-travail:272, code-du-travail:266, code-du-travail:265, code-du-travail:216 | - | 0.156 | cited code-du-travail:272 |
| g096 | ar | no_answer | - | code-du-travail:232, code-du-travail:238, code-du-travail:235, code-du-travail:231, code-du-travail:240 | - | 0.375 | refused (out_of_scope) |
| g097 | fr | no_answer | - | code-du-travail:77, code-du-travail:13, code-du-travail:97, code-du-travail:51, code-du-travail:50 | - | 0.128 | refused (out_of_scope) |
| g098 | ar | single | code-de-la-famille:351 | code-de-la-famille:393, code-de-la-famille:395, code-de-la-famille:193, code-de-la-famille:359, code-de-la-famille:394 | - | 0.284 | cited code-de-la-famille:393 |
| g099 | fr | no_answer | - | code-du-travail:481, code-de-la-famille:272, code-du-travail:482, code-du-travail:138, code-du-travail:358 | - | 0.305 | refused (out_of_scope) |
| g100 | ar | no_answer | - | code-de-la-famille:354, code-du-travail:48, code-du-travail:97, code-du-travail:52, code-du-travail:123 | - | 0.055 | cited code-de-la-famille:354 |
| g101 | fr | no_answer | - | code-du-travail:156, code-du-travail:154, code-du-travail:152, code-du-travail:269 | - | 0.295 | refused (out_of_scope) |
| g102 | ar | no_answer | - | loi-09-08:44, loi-09-08:43, code-du-travail:144, code-du-travail:514 | - | 0.283 | refused (out_of_scope) |
| g103 | darija | no_answer | - | code-du-travail:248, code-du-travail:210, code-du-travail:125, code-du-travail:174, code-du-travail:506 | - | 0.167 | refused (out_of_scope) |
| g104 | fr | no_answer | - | code-du-travail:270, code-du-travail:253, code-du-travail:461, code-du-travail:277, code-du-travail:252 | - | 0.140 | refused (out_of_scope) |
| g105 | ar | no_answer | - | code-du-travail:57, code-du-travail:85, code-du-travail:329, code-de-la-famille:268, code-du-travail:308 | - | 0.062 | cited code-du-travail:57 |
| g106 | fr | no_answer | - | code-du-travail:85, code-du-travail:390, code-de-la-famille:189, code-du-travail:526, code-de-la-famille:190 | - | 0.081 | refused (out_of_scope) |
| g107 | ar | no_answer | - | code-du-travail:235, code-du-travail:60, code-du-travail:526, code-du-travail:53, code-du-travail:49 | - | 0.115 | refused (out_of_scope) |
| g108 | darija | no_answer | - | code-du-travail:529, code-du-travail:350, code-du-travail:526, code-du-travail:53 | - | 0.255 | refused (out_of_scope) |
| g109 | fr | no_answer | - | code-du-travail:394, code-du-travail:391, code-du-travail:380, code-du-travail:361, code-du-travail:137 | - | 0.130 | refused (out_of_scope) |
| g110 | ar | no_answer | - | code-du-travail:76, code-du-travail:57, code-du-travail:301, code-du-travail:382, code-du-travail:60 | - | 0.241 | refused (out_of_scope) |
| g111 | fr | no_answer | - | code-du-travail:202, code-du-travail:198, code-du-travail:196, code-du-travail:197, code-du-travail:201 | - | 0.448 | refused (out_of_scope) |
| g112 | fr | no_answer | - | code-de-la-famille:241, code-du-travail:31, code-du-travail:129, code-du-travail:204, code-du-travail:391 | - | 0.141 | cited code-de-la-famille:241 |
| g113 | ar | no_answer | - | code-de-la-famille:272, code-de-la-famille:128, code-de-la-famille:61, code-du-travail:83, code-du-travail:13 | - | 0.220 | cited code-de-la-famille:272 |
| g114 | fr | no_answer | - | code-du-travail:62, code-du-travail:37, code-de-la-famille:270, code-de-la-famille:271 | - | 0.164 | refused (out_of_scope) |
| g115 | ar | no_answer | - | loi-09-08:41, code-du-travail:495, code-du-travail:125, code-du-travail:481, code-du-travail:404 | - | 0.141 | cited loi-09-08:41 |
| g116 | fr | single | loi-09-08:10 | loi-09-08:10, code-du-travail:393, code-du-travail:122 | 1 | 0.187 | cited loi-09-08:10 |
| g117 | ar | single | loi-09-08:7 | decret-2-09-165:38, decret-2-09-165:39, loi-09-08:5, loi-09-08:7 | 4 | 0.143 | cited decret-2-09-165:38 |
| g118 | fr | single | loi-09-08:8 | decret-2-09-165:40, decret-2-09-165:41, loi-09-08:8, loi-09-08:10 | 3 | 0.192 | cited loi-09-08:8 |
| g119 | ar | single | loi-09-08:9 | loi-09-08:10, loi-09-08:9 | 2 | 0.256 | cited loi-09-08:10 |
| g120 | fr | multi_article | loi-09-08:43, loi-09-08:44 | decret-2-09-165:50, loi-09-08:44, loi-09-08:43, code-du-travail:514, code-du-travail:376 | 2 | 0.113 | cited code-du-travail:376 |
| g121 | ar | multi_article | loi-09-08:32, decret-2-09-165:2 | loi-09-08:32, decret-2-09-165:2, decret-2-09-165:1, decret-2-09-165:4 | 1 | 0.594 | cited loi-09-08:32 |
| g122 | fr | single | loi-09-08:19 | loi-09-08:19, loi-09-08:51, loi-09-08:27, code-du-travail:567 | 1 | 0.691 | cited loi-09-08:19 |
| g123 | ar | single | decret-2-09-165:28 | decret-2-09-165:28, decret-2-09-165:25, loi-09-08:19, loi-09-08:28 | 1 | 0.586 | cited decret-2-09-165:28 |
| g124 | fr | single | decret-2-09-165:19 | loi-09-08:30, loi-09-08:66, code-du-travail:534, loi-09-08:36, loi-09-08:37 | - | 0.228 | cited loi-09-08:30 |
| g125 | ar | named_article | loi-09-08:4 | loi-09-08:4 | 1 | - | cited loi-09-08:4 |
| g126 | fr | named_article | loi-09-08:45 | loi-09-08:45 | 1 | - | cited loi-09-08:45 |
| g127 | fr | single | loi-09-08:53 | loi-09-08:53, loi-09-08:63, loi-09-08:62, loi-09-08:52 | 1 | 0.626 | cited loi-09-08:53 |
| g128 | ar | single | loi-09-08:65 | loi-09-08:61, code-du-travail:12, loi-09-08:53, code-du-travail:299, loi-09-08:65 | 5 | 0.451 | cited loi-09-08:61 |
| g129 | fr | no_answer | - | code-de-la-famille:324, code-du-travail:395, loi-09-08:67, code-de-la-famille:323, loi-09-08:50 | - | 0.079 | cited code-de-la-famille:324 |
| g130 | ar | no_answer | - | loi-09-08:53, code-du-travail:521, loi-09-08:12, loi-09-08:52, code-du-travail:18 | - | 0.125 | cited loi-09-08:53 |
| g131 | ar | multi_article | code-de-la-famille:344, code-de-la-famille:351 | code-de-la-famille:321, code-de-la-famille:394, code-de-la-famille:369, code-de-la-famille:301, code-de-la-famille:395 | - | 0.195 | cited code-de-la-famille:321 |
| g132 | fr | multi_article | code-de-la-famille:19, code-de-la-famille:20 | code-de-la-famille:20, code-de-la-famille:17, code-de-la-famille:19 | 1 | 0.266 | cited code-de-la-famille:20 |
| g133 | ar | multi_article | code-de-la-famille:40, code-de-la-famille:42, code-de-la-famille:43 | code-de-la-famille:46, code-de-la-famille:51, code-de-la-famille:29, code-de-la-famille:42 | 4 | 0.264 | cited code-de-la-famille:51 |
| g134 | fr | single | code-de-la-famille:171 | code-de-la-famille:85, code-de-la-famille:171, code-de-la-famille:88, code-de-la-famille:369, code-de-la-famille:119 | 2 | 0.235 | cited code-de-la-famille:85 |
| g135 | ar | single | code-de-la-famille:175 | code-de-la-famille:54, code-de-la-famille:119, code-de-la-famille:175, code-de-la-famille:127, code-de-la-famille:131 | 3 | 0.389 | cited code-de-la-famille:54 |
| g136 | fr | single | code-de-la-famille:198 | code-de-la-famille:198, code-de-la-famille:188, code-de-la-famille:197, code-de-la-famille:168 | 1 | 0.188 | cited code-de-la-famille:198 |
| g137 | ar | single | code-de-la-famille:189 | code-de-la-famille:200, code-de-la-famille:189, code-de-la-famille:191, code-de-la-famille:190, code-de-la-famille:197 | 2 | 0.410 | cited code-de-la-famille:200 |
| g138 | fr | single | code-de-la-famille:114 | code-de-la-famille:120, code-de-la-famille:112, code-de-la-famille:114, code-de-la-famille:82 | 3 | 0.317 | cited code-de-la-famille:120 |
| g139 | ar | multi_article | code-de-la-famille:98, code-de-la-famille:99, code-de-la-famille:100 | code-de-la-famille:107, code-de-la-famille:114, code-de-la-famille:99, code-de-la-famille:112, code-de-la-famille:79 | 3 | 0.351 | cited code-de-la-famille:107 |
| g140 | fr | single | code-de-la-famille:53 | code-de-la-famille:53, code-de-la-famille:121, code-de-la-famille:43 | 1 | 0.224 | cited code-de-la-famille:53 |
| g141 | fr | single | code-de-la-famille:332 | code-de-la-famille:332, code-de-la-famille:337, code-de-la-famille:39, code-de-la-famille:342 | 1 | 0.289 | cited code-de-la-famille:332 |
| g142 | ar | single | code-de-la-famille:280 | code-de-la-famille:280, code-de-la-famille:271, code-de-la-famille:226, code-de-la-famille:371, code-de-la-famille:237 | 1 | 0.340 | cited code-de-la-famille:280 |
| g143 | fr | multi_article | code-de-la-famille:277, code-de-la-famille:301, code-de-la-famille:281 | code-de-la-famille:280, code-de-la-famille:287, code-de-la-famille:288, code-de-la-famille:289, code-de-la-famille:281 | 5 | 0.300 | cited code-de-la-famille:280 |
| g144 | ar | named_article | code-de-la-famille:19 | code-de-la-famille:19 | 1 | - | cited code-de-la-famille:19 |
| g145 | fr | named_article | code-de-la-famille:171 | code-de-la-famille:171 | 1 | - | cited code-de-la-famille:171 |
| g146 | darija | multi_article | code-de-la-famille:202, code-de-la-famille:198 | code-de-la-famille:85, code-de-la-famille:119, code-de-la-famille:83 | - | 0.552 | cited code-de-la-famille:85 |
| g147 | darija | multi_article | code-de-la-famille:94, code-de-la-famille:97, code-de-la-famille:98 | code-de-la-famille:114, code-de-la-famille:120, code-de-la-famille:117, code-de-la-famille:98 | 4 | 0.532 | cited code-de-la-famille:114 |
| g148 | ar | multi_article | code-de-la-famille:129, code-de-la-famille:132 | code-de-la-famille:129, code-de-la-famille:132, code-de-la-famille:137, code-de-la-famille:196, code-du-travail:274 | 1 | 0.191 | cited code-de-la-famille:129 |
| g149 | fr | single | code-de-la-famille:164 | code-de-la-famille:164, code-de-la-famille:174, code-de-la-famille:175, code-de-la-famille:171, code-de-la-famille:166 | 1 | 0.610 | cited code-de-la-famille:164 |
| g150 | fr | no_answer | - | code-de-la-famille:68, code-de-la-famille:331, code-du-travail:270, code-de-la-famille:54, code-de-la-famille:241 | - | 0.122 | cited code-de-la-famille:331 |
| g151 | ar | no_answer | - | code-de-la-famille:229, code-de-la-famille:179, code-de-la-famille:232, code-de-la-famille:271 | - | 0.139 | cited code-de-la-famille:229 |
