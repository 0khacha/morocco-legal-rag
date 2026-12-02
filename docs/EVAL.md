# Evaluation

No evaluation results yet: the harness and golden set arrive in phase 6. The phase 4
retrieval smoke set (12 queries) and its results are in `docs/RETRIEVAL.md`.

## Golden set (planned)

At least 100 question/answer pairs, mixing FR, AR and Darija. Each lists its expected
article(s). Some questions have answers outside the corpus, and the correct output for
those is a refusal.

## Metrics

| Metric | Definition |
|---|---|
| Recall@5 | Share of questions where at least one expected article is in the top 5 retrieved chunks |
| MRR | Mean reciprocal rank of the first expected article |
| Citation accuracy | Share of answer citations that match an expected article |
| Faithfulness | Share of answer claims supported by the cited chunk text |
| Correct refusal rate | Share of out-of-corpus questions the system refuses |

## Results

| Retriever | Recall@5 | MRR | Citation acc. | Faithfulness | Refusal rate |
|---|---|---|---|---|---|
| BM25 only | – | – | – | – | – |
| Dense only | – | – | – | – | – |
| Hybrid (RRF) | – | – | – | – | – |
| Hybrid + rerank | – | – | – | – | – |
