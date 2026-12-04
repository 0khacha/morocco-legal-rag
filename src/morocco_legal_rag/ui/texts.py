"""Every user-facing UI string, in French and Arabic, and the example questions."""

from __future__ import annotations

from typing import Literal

UiLanguage = Literal["fr", "ar"]

LABELS: dict[UiLanguage, dict[str, str]] = {
    "fr": {
        "title": "Droit marocain : questions et citations",
        "banner": "Réponses extractives : citations directes des textes officiels, pas de "
        "reformulation. Ne constitue pas un avis juridique.",
        "language": "Langue de l'interface",
        "question": "Votre question (français, arabe ou darija)",
        "ask": "Poser la question",
        "examples": "Exemples",
        "thinking": "Recherche dans les textes…",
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
        "banner": "أجوبة مقتبسة: اقتباسات حرفية من النصوص الرسمية دون إعادة صياغة. "
        "لا تشكل استشارة قانونية.",
        "language": "لغة الواجهة",
        "question": "سؤالك (بالعربية أو الفرنسية أو الدارجة)",
        "ask": "اطرح السؤال",
        "examples": "أمثلة",
        "thinking": "جار البحث في النصوص…",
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

# French, Arabic, Darija, a named article, a family question, a question with no answer.
EXAMPLES: list[str] = [
    "Combien de temps peut durer la période d'essai d'un cadre en CDI ?",
    "متى يستحق الأجير العطلة السنوية المؤدى عنها؟",
    "واش يقدر الباطرون يجريني من الخدمة بلا سبب؟",
    "Que dit l'article 39 du Code du travail ?",
    "بعد الطلاق، من له الأولوية في حضانة الأطفال؟",
    "Comment renouveler mon passeport ?",
]
