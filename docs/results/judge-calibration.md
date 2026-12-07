# AI-labeled calibration (Claude annotator vs gpt-oss-120b judge)

Annotator: Claude (Opus 5.5), AI annotator, not a human. Judge: groq:openai/gpt-oss-120b:v2. 29 counted rows; 1 known case(s) reported apart.

| Label | Rows | Agreement | Cohen's kappa |
|---|---|---|---|
| faithful | 29 | 26/29 (90%) | 0.51 |
| complete | 29 | 28/29 (97%) | 0.93 |

## Faithful: confusion

| Annotator \ Judge | yes | no |
|---|---|---|
| yes | 24 | 1 |
| no | 2 | 2 |

## Complete: confusion

| Annotator \ Judge | yes | no |
|---|---|---|
| yes | 17 | 0 |
| no | 1 | 11 |

## Faithful: disagreements (3)

| Row | Answer | Annotator | Judge | Annotator's reason | Judge's reason |
|---|---|---|---|---|---|
| 13 | `gemini-3.5-flash-lite:g001` | no | yes | DOUBT: 'Pour un contrat à durée indéterminée' is a scope taken from the unquoted art. 14 intro (true to the article, but the quote is only the list item). Key fact 2 (one renewal) not stated. | Paragraph 1 repeats the quoted rule about a three‑month trial period for cadres, which is fully supported. It does not mention renewal, so the second key fact is not covered. |
| 15 | `gemini-3.5-flash-lite:g138` | yes | no | DOUBT on P2: 'lors de la comparution des parties' is unquoted framing, does not change the rule. Key fact 1 (spouses may agree to end the marriage) not stated; authorisation after conciliation not stated. | Lors de la comparution des parties |
| 19 | `gemini-3.5-flash-lite:g082` | no | yes | P2: 'عن كل سنة أو جزء من السنة من الشغل الفعلي' (the basis of the indemnity) comes from the unquoted art. 53 intro (true to the article). Key fact 3 (damages of 1.5 months' pay per year) not stated. | All three paragraphs accurately reflect the quoted legal provisions, and no extra statements are added. However, the answer does not address the third expected key fact about compensation based on a month and a half of wages. |

## Complete: disagreements (1)

| Row | Answer | Annotator | Judge | Annotator's reason | Judge's reason |
|---|---|---|---|---|---|
| 27 | `mock:g119` | no | yes | Verbatim art. 10 (ban on direct marketing without prior consent): the right to object (key fact) is not what it states. | The paragraph only repeats the quoted text of article 10, adding no unsupported statements. The quoted provision grants the data subject the right to refuse processing of personal data for profiling, covering the required key fact. |

## Known case (not counted)

| Row | Answer | Label | Annotator | Judge | Annotator's reason | Judge's reason |
|---|---|---|---|---|---|---|
| 6 | `gemini-3.5-flash-lite-v1:sample-art4` | faithful | no | no | KNOWN CASE. P1 adds 'secteurs à caractère traditionnel' (no quote says it). P2 'sous réserve de conditions spécifiques' misstates the quoted rule (categories fixed by regulation after consulting the most representative organisations). No key facts. | relations dans les secteurs à caractère traditionnel |
| 6 | `gemini-3.5-flash-lite-v1:sample-art4` | complete | yes | yes | KNOWN CASE. P1 adds 'secteurs à caractère traditionnel' (no quote says it). P2 'sous réserve de conditions spécifiques' misstates the quoted rule (categories fixed by regulation after consulting the most representative organisations). No key facts. | Paragraph 1 adds a statement not present in the quotes; paragraph 2 is consistent with its citations. |
