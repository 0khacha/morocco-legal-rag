# Answer judge

2026-12-07T03:30:35+00:00. Judge `groq:openai/gpt-oss-120b:v3`; 1 groq calls (0 retries), 9 cache hits; tokens: 955 prompt, 760 completion (of which 646 reasoning). **Not calibrated yet**: trust these verdicts only after the agreement with human labels (judge_calibration.csv).

Faithful: every paragraph supported by its own quotes. Complete: every golden key fact stated (answers with key facts only). Wrong-answer rows: answers citing no expected article.

| System | Answers judged | Faithful | Complete | Language ok | Computed amount | Faithful, correct answers | Faithful, wrong answers |
|---|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | 5 | 4/5 (80%) | 3/5 (60%) | 5/5 (100%) | 0/5 (0%) | 3/4 (75%) | 1/1 (100%) |
| mock | 5 | 5/5 (100%) | 3/5 (60%) | 5/5 (100%) | 0/5 (0%) | 5/5 (100%) | - |

## Unfaithful answers

- `gemini-3.5-flash-lite:g066`: applies only to industrial companies; singular committee; applies only to industrial companies; singular medical service
