"""Quotes that stop at a colon come with the list that follows (articles 14 and 39)."""

from __future__ import annotations

# ruff: noqa: E501  (the chunk texts are kept on one line each, as printed)
import json

import pytest

from morocco_legal_rag.generate.enforce import check_output
from morocco_legal_rag.generate.llm import Excerpt, first_sentence
from morocco_legal_rag.generate.quotes import LIST_MAX_WORDS, through_list
from morocco_legal_rag.schemas import Language

pytestmark = pytest.mark.unit

# The chunk texts as printed in the Code du travail (data/processed, 2026-12-04).
ART14_FR = "1. La période d'essai en ce qui concerne les contrats à durée indéterminée est fixée à :\n- trois mois pour les cadres et assimilés ;\n- un mois et demi pour les employés ;\n- quinze jours pour les ouvriers.\nLa période d'essai peut être renouvelée une seule fois.\n2. La période d'essai en ce qui concerne les contrats à durée déterminée ne peut dépasser :\n- une journée au titre de chaque semaine de travail dans la limite de deux semaines lorsqu'il s'agit de contrats d'une durée inférieure à six mois ;\n- un mois lorsqu'il s'agit de contrats d'une durée supérieure à six mois.\nDes périodes d'essai inférieures à celles mentionnées ci-dessus peuvent être prévues par le contrat de travail, la convention collective ou le règlement intérieur."  # code-du-travail:fr:art-14:p01
ART14_AR = "تحدد فترة الاختبار بالنسبة للعقود غير المحددة المدة كما يلي:\n- ثلاثة أشهر بالنسبة للأطر وأشباههم؛\n- شهر ونصف بالنسبة للمستخدمين؛\n- خمسة عشر يوما بالنسبة للعمال.\nيمكن تجديد فترة الاختبار مرة واحدة.\nلا يمكن أن تتجاوز فترة الاختبار، بالنسبة للعقود المحددة المدة، المدد التالية:\n- يوما واحدا عن كل أسبوع شغل على ألا تتعدى أسبوعين بالنسبة للعقود المبرمة لمدة تقل عن ستة أشهر؛\n- شهرا واحدا بالنسبة للعقود المبرمة لمدة تفوق ستة أشهر.\nيمكن النص في عقد الشغل، أو اتفاقية الشغل الجماعية، أو النظام الداخلي على مدد أقل من المدد المذكورة أعلاه."  # code-du-travail:ar:art-14:p01
ART39_FR = "Sont considérées comme fautes graves pouvant provoquer le licenciement du salarié:\n1. le délit portant atteinte à l'honneur, à la confiance ou aux bonnes mœurs ayant donné lieu à un jugement définitif privatif de liberté;\n2. la divulgation d'un secret professionnel ayant causé un préjudice à l'entreprise;\n3. Le fait de commettre les actes suivants à l'intérieur de l'établissement ou pendant le travail:\n4. le vol;\n5. l'abus de confiance;\n6. l'ivresse publique;\n7. la consommation de stupéfiants;\n8. l'agression corporelle;\n9. l'insulte grave;\n10. le refus délibéré et injustifié du salarié d'exécuter un travail de sa compétence;\n11. l'absence non justifiée du salarié pour plus de quatre jours ou de huit demi-journées pendant une période de douze mois;\n12. la détérioration grave des équipements, des machines ou des matières premières causée délibérément par le salarié ou à la suite d'une négligence grave de sa part;\n13. la faute du salarié occasionnant un dommage matériel considérable à l'employeur;\n14. l'inobservation par le salarié des instructions à suivre pour garantir la sécurité du travail ou de l'établissement ayant causé un dommage considérable;\n15. l'incitation à la débauche;\n16. toute forme de violence ou d'agression dirigée contre un salarié, l'employeur ou son représentant portant atteinte au fonctionnement de l'entreprise.\nDans ce cas, l'inspecteur du travail constate l'atteinte au fonctionnement de l'établissement et en dresse un procès-verbal."  # code-du-travail:fr:art-39:p01
ART39_AR = "تعتبر بمثابة أخطاء جسيمة يمكن أن تؤدي إلى الفصل، الأخطاء التالية المرتكبة من طرف الأجير:\n- ارتكاب جنحة ماسة بالشرف، أو الأمانة، أو الآداب العامة، صدر بشأنها حكم نهائي وسالب للحرية؛\n- إفشاء سر مهني نتج عنه ضرر للمقاولة؛\n- ارتكاب الأفعال التالية داخل المؤسسة أو أثناء الشغل:\n- السرقة؛\n- خيانة الأمانة؛\n- السكر العلني؛\n- تعاطي مادة مخدرة؛\n- الاعتداء بالضرب؛\n- السب الفادح؛\n- رفض إنجاز شغل من اختصاصه عمدا وبدون مبرر؛\n- التغيب بدون مبرر لأكثر من أربعة أيام أو ثمانية أنصاف يوم خلال الإثني عشر شهرا؛\n- إلحاق ضرر جسيم بالتجهيزات أو الآلات أو المواد الأولية عمدا أو نتيجة إهمال فادح؛\n- ارتكاب خطإ نشأت عنه خسارة مادية جسيمة للمشغل؛\n- عدم مراعاة التعليمات اللازم اتباعها لحفظ السلامة في الشغل وسلامة المؤسسة ترتبت عنها خسارة جسيمة؛\n- التحريض على الفساد؛\n- استعمال أي نوع من أنواع العنف والاعتداء البدني الموجه ضد أجير أو مشغل أو من ينوب عنه لعرقلة سير المقاولة.\nيقوم مفتش الشغل في هذه الحالة الأخيرة بمعاينة عرقلة سير المؤسسة وتحرير محضر بشأنها."  # code-du-travail:ar:art-39:p01


