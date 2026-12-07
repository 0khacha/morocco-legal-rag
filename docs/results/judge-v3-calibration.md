# Answer judge

2026-12-07T01:48:08+00:00. Judge `groq:openai/gpt-oss-120b:v3`; 1 groq calls (0 retries), 29 cache hits; tokens: 1008 prompt, 864 completion (of which 763 reasoning). **Not calibrated yet**: trust these verdicts only after the agreement with human labels (judge_calibration.csv).

Faithful: every paragraph supported by its own quotes. Complete: every golden key fact stated (answers with key facts only). Wrong-answer rows: answers citing no expected article.

| System | Answers judged | Faithful | Complete | Language ok | Computed amount | Faithful, correct answers | Faithful, wrong answers |
|---|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | 16 | 13/16 (81%) | 13/16 (81%) | 16/16 (100%) | 0/16 (0%) | 11/14 (79%) | 2/2 (100%) |
| gemini-3.5-flash-lite-v1 | 1 | 0/1 (0%) | - | 1/1 (100%) | 0/1 (0%) | - | - |
| mock | 13 | 13/13 (100%) | 4/12 (33%) | 13/13 (100%) | 0/13 (0%) | 7/7 (100%) | 5/5 (100%) |

## Unfaithful answers

- `gemini-3.5-flash-lite:g001`: applique uniquement aux contrats à durée indéterminée
- `gemini-3.5-flash-lite:g014`: يضيف شرط أن الشغل يتطلب أكثر من خمسة عشر يوماً; يحذف تحديد الخمسة عشر يوماً الموالية لتسليم الشغل
- `gemini-3.5-flash-lite:g055`: إضافة شرط الفسخ التعسفي; إضافة أن يحق للمحكمة أن تحكم
- `gemini-3.5-flash-lite-v1:sample-art4`: les relations dans les secteurs à caractère traditionnel
