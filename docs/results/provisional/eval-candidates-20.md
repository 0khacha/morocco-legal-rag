> **PROVISIONAL — unreviewed golden set.** 0 of 100 golden entries reviewed (100 draft); this run uses 100 entries including drafts. Do not quote these numbers as results.

# Evaluation (candidates-20)

2026-12-03T14:16:34+00:00. Golden set: 0 reviewed, 100 draft; 100 used (90 answerable, 10 no-answer).
Embedder `BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181`, reranker `BAAI/bge-reranker-v2-m3@953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e` (20 candidates, 256 tokens, 8 threads), top 5, refusal threshold 0.2, LLM: MockLLM (extractive). Darija lexicon: 0 of 46 entries reviewed. Peak RAM 3,188 MiB. Candidate cache: 4 reused, 0 computed.

## Retrieval (answerable questions)

| Retriever | Recall@5 |
|---|---|
| BM25 only | 46% |
| Dense only | 77% |
| Hybrid (RRF) | 72% |
| Hybrid + rerank | 88% |

MRR (final) 0.759; all expected articles in the top 5 for multi-article questions: 55% of 11.

## By language

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| ar | 45 | 92% | 48% | 82% | 0.818 | 100% | 22% | 84% | 47% |
| darija | 10 | 50% | 30% | 30% | 0.375 | - | 90% | 100% | 100% |
| fr | 45 | 92% | 48% | 82% | 0.797 | 100% | 40% | 75% | 33% |

## By type

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| multi_article | 11 | 91% | 55% | 82% | 0.723 | - | 45% | 83% | 6% |
| named_article | 10 | 100% | 70% | 60% | 1.000 | - | 0% | 100% | 47% |
| no_answer | 10 | - | - | - | - | 100% | - | - | - |
| single | 69 | 86% | 41% | 78% | 0.730 | - | 42% | 75% | 47% |

## Answers

Correct refusal rate (no-answer questions refused): 100%. False refusal rate (answerable questions refused): 38%. Refusals by kind: not_found 34, rephrase 9, uncited 1.
Citation accuracy (cited articles that are expected): 80%. Key-fact coverage (lexical proxy, MockLLM quotes one sentence): 41%.

## False refusals

34 of 90 answerable questions refused.

| Cause | n |
|---|---|
| Darija question | 9 |
| expected article in the top 5, refused after generation (citations) | 1 |
| expected article in the top 5, top rerank score below the threshold | 20 |
| expected article not in the top 5 (wrong article retrieved) | 4 |

By language: ar 9, darija 9, fr 16. By type: multi_article 5, single 29. By language and cause: ar/low_score_correct 7, ar/wrong_article 2, darija/darija 9, fr/generation 1, fr/low_score_correct 13, fr/wrong_article 2.

Worst (lowest score of an expected article; '-' = not reranked):

| id | lang | question | expected (best score) | cause | top 3 reranked (article: score) |
|---|---|---|---|---|---|
| g080 | darija | تزاد ليا ولد البارح، شحال عندي ديال النهارات باش نبقى معاه؟ | 269 (-) | darija | 274: 0.000; 201: 0.000; 19: 0.000 |
| g084 | darija | الشاف ديالي كيسبني قدام الناس ومرة ضربني، واش إلا خرجت من الخدمة نقدر نطالب بحقي؟ | 40 (-) | darija | 39: 0.000; 62: 0.000; 36: 0.000 |
| g081 | darija | كملت عام فالشركة، شحال عندي ديال الكونجي مخلص؟ | 231 (-) | darija | 261: 0.000; 237: 0.000; 233: 0.000 |
| g077 | darija | شحال من ساعة خاصني نخدم فالسيمانة على حساب القانون؟ | 184 (-) | darija | 202: 0.001; 161: 0.000; 199: 0.000 |
| g083 | darija | ولدي عندو أربعطاش عام وبغا يخدم فالصيف فواحد المعمل، واش القانون كيسمح؟ | 143 (-) | darija | 4: 0.001; 195: 0.001; 175: 0.001 |

Worst outside Darija:

