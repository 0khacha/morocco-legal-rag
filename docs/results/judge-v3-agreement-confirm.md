# Judge v3 agreement: confirmation sample

Annotator: Claude (fresh session). Judge: groq:openai/gpt-oss-120b:v3. 10 counted rows.

| Label | Rows | Agreement | Cohen's kappa |
|---|---|---|---|
| faithful | 10 | 9/10 (90%) | 0.00 |
| complete | 10 | 10/10 (100%) | 1.00 |

## Faithful: confusion

| Annotator \ Judge | yes | no |
|---|---|---|
| yes | 9 | 1 |
| no | 0 | 0 |

## Complete: confusion

| Annotator \ Judge | yes | no |
|---|---|---|
| yes | 6 | 0 |
| no | 0 | 4 |

## Faithful: disagreements (1)

| Row | Answer | Annotator | Judge | Annotator's reason | Judge's reason |
|---|---|---|---|---|---|
| 3 | `gemini-3.5-flash-lite:g066` | yes | no | Doubtful only in that both paragraphs narrow the quoted list to industrial firms, which matches the question and adds no condition. | applies only to industrial companies; singular committee; applies only to industrial companies; singular medical service |

## Complete: disagreements (0)
