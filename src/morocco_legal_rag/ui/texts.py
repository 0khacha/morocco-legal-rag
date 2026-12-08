"""Every user-facing UI string, in French and Arabic, and the example questions."""

from __future__ import annotations

from typing import Literal

UiLanguage = Literal["fr", "ar"]

LABELS: dict[UiLanguage, dict[str, str]] = {
    "fr": {
        "title": "Droit marocain : questions et citations",
        "banner": "Chaque réponse cite le texte officiel mot pour mot ; chaque citation est "
        "vérifiée. Ne constitue pas un avis juridique.",
        "privacy_llm": "Les questions en darija ou en arabizi sont reformulées par le "
        "fournisseur de modèle de langage (LLM) choisi par l'exploitant de ce site, qui les "
        "reçoit : selon ses conditions, il peut les conserver ou les utiliser. N'y mettez pas "
        "d'informations personnelles.",
        "privacy_llm_answers": "Les réponses sont rédigées par le fournisseur de modèle de "
        "langage (LLM) choisi par l'exploitant de ce site, qui reçoit votre question et les "
        "articles trouvés : selon ses conditions, il peut les conserver ou les utiliser. N'y "
        "mettez pas d'informations personnelles.",
        "language": "Langue de l'interface",
        "question": "Votre question (français, arabe ou darija)",
        "ask": "Poser la question",
        "examples": "Exemples",
        "thinking": "Recherche dans les textes…",
        "step_searching": "Recherche dans les lois…",
        "step_ranking": "Classement des articles…",
        "step_writing": "Rédaction de la réponse…",
        "step_checking": "Rédaction de la réponse et vérification des citations…",
        "found": "Articles trouvés (la réponse suit, une fois ses citations vérifiées)",
        "queued": "En file d'attente : une autre question est en cours de traitement…",
        "sources": "Sources",
        "warnings": "Avertissements",
        "open": "Ouvrir l'article",
        "close": "Fermer",
        "see_also": "voir aussi",
        "authoritative": "texte arabe, qui fait foi",
        "arabic_text": "texte arabe",
        "french_text": "texte français",
        "article": "article",
        "which_law": "Choisissez le texte :",
        "rate_limited": "Trop de questions en peu de temps. Réessayez dans {seconds} s.",
        "starting": "Le service démarre (chargement des modèles). Réessayez dans un instant.",
        "unreachable": "Le service est injoignable pour le moment.",
        "error": "Erreur : {detail}",
        "laws": "Textes disponibles",
    },
    "ar": {
        "title": "القانون المغربي: أسئلة واقتباسات",
        "banner": "كل جواب يقتبس النص الرسمي حرفيا، ويُتحقق من كل اقتباس. لا تشكل استشارة قانونية.",
        "privacy_llm": "تُرسَل الأسئلة المكتوبة بالدارجة أو بالحروف اللاتينية إلى مزوّد النموذج "
        "اللغوي الذي اختاره مشغّل هذا الموقع لإعادة صياغتها، وقد يحتفظ بها أو يستعملها حسب "
        "شروطه. لا تضع فيها معلومات شخصية.",
        "privacy_llm_answers": "تُصاغ الأجوبة بواسطة مزوّد النموذج اللغوي الذي اختاره مشغّل "
        "هذا الموقع، ويتلقى سؤالك والمواد التي تم العثور عليها، وقد يحتفظ بها أو يستعملها "
        "حسب شروطه. لا تضع فيها معلومات شخصية.",
        "language": "لغة الواجهة",
        "question": "سؤالك (بالعربية أو الفرنسية أو الدارجة)",
        "ask": "اطرح السؤال",
        "examples": "أمثلة",
        "thinking": "جار البحث في النصوص…",
        "step_searching": "جار البحث في القوانين…",
        "step_ranking": "جار ترتيب المواد…",
        "step_writing": "جار تحرير الجواب…",
        "step_checking": "جار تحرير الجواب والتحقق من الاستشهادات…",
        "found": "المواد التي تم العثور عليها (يليها الجواب بعد التحقق من استشهاداته)",
        "queued": "في قائمة الانتظار: يجري الآن معالجة سؤال آخر…",
        "sources": "المصادر",
        "warnings": "تنبيهات",
        "open": "عرض المادة",
        "close": "إغلاق",
        "see_also": "انظر أيضا",
        "authoritative": "النص العربي المعتمد",
        "arabic_text": "النص العربي",
        "french_text": "النص الفرنسي",
        "article": "المادة",
        "which_law": "اختر النص:",
        "rate_limited": "عدد كبير من الأسئلة في وقت قصير. أعد المحاولة بعد {seconds} ثانية.",
        "starting": "الخدمة قيد التشغيل (تحميل النماذج). أعد المحاولة بعد لحظات.",
        "unreachable": "تعذر الوصول إلى الخدمة حاليا.",
        "error": "خطأ: {detail}",
        "laws": "النصوص المتوفرة",
    },
}

# French, Arabic, Darija, a named article, a family question, a question with no answer,
# and Darija in Latin letters (Arabizi), the way most Moroccans type it.
EXAMPLES: list[str] = [
    "Combien de temps peut durer la période d'essai d'un cadre en CDI ?",
    "متى يستحق الأجير العطلة السنوية المؤدى عنها؟",
    "واش يقدر الباطرون يجريني من الخدمة بلا سبب؟",
    "Que dit l'article 39 du Code du travail ?",
    "بعد الطلاق، من له الأولوية في حضانة الأطفال؟",
    "Comment renouveler mon passeport ?",
    "wach lpatron y9der yjrini bla sbab?",
]
