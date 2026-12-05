# Evaluation (space-t2-fr-ar)

2026-12-05T00:44:20+00:00. Golden set: 20 reviewed, 131 AI-reviewed, 16 other; 30 used (AI-reviewed and human-reviewed; 29 answerable, 1 no-answer), only ar, fr questions.
Embedder `BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181`, reranker `BAAI/bge-reranker-v2-m3@953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e+onnx-int8` (15 candidates, 256 tokens, 2 threads), top 5, refusal threshold 0.05, scope check e45244de1d30@0.5, LLM: MockLLM (extractive). Darija lexicon: 64 of 64 entries reviewed. Peak RAM 1,208 MiB. Candidate cache: 30 reused, 0 computed.

## Retrieval (answerable questions)

| Retriever | Recall@5 |
|---|---|
| BM25 only | 41% |
| Dense only | 79% |
| Hybrid (RRF) | 86% |
| Hybrid + rerank | 93% |

MRR (final) 0.862; all expected articles in the top 5 for multi-article questions: 71% of 7.

## By language

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| ar | 9 | 89% | 22% | 67% | 0.889 | - | 11% | 88% | 50% |
| fr | 21 | 95% | 50% | 85% | 0.850 | 100% | 35% | 85% | 27% |

## By type

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| multi_article | 7 | 100% | 57% | 86% | 0.929 | - | 43% | 75% | 0% |
| named_article | 2 | 100% | 50% | 50% | 1.000 | - | 0% | 100% | 100% |
| no_answer | 1 | - | - | - | - | 100% | - | - | - |
| single | 20 | 90% | 35% | 80% | 0.825 | - | 25% | 87% | 41% |

## By law (the law of the expected articles; none = no-answer)

| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal | Citation acc. | Key facts |
|---|---|---|---|---|---|---|---|---|---|
| code-de-la-famille | 1 | 100% | 0% | 100% | 1.000 | - | 100% | - | - |
| code-du-travail | 28 | 93% | 43% | 79% | 0.857 | - | 25% | 86% | 36% |
| none | 1 | - | - | - | - | 100% | - | - | - |

## Answers

Correct refusal rate (no-answer questions refused): 100%. False refusal rate (answerable questions refused): 28%. Refusals by kind: not_found 8, out_of_scope 1.
Citation accuracy (cited articles that are expected): 86%. Key-fact coverage (lexical proxy, MockLLM quotes one sentence): 36%.

The MockLLM cites one article, the top-1 reranked one, so citation accuracy here is the top-1 precision of retrieval. Of 21 cited articles, 18 are expected; 2 are not but the expected article is at rank 2-5 (a model choosing among the excerpts could cite it); 1 answer from a wrong top 5.

## False refusals

8 of 29 answerable questions refused.

| Cause | n |
|---|---|
| expected article in the top 5, top rerank score below the threshold | 7 |
| expected article not in the top 5 (wrong article retrieved) | 1 |

By language: ar 1, fr 7. By type: multi_article 3, single 5. By language and cause: ar/low_score_correct 1, fr/low_score_correct 6, fr/wrong_article 1.

Worst (lowest score of an expected article; '-' = not reranked):

| id | lang | question | expected (best score) | cause | top 3 reranked (article: score) |
|---|---|---|---|---|---|
| g021 | fr | Mon employeur veut me faire signer un CDD pour un poste qui existe toute l'année. Il a le droit ? | code-du-travail:16 (-) | wrong_article | code-du-travail:17: 0.010; code-du-travail:83: 0.008; code-du-travail:19: 0.006 |
| g031 | fr | À mon départ, l'entreprise me demande de signer un papier disant que j'ai tout touché et qu'elle ne me doit plus rien. À quoi ça m'engage ? | code-du-travail:73, code-du-travail:75 (0.002) | low_score_correct | code-du-travail:73: 0.002; code-du-travail:245: 0.001; code-du-travail:74: 0.001 |
| g032 | fr | Nous confions le nettoyage de nos locaux à une société extérieure. Faut-il un contrat particulier ? | code-du-travail:86 (0.002) | low_score_correct | code-du-travail:191: 0.006; code-du-travail:86: 0.002; code-du-travail:281: 0.002 |
| g005 | fr | Je suis RH et je prépare les plannings : quel est le minimum de repos par semaine que je dois laisser à chaque employé ? | code-du-travail:205 (0.021) | low_score_correct | code-du-travail:213: 0.023; code-du-travail:205: 0.021; code-du-travail:216: 0.018 |
| g020 | ar | كم هي مدة العدة بالنسبة للمرأة المطلقة؟ | code-de-la-famille:136, code-de-la-famille:133, code-de-la-famille:130 (0.024) | low_score_correct | code-de-la-famille:136: 0.024; code-de-la-famille:135: 0.017; code-de-la-famille:132: 0.013 |

Worst outside Darija:

