# Retrieval

## Index (`mlrag index`)

Built from every `data/processed/<law_id>/chunks.jsonl`, one law at a time; all of it is
gitignored.

| Part | Where | Content |
|---|---|---|
| Dense | `data/qdrant/`, collection `chunks` | BGE-M3 vector (1024 dims, cosine) of each chunk's `embed_text`. Point ID = UUIDv5 of the chunk ID; payload: `chunk_id`, language, law, article |
| BM25 | `data/index/bm25/<law_id>/bm25_ar/`, `bm25_fr/` | One bm25s index per law and language over the analysed `embed_text` (so "المادة 39" / "Article 39" in the header can match); a search merges the laws' results by score |
| Chunks | `data/index/chunks/<law_id>.jsonl` | Copy of the indexed chunks, for lookup and display |
| Manifest | `data/index/index_manifest.json` | Per law: chunk file checksum, counts, time indexed; embedder and revision, BM25 analyzer switches |

**Incremental updates.** `mlrag index` compares each law's `chunks.jsonl` checksum with the
manifest: a new or changed law is re-embedded (its Qdrant points deleted by `law_id`, then
added) and its BM25 index rebuilt; a removed law is deleted; the others are left alone. A
change of the BM25 analyzer switches rebuilds the BM25 indexes only. Everything is
re-embedded only for a new embedder, or with `mlrag index --full`. An index in the phase 4
layout (one BM25 index per language) is converted on the next `mlrag index` without
re-embedding; until then, searches refuse it as stale. Each law's BM25 scores come from its
own corpus, so merged BM25 ranks are approximate across laws; fusion and the reranker
decide the final order.

`search`, `smoke`, `ask` and `samples` refuse an index whose manifest no longer matches the
chunk files, the embedder or the analyzer settings ("run `mlrag index`").

**Fake and real indexes are kept apart.** With `--fake` (hash embedder, word-overlap
reranker) every command uses `data/index-fake/` and `data/qdrant-fake/` (in general
`<INDEX_DIR>-fake`, `<QDRANT_PATH>-fake`), never the real paths. The manifest records
`fake: true/false`; real models refuse a fake index and fake models a real one, and
`build_index` refuses to replace an index of the other kind.

Models are pinned in `config.py`: `BAAI/bge-m3` at `5617a9f6…` and
`BAAI/bge-reranker-v2-m3` at `953dc6f6…` (Hugging Face commits), on CPU. They need
`uv sync --extra ml --extra onnx` (CPU-only PyTorch plus the ONNX exporter). BGE-M3 loads in
fp32 (checked at load). The reranker runs by default as int8 ONNX (`RERANKER_BACKEND=onnx-int8`:
exported and quantized once into `data/models/onnx/`, then run by onnxruntime);
`RERANKER_BACKEND=fp32` (or `--reranker-backend fp32` on `mlrag eval`) runs it in PyTorch
fp32 instead and needs only `--extra ml`. Both use `TORCH_THREADS` CPU threads (default: physical cores, 8 on the test machine). Each command loads them once and releases
them at the end; `mlrag samples --smoke-out …` runs the smoke set and the sample answers in
one process.

## BM25 analyzers (BM25 only)

Never applied to stored or quoted text. Both can be switched off in settings.

- **Arabic** (`BM25_AR_PREFIXES`): the search folding of `search_text` (diacritics,
  tatweel, أ إ آ → ا, ى → ي, ة → ه, Eastern digits), then one leading clitic + article is
  removed when at least 3 letters remain: `ال`, `وال`, `فال`, `بال`, `كال`, `لل`, `ولل`,
  `فلل`. "العقد", "والعقد", "بالعقد" and "للعقد" all index as "عقد". A clitic without the
  article ("وقت") is never stripped. No stemmer: suffixes and broken plurals stay as they are.
  With the switch off, tokens are the folded words.
- **French** (`BM25_FR_ANALYZER`): lowercase, accents folded, elisions split (l', d', qu',
  j', n', s', c', m', t', jusqu', lorsqu'), and a small stopword list removed. With the
  switch off, tokens are the lowercased words.

## Search (`mlrag search "…" --verbose`)