| id | lang | question | expected (best score) | cause | top 3 reranked (article: score) |
|---|---|---|---|---|---|
| g045 | fr | J'ai signé ma fiche de paie en écrivant que je l'approuvais, mais il manque une prime. Ai-je perdu le droit de la réclamer ? | 370 (-) | wrong_article | 361: 0.003; 389: 0.002; 350: 0.002 |
| g046 | fr | J'ai quitté mon travail il y a trois ans et je n'ai jamais touché ma dernière paie. Puis-je encore la réclamer ? | 395 (-) | wrong_article | 270: 0.004; 41: 0.004; 351: 0.002 |
| g068 | ar | يريد صاحب الشركة أن يدفع لي جزءا من الأجر بالأورو. هل يجوز له ذلك؟ | 362 (-) | wrong_article | 386: 0.010; 387: 0.003; 378: 0.002 |
| g031 | fr | À mon départ, l'entreprise me demande de signer un papier disant que j'ai tout touché et qu'elle ne me doit plus rien. À quoi ça m'engage ? | 73 (0.001) | low_score_correct | 19: 0.001; 246: 0.001; 73: 0.001 |
| g051 | ar | فصلتني الشركة وقالت إن ذلك لأسباب تنظيمية دون أن تشرح شيئا. من عليه أن يثبت سبب الفصل؟ | 35, 63 (0.002) | wrong_article | 67: 0.127; 66: 0.057; 64: 0.030 |

## Refusal threshold sweep (pre-generation refusal; named articles bypass it)

| Threshold | Correct refusal | False refusal | False refusal (excl. Darija) | Darija refused |
|---|---|---|---|---|
| 0.0 | 0% | 0% | 0% | 0% |
| 0.005 | 30% | 14% | 5% | 90% |
| 0.01 | 50% | 17% | 8% | 90% |
| 0.02 | 70% | 19% | 10% | 90% |
| 0.05 | 90% | 24% | 16% | 90% |
| 0.1 | 90% | 32% | 25% | 90% |
| 0.15 | 90% | 33% | 26% | 90% |
| 0.2 | 100% | 37% | 30% | 90% |
| 0.3 | 100% | 42% | 35% | 100% |
| 0.4 | 100% | 50% | 44% | 100% |
| 0.5 | 100% | 56% | 50% | 100% |

## Reranked candidates (Recall@5 if only the first N fused candidates were reranked)

| N | 5 | 10 | 15 | 20 |
|---|---|---|---|---|
| Recall@5 | 74% | 79% | 88% | 88% |

## Latency (ms; rerank over reranked questions only)

| Stage | Median | p90 |
|---|---|---|
| bm25 | 0 | 0 |
| dense | 179 | 198 |
| fusion | 0 | 0 |
| lookup | 0 | 0 |
| rerank | 7942 | 10131 |
| total | 7763 | 10326 |

## Questions