| id | lang | question | expected (best score) | cause | top 3 reranked (article: score) |
|---|---|---|---|---|---|
| g021 | fr | Mon employeur veut me faire signer un CDD pour un poste qui existe toute l'année. Il a le droit ? | code-du-travail:16 (-) | wrong_article | code-du-travail:17: 0.010; code-du-travail:83: 0.008; code-du-travail:19: 0.006 |
| g031 | fr | À mon départ, l'entreprise me demande de signer un papier disant que j'ai tout touché et qu'elle ne me doit plus rien. À quoi ça m'engage ? | code-du-travail:73, code-du-travail:75 (0.002) | low_score_correct | code-du-travail:73: 0.002; code-du-travail:245: 0.001; code-du-travail:74: 0.001 |
| g032 | fr | Nous confions le nettoyage de nos locaux à une société extérieure. Faut-il un contrat particulier ? | code-du-travail:86 (0.002) | low_score_correct | code-du-travail:191: 0.006; code-du-travail:86: 0.002; code-du-travail:281: 0.002 |
| g005 | fr | Je suis RH et je prépare les plannings : quel est le minimum de repos par semaine que je dois laisser à chaque employé ? | code-du-travail:205 (0.021) | low_score_correct | code-du-travail:213: 0.023; code-du-travail:205: 0.021; code-du-travail:216: 0.018 |
| g020 | ar | كم هي مدة العدة بالنسبة للمرأة المطلقة؟ | code-de-la-famille:136, code-de-la-famille:133, code-de-la-famille:130 (0.024) | low_score_correct | code-de-la-famille:136: 0.024; code-de-la-famille:135: 0.017; code-de-la-famille:132: 0.013 |

## Refusal threshold sweep (end to end with the MockLLM; named articles bypass it)

| Threshold | Correct refusal | False refusal | False refusal (excl. Darija) | Darija refused |
|---|---|---|---|---|
| 0.0 | 100% | 0% | 0% | - |
| 0.005 | 100% | 3% | 3% | - |
| 0.01 | 100% | 7% | 7% | - |
| 0.02 | 100% | 10% | 10% | - |
| 0.05 | 100% | 28% | 28% | - |
| 0.1 | 100% | 31% | 31% | - |
| 0.15 | 100% | 34% | 34% | - |
| 0.2 | 100% | 38% | 38% | - |
| 0.3 | 100% | 59% | 59% | - |
| 0.4 | 100% | 62% | 62% | - |
| 0.5 | 100% | 69% | 69% | - |

By language (correct refusal / false refusal; '-' = no such questions):

| Threshold | ar | fr |
|---|---|---|
| 0.0 | - / 0% | 100% / 0% |
| 0.005 | - / 0% | 100% / 5% |
| 0.01 | - / 0% | 100% / 10% |
| 0.02 | - / 0% | 100% / 15% |
| 0.05 | - / 11% | 100% / 35% |
| 0.1 | - / 11% | 100% / 40% |
| 0.15 | - / 11% | 100% / 45% |
| 0.2 | - / 11% | 100% / 50% |
| 0.3 | - / 44% | 100% / 65% |
| 0.4 | - / 44% | 100% / 70% |
| 0.5 | - / 56% | 100% / 75% |

## Reranked candidates (Recall@5 if only the first N fused candidates were reranked)

| N | 5 | 10 | 15 |
|---|---|---|---|
| Recall@5 | 86% | 93% | 93% |

## Latency (ms; rerank over reranked questions only)

| Stage | Median | p90 |
|---|---|---|
| bm25 | 1 | 1 |
| dense | 207 | 230 |
| fusion | 0 | 0 |
| lookup | 0 | 0 |
| rerank | 5684 | 6475 |
| total | 5843 | 6723 |

## Questions

