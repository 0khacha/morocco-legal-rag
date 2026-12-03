> **PROVISIONAL — unreviewed golden set.** 0 of 115 golden entries reviewed (115 draft); this run uses 115 entries including drafts. Do not quote these numbers as results.

# Evaluation (scope)

2026-12-03T15:06:10+00:00. Golden set: 0 reviewed, 115 draft; 115 used (90 answerable, 25 no-answer).
Embedder `BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181`, reranker `BAAI/bge-reranker-v2-m3@953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e+onnx-int8` (15 candidates, 256 tokens, 8 threads), top 5, refusal threshold 0.2, scope check 70ffac8dcc5a@0.5, LLM: MockLLM (extractive). Darija lexicon: 0 of 46 entries reviewed. Peak RAM 3,185 MiB. Candidate cache: 100 reused, 15 computed.

## Retrieval (answerable questions)

| Retriever | Recall@5 |
|---|---|
| BM25 only | 46% |
| Dense only | 77% |
| Hybrid (RRF) | 72% |
| Hybrid + rerank | 87% |

MRR (final) 0.758; all expected articles in the top 5 for multi-article questions: 55% of 11.

## By language

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| ar | 51 | 92% | 48% | 82% | 0.836 | 100% | 28% | 83% | 47% |
| darija | 12 | 50% | 30% | 30% | 0.383 | 100% | 90% | 100% | 100% |
| fr | 52 | 90% | 48% | 82% | 0.774 | 83% | 38% | 76% | 27% |

## By type

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| multi_article | 11 | 82% | 55% | 82% | 0.712 | - | 45% | 83% | 6% |
| named_article | 10 | 100% | 70% | 60% | 1.000 | - | 0% | 100% | 47% |
| no_answer | 25 | - | - | - | - | 92% | - | - | - |
| single | 69 | 86% | 41% | 78% | 0.730 | - | 43% | 74% | 43% |

## Answers

Correct refusal rate (no-answer questions refused): 92%. False refusal rate (answerable questions refused): 39%. Refusals by kind: not_found 29, out_of_scope 20, rephrase 9.
Citation accuracy (cited articles that are expected): 80%. Key-fact coverage (lexical proxy, MockLLM quotes one sentence): 38%.

## False refusals

35 of 90 answerable questions refused.

| Cause | n |
|---|---|
| Darija question | 9 |
| expected article in the top 5, top rerank score below the threshold | 21 |
| expected article not in the top 5 (wrong article retrieved) | 5 |

By language: ar 11, darija 9, fr 15. By type: multi_article 5, single 30. By language and cause: ar/low_score_correct 9, ar/wrong_article 2, darija/darija 9, fr/low_score_correct 12, fr/wrong_article 3.

Worst (lowest score of an expected article; '-' = not reranked):

| id | lang | question | expected (best score) | cause | top 3 reranked (article: score) |
|---|---|---|---|---|---|
| g080 | darija | تزاد ليا ولد البارح، شحال عندي ديال النهارات باش نبقى معاه؟ | 269 (-) | darija | 19: 0.000; 274: 0.000; 201: 0.000 |
| g084 | darija | الشاف ديالي كيسبني قدام الناس ومرة ضربني، واش إلا خرجت من الخدمة نقدر نطالب بحقي؟ | 40 (-) | darija | 64: 0.000; 36: 0.000; 62: 0.000 |
| g081 | darija | كملت عام فالشركة، شحال عندي ديال الكونجي مخلص؟ | 231 (-) | darija | 233: 0.000; 79: 0.000; 190: 0.000 |
| g077 | darija | شحال من ساعة خاصني نخدم فالسيمانة على حساب القانون؟ | 184 (-) | darija | 202: 0.001; 161: 0.000; 383: 0.000 |
| g083 | darija | ولدي عندو أربعطاش عام وبغا يخدم فالصيف فواحد المعمل، واش القانون كيسمح؟ | 143 (-) | darija | 4: 0.001; 175: 0.001; 195: 0.001 |

Worst outside Darija:

