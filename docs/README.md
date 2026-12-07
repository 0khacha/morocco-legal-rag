# Documentation

| Document | What it covers |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | Modules, data flow, design decisions |
| [DATA.md](DATA.md) | Sources, manifest, ingestion, chunking, corpus status |
| [RETRIEVAL.md](RETRIEVAL.md) | Hybrid index (BM25 + BGE-M3), reranking, Darija and Arabizi query rewriting |
| [GENERATION.md](GENERATION.md) | Answer format, citation enforcement, refusals |
| [EVAL.md](EVAL.md) | Golden set, review process, metrics, how to run `mlrag eval` |
| [DEPLOY.md](DEPLOY.md) | Docker image, compose, Hugging Face Space, latency and memory |
| [DEPLOY_ORACLE.md](DEPLOY_ORACLE.md) | Free hosting on Oracle Cloud Always Free (ARM), step by step |
| [VERIFY.md](VERIFY.md) | Source facts still to check against the Bulletin Officiel |

Also here: [REVIEW_TODO.md](REVIEW_TODO.md) (generated list of what waits on a human
reviewer), [EVAL_LOG.md](EVAL_LOG.md) (dated log of evaluation runs and decisions) and
[`results/`](results/) (evaluation reports; [`results/provisional/`](results/provisional/)
for runs that include draft questions; [Gemini vs extractive answers](results/compare-mock-gemini.md)
for the answer models).
