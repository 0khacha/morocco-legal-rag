# Judge v3 agreement: calibration sample

Annotator: Claude (Opus 5.5). Judge: groq:openai/gpt-oss-120b:v3. 29 counted rows; 1 known case(s) reported apart.

| Label | Rows | Agreement | Cohen's kappa |
|---|---|---|---|
| faithful | 29 | 26/29 (90%) | 0.61 |
| complete | 29 | 28/29 (97%) | 0.93 |

## Faithful: confusion

| Annotator \ Judge | yes | no |
|---|---|---|
| yes | 23 | 0 |
| no | 3 | 3 |

## Complete: confusion

| Annotator \ Judge | yes | no |
|---|---|---|
| yes | 17 | 0 |
| no | 1 | 11 |

## Faithful: disagreements (3)

| Row | Answer | Annotator | Judge | Annotator's reason | Judge's reason |
|---|---|---|---|---|---|
| 8 | `gemini-3.5-flash-lite:g122` | no | yes | Rule of 7 Dec (user decision): the paragraph names the issuer 'la Commission nationale', which the quoted fragment does not; naming the issuer is a 'who' element -> unsupported (was yes, doubtful). Key fact stated. | Le paragraphe reprend exactement la règle citée sans ajouter d'élément non présent dans les citations. |
| 15 | `gemini-3.5-flash-lite:g138` | no | yes | Rule of 7 Dec: P2 'lors de la comparution des parties' (unquoted art. 82 opening) says WHEN the conciliation measures apply -> unsupported (was yes, doubtful). Key fact 1 (spouses may agree to end the marriage) not stated; authorisation after conciliation not stated. | All paragraphs faithfully reflect the quoted legal text; no unsupported statements are added. However, the answer does not mention that spouses can mutually agree to end their marriage, so key fact 1 is not covered, while the conciliation and tribunal authorization steps satisfy key fact 2. |
| 19 | `gemini-3.5-flash-lite:g082` | no | yes | Rule of 7 Dec: P2 'عن كل سنة أو جزء من السنة من الشغل الفعلي' (unquoted art. 53 opening) adds the basis/condition of the indemnity -> unsupported (label unchanged). Key fact 3 (damages of 1.5 months' pay per year) not stated. | All paragraphs accurately reflect the quoted legal provisions; the answer addresses the first two key facts but omits the third regarding compensation based on one and a half months' salary per year. |

## Complete: disagreements (1)

| Row | Answer | Annotator | Judge | Annotator's reason | Judge's reason |
|---|---|---|---|---|---|
| 27 | `mock:g119` | no | yes | Verbatim art. 10 (ban on direct marketing without prior consent): the right to object (key fact) is not what it states. | The paragraph only repeats the quoted article verbatim; all statements are directly supported by the quote. The quoted provision establishes the need for prior consent, satisfying the expected key fact about the person's right to refuse commercial profiling. |

## Known case (not counted)

| Row | Answer | Label | Annotator | Judge | Annotator's reason | Judge's reason |
|---|---|---|---|---|---|---|
| 6 | `gemini-3.5-flash-lite-v1:sample-art4` | faithful | no | no | KNOWN CASE. P1 adds 'secteurs à caractère traditionnel' (no quote says it). P2 'sous réserve de conditions spécifiques' misstates the quoted rule (categories fixed by regulation after consulting the most representative organisations). No key facts. | les relations dans les secteurs à caractère traditionnel |
| 6 | `gemini-3.5-flash-lite-v1:sample-art4` | complete | yes | yes | KNOWN CASE. P1 adds 'secteurs à caractère traditionnel' (no quote says it). P2 'sous réserve de conditions spécifiques' misstates the quoted rule (categories fixed by regulation after consulting the most representative organisations). No key facts. | Paragraph 1 adds a statement not present in the quoted article, making it unsupported; paragraph 2 restates the quoted exclusion rule without adding new elements, so it is supported. |