| id | lang | question | expected (best score) | cause | top 3 reranked (article: score) |
|---|---|---|---|---|---|
| g045 | fr | J'ai signé ma fiche de paie en écrivant que je l'approuvais, mais il manque une prime. Ai-je perdu le droit de la réclamer ? | 370 (-) | wrong_article | 361: 0.002; 389: 0.002; 402: 0.002 |
| g046 | fr | J'ai quitté mon travail il y a trois ans et je n'ai jamais touché ma dernière paie. Puis-je encore la réclamer ? | 395 (-) | wrong_article | 270: 0.005; 351: 0.004; 41: 0.004 |
| g021 | fr | Mon employeur veut me faire signer un CDD pour un poste qui existe toute l'année. Il a le droit ? | 16 (-) | wrong_article | 17: 0.009; 19: 0.007; 41: 0.005 |
| g068 | ar | يريد صاحب الشركة أن يدفع لي جزءا من الأجر بالأورو. هل يجوز له ذلك؟ | 362 (-) | wrong_article | 386: 0.013; 387: 0.003; 378: 0.002 |
| g051 | ar | فصلتني الشركة وقالت إن ذلك لأسباب تنظيمية دون أن تشرح شيئا. من عليه أن يثبت سبب الفصل؟ | 35, 63 (-) | wrong_article | 67: 0.110; 66: 0.085; 64: 0.042 |

## Refusal threshold sweep (end to end with the MockLLM; named articles bypass it)

| Threshold | Correct refusal | False refusal | False refusal (excl. Darija) | Darija refused |
|---|---|---|---|---|
| 0.0 | 60% | 0% | 0% | 0% |
| 0.005 | 80% | 14% | 5% | 90% |
| 0.01 | 84% | 18% | 9% | 90% |
| 0.02 | 88% | 20% | 11% | 90% |
| 0.05 | 92% | 26% | 18% | 90% |
| 0.1 | 92% | 32% | 25% | 90% |
| 0.15 | 92% | 36% | 29% | 90% |
| 0.2 | 92% | 39% | 32% | 90% |
| 0.3 | 92% | 49% | 42% | 100% |
| 0.4 | 96% | 54% | 49% | 100% |
| 0.5 | 96% | 57% | 51% | 100% |

By language (correct refusal / false refusal; '-' = no such questions):

| Threshold | ar | darija | fr |
|---|---|---|---|
| 0.0 | 55% / 0% | 50% / 0% | 67% / 0% |
| 0.005 | 91% / 2% | 100% / 90% | 67% / 8% |
| 0.01 | 100% / 5% | 100% / 90% | 67% / 12% |
| 0.02 | 100% / 8% | 100% / 90% | 75% / 15% |
| 0.05 | 100% / 10% | 100% / 90% | 83% / 25% |
| 0.1 | 100% / 18% | 100% / 90% | 83% / 32% |
| 0.15 | 100% / 22% | 100% / 90% | 83% / 35% |
| 0.2 | 100% / 28% | 100% / 90% | 83% / 38% |
| 0.3 | 100% / 38% | 100% / 100% | 83% / 48% |
| 0.4 | 100% / 42% | 100% / 100% | 92% / 55% |
| 0.5 | 100% / 45% | 100% / 100% | 92% / 57% |

## Reranked candidates (Recall@5 if only the first N fused candidates were reranked)

| N | 5 | 10 | 15 |
|---|---|---|---|
| Recall@5 | 74% | 78% | 87% |

## Latency (ms; rerank over reranked questions only)

| Stage | Median | p90 |
|---|---|---|
| bm25 | 0 | 0 |
| dense | 177 | 197 |
| fusion | 0 | 0 |
| lookup | 0 | 0 |
| rerank | 2538 | 2659 |
| total | 2706 | 2863 |

## Questions

