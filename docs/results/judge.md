# Answer judge

2026-12-06T20:30:37+00:00. Judge `groq:openai/gpt-oss-120b:v2`; 3 groq calls (0 retries), 200 cache hits; tokens: 2134 prompt, 1397 completion (of which 1104 reasoning). **Not calibrated yet**: trust these verdicts only after the agreement with human labels (judge_calibration.csv).

Faithful: every paragraph supported by its own quotes. Complete: every golden key fact stated (answers with key facts only). Wrong-answer rows: answers citing no expected article.

| System | Answers judged | Faithful | Complete | Language ok | Computed amount | Faithful, correct answers | Faithful, wrong answers |
|---|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | 96 | 83/96 (86%) | 68/96 (71%) | 96/96 (100%) | 0/96 (0%) | 79/90 (88%) | 4/6 (67%) |
| gemini-3.5-flash-lite-v1 | 1 | 0/1 (0%) | - | 1/1 (100%) | 0/1 (0%) | - | - |
| mock | 106 | 105/106 (99%) | 40/104 (38%) | 106/106 (100%) | 0/106 (0%) | 76/77 (99%) | 27/27 (100%) |

## Unfaithful answers

- `mock:g022`: CDD d'une année maximum renouvelable une seule fois; au-delà, le contrat devient CDI; secteur agricole : six mois renouvelables, sans dépasser deux ans
- `gemini-3.5-flash-lite:g003`: Pour chaque année ou fraction d'année de travail effectif, le montant de l'indemnité correspond à
- `gemini-3.5-flash-lite:g007`: À la cessation du contrat de travail, l'employeur est tenu de délivrer au salarié un certificat de travail; bien que les parties puissent s'accorder pour y inclure ses qualifications professionnelles et les services rendus
- `gemini-3.5-flash-lite:g012`: Paragraph 1 accurately reflects its quoted article. Paragraph 2 omits the reinstatement option present in the quote, making its statement stricter than the source.
- `gemini-3.5-flash-lite:g013`: الاستقالة المصادق على صحة إمضائها من طرف الجهة المختصة; يمكن للأجير إنهاء عقد الشغل غير محدد المدة
- `gemini-3.5-flash-lite:g014`: شرط أن العمل يتطلب أكثر من خمسة عشر يوماً
- `gemini-3.5-flash-lite:g034`: l'employeur n'est pas tenu de communiquer le règlement aux délégués des salariés et aux représentants syndicaux (condition omise)
- `gemini-3.5-flash-lite:g042`: ce qui s'applique aussi en cas de reconnaissance de paternité
- `gemini-3.5-flash-lite:g055`: في حالة ثبوت فصل الأجير تعسفيا; يحق للمحكمة أن تحكم
- `gemini-3.5-flash-lite:g081`: قضى مدة من العمل (بدون شرط الستة أشهر المتصلة)
- `gemini-3.5-flash-lite:g084`: يحق للأجير رفع دعوى أمام المحكمة المختصة التي لها أن تحكم في حالة ثبوت فصل الأجير تعسفيا
- `gemini-3.5-flash-lite:g087`: sauf dispositions plus favorables
- `gemini-3.5-flash-lite:g138`: Lors de la comparution des parties
- `gemini-3.5-flash-lite:g147`: دون موافقة زوجها
- `gemini-3.5-flash-lite-v1:sample-art4`: relations dans les secteurs à caractère traditionnel
