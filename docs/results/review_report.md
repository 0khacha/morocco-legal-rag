# AI review of the golden set and the Darija lexicon

An AI reviewer (not the author of these files) checked every draft golden question
against the **full text** of its expected articles in `data/processed/`, and every
Darija lexicon term. Nothing here counts in the metrics or rewrites queries yet: only
`status: reviewed`, a human's sign-off, does. This report is for that sign-off.

## Counts

| | ai-reviewed (unchanged) | fixed | rejected | needs-human | total |
|---|---|---|---|---|---|
| Golden questions (`data/eval/golden.yaml`) | 133 | 18 | 0 | 0 | 151 |
| Darija lexicon (`data/lexicons/darija_msa.yaml`) | 56 | 2 | 0 | 7 | 65 |

A fixed entry has `status: ai-reviewed` and a `review_note`; a needs-human entry has a
`review_note` saying what is uncertain.

## How the golden set was checked

- **The expected articles answer the question.** Each article was read in full, not just
  its opening, and related articles were looked up when the answer seemed to sit
  elsewhere (for example, the rule the question actually asks about).
- **The key facts are in the articles.** Each fact was checked by meaning, and also with
  the evaluation's own matcher (`key_fact_covered`, 60 % of content words) against the
  full article text. A fact the matcher cannot find in its own article can never be
  scored as covered: 10 facts failed this check before the review, and each one was
  reworded to the article's words, replaced or dropped. Every key fact passes it now.
  Most facts are close paraphrases rather than exact quotes: the matcher is lexical, so
  near-verbatim is enough, and that is the bar used.
- **No-answer questions really have no answer.** The four indexed texts (Code du travail,
  Code de la famille, law 09-08, decree 2-09-165) were searched for each trap's topic
  (CNSS rates, income tax, leases, company capital, civil servants, copyright, civil
  status, passports...). None answers any of the 27 no-answer questions.
- **The questions sound like real people.** `mlrag golden` reports no 5-word run shared
  with an expected article, before and after the changes. The Darija questions were read
  for natural phrasing; two were changed (g079, g084).

## Every change, with its reason

### Golden questions

#### g012 · ar · single

**Why:** Key facts: added how art. 41 sets the damages (1.5 months' pay per year, capped at 36 months), which is what the question asks; dropped the advance-waiver fact (true but not asked, and never matched the article's wording).

- Key fact removed: ~~لا يمكن التنازل مقدما عن هذا الحق~~
- Key fact added: تعويض عن الضرر يحدد على أساس أجر شهر ونصف عن كل سنة عمل أو جزء من السنة
- Key fact added: على أن لا يتعدى سقف 36 شهرا

#### g018 · ar · named_article

**Why:** Key fact 1 reworded to the article's own words (مدة أدناها); the paraphrase 'على الأقل' was missed by the lexical key-fact check.

- Key fact removed: ~~راحة أسبوعية إلزامية مدتها أربع وعشرون ساعة على الأقل~~
- Key fact added: راحة أسبوعية إلزامية تستغرق مدة أدناها أربع وعشرون ساعة

#### g020 · ar · multi_article

**Why:** Added art. 130: a woman divorced before consummation has no waiting period, so a complete answer about a divorced woman's idda needs it.

- Articles: code-de-la-famille:136, code-de-la-famille:133 → **code-de-la-famille:136, code-de-la-famille:133, code-de-la-famille:130**
- Key fact added: لا تلزم العدة قبل البناء والخلوة الصحيحة إلا للوفاة

#### g031 · fr · single → multi_article

**Why:** The question asks what signing commits the worker to: added art. 75 (the receipt can be challenged within 60 days) and art. 73's second paragraph (a waiver of sums due is void); now multi_article.

- Articles: code-du-travail:73 → **code-du-travail:73, code-du-travail:75**
- Key fact added: est nul tout quitus portant renonciation à tout paiement dû au salarié
- Key fact added: le reçu pour solde de tout compte peut être dénoncé dans les soixante jours suivant la date de sa signature

#### g041 · fr · single

**Why:** Key fact 1 reworded closer to art. 240 (agreement between the employee and the employer); the paraphrase was missed by the lexical key-fact check.