| id | lang | type | expected | top 5 articles | rank | top score | outcome |
|---|---|---|---|---|---|---|---|
| g001 | fr | single | 14 | 14, 502, 13, 80 | 1 | 0.860 | cited 14 |
| g002 | fr | single | 13 | 13, 14, 502, 51 | 1 | 0.361 | cited 13 |
| g003 | fr | multi_article | 52, 53 | 52, 53, 57, 351, 85 | 1 | 0.457 | cited 52 |
| g004 | fr | single | 201 | 201, 202, 197, 196, 198 | 1 | 0.720 | cited 201 |
| g005 | fr | single | 205 | 205, 213, 216, 224, 206 | 1 | 0.024 | refused (not_found) |
| g006 | fr | single | 159 | 160, 159, 158, 152, 154 | 2 | 0.987 | cited 160 |
| g007 | fr | single | 72 | 72, 271, 160, 141 | 1 | 0.892 | cited 72 |
| g008 | ar | multi_article | 231, 232 | 231, 253, 238, 232, 239 | 1 | 0.704 | cited 231 |
| g009 | ar | single | 161 | 161, 165, 162, 156 | 1 | 0.924 | cited 161 |
| g010 | ar | single | 274 | 274, 276, 49 | 1 | 0.294 | cited 274 |
| g011 | ar | single | 152 | 152, 156, 154, 153, 165 | 1 | 0.384 | cited 152 |
| g012 | ar | single | 41 | 41, 61, 59, 82, 301 | 1 | 0.681 | cited 41 |
| g013 | ar | single | 43 | 246, 51, 34, 43, 16 | 4 | 0.314 | cited 246 |
| g014 | ar | single | 364 | 364, 347, 367, 354, 369 | 1 | 0.192 | refused (not_found) |
| g015 | darija | single | 152 | 413, 152, 587, 160, 383 | 2 | 0.000 | refused (out_of_scope) |
| g016 | darija | single | 72 | 72, 510, 291, 161 | 1 | 0.250 | cited 72 |
| g017 | fr | named_article | 53 | 53 | 1 | - | cited 53 |
| g018 | ar | named_article | 205 | 205 | 1 | - | cited 205 |
| g019 | fr | no_answer | - | 31, 178, 129, 438 | - | 0.002 | refused (out_of_scope) |
| g020 | ar | no_answer | - | 152, 154, 156, 153, 160 | - | 0.012 | refused (out_of_scope) |
| g021 | fr | single | 16 | 17, 19, 41, 185, 508 | - | 0.009 | refused (not_found) |
| g022 | fr | single | 17 | 17, 14, 16, 33, 119 | 1 | 0.117 | refused (not_found) |
| g023 | fr | single | 18 | 18, 15, 80, 501 | 1 | 0.075 | refused (not_found) |
| g024 | fr | single | 19 | 19, 15, 17, 131 | 1 | 0.031 | refused (not_found) |
| g025 | fr | multi_article | 34, 43 | 97, 34, 43, 47, 44 | 2 | 0.040 | refused (not_found) |
| g026 | fr | single | 37 | 37, 61, 38, 293, 63 | 1 | 0.230 | cited 37 |
| g027 | fr | multi_article | 62, 63 | 62, 40, 63, 66, 39 | 1 | 0.324 | cited 62 |
| g028 | fr | single | 40 | 40, 39, 9, 75 | 1 | 0.043 | refused (not_found) |
| g029 | fr | single | 51 | 51, 13, 61, 293, 43 | 1 | 0.289 | cited 51 |
| g030 | fr | multi_article | 66, 67 | 66, 62, 67, 498, 71 | 1 | 0.310 | cited 66 |
| g031 | fr | single | 73 | 245, 19, 73, 74 | 3 | 0.002 | refused (not_found) |
| g032 | fr | single | 86 | 191, 86, 281, 321, 169 | 2 | 0.005 | refused (not_found) |
| g033 | fr | single | 104 | 108, 112, 109, 101, 104 | 5 | 0.232 | cited 108 |
| g034 | fr | single | 138 | 138, 140, 139, 141, 142 | 1 | 0.780 | cited 138 |
| g035 | fr | single | 154 | 154, 156, 153, 159 | 1 | 0.894 | cited 154 |
| g036 | fr | single | 172 | 172, 174, 177, 178, 173 | 1 | 0.686 | cited 172 |
| g037 | fr | single | 185 | 184, 199, 185, 349 | 3 | 0.612 | cited 184 |
| g038 | fr | single | 198 | 198, 197, 202, 199 | 1 | 0.018 | refused (not_found) |
| g039 | fr | single | 206 | 224, 222, 227, 206, 223 | 4 | 0.238 | cited 224 |
| g040 | fr | single | 217 | 217, 226, 223, 224, 379 | 1 | 0.162 | refused (not_found) |
| g041 | fr | single | 240 | 240, 208, 239, 54, 274 | 1 | 0.056 | refused (not_found) |
| g042 | fr | single | 269 | 269, 270, 156, 272, 276 | 1 | 0.793 | cited 269 |
| g043 | fr | single | 304 | 323, 326, 321, 312, 318 | - | 0.527 | cited 323 |
| g044 | fr | single | 363 | 363, 366, 14, 359, 17 | 1 | 0.070 | refused (not_found) |
| g045 | fr | single | 370 | 361, 389, 402, 350, 354 | - | 0.002 | refused (not_found) |
| g046 | fr | single | 395 | 270, 351, 41, 402, 365 | - | 0.005 | refused (not_found) |
| g047 | fr | single | 430 | 430, 437, 431, 434, 447 | 1 | 0.741 | cited 430 |
| g048 | fr | single | 457 | 67, 70, 457, 459, 62 | 3 | 0.680 | cited 67 |
| g049 | ar | multi_article | 6, 18 | 6, 350, 379, 438, 145 | 1 | 0.093 | refused (not_found) |
| g050 | ar | single | 36 | 36, 35, 426, 417, 428 | 1 | 0.425 | cited 36 |
| g051 | ar | multi_article | 35, 63 | 67, 66, 64, 160, 70 | - | 0.110 | refused (not_found) |
| g052 | ar | single | 61 | 61, 13, 293, 51, 43 | 1 | 0.976 | cited 61 |
| g053 | ar | single | 24 | 24, 337, 326, 323, 338 | 1 | 0.567 | cited 24 |
| g054 | ar | single | 32 | 272, 159, 271, 32 | 4 | 0.167 | refused (not_found) |
| g055 | ar | single | 59 | 59, 41, 53, 57, 55 | 1 | 0.868 | cited 59 |
| g056 | ar | single | 145 | 145, 178, 149, 147 | 1 | 0.066 | refused (not_found) |
| g057 | ar | single | 147 | 147, 289, 181, 144 | 1 | 0.620 | cited 147 |
| g058 | ar | single | 158 | 158, 157, 43, 51, 45 | 1 | 0.716 | cited 158 |
| g059 | ar | single | 166 | 166, 144, 266, 265, 41 | 1 | 0.005 | refused (not_found) |
| g060 | ar | single | 189 | 196, 189, 348, 227, 198 | 2 | 0.054 | refused (not_found) |
| g061 | ar | single | 233 | 33, 17, 16, 43, 233 | 5 | 0.264 | cited 33 |
| g062 | ar | single | 245 | 245, 244, 248, 253, 247 | 1 | 0.969 | cited 245 |
| g063 | ar | multi_article | 184, 201 | 197, 200, 199, 202, 198 | - | 0.688 | cited 197 |
| g064 | ar | single | 274 | 274, 49, 271, 272 | 1 | 0.294 | cited 49 |
| g065 | ar | single | 281 | 281, 169, 282, 511 | 1 | 0.763 | cited 281 |
| g066 | ar | multi_article | 304, 336 | 336, 304, 305, 337, 24 | 1 | 0.813 | cited 336 |
| g067 | ar | multi_article | 356, 360 | 360, 56, 15, 105, 378 | 1 | 0.135 | refused (not_found) |
| g068 | ar | single | 362 | 386, 387, 378, 353, 381 | - | 0.013 | refused (not_found) |
| g069 | ar | single | 385 | 376, 386, 393, 385, 22 | 4 | 0.293 | cited 376 |
| g070 | ar | single | 551 | 551, 552, 554, 556, 553 | 1 | 0.990 | cited 551 |
| g071 | ar | single | 464 | 464, 398, 467, 496, 186 | 1 | 0.540 | cited 464 |
| g072 | ar | single | 432 | 432, 456, 457, 430, 435 | 1 | 0.917 | cited 432 |
| g073 | ar | single | 477 | 477, 135, 483, 481 | 1 | 0.021 | refused (not_found) |
| g074 | ar | single | 495 | 495, 496, 501, 503, 499 | 1 | 0.934 | cited 495 |
| g075 | ar | single | 516 | 516, 512, 501, 133, 520 | 1 | 0.003 | refused (not_found) |
| g076 | ar | single | 526 | 526, 17, 60, 586 | 1 | 0.847 | cited 526 |
| g077 | darija | single | 184 | 202, 161, 383, 4, 199 | - | 0.001 | refused (rephrase) |
| g078 | darija | single | 363 | 363, 187, 493, 357, 91 | 1 | 0.001 | refused (rephrase) |
| g079 | darija | single | 62 | 62, 70, 176, 293, 55 | 1 | 0.001 | refused (rephrase) |
| g080 | darija | single | 269 | 19, 274, 201, 166, 121 | - | 0.000 | refused (rephrase) |
| g081 | darija | single | 231 | 233, 79, 190, 531, 264 | - | 0.000 | refused (rephrase) |
| g082 | darija | multi_article | 52, 53 | 191, 166, 52, 251, 526 | 3 | 0.001 | refused (rephrase) |
| g083 | darija | single | 143 | 4, 175, 195, 176, 144 | - | 0.001 | refused (rephrase) |
| g084 | darija | single | 40 | 64, 36, 62, 510, 351 | - | 0.000 | refused (rephrase) |
| g085 | fr | named_article | 39 | 39 | 1 | - | cited 39 |
| g086 | ar | named_article | 16 | 16 | 1 | - | cited 16 |
| g087 | fr | named_article | 231 | 231 | 1 | - | cited 231 |
| g088 | ar | named_article | 152 | 152 | 1 | - | cited 152 |
| g089 | fr | named_article | 526 | 526 | 1 | - | cited 526 |
| g090 | ar | named_article | 363 | 363 | 1 | - | cited 363 |
| g091 | fr | named_article | 184 | 184 | 1 | - | cited 184 |
| g092 | ar | named_article | 430 | 430 | 1 | - | cited 430 |
| g093 | fr | no_answer | - | 387, 350, 226, 348, 370 | - | 0.020 | refused (out_of_scope) |
| g094 | ar | no_answer | - | 387, 493, 350, 390, 386 | - | 0.008 | refused (out_of_scope) |
| g095 | fr | no_answer | - | 266, 272, 265, 54 | - | 0.034 | refused (out_of_scope) |
| g096 | ar | no_answer | - | 232, 238, 235, 231, 240 | - | 0.166 | refused (out_of_scope) |
| g097 | fr | no_answer | - | 97, 13, 43, 44, 47 | - | 0.021 | refused (out_of_scope) |
| g098 | ar | no_answer | - | 377, 346, 274, 151, 199 | - | 0.000 | refused (out_of_scope) |
| g099 | fr | no_answer | - | 481, 483, 138, 416, 520 | - | 0.022 | refused (out_of_scope) |
| g100 | ar | no_answer | - | 14, 502, 23, 13, 123 | - | 0.000 | refused (not_found) |
| g101 | fr | no_answer | - | 152, 154, 156, 269 | - | 0.351 | cited 152 |
| g102 | ar | no_answer | - | 514, 320, 144, 271 | - | 0.002 | refused (out_of_scope) |
| g103 | darija | no_answer | - | 195, 111, 481, 125, 586 | - | 0.000 | refused (rephrase) |
| g104 | fr | no_answer | - | 270, 277, 461, 253, 441 | - | 0.006 | refused (out_of_scope) |
| g105 | ar | no_answer | - | 308, 389, 54, 271, 519 | - | 0.000 | refused (out_of_scope) |
| g106 | fr | no_answer | - | 354, 526, 85, 390, 357 | - | 0.001 | refused (out_of_scope) |
| g107 | ar | no_answer | - | 53, 60, 402, 526, 235 | - | 0.003 | refused (out_of_scope) |
| g108 | darija | no_answer | - | 481, 17, 3, 350 | - | 0.000 | refused (out_of_scope) |
| g109 | fr | no_answer | - | 361, 394, 381, 391, 12 | - | 0.007 | refused (out_of_scope) |
| g110 | ar | no_answer | - | 76, 57, 389, 382, 19 | - | 0.469 | refused (out_of_scope) |
| g111 | fr | no_answer | - | 202, 198, 201, 197, 199 | - | 0.517 | cited 202 |
| g112 | fr | no_answer | - | 381, 391, 361, 132, 25 | - | 0.011 | refused (not_found) |
| g113 | ar | no_answer | - | 82, 13, 39, 409, 83 | - | 0.000 | refused (out_of_scope) |
| g114 | fr | no_answer | - | 482, 488, 584, 519, 62 | - | 0.002 | refused (out_of_scope) |
| g115 | ar | no_answer | - | 9, 481, 495, 208 | - | 0.010 | refused (not_found) |
