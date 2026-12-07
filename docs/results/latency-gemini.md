# End-to-end latency with Gemini answers (7 December 2026)

Full `POST /ask` round trip, one question at a time, `mlrag serve` run natively (not in a
container) on the development machine (8 physical cores, 16 threads), int8 reranker, default
settings. Answer model `gemini-3.5-flash-lite` (prompt v2), rewriter `gemini-2.5-flash`. Each run
started a fresh API process with empty Gemini caches and the answer cache off, on 26 golden
questions drawn with seed 42 (8 French, 8 Arabic, 6 Darija, 4 Arabizi; single and multi-article).

**Gemini was overloaded that day**: it answered HTTP 503 to many calls, which the API turns into
extractive answers. Those rows measure the fallback, not Gemini, so they are left out: the runs
were repeated (fresh caches each time) and the first row of each question that Gemini answered,
or that was refused before the model, is kept. 24 of 26 questions got one; g002 and g015 did not.
Successful calls were slow too: the answer call took a median of 6.3 s for French and Arabic
here, against 4.0 s during the evaluation of 5-6 December (compare-mock-gemini.md).

| Questions | n | Median | p90 | Max |
|---|---|---|---|---|
| French and Arabic, answered by Gemini | 9 | 9.3 s | 13.5 s | 21.7 s |
| French and Arabic, refused before the model | 6 | 2.5 s | 2.7 s | 3.2 s |
| Darija and Arabizi, answered by Gemini | 8 | 21.1 s | 23.5 s | 29.5 s |

"Answered by Gemini" includes model refusals (the model was called). A Darija or Arabizi question
adds the Gemini rewrite and a second reranking pass before the answer call.

| Id | Language | Outcome | Total | Retrieval and rerank | Rest (rewrite, answer model) |
|---|---|---|---|---|---|
| g007 | fr | answered | 13.5 s | 3.2 s | 10.3 s |
| g021 | fr | not_found | 3.2 s | 3.2 s | 0.0 s |
| g022 | fr | answered | 12.3 s | 3.8 s | 8.5 s |
| g028 | fr | not_found | 2.5 s | 2.5 s | 0.0 s |
| g029 | fr | answered | 9.8 s | 2.0 s | 7.8 s |
| g031 | fr | not_found | 2.7 s | 2.7 s | 0.0 s |
| g127 | fr | answered | 9.3 s | 2.9 s | 6.3 s |
| g009 | ar | answered | 21.7 s | 3.5 s | 18.3 s |
| g010 | ar | answered | 7.7 s | 2.4 s | 5.3 s |
| g013 | ar | answered | 7.7 s | 2.6 s | 5.0 s |
| g068 | ar | not_found | 2.1 s | 2.1 s | 0.0 s |
| g075 | ar | not_found | 2.0 s | 2.0 s | 0.0 s |
| g117 | ar | not_found | 2.5 s | 2.4 s | 0.0 s |
| g133 | ar | model_refused | 7.8 s | 2.1 s | 5.7 s |
| g142 | ar | model_refused | 5.3 s | 2.4 s | 2.9 s |
| g016 | darija | answered | 12.4 s | 8.2 s | 4.2 s |
| g078 | darija | model_refused | 29.5 s | 11.8 s | 17.7 s |
| g079 | darija | answered | 23.5 s | 13.8 s | 9.7 s |
| g083 | darija | answered | 20.8 s | 8.8 s | 12.0 s |
| g146 | darija | answered | 21.4 s | 7.9 s | 13.5 s |
| g155 | arabizi | rephrase | 9.6 s | 9.6 s | 0.0 s |
| g160 | arabizi | answered | 17.6 s | 8.9 s | 8.8 s |
| g162 | arabizi | answered | 18.0 s | 8.9 s | 9.1 s |
| g163 | arabizi | answered | 22.9 s | 11.2 s | 11.7 s |
