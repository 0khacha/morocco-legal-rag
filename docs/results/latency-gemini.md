# End-to-end latency with Gemini answers (8 December 2026, v0.3.0)

Full `POST /ask/stream` round trip, one question at a time, `mlrag serve` run natively (not in
a container) on the development machine (8 physical cores, 16 threads), int8 reranker, default
settings (`PARALLEL_RETRIEVAL` and `SOURCES_FIRST` on, rewriter thinking off,
`RERANK_QUERY=rewrites`). Answer model `gemini-3.5-flash-lite` (thinking budget 1024), rewriter
`gemini-2.5-flash`. Each run started a fresh API process with empty Gemini caches and the
answer cache off, on 26 golden questions drawn with seed 42 (8 French, 8 Arabic, 6 Darija,
4 Arabizi; single and multi-article).

**Gemini was overloaded again**: of 130 rows (5 runs), 53 were extractive fallbacks (HTTP 503,
timeouts, dropped TLS connections) and 15 Darija or Arabizi rewrites fell back to the lexicon.
Those rows measure the fallback, not Gemini, so they are left out. Each question's time is
the median of its remaining rows; 24 of 26 questions kept at least one (g015 and g155 did
not).

| Questions | n | Median | p90 | Max |
|---|---|---|---|---|
| French and Arabic, answered by Gemini | 10 | 9.7 s | 16.0 s | 16.0 s |
| French and Arabic, refused before the model | 6 | 3.4 s | 3.5 s | 3.6 s |
| Darija and Arabizi, answered by Gemini | 7 | 14.2 s | 15.2 s | 17.3 s |
| Darija and Arabizi, refused before the model | 1 | 10.9 s | 10.9 s | 10.9 s |

"Answered by Gemini" includes model refusals (the model was called). The articles found are
shown once retrieval and reranking end (the "Local" column below): a median of 3.7 s for French
and Arabic and 9.9 s for Darija and Arabizi, while the answer is being written.

| Stage (median) | French and Arabic | Darija and Arabizi |
|---|---|---|
| Wait for the rewrite after the first search | - | 0.8 s |
| Reranking | 3.4 s | 8.4 s |
| Local stages in all (up to the articles found) | 3.7 s | 9.9 s |
| Answer call | 5.9 s | 3.8 s |

**Against 7 December (v0.2.0).** Darija and Arabizi answered: 21.1 s to 14.2 s. The rewrite
runs without thinking and the question as typed is searched meanwhile, so it adds 0.8 s
instead of 1.3 s or more before the first search. French and Arabic answered: 9.3 s to 9.7 s,
the answer call (5.9 s against 6.3 s) still dominating on an overloaded day. French and
Arabic refused before the model: 2.5 s to 3.4 s. That path did not change in this release:
the reranking median varied between 2.0 s and 4.0 s from one run to the next on this machine
(run 5, 2.0 s; run 1, 4.0 s), which also covers the 0.5-1 s spread of the other rows.

| Id | Language | Outcome | Rows | Total | Local | Rewrite wait | Rerank | Answer call |
|---|---|---|---|---|---|---|---|---|
| g127 | fr | answered | 1 | 14.2 s | 7.0 s | 0.0 s | 3.9 s | 7.2 s |
| g021 | fr | not_found | 5 | 3.4 s | 3.4 s | 0.0 s | 3.2 s | 0.0 s |
| g002 | fr | answered | 3 | 16.0 s | 3.0 s | 0.0 s | 2.8 s | 13.0 s |
| g031 | fr | not_found | 5 | 3.3 s | 3.3 s | 0.0 s | 3.1 s | 0.0 s |
| g029 | fr | answered | 1 | 15.2 s | 3.7 s | 0.0 s | 3.4 s | 11.5 s |
| g028 | fr | not_found | 5 | 3.6 s | 3.6 s | 0.0 s | 3.4 s | 0.0 s |
| g022 | fr | answered | 1 | 16.0 s | 5.0 s | 0.0 s | 4.7 s | 10.9 s |
| g007 | fr | answered | 1 | 8.9 s | 3.2 s | 0.0 s | 2.9 s | 5.7 s |
| g133 | ar | model_refused | 2 | 6.8 s | 2.4 s | 0.0 s | 2.2 s | 4.5 s |
| g142 | ar | model_refused | 3 | 4.6 s | 2.4 s | 0.0 s | 2.2 s | 2.4 s |
| g075 | ar | not_found | 5 | 3.5 s | 3.5 s | 0.0 s | 3.3 s | 0.0 s |
| g013 | ar | answered | 3 | 6.2 s | 3.7 s | 0.0 s | 3.5 s | 2.6 s |
| g117 | ar | not_found | 5 | 3.3 s | 3.3 s | 0.0 s | 3.1 s | 0.0 s |
| g068 | ar | not_found | 5 | 3.1 s | 3.1 s | 0.0 s | 2.9 s | 0.0 s |
| g010 | ar | answered | 2 | 8.3 s | 4.2 s | 0.0 s | 3.9 s | 4.1 s |
| g009 | ar | answered | 1 | 10.5 s | 4.4 s | 0.0 s | 4.1 s | 6.0 s |
| g016 | darija | answered | 1 | 14.1 s | 10.3 s | 1.1 s | 8.6 s | 3.8 s |
| g078 | darija | answered | 1 | 12.5 s | 9.5 s | 0.7 s | 8.4 s | 3.0 s |
| g146 | darija | model_refused | 2 | 14.2 s | 9.9 s | 1.2 s | 8.2 s | 4.3 s |
| g083 | darija | rephrase | 4 | 10.9 s | 10.9 s | 0.7 s | 9.6 s | 0.0 s |
| g079 | darija | answered | 3 | 14.2 s | 9.4 s | 0.8 s | 8.2 s | 4.7 s |
| g163 | arabizi | answered | 2 | 15.2 s | 11.8 s | 0.8 s | 10.5 s | 3.5 s |
| g162 | arabizi | answered | 2 | 10.7 s | 9.7 s | 0.8 s | 8.3 s | 1.0 s |
| g160 | arabizi | model_refused | 2 | 17.3 s | 10.1 s | 1.1 s | 8.6 s | 7.2 s |

"Local" is the total minus the answer call: lookup, the first search, the wait for the
rewrite, the search of the rewrites, fusion and reranking. "Rewrite wait" is the time spent
waiting for the Gemini rewrite after the first search. The 7 December report is in the git
history of this file (v0.2.0).
