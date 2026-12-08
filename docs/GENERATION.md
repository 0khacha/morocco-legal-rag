# Generation

`mlrag ask "…"`, the API and the web page answer a question from the index. Every paragraph
of an answer cites a retrieved article with a quote copied from it; anything else is refused.

**Who writes the answer** (`LLM_PROVIDER`, none by default):

- **The configured LLM** (`LLM_PROVIDER` = `openai_compatible` or `gemini`, `LLM_MODEL`,
  see the provider table in the README): it writes the answer in its own words from the
  numbered excerpts (answer prompt v2), as JSON (a response schema where the provider takes
  one, the schema in the prompt otherwise), and every statement must rest on verbatim
  quotes. The adapters are in `llm/` (`chat.py`: the interface and the OpenAI-compatible
  client; `gemini.py`); `generate/remote.py` (`ChatLLM`) times their answers and caches
  them on disk (`GENERATION_CACHE`), so a repeated request spends no quota.
- **The extractive fallback** quotes the first sentence of the best excerpt in the answer
  language (the `MockLLM` class). It answers when the LLM gives no response (daily or
  per-minute quota, timeout, outage) and, without an LLM configured, every question. Such an answer
  starts with a notice: "Réponse extractive : service de génération indisponible" (in
  Arabic for an Arabic answer); the API marks it `extractive: true` and does not cache it
  when the LLM was down, so the next asking gets a written answer.

Both go through the same citation check, retry and refusals. Evaluations (`mlrag eval`)
have no fallback: a question with no response is the refusal kind `unavailable`, and a spent
daily quota stops the run (resumable). `LLM_PROVIDER=mock` forces the extractive answerer
(tests, CI, offline runs).

**Privacy.** With an LLM configured, every question and its retrieved excerpts are sent to
the LLM provider configured by the operator, under that provider's terms; the page says so
above the question box.

```
question ─▶ Darija analysis ─▶ retrieval ─▶ refuse early? ─▶ LLM ─▶ citation check ─▶ answer
                                               │                       │ fail: retry once
                                               ▼                       ▼ fail again
                                  "not found" / "rephrase"     refusal + nearest articles
```

## Answer language

| Question | Answer |
|---|---|
| French (mostly Latin letters) | French |
| Modern Standard Arabic | MSA |
| Darija | simple MSA |

## Refusals

| When | Message | Model called |
|---|---|---|
| Nothing retrieved | not found in the texts | no |
| No named article and top rerank score < `REFUSAL_THRESHOLD` (0.05), and the question matches an out-of-scope domain | "this seems to be about <domain>, which isn't in my sources yet; I currently cover: <indexed laws>" | no |
| No named article, a strong out-of-scope match and top score < `SCOPE_CONFIDENT_SCORE` (0.5) | same | no |
| No named article and top rerank score < `REFUSAL_THRESHOLD` (0.05) | not found in the texts | no |
| Same, and the question is Darija | "Could you rephrase this in Modern Standard Arabic or French?" in Arabic and French | no |
| The model answers `{"refuse": true}` | the articles found do not answer; nearest articles listed | yes |
| Citation check fails twice | no answer with exact citations; nearest articles listed | yes (2 attempts) |
| The LLM gives no response | not a refusal: the extractive fallback answers, with its notice (evaluations: refusal `unavailable`) | yes, then the fallback |

**Scope check.** `data/scope/out_of_scope.yaml` lists nearby domains that are not indexed
(public service, social security, penal law, family law, tax, commercial law, civil
contracts and leases), each with French, MSA and Darija trigger terms. Terms are matched on
BM25 tokens (accents and Arabic clitics folded); strong terms count 2, weak ones 1, and a
score of 2 is a strong match. The message names the domain and lists the indexed laws (from
the index itself). The check never blocks an indexed law: a domain is switched off as soon
as one of its `law_ids` is indexed, named-article questions are never checked, and above
the threshold it needs both a strong match and no hit scoring `SCOPE_CONFIDENT_SCORE` or
more. `tests/unit/test_scope.py` checks both directions, including that no answerable
golden question gets a strong match.

A query that names an article ("المادة 39", "art. 39") bypasses the threshold: the article's
chunks are returned without reranking, so there is no score to compare. The threshold
(0.05) is the lowest that keeps correct refusals at 90% or more on the provisional golden
set (25 no-answer questions; see [EVAL_LOG.md](EVAL_LOG.md)); on the smoke set, answered queries
score ≥ 0.88 and no-answer queries ≤ 0.005.