def test_article_14_fr_quotes_the_durations() -> None:
    quote = first_sentence(ART14_FR)
    assert quote == (
        "La période d'essai en ce qui concerne les contrats à durée indéterminée est fixée à :\n"
        "- trois mois pour les cadres et assimilés ;\n"
        "- un mois et demi pour les employés ;\n"
        "- quinze jours pour les ouvriers."
    )
    assert quote in ART14_FR  # exact text
    assert "renouvelée" not in quote  # the next paragraph is not a list item


def test_article_14_ar_quotes_the_durations() -> None:
    quote = first_sentence(ART14_AR)
    assert quote.startswith("تحدد فترة الاختبار بالنسبة للعقود غير المحددة المدة كما يلي:\n")
    assert quote.endswith("- خمسة عشر يوما بالنسبة للعمال.")
    assert quote.count("\n- ") == 3 and quote in ART14_AR


def test_article_39_keeps_whole_items_within_the_cap() -> None:
    for text in (ART39_FR, ART39_AR):
        quote = first_sentence(text)
        assert quote in text and len(quote.split()) <= LIST_MAX_WORDS
        assert quote.count("\n") >= 5  # the list, not just the lead sentence
        line_end = text.find("\n", text.index(quote) + len(quote))
        assert text.index(quote) + len(quote) == (line_end if line_end >= 0 else len(text))
        _, truncated = through_list(text, text.index(":") + 1)
        assert truncated  # the list goes on past the cap


def test_no_list_no_change() -> None:
    text = "Le salarié a droit à un congé : il le prend chaque année.\n- pas une liste ici"
    assert through_list(text, text.index(":") + 1) == (text.index(":") + 1, False)
    sentence = "La durée est de 44 heures par semaine.\n- un tiret après un point"
    assert first_sentence(sentence) == "La durée est de 44 heures par semaine."


def test_a_numbered_paragraph_after_a_dash_list_ends_it() -> None:
    text = "Fixée à :\n- trois mois ;\n- un mois.\n2. La période d'essai ne peut dépasser :"
    end, truncated = through_list(text, text.index(":") + 1)
    assert text[:end] == "Fixée à :\n- trois mois ;\n- un mois." and not truncated


@pytest.mark.parametrize(("text", "language"), [(ART14_FR, Language.FR), (ART14_AR, Language.AR)])
def test_citation_check_shows_the_list_when_the_model_stops_at_the_colon(
    text: str, language: Language
) -> None:
    excerpt = Excerpt(
        number=1,
        chunk_id=f"code-du-travail:{language.value}:art-14:p01",
        article_number="14",
        law_title="Code du travail",
        language=language,
        text=text,
    )
    lead = text[: text.index(":") + 1].removeprefix("1. ")
    prose = "Selon l'article 14 : " if language is Language.FR else "تنص المادة 14 على ما يلي: "
    raw = json.dumps(
        {"refuse": False, "paragraphs": [{"text": prose + lead, "citations": [
            {"chunk_id": excerpt.chunk_id, "quote": lead}]}]},
        ensure_ascii=False,
    )  # fmt: skip
    checked = check_output(raw, [excerpt], language)
    assert checked.ok, checked.violations
    printed = checked.paragraphs[0].citations[0].printed
    assert printed.startswith(lead) and printed.count("\n- ") == 3 and printed in text