- Key fact removed: ~~fractionnement ou cumul sur deux ans possible avec l'accord de l'employeur~~
- Key fact added: le congé annuel payé peut, après accord entre le salarié et l'employeur, être fractionné ou cumulé sur deux années consécutives

#### g042 · fr · single

**Why:** Key fact 2 reworded to art. 269's words; the paraphrase ('continus ou non, dans le mois suivant') was missed by the lexical key-fact check.

- Key fact removed: ~~continus ou non, à prendre dans le mois suivant la naissance~~
- Key fact added: continus ou discontinus, inclus dans la période d'un mois à compter de la date de la naissance

#### g054 · ar · single → multi_article

**Why:** The question asks whether the employer can treat the absence as quitting: art. 272 answers that directly (only past 180 days of sickness in 365), and art. 271 sets the worker's duty to notify within 48 hours with a certificate. Added both; now multi_article.

- Articles: code-du-travail:32 → **code-du-travail:32, code-du-travail:272, code-du-travail:271**
- Key fact added: يمكن للمشغل أن يعتبر الأجير في حكم المستقيل إذا زاد غيابه لمرض على مائة وثمانين يوما متوالية خلال فترة ثلاثة مائة وخمسة وستين يوما
- Key fact added: يجب على الأجير أن يشعر مشغله خلال الثماني والأربعين ساعة وأن يدلي بشهادة طبية إذا استمر الغياب أكثر من أربعة أيام

#### g079 · darija · single

**Why:** Darija wording: 'بلا ما يسمع ليا ويعطيني' read as 'without listening, and gives me a chance'; the negation needs 'ولا يعطيني', and 'باش' is the natural link before ندافع.

- Question: ~~واش يقدر الباطرون يجريني بلا ما يسمع ليا ويعطيني الفرصة ندافع على راسي؟~~ → واش يقدر الباطرون يجريني بلا ما يسمع ليا ولا يعطيني الفرصة باش ندافع على راسي؟

#### g082 · darija · multi_article