## Model contract

The excerpts are the first 6 retrieved chunks. When one of them comes only in the other
language (the French text of an article for an Arabic or Darija question, or the Arabic text
for a French one), the same passage in the answer language is added after the retrieved
excerpts, for at most 2 articles (the best ranked), so the answer can quote it. The retrieved
excerpts keep their order, so the extractive fallback (the first excerpt in the answer
language) changes only when there was none. An outdated French text is never added this way (retrieval already adds
the Arabic text of an outdated French hit).

The prompt (`generate/prompt.py`) gives numbered excerpts (chunk ID, law, article, language,
and a flag on French texts that may be outdated) and asks for one JSON object:

```json
{"refuse": false,
 "paragraphs": [{"text": "…",
                 "citations": [{"chunk_id": "code-du-travail:ar:art-39:p01",
                                "quote": "words copied from that excerpt"}]}]}
```

## Citation enforcement (`generate/enforce.py`)

An output is rejected, with the reasons listed, if:

1. it is not that JSON object, or has no paragraphs;
2. a paragraph has no citation;
3. a citation names a chunk that was not among the excerpts;
4. a quote has fewer than 3 words, or is not in the cited chunk's text;
5. a French chunk flagged `fr_version_mismatch` is cited without the Arabic text of the same
   article;
6. a paragraph is not in the answer language (script check on the text outside quotes);
7. a paragraph states a number (digits, or French or Arabic number words) that its quotes,
   an article number or a law title or number do not state.

Quotes are matched on normalised text: the search folding of ingestion (Arabic diacritics and
tatweel removed, أ إ آ ٱ → ا, ى → ي, ة → ه; French casefolded) plus collapsed whitespace.
Folding works character by character, so the match maps back to the original span, and the
answer and sources always show the text as printed (diacritics, case and spacing included).

On a rejection the request is sent again with the violations appended; a second rejection
refuses.

## Sources and warnings

Each cited source shows the law, article, language, **version date** of that text (Arabic:
2026-07-16, French: 2011-10-26), pages and chunk ID, with the printed quote. Citing a French
text flagged as outdated adds a warning that the Arabic text is authoritative. A French
answer always lists the Arabic text of every cited French article as the authoritative
text, flagged or not: the flag comes from footnotes and can miss an amendment. Every answer
ends with a disclaimer (general legal information, not legal advice).

A cited article with `related_ids` (e.g. a law 09-08 article whose footnote points to decree
2-09-165) lists the related articles as **see also**: no quote and no claim, in the answer
language when that text exists, else in Arabic. A French answer that cites or lists a text
with no indexed French version (decree 2-09-165) adds a note that the Arabic text is cited.

## Sample answers (`mlrag samples`)

`mlrag samples` answers the questions in `data/eval/samples.yaml` (2 French, 2
Arabic, 1 Darija, 1 with no answer in the law, 1 fault-mode example) and writes
`samples/answers.md` with the verbose details of each answer. With
`--smoke-out samples/smoke.md` it also runs the retrieval smoke set, loading the
models once for both. The file records the models, settings, lexicon status and the
process's peak RAM.

## Fault modes (`mlrag ask --fault MODE`)

The extractive answerer can inject a fault, to see citation enforcement at work (no
fallback then):

| Mode | What it does | Caught by rule |
|---|---|---|
| `invented_chunk` | cites a chunk that was not retrieved | 3 |
| `paraphrase` | the quote is reworded | 4 |
| `missing_citation` | a paragraph without a citation | 2 |
| `stale_french_only` | cites outdated French without the Arabic | 5 |
| `bad_json` | prose instead of JSON | 1 |
| `wrong_language` | answers in the other language | 6 |

Faults apply to every attempt (so the retry fails too and the answer is refused); in tests,
`fault_attempts=1` shows a retry that succeeds.

## Darija

Darija and Arabizi are handled on the query side: the LLM rewrites the question into an MSA
and a French legal query (the reviewed lexicon, `data/lexicons/darija_msa.yaml`, is the
fallback), and the answer is written in simple MSA, in Arabic or Latin script alike. When a
rewrite was searched, the answer starts with how the question was understood: "فهمت سؤالك
هكذا: …" with the MSA rewrite (a French answer built from a rewrite shows "J'ai compris
votre question ainsi : …"). Details and measurements:
[RETRIEVAL.md](RETRIEVAL.md).