| id | lang | type | expected | top 5 articles | rank | top score | outcome |
|---|---|---|---|---|---|---|---|
| g001 | fr | single | 14 | 14, 502, 13, 80 | 1 | 0.878 | refused (uncited) |
| g002 | fr | single | 13 | 13, 14, 82, 51 | 1 | 0.302 | cited 13 |
| g003 | fr | multi_article | 52, 53 | 52, 55, 53, 57, 351 | 1 | 0.510 | cited 52 |
| g004 | fr | single | 201 | 201, 202, 197, 367 | 1 | 0.748 | cited 201 |
| g005 | fr | single | 205 | 205, 213, 216, 206, 224 | 1 | 0.036 | refused (not_found) |
| g006 | fr | single | 159 | 160, 159, 158, 152, 165 | 2 | 0.988 | cited 160 |
| g007 | fr | single | 72 | 72, 271, 141, 160 | 1 | 0.891 | cited 72 |
| g008 | ar | multi_article | 231, 232 | 231, 232, 253, 239, 238 | 1 | 0.802 | cited 231 |
| g009 | ar | single | 161 | 161, 165, 162, 153 | 1 | 0.947 | cited 161 |
| g010 | ar | single | 274 | 276, 274, 49 | 2 | 0.314 | cited 274 |
| g011 | ar | single | 152 | 152, 156, 154 | 1 | 0.416 | cited 152 |
| g012 | ar | single | 41 | 41, 70, 61, 59, 301 | 1 | 0.753 | cited 41 |
| g013 | ar | single | 43 | 246, 43, 34, 51, 16 | 2 | 0.320 | cited 246 |
| g014 | ar | single | 364 | 364, 347, 367, 52, 365 | 1 | 0.258 | cited 364 |
| g015 | darija | single | 152 | 413, 152, 587, 148, 165 | 2 | 0.000 | refused (rephrase) |
| g016 | darija | single | 72 | 72, 510, 291 | 1 | 0.274 | cited 72 |
| g017 | fr | named_article | 53 | 53 | 1 | - | cited 53 |
| g018 | ar | named_article | 205 | 205 | 1 | - | cited 205 |
| g019 | fr | no_answer | - | 31, 178, 297, 129 | - | 0.003 | refused (not_found) |
| g020 | ar | no_answer | - | 152, 153, 154, 156 | - | 0.010 | refused (not_found) |
| g021 | fr | single | 16 | 16, 17, 83, 41, 19 | 1 | 0.060 | refused (not_found) |
| g022 | fr | single | 17 | 17, 14, 16, 119, 80 | 1 | 0.152 | refused (not_found) |
| g023 | fr | single | 18 | 18, 15, 501, 80 | 1 | 0.057 | refused (not_found) |
| g024 | fr | single | 19 | 19, 15, 17, 131 | 1 | 0.045 | refused (not_found) |
| g025 | fr | multi_article | 34, 43 | 97, 43, 34, 47, 44 | 2 | 0.056 | refused (not_found) |
| g026 | fr | single | 37 | 37, 293, 61, 38, 77 | 1 | 0.223 | cited 37 |
| g027 | fr | multi_article | 62, 63 | 62, 40, 63, 66, 39 | 1 | 0.409 | cited 62 |
| g028 | fr | single | 40 | 40, 39, 75, 9 | 1 | 0.035 | refused (not_found) |
| g029 | fr | single | 51 | 51, 13, 61, 293, 255 | 1 | 0.331 | cited 51 |
| g030 | fr | multi_article | 66, 67 | 66, 62, 67, 498, 70 | 1 | 0.431 | cited 66 |
| g031 | fr | single | 73 | 19, 246, 73, 72, 74 | 3 | 0.001 | refused (not_found) |
| g032 | fr | single | 86 | 191, 86, 89, 281, 489 | 2 | 0.005 | refused (not_found) |
| g033 | fr | single | 104 | 92, 101, 108, 112, 104 | 5 | 0.440 | cited 92 |
| g034 | fr | single | 138 | 138, 140, 139, 141, 142 | 1 | 0.809 | cited 138 |
| g035 | fr | single | 154 | 154, 156, 153, 45 | 1 | 0.894 | cited 154 |
| g036 | fr | single | 172 | 172, 174, 177, 173 | 1 | 0.720 | cited 172 |
| g037 | fr | single | 185 | 184, 199, 185, 349 | 3 | 0.630 | cited 184 |
| g038 | fr | single | 198 | 198, 197, 202, 201, 199 | 1 | 0.017 | refused (not_found) |
| g039 | fr | single | 206 | 224, 222, 210, 227, 206 | 5 | 0.337 | cited 224 |
| g040 | fr | single | 217 | 217, 226, 224, 223, 379 | 1 | 0.192 | refused (not_found) |
| g041 | fr | single | 240 | 240, 208, 239, 54, 275 | 1 | 0.049 | refused (not_found) |
| g042 | fr | single | 269 | 269, 270, 156, 272, 276 | 1 | 0.828 | cited 269 |
| g043 | fr | single | 304 | 306, 323, 326, 312, 318 | - | 0.711 | cited 306 |
| g044 | fr | single | 363 | 363, 366, 14, 359, 17 | 1 | 0.071 | refused (not_found) |
| g045 | fr | single | 370 | 361, 389, 350, 402, 354 | - | 0.003 | refused (not_found) |
| g046 | fr | single | 395 | 270, 41, 351, 402, 365 | - | 0.004 | refused (not_found) |
| g047 | fr | single | 430 | 430, 437, 447, 431, 434 | 1 | 0.819 | cited 430 |
| g048 | fr | single | 457 | 67, 70, 457, 459, 62 | 3 | 0.654 | cited 67 |
| g049 | ar | multi_article | 6, 18 | 6, 379, 350, 438, 166 | 1 | 0.097 | refused (not_found) |
| g050 | ar | single | 36 | 36, 35, 426, 417, 9 | 1 | 0.496 | cited 36 |
| g051 | ar | multi_article | 35, 63 | 67, 66, 64, 160, 70 | - | 0.127 | refused (not_found) |
| g052 | ar | single | 61 | 61, 293, 13, 51, 43 | 1 | 0.974 | cited 61 |
| g053 | ar | single | 24 | 24, 337, 326, 323, 338 | 1 | 0.571 | cited 24 |
| g054 | ar | single | 32 | 272, 271, 159, 32 | 4 | 0.205 | cited 272 |
| g055 | ar | single | 59 | 59, 41, 53, 57, 55 | 1 | 0.823 | cited 59 |
| g056 | ar | single | 145 | 145, 178, 149, 147 | 1 | 0.073 | refused (not_found) |
| g057 | ar | single | 147 | 147, 289, 287, 144, 181 | 1 | 0.627 | cited 147 |
| g058 | ar | single | 158 | 158, 157, 43, 51, 61 | 1 | 0.784 | cited 158 |
| g059 | ar | single | 166 | 144, 166, 41, 265, 266 | 2 | 0.007 | refused (not_found) |
| g060 | ar | single | 189 | 196, 189, 227, 348 | 2 | 0.057 | refused (not_found) |
| g061 | ar | single | 233 | 33, 17, 16, 83, 43 | - | 0.264 | cited 33 |
| g062 | ar | single | 245 | 245, 248, 244, 247, 253 | 1 | 0.986 | cited 245 |
| g063 | ar | multi_article | 184, 201 | 197, 200, 199, 202, 201 | 5 | 0.771 | cited 197 |
| g064 | ar | single | 274 | 274, 49, 271 | 1 | 0.311 | cited 274 |
| g065 | ar | single | 281 | 281, 169, 282 | 1 | 0.838 | cited 281 |
| g066 | ar | multi_article | 304, 336 | 336, 304, 305, 338 | 1 | 0.799 | cited 336 |
| g067 | ar | multi_article | 356, 360 | 360, 345, 15, 56 | 1 | 0.156 | refused (not_found) |
| g068 | ar | single | 362 | 386, 387, 378, 385, 353 | - | 0.010 | refused (not_found) |
| g069 | ar | single | 385 | 376, 386, 393, 385, 379 | 4 | 0.309 | cited 376 |
| g070 | ar | single | 551 | 551, 552, 554 | 1 | 0.991 | cited 551 |
| g071 | ar | single | 464 | 464, 398, 467, 465, 186 | 1 | 0.558 | cited 464 |
| g072 | ar | single | 432 | 432, 460, 455, 456, 433 | 1 | 0.935 | cited 432 |
| g073 | ar | single | 477 | 477, 481, 483, 135 | 1 | 0.025 | refused (not_found) |
| g074 | ar | single | 495 | 495, 496, 503, 501, 499 | 1 | 0.959 | cited 495 |
| g075 | ar | single | 516 | 516, 512, 501, 513, 133 | 1 | 0.004 | refused (not_found) |
| g076 | ar | single | 526 | 526, 60, 586, 17 | 1 | 0.872 | cited 526 |
| g077 | darija | single | 184 | 202, 161, 199, 200, 383 | - | 0.001 | refused (rephrase) |
| g078 | darija | single | 363 | 363, 187, 367, 493, 357 | 1 | 0.001 | refused (rephrase) |
| g079 | darija | single | 62 | 62, 70, 176, 302, 293 | 1 | 0.002 | refused (rephrase) |
| g080 | darija | single | 269 | 274, 201, 19, 563, 74 | - | 0.000 | refused (rephrase) |
| g081 | darija | single | 231 | 261, 237, 233, 439, 79 | - | 0.000 | refused (rephrase) |
| g082 | darija | multi_article | 52, 53 | 350, 166, 191, 52, 251 | 4 | 0.001 | refused (rephrase) |
| g083 | darija | single | 143 | 4, 195, 175, 144, 383 | - | 0.001 | refused (rephrase) |
| g084 | darija | single | 40 | 39, 62, 36, 64, 510 | - | 0.000 | refused (rephrase) |
| g085 | fr | named_article | 39 | 39 | 1 | - | cited 39 |
| g086 | ar | named_article | 16 | 16 | 1 | - | cited 16 |
| g087 | fr | named_article | 231 | 231 | 1 | - | cited 231 |
| g088 | ar | named_article | 152 | 152 | 1 | - | cited 152 |
| g089 | fr | named_article | 526 | 526 | 1 | - | cited 526 |
| g090 | ar | named_article | 363 | 363 | 1 | - | cited 363 |
| g091 | fr | named_article | 184 | 184 | 1 | - | cited 184 |
| g092 | ar | named_article | 430 | 430 | 1 | - | cited 430 |
| g093 | fr | no_answer | - | 387, 350, 226, 348, 201 | - | 0.017 | refused (not_found) |
| g094 | ar | no_answer | - | 493, 387, 350, 390, 386 | - | 0.008 | refused (not_found) |
| g095 | fr | no_answer | - | 266, 272, 265, 54 | - | 0.040 | refused (not_found) |
| g096 | ar | no_answer | - | 232, 238, 231, 235 | - | 0.160 | refused (not_found) |
| g097 | fr | no_answer | - | 97, 13, 43, 44, 51 | - | 0.036 | refused (not_found) |
| g098 | ar | no_answer | - | 346, 377, 274, 199, 240 | - | 0.000 | refused (not_found) |
| g099 | fr | no_answer | - | 481, 483, 138, 416, 439 | - | 0.018 | refused (not_found) |
| g100 | ar | no_answer | - | 14, 502, 92, 13, 123 | - | 0.000 | refused (not_found) |