| id | lang | type | expected | top 5 articles | rank | top score | outcome |
|---|---|---|---|---|---|---|---|
| g001 | fr | single | code-du-travail:14 | code-du-travail:14, code-du-travail:502, code-du-travail:13, code-du-travail:80 | 1 | 0.886 | cited code-du-travail:14 |
| g002 | fr | single | code-du-travail:13 | code-du-travail:13, code-du-travail:14, code-du-travail:502, code-du-travail:51 | 1 | 0.281 | cited code-du-travail:13 |
| g003 | fr | multi_article | code-du-travail:52, code-du-travail:53 | code-du-travail:55, code-du-travail:52, code-du-travail:53, code-du-travail:351, code-du-travail:264 | 2 | 0.456 | cited code-du-travail:55 |
| g004 | fr | single | code-du-travail:201 | code-du-travail:201, code-du-travail:202, code-du-travail:197, code-du-travail:203, code-du-travail:196 | 1 | 0.703 | cited code-du-travail:201 |
| g005 | fr | single | code-du-travail:205 | code-du-travail:213, code-du-travail:205, code-du-travail:216, code-du-travail:206, code-du-travail:224 | 2 | 0.023 | refused (not_found) |
| g006 | fr | single | code-du-travail:159 | code-du-travail:160, code-du-travail:159, code-du-travail:158, code-du-travail:152, code-du-travail:154 | 2 | 0.984 | cited code-du-travail:160 |
| g007 | fr | single | code-du-travail:72 | code-du-travail:72, code-du-travail:271, code-du-travail:141, code-du-travail:160 | 1 | 0.847 | cited code-du-travail:72 |
| g008 | ar | multi_article | code-du-travail:231, code-du-travail:232 | code-du-travail:231, code-du-travail:253, code-du-travail:232, code-du-travail:238, code-du-travail:240 | 1 | 0.697 | cited code-du-travail:231 |
| g009 | ar | single | code-du-travail:161 | code-du-travail:161, code-du-travail:165, code-du-travail:162, code-du-travail:156 | 1 | 0.930 | cited code-du-travail:161 |
| g010 | ar | single | code-du-travail:274 | code-du-travail:274, code-du-travail:276, code-du-travail:49 | 1 | 0.287 | cited code-du-travail:274 |
| g011 | ar | single | code-du-travail:152 | code-du-travail:152, code-du-travail:156, code-du-travail:154, code-du-travail:161 | 1 | 0.462 | cited code-du-travail:152 |
| g012 | ar | single | code-du-travail:41 | code-du-travail:41, code-du-travail:61, code-du-travail:59, code-du-travail:82, code-du-travail:301 | 1 | 0.589 | cited code-du-travail:41 |
| g013 | ar | single | code-du-travail:43 | code-du-travail:246, code-du-travail:51, code-du-travail:34, code-du-travail:16, code-du-travail:245 | - | 0.299 | cited code-du-travail:246 |
| g014 | ar | single | code-du-travail:364 | code-du-travail:364, code-du-travail:367, code-du-travail:354, code-du-travail:369, code-du-travail:219 | 1 | 0.203 | cited code-du-travail:364 |
| g017 | fr | named_article | code-du-travail:53 | code-du-travail:53 | 1 | - | cited code-du-travail:53 |
| g018 | ar | named_article | code-du-travail:205 | code-du-travail:205 | 1 | - | cited code-du-travail:205 |
| g019 | fr | no_answer | - | code-du-travail:31, loi-09-08:52, code-du-travail:438, code-du-travail:481 | - | 0.003 | refused (out_of_scope) |
| g020 | ar | multi_article | code-de-la-famille:136, code-de-la-famille:133, code-de-la-famille:130 | code-de-la-famille:136, code-de-la-famille:135, code-de-la-famille:132, code-de-la-famille:131 | 1 | 0.024 | refused (not_found) |
| g021 | fr | single | code-du-travail:16 | code-du-travail:17, code-du-travail:83, code-du-travail:19, code-du-travail:41, code-du-travail:508 | - | 0.010 | refused (not_found) |
| g022 | fr | single | code-du-travail:17 | code-du-travail:17, code-du-travail:14, code-du-travail:16, code-du-travail:34, code-du-travail:119 | 1 | 0.116 | cited code-du-travail:17 |
| g023 | fr | single | code-du-travail:18 | code-du-travail:18, code-du-travail:15, code-du-travail:501, code-du-travail:80 | 1 | 0.067 | cited code-du-travail:18 |
| g024 | fr | single | code-du-travail:19 | code-du-travail:19, code-du-travail:15, code-du-travail:17, code-de-la-famille:398 | 1 | 0.038 | refused (not_found) |
| g025 | fr | multi_article | code-du-travail:34, code-du-travail:43 | code-du-travail:43, code-du-travail:34, code-du-travail:47, code-du-travail:97, code-du-travail:45 | 1 | 0.042 | refused (not_found) |
| g026 | fr | single | code-du-travail:37 | code-du-travail:37, code-du-travail:38, code-du-travail:63, loi-09-08:63, code-du-travail:77 | 1 | 0.183 | cited code-du-travail:37 |
| g027 | fr | multi_article | code-du-travail:62, code-du-travail:63 | code-du-travail:62, code-du-travail:40, code-du-travail:39, code-du-travail:66, code-du-travail:63 | 1 | 0.241 | cited code-du-travail:62 |
| g028 | fr | single | code-du-travail:40 | code-du-travail:40, code-du-travail:39, code-du-travail:75, code-du-travail:41 | 1 | 0.031 | refused (not_found) |
| g029 | fr | single | code-du-travail:51 | code-du-travail:51, code-du-travail:13, code-du-travail:61, code-du-travail:293, code-du-travail:255 | 1 | 0.296 | cited code-du-travail:51 |
| g030 | fr | multi_article | code-du-travail:66, code-du-travail:67 | code-du-travail:66, code-du-travail:62, code-du-travail:67, code-du-travail:498, code-du-travail:71 | 1 | 0.387 | cited code-du-travail:66 |
| g031 | fr | multi_article | code-du-travail:73, code-du-travail:75 | code-du-travail:73, code-du-travail:245, code-du-travail:74, code-du-travail:72 | 1 | 0.002 | refused (not_found) |
| g032 | fr | single | code-du-travail:86 | code-du-travail:191, code-du-travail:86, code-du-travail:281, code-du-travail:321, code-du-travail:169 | 2 | 0.006 | refused (not_found) |