| Stage | What it does |
|---|---|
| lookup | Article references in the query ("المادة 39", "art. 16 bis", "الفصل 2-1") are resolved by article number: every part, Arabic first, then French. Always listed first. A law named in the query ("code de la famille", "مدونة الأسرة", "09-08"; `data/laws/aliases.yaml`) restricts the lookup and the candidates to it. When several laws have the number and none is named, a query with other content lets the reranker pick the law (the answer names it), and a bare "article N" / "المادة N" is answered with "which law?" and the laws that have it |
| bm25 | Only the index of the query's script: Arabic script (MSA or Darija) → AR, Latin → FR, mixed (minority script ≥ 20% of letters) or no letters → both. Top 50 each |
| dense | Query embedding against all chunks, both languages. Top 50 |
| fusion | Reciprocal rank fusion: score = Σ 1 / (60 + rank) over the BM25 and dense lists |
| rerank | bge-reranker-v2-m3 on the top `RERANK_CANDIDATES` (default 15) fused chunks, each pair truncated to `RERANK_MAX_TOKENS` (256); logits → [0, 1] with a sigmoid. The best `TOP_K` (default 5) are kept. Skipped when the query names an article (the article's chunks are returned as they are) |

**Query rewriting** (`retrieve/rewrite.py`, `QUERY_REWRITER`). A `QueryRewriter` turns
the query into a rewrite that is searched alongside it: BM25 and dense run on both (the
`*_rewritten` rankings) and everything is fused, and the reranker scores each candidate
against both and keeps the higher score, so a rewrite only adds evidence. `mock` (default,
key-free) replaces Darija terms from the reviewed lexicon entries and, with
`REWRITE_CONDENSE` (off by default), condenses a question of 15 words or more to its last interrogative
sentence (after a `:` that introduces it), when that keeps enough content words to stand
alone. `gemini` is a stub for phase 10 (it raises: no LLM call yet), `off` searches the query
as typed. A rewritten query costs a second reranking pass.

A French hit flagged `fr_version_mismatch` brings its Arabic counterpart in just before it
(marked "added for …"), because answers must rely on the Arabic text.

`--verbose` prints the script, the BM25 indexes searched, the article references, the
latency of each stage, the top rerank score, and for each hit its BM25 rank, dense rank and
fused score.

## Token cap (BGE-M3 tokenizer)

`mlrag chunk` counts BGE-M3 tokens (special tokens included) of every `embed_text`. An
article with a chunk over `TOKEN_CAP` (512) is re-split by tokens; other articles keep their
word-based split points. The counts go to `chunk_report.json` (`token_histogram`,
`max_tokens`, `resplit_for_tokens`).

Code du travail, BGE-M3 tokens per `embed_text` (header + text), 600 chunks per language:

| Tokens | 0-128 | 129-256 | 257-384 | 385-512 | >512 | Max |
|---|---|---|---|---|---|---|
| Arabic | 299 | 260 | 33 | 8 | 0 | 483 |
| French | 227 | 319 | 36 | 18 | 0 | 470 |

No chunk is over the cap, so no article was re-split: the split points of the 250-word
budget stand (8 Arabic and 9 French articles split).

## Smoke set

`data/eval/smoke.yaml`: 12 queries (4 French, 4 Arabic, 2 Darija, 2 with no answer in the
corpus; two of the eight FR/AR ones name an article). `mlrag smoke` runs them with the BM25
analyzers on and off and writes `samples/phase4_smoke.md` and `.json` (gitignored). A
dozen queries show gross failures only; the evaluation set comes in phase 6.

Results (2 December 2026; BGE-M3 and bge-reranker-v2-m3 at the pinned revisions, 30
reranked candidates, CPU: AMD Ryzen 9 270, 8 PyTorch threads). Rank = first position of
the expected article; `-` = not in the results (top 5 + lookups, or top 50 for BM25 and
dense).

| Query | Expected | Rank | BM25 rank (on / off) | Dense rank | Top score |
|---|---|---|---|---|---|
| Quelle est la durée normale du travail par semaine ? | 184 | 1 | 3 / 2 | 1 | 0.998 |
| Quelles fautes graves peuvent justifier le licenciement d'un salarié ? | 39 | 1 | 3 / 2 | 1 | 1.000 |
| Combien dure la période d'essai d'un cadre en CDI ? | 14 | 1 | 1 / 1 | 1 | 0.999 |
| Que prévoit l'article 152 ? (lookup) | 152 | 1 | 2 / 2 | 37 | 0.735 |
| ما هو السن الأدنى لتشغيل الأحداث؟ | 143 | 1 | 35 / 16 | 1 | 0.882 |
| متى يستحق الأجير العطلة السنوية المؤدى عنها؟ | 231 | 1 | 5 / 21 | 5 | 0.996 |
| كم مدة إجازة الولادة بالنسبة للأجيرة الحامل؟ | 152 | 1 | 6 / - | 1 | 0.987 |
| ماذا تنص عليه المادة 39؟ (lookup) | 39 | 1 | 7 / 7 | 1 | 0.758 |
| شحال ديال السوايع ديال الخدمة فالسيمانة؟ (Darija) | 184 | - | - / - | - | 0.000 |
| واش يقدر الباطرون يجريني من الخدمة بلا سبب؟ (Darija) | 35 | - | - / - | 28 | 0.001 |
| Quelle est la peine prévue pour un vol simple ? | none | - | - / - | - | 0.005 |
| كيف أجدد جواز السفر؟ | none | - | - / - | - | 0.000 |

| Recall@5 (10 answerable) | Final | BM25 alone | Dense alone |
|---|---|---|---|
| Analyzers on | 8/10 | 5/10 | 7/10 |
| Analyzers off | 8/10 | 4/10 | 7/10 |

- **Analyzers:** no effect on the final results here; they move Arabic BM25 ranks both ways
  (231: 21 → 5, 152: not found → 6, 143: 16 → 35). Too few queries to decide; kept on, to
  re-check on the phase 6 set.
- **Darija fails at every stage:** its vocabulary (السوايع, الخدمة, السيمانة, الباطرون) is not
  in the corpus and BGE-M3 does not map it to MSA (a strict `xfail` in
  `tests/integration/test_real_models.py` records this). Its top scores (0.000, 0.001) look
  like the no-answer queries (0.005, 0.000), so a score threshold would refuse Darija
  questions instead of answering them: Darija needs query rewriting before retrieval.
- **Refusal threshold:** answered FR/AR queries scored 0.882 or more (lookups 0.735 and
  0.758, because "what does article N say?" has little to match); no-answer queries 0.005 or
  less.

Latency per query, milliseconds (median / max over the 12 queries, analyzers on, models
already loaded):

| lookup | bm25 | dense | fusion | rerank | total |
|---|---|---|---|---|---|
| 0.0 / 0.2 | 0.3 / 1.3 | 112 / 133 | 0.1 / 0.1 | 10 483 / 13 159 | ~10 600 / 13 265 |

Reranking 30 candidates of up to 512 tokens is about 99% of the time (about 0.35 s per
pair on this CPU). Loading the models takes about 17.5 s (BGE-M3) and 4.5 s (reranker),
once per process. Building the index took 409 s for 1,200 chunks.

### Phase 5 settings (15 candidates, 256 tokens)

Measured on 3 December 2026 (`samples/phase5_smoke.md`, same CPU, 4 PyTorch threads):
recall@5 is unchanged (final 8/10, BM25 5/10, dense 7/10 with the analyzers on; 8/10,
4/10, 7/10 off).

| | Rerank median | Rerank p90 | Per pair |
|---|---|---|---|
| Phase 4: 30 candidates, 512 tokens, 8 threads | 10 483 ms | - | ~0.35 s |
| Phase 5: 15 candidates, 256 tokens, 4 threads (10 reranked queries) | 7 131 ms | 8 097 ms | ~0.48 s |
| Same 15 pairs, 8 threads (micro-benchmark, median of 3) | 4 342 ms | - | ~0.29 s |
| Same 15 pairs, 4 threads (micro-benchmark, median of 3) | 7 266 ms | - | ~0.48 s |

Named-article queries skip reranking (about 120 ms in total). Peak memory of the process
that loads both models and runs the smoke set and the 7 sample answers: 4,681 MiB.

### Default reranker: int8 ONNX (3 December 2026)

The reranker runs as int8 ONNX by default. On the provisional phase 6 evaluation (100 draft
golden questions, 15 candidates, 8 threads; `docs/results/provisional/`) it keeps the fp32
ranking quality at about half the time and memory:

| Backend | Recall@5 | MRR | False refusal | Rerank median | Peak RAM (eval) |
|---|---|---|---|---|---|
| fp32 (PyTorch) | 88% | 0.754 | 38% | 7 064 ms | 3,210 MiB |
| int8 ONNX (default) | 87% | 0.758 | 40% | 3 938 ms | 1,528 MiB |

Smoke set with int8 (`samples/phase5_smoke.md`, 8 threads): the same ranks as fp32 for
every query (final 8/10, BM25 5/10, dense 7/10 with the analyzers on); answered FR/AR
queries score 0.880 or more, no-answer and Darija queries 0.004 or less; rerank median
2 778 ms, p90 2 960 ms over 10 reranked queries. Peak memory of the smoke run: 3,168 MiB.

### Reranker determinism and latency (3 December 2026)

Dynamic int8 quantization computes activation scales over the whole input, so batched int8
scores depended on the other candidates in the batch: on the smoke set, batches of 8 and
single pairs differed by up to 0.126 (0.048 on a top score). The int8 reranker therefore
scores every pair on its own; the fp32 reranker is batch-independent (5e-10) and keeps its
batches.

Same inputs (the 15 fused candidates of the 19 non-lookup smoke queries, scored twice,
the two models interleaved so they share the machine load):

| Reranker | Rerank median | p90 |
|---|---|---|
| int8 ONNX, one pair at a time (default) | 3 020 ms | 3 490 ms |
| fp32 PyTorch, batched | 7 591 ms | 8 640 ms |

The int8 default stays: deterministic and 2.5 times faster. Absolute times vary with the
machine load (the same int8 code measured 1.4-1.6 s per query on a quieter machine).