**Why:** The worker says the dismissal was without reason (بلا سبب), i.e. abusive: added art. 41 (damages, 1.5 months' pay per year) alongside the severance articles 52-53.

- Articles: code-du-travail:52, code-du-travail:53 → **code-du-travail:52, code-du-travail:53, code-du-travail:41**
- Key fact added: تعويض عن الضرر يحدد على أساس أجر شهر ونصف عن كل سنة عمل أو جزء من السنة

#### g084 · darija · single

**Why:** Question: 'الشاف ديالي' (a line manager) became 'الباطرون' because art. 40 covers faults by the employer or the head of the business, not any supervisor; key fact 2 reworded to the article's words (it was missed by the lexical check).

- Question: ~~الشاف ديالي كيسبني قدام الناس ومرة ضربني، واش إلا خرجت من الخدمة نقدر نطالب بحقي؟~~ → الباطرون كيسبني قدام الناس ومرة ضربني، واش إلا خرجت من الخدمة نقدر نطالب بحقي؟
- Key fact removed: ~~مغادرة الأجير بسببها عند ثبوتها تعتبر بمثابة فصل تعسفي~~
- Key fact added: تعتبر مغادرة الأجير لشغله بسبب أحد هذه الأخطاء في حالة ثبوت ارتكاب المشغل لها بمثابة فصل تعسفي

#### g086 · ar · named_article

**Why:** Key fact 3 reworded to art. 16's words (ذا طبيعة موسمية); 'الطابع الموسمي' was missed by the lexical key-fact check.

- Key fact removed: ~~الشغل ذو الطابع الموسمي~~
- Key fact added: إذا كان الشغل ذا طبيعة موسمية

#### g120 · fr · multi_article

**Why:** Key fact 2 reworded to art. 44's words; the paraphrase was missed by the lexical key-fact check.

- Key fact removed: ~~des dérogations sont possibles notamment avec le consentement exprès de la personne ou une autorisation de la Commission nationale~~
- Key fact added: par dérogation, le transfert est possible si la personne a consenti expressément à leur transfert, ou sur autorisation expresse et motivée de la Commission nationale

#### g123 · ar · single

**Why:** Added the article's last rule: silence past the deadline counts as authorization, which matters to someone waiting for an answer.

- Key fact added: يعتبر عدم إدلاء اللجنة بقرارها داخل هذه الآجال بمثابة إذن

#### g124 · fr · single

**Why:** Decree 2-09-165 is indexed in Arabic only, so the answer can only quote Arabic text and a French key fact could never be found in its quotes: the key fact is now in Arabic (same meaning).

- Key fact removed: ~~le procureur du Roi territorialement compétent est informé au plus tard 24 heures avant le contrôle~~
- Key fact added: يتعين مسبقا إشعار وكيل جلالة الملك المختص ترابيا قبل أربع وعشرين ساعة على الأكثر من المراقبة

#### g133 · ar · multi_article

**Why:** The question is whether the first wife can be kept unaware: art. 43 answers it (the court summons her). Added it.

- Articles: code-de-la-famille:40, code-de-la-famille:42 → **code-de-la-famille:40, code-de-la-famille:42, code-de-la-famille:43**
- Key fact added: تستدعي المحكمة الزوجة المراد التزوج عليها للحضور

#### g135 · ar · single

**Why:** The only key fact ('in specific cases') said nothing checkable: added the main case (child under seven or harmed by separation) and that the father still owes maintenance.

- Key fact added: إذا كان المحضون صغيرا لم يتجاوز سبع سنوات أو يلحقه ضرر من فراقها
- Key fact added: وتبقى نفقة المحضون واجبة على الأب

#### g139 · ar · multi_article

**Why:** Art. 94 only says the court tries to reconcile in a shiqaq dispute; for a wife who is beaten and insulted, arts. 99 (what counts as harm) and 100 (proof by any means, shiqaq if harm is not proven) are the answer. Replaced 94 with 99 and 100.

- Articles: code-de-la-famille:94, code-de-la-famille:98 → **code-de-la-famille:98, code-de-la-famille:99, code-de-la-famille:100**
- Key fact removed: ~~يمكن لأحد الزوجين طلب التطليق للشقاق~~
- Key fact added: يعتبر ضررا مبررا لطلب التطليق كل تصرف من الزوج يلحق بالزوجة إساءة مادية أو معنوية
- Key fact added: تثبت وقائع الضرر بكل وسائل الإثبات بما فيها شهادة الشهود
- Key fact added: إذا لم تثبت الزوجة الضرر يمكنها اللجوء إلى مسطرة الشقاق

#### g147 · darija · multi_article

**Why:** Added art. 97: it is what makes divorce possible without the husband's consent (the court pronounces it when shiqaq persists); key fact 1 reworded to art. 94's words.

- Articles: code-de-la-famille:94, code-de-la-famille:98 → **code-de-la-famille:94, code-de-la-famille:97, code-de-la-famille:98**
- Key fact removed: ~~يمكن لأحد الزوجين طلب التطليق للشقاق~~
- Key fact added: يمكن للزوجين أو لأحدهما أن يطلب من المحكمة حل نزاع بينهما يخاف منه الشقاق
- Key fact added: في حالة تعذر الإصلاح واستمرار الشقاق تحكم المحكمة بالتطليق

### Darija lexicon

| Darija | Before (MSA · FR) | After (MSA · FR) | Why |
|---|---|---|---|
| لاكسيدة | حادثة الشغل · accident du travail | حادثة · accident | لاكسيدة (l'accident) is any accident, a road accident as much as a work one; mapping it to حادثة الشغل put 'work' into questions about other accidents. Now حادثة: 'لاكسيدة فالخدمة' still becomes حادثة الشغل through الخدمة -> الشغل. |
| شحال كيطيح لي → شحال كيطيح ليا | كم نصيبي · quelle est ma part | كم نصيبي · quelle est ma part | Moroccan Darija writes 'to me' as ليا (as in this lexicon's 'تزاد ليا ولد' and the golden questions); the matcher compares whole words, so 'لي' missed the usual spelling. |

### Flagged needs-human (lexicon)

| Darija | MSA | FR | What is uncertain |
|---|---|---|---|
| الماطيرنيتي | إجازة الولادة | congé de maternité | Loanword from 'maternité'; I am not sure it is used on its own rather than inside 'الكونجي ديال الماطيرنيتي', nor which spelling is usual. |
| الخدامة | الأجراء | salariés | Ambiguous: الخدّامة is also the singular 'female worker' and, commonly, 'housemaid' (domestic work is outside the indexed codes). A native speaker should decide whether the plural 'workers' reading is the usual one. |
| لانديمنيتي | التعويض | indemnité | Real loanword (l'indemnité), but the Arabic-script spelling varies (لاندامنيتي, لانديمنيتي); a native speaker should pick the common one. |
| السكور | الضمان الاجتماعي | sécurité sociale (CNSS) | I cannot confirm that السكور is used for the CNSS / social security; Moroccans usually say الضمان or لاسي إن إس إس. Possibly a wrong term. |
| المرا | الزوجة | la femme, l'épouse | Means 'woman' in general and 'wife' mainly with a possessive (المرا ديالي); mapping it to الزوجة may mislead in 'واحد المرا'. Consider المرأة. |
| الراجل | الزوج | le mari | Means 'man' in general and 'husband' mainly with a possessive (الراجل ديالي); mapping it to الزوج may mislead. Consider الرجل. |
| طلقات | مطلقة | divorcée | The Darija verb 'she got divorced' is spelled like the plural طلقات ('pronouncements of divorce', as in 'ثلاث طلقات'), which the matcher would also rewrite to مطلقة. |

## Spot-check sample (20 golden entries)

All 14 Darija questions, plus 6 others drawn at random
(`random.Random(20261204)`). Tick each one you agree with; if any is wrong, the rest of
the review deserves a closer look.

| ✓ | id | lang | type | question | articles | key facts | AI review |
|---|---|---|---|---|---|---|---|
| ☐ | g003 | fr | multi_article | On me licencie après 7 ans dans la même boîte, en CDI. J'ai droit à une indemnité ? Elle se calcule comment ? | code-du-travail:52, code-du-travail:53 | droit à une indemnité de licenciement en CDI après six mois de travail dans la même entreprise; 96 heures de salaire par année pour les cinq premières années d'ancienneté; 144 heures de salaire par année pour la période de 6 à 10 ans | ai-reviewed |
| ☐ | g015 | darija | single | مراتي غادي تولد قريب، شحال من سيمانة ديال الكونجي كيعطيها القانون؟ | code-du-travail:152 | إجازة ولادة مدتها أربعة عشر أسبوعا | ai-reviewed |
| ☐ | g016 | darija | single | خرجت من الخدمة والباطرون باقي ما عطانيش شهادة العمل، شحال عندو ديال الوقت باش يعطيهالي؟ | code-du-travail:72 | داخل أجل أقصاه ثمانية أيام عند انتهاء عقد الشغل | ai-reviewed |
| ☐ | g024 | fr | single | Notre société vient d'être rachetée par un groupe étranger. Est-ce que nos contrats restent valables ? | code-du-travail:19 | en cas de vente, fusion, succession ou privatisation, les contrats en cours subsistent avec le nouvel employeur | ai-reviewed |
| ☐ | g047 | fr | single | Nous sommes 15 salariés permanents dans une agence. Doit-on élire des délégués du personnel ? | code-du-travail:430 | des délégués des salariés sont élus dans les établissements employant au moins dix salariés permanents | ai-reviewed |
| ☐ | g055 | ar | single | ثبت أن فصلي من العمل كان تعسفيا. ما هي التعويضات التي أستحقها؟ | code-du-travail:59 | التعويض عن الضرر; التعويض عن أجل الإخطار; التعويض عن فقدان الشغل | ai-reviewed |
| ☐ | g077 | darija | single | شحال من ساعة خاصني نخدم فالسيمانة على حساب القانون؟ | code-du-travail:184 | مدة الشغل العادية 44 ساعة في الأسبوع أو 2288 ساعة في السنة في النشاطات غير الفلاحية | ai-reviewed |
| ☐ | g078 | darija | single | أنا خدام فالشانطي والباطرون كيخلصني غير مرة فالشهر، واش هادشي قانوني؟ | code-du-travail:363 | يجب أداء الأجر للعمال مرتين في الشهر على الأقل بفاصل أقصاه ستة عشر يوما | ai-reviewed |
| ☐ | g079 | darija | single | واش يقدر الباطرون يجريني بلا ما يسمع ليا ولا يعطيني الفرصة باش ندافع على راسي؟ | code-du-travail:62 | يجب الاستماع إلى الأجير قبل فصله بحضور مندوب الأجراء أو الممثل النقابي داخل أجل ثمانية أيام | ai-reviewed: Darija wording: 'بلا ما يسمع ليا ويعطيني' read as 'without listening, and gives me a chance'; the negation needs 'ولا يعطيني', and 'باش' is the natural link before ندافع. |
| ☐ | g080 | darija | single | تزاد ليا ولد البارح، شحال عندي ديال النهارات باش نبقى معاه؟ | code-du-travail:269 | إجازة مدتها ثلاثة أيام بمناسبة كل ولادة تقضى داخل شهر من تاريخ الولادة | ai-reviewed |
| ☐ | g081 | darija | single | كملت عام فالشركة، شحال عندي ديال الكونجي مخلص؟ | code-du-travail:231 | يوم ونصف من أيام الشغل الفعلي عن كل شهر بعد ستة أشهر متصلة من الشغل | ai-reviewed |
| ☐ | g082 | darija | multi_article | جراو عليا من الخدمة من بعد ست سنين بلا سبب، شحال خاصهم يعطيوني؟ | code-du-travail:52, code-du-travail:53, code-du-travail:41 | يستحق الأجير تعويضا عن الفصل بعد ستة أشهر من الشغل; 96 ساعة من الأجرة عن كل سنة في الخمس سنوات الأولى و144 ساعة من السنة السادسة إلى العاشرة; تعويض عن الضرر يحدد على أساس أجر شهر ونصف عن كل سنة عمل أو جزء من السنة | ai-reviewed: The worker says the dismissal was without reason (بلا سبب), i.e. abusive: added art. 41 (damages, 1.5 months' pay per year) alongside the severance articles 52-53. |
| ☐ | g083 | darija | single | ولدي عندو أربعطاش عام وبغا يخدم فالصيف فواحد المعمل، واش القانون كيسمح؟ | code-du-travail:143 | لا يمكن تشغيل الأحداث قبل بلوغهم سن خمس عشرة سنة كاملة | ai-reviewed |
| ☐ | g084 | darija | single | الباطرون كيسبني قدام الناس ومرة ضربني، واش إلا خرجت من الخدمة نقدر نطالب بحقي؟ | code-du-travail:40 | السب الفادح والعنف من طرف المشغل من الأخطاء الجسيمة; تعتبر مغادرة الأجير لشغله بسبب أحد هذه الأخطاء في حالة ثبوت ارتكاب المشغل لها بمثابة فصل تعسفي | ai-reviewed: Question: 'الشاف ديالي' (a line manager) became 'الباطرون' because art. 40 covers faults by the employer or the head of the business, not any supervisor; key fact 2 reworded to the article's words (it was missed by the lexical check). |
| ☐ | g101 | fr | no_answer | Je suis enseignante dans un lycée public. À combien de semaines de congé de maternité ai-je droit ? | - | - | ai-reviewed |
| ☐ | g103 | darija | no_answer | خدام فالجماعة كموظف، واش عندي الحق نخدم حتى فشركة خاصة فالعشية؟ | - | - | ai-reviewed |
| ☐ | g108 | darija | no_answer | بغيت نعرف شحال غادي نشد فالروتريت إلا خدمت عشرين عام فالقطاع الخاص؟ | - | - | ai-reviewed |
| ☐ | g138 | fr | single | Mon mari et moi voulons nous séparer à l'amiable. Comment ça se passe devant le tribunal ? | code-de-la-famille:114 | les époux peuvent convenir de mettre fin à leur union, avec ou sans conditions; le tribunal tente de les concilier puis autorise le divorce | ai-reviewed |
| ☐ | g146 | darija | multi_article | راجلي طلقني وما بغاش يعطيني المصروف ديال الولاد، شنو نقدر ندير؟ | code-de-la-famille:202, code-de-la-famille:198 | تطبق مقتضيات إهمال الأسرة على من توقف عن الإنفاق على الأطفال; يجب على الأب الإنفاق على أولاده | ai-reviewed |
| ☐ | g147 | darija | multi_article | مراتي بغات تطلق وأنا ما بغيتش، واش تقدر تطلق بلا رضايا؟ | code-de-la-famille:94, code-de-la-famille:97, code-de-la-famille:98 | يمكن للزوجين أو لأحدهما أن يطلب من المحكمة حل نزاع بينهما يخاف منه الشقاق; في حالة تعذر الإصلاح واستمرار الشقاق تحكم المحكمة بالتطليق; للزوجة طلب التطليق لأسباب منها الضرر | ai-reviewed: Added art. 97: it is what makes divorce possible without the husband's consent (the court pronounces it when shiqaq persists); key fact 1 reworded to art. 94's words. |

## Spot-check: the whole Darija lexicon

Every lexicon term is Darija, so all of them are listed.

| ✓ | Darija | MSA | French | AI review |
|---|---|---|---|---|
| ☐ | شحال | كم | combien | ai-reviewed |
| ☐ | واش | هل | est-ce que | ai-reviewed |
| ☐ | شنو | ما | quoi, quel | ai-reviewed |
| ☐ | علاش | لماذا | pourquoi | ai-reviewed |
| ☐ | كيفاش | كيف | comment | ai-reviewed |
| ☐ | فين | أين | où | ai-reviewed |
| ☐ | إمتى | متى | quand | ai-reviewed |
| ☐ | السوايع | الساعات | heures | ai-reviewed |
| ☐ | سوايع | ساعات | heures | ai-reviewed |
| ☐ | السوايع الزايدين | الساعات الإضافية | heures supplémentaires | ai-reviewed |
| ☐ | السيمانة | الأسبوع | semaine | ai-reviewed |
| ☐ | السيمانات | الأسابيع | semaines | ai-reviewed |
| ☐ | ليام | الأيام | jours | ai-reviewed |
| ☐ | النهار | اليوم | jour | ai-reviewed |
| ☐ | الكونجي | العطلة | congé | ai-reviewed |
| ☐ | كونجي | عطلة | congé | ai-reviewed |
| ☐ | كونجي ديال الولادة | إجازة الولادة | congé de maternité | ai-reviewed |
| ☐ | الماطيرنيتي | إجازة الولادة | congé de maternité | needs-human: Loanword from 'maternité'; I am not sure it is used on its own rather than inside 'الكونجي ديال الماطيرنيتي', nor which spelling is usual. |
| ☐ | الريتريت | التقاعد | retraite | ai-reviewed |
| ☐ | الخدمة | الشغل | travail, emploi | ai-reviewed |
| ☐ | خدمة | شغل | travail, emploi | ai-reviewed |
| ☐ | خدام | أجير | salarié | ai-reviewed |
| ☐ | الخدامة | الأجراء | salariés | needs-human: Ambiguous: الخدّامة is also the singular 'female worker' and, commonly, 'housemaid' (domestic work is outside the indexed codes). A native speaker should decide whether the plural 'workers' reading is the usual one. |
| ☐ | الباطرون | المشغل | employeur | ai-reviewed |
| ☐ | باطرون | مشغل | employeur | ai-reviewed |
| ☐ | الشاف | الرئيس المباشر | chef, supérieur | ai-reviewed |
| ☐ | البوسط | المنصب | poste | ai-reviewed |
| ☐ | الشانطي | الورش | chantier | ai-reviewed |
| ☐ | الخلصة | الأجر | salaire | ai-reviewed |
| ☐ | خلصة | أجر | salaire | ai-reviewed |
| ☐ | الصالير | الأجر | salaire | ai-reviewed |
| ☐ | الشهرية | الأجر الشهري | salaire mensuel | ai-reviewed |
| ☐ | البريم | المنحة | prime | ai-reviewed |
| ☐ | لانديمنيتي | التعويض | indemnité | needs-human: Real loanword (l'indemnité), but the Arabic-script spelling varies (لاندامنيتي, لانديمنيتي); a native speaker should pick the common one. |
| ☐ | الكونطرا | العقد | contrat | ai-reviewed |
| ☐ | كونطرا | عقد | contrat | ai-reviewed |
| ☐ | طردني | فصلني | il m'a licencié | ai-reviewed |
| ☐ | جراني | فصلني | il m'a licencié | ai-reviewed |
| ☐ | يطردني | يفصلني | me licencier | ai-reviewed |
| ☐ | يجريني | يفصلني | me licencier | ai-reviewed |
| ☐ | الديميسيون | الاستقالة | démission | ai-reviewed |
| ☐ | بلا سبب | دون مبرر مقبول | sans motif valable | ai-reviewed |
| ☐ | السكور | الضمان الاجتماعي | sécurité sociale (CNSS) | needs-human: I cannot confirm that السكور is used for the CNSS / social security; Moroccans usually say الضمان or لاسي إن إس إس. Possibly a wrong term. |
| ☐ | لاكسيدة | حادثة | accident | ai-reviewed: لاكسيدة (l'accident) is any accident, a road accident as much as a work one; mapping it to حادثة الشغل put 'work' into questions about other accidents. Now حادثة: 'لاكسيدة فالخدمة' still becomes حادثة الشغل through الخدمة -> الشغل. |
| ☐ | السانديكا | النقابة | syndicat | ai-reviewed |
| ☐ | لاكريف | الإضراب | grève | ai-reviewed |
| ☐ | مراتي | زوجتي | ma femme | ai-reviewed |
| ☐ | المرا | الزوجة | la femme, l'épouse | needs-human: Means 'woman' in general and 'wife' mainly with a possessive (المرا ديالي); mapping it to الزوجة may mislead in 'واحد المرا'. Consider المرأة. |
| ☐ | راجلي | زوجي | mon mari | ai-reviewed |
| ☐ | الراجل | الزوج | le mari | needs-human: Means 'man' in general and 'husband' mainly with a possessive (الراجل ديالي); mapping it to الزوج may mislead. Consider الرجل. |
| ☐ | الولاد | الأولاد | les enfants | ai-reviewed |
| ☐ | ولادي | أولادي | mes enfants | ai-reviewed |
| ☐ | الدراري | الأطفال | les enfants | ai-reviewed |
| ☐ | الخطوبة | الخطبة | les fiançailles | ai-reviewed |
| ☐ | الكاغيط ديال الزواج | عقد الزواج | acte de mariage | ai-reviewed |
| ☐ | طلقات | مطلقة | divorcée | needs-human: The Darija verb 'she got divorced' is spelled like the plural طلقات ('pronouncements of divorce', as in 'ثلاث طلقات'), which the matcher would also rewrite to مطلقة. |
| ☐ | بغيت نطلق | أريد الطلاق | je veux divorcer | ai-reviewed |
| ☐ | شكون ياخد الولاد | من يحضن الأولاد | qui a la garde des enfants | ai-reviewed |
| ☐ | المصروف ديال الولاد | نفقة الأولاد | pension des enfants | ai-reviewed |
| ☐ | ما كيخلصش النفقة | لا يؤدي النفقة | ne paie pas la pension | ai-reviewed |
| ☐ | دار الزوجية | بيت الزوجية | domicile conjugal | ai-reviewed |
| ☐ | الورث | الإرث | l'héritage | ai-reviewed |
| ☐ | الورثة ديالو | ورثته | ses héritiers | ai-reviewed |
| ☐ | شحال كيطيح ليا | كم نصيبي | quelle est ma part | ai-reviewed: Moroccan Darija writes 'to me' as ليا (as in this lexicon's 'تزاد ليا ولد' and the golden questions); the matcher compares whole words, so 'لي' missed the usual spelling. |
| ☐ | تزاد ليا ولد | ولد لي مولود | j'ai eu un enfant | ai-reviewed |

## Noticed along the way (not changed)

- **Article 39 of the Code du travail (French text) is mis-numbered.** The list of
  serious faults reads "3. Le fait de commettre les actes suivants…" and then numbers
  the acts 4 to 16, so theft, drunkenness and the rest look like separate items instead
  of the sub-list of item 3. The official French PDF prints it that way (page 27), and
  the parser copies it faithfully; the authoritative Arabic text uses plain dashes. It
  affects g085's quotes.
- **g020 and g098 have stale notes** ("No-answer until phase 7"): the Code de la famille
  is indexed now, and both entries are answerable as written.
- **g108 spells retirement الروتريت, but the lexicon has الريتريت.** Both spellings
  occur. The matcher compares whole words, so adding الروتريت as a second entry would
  let g108's wording be detected.
- **The AI reviewer is not a native Darija speaker.** Judgements on Darija phrasing are
  the least certain part of this review, which is why the sample includes every Darija
  entry.
