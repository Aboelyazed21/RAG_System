"""Strings the system speaks.

English is the default and is the only language the template renderer produces in
full. Arabic strings exist for the frame (headers, refusals, the fallback note),
because Arabic output is the job of the LLM composer later: the rule messages are
generated from the data in English, and rephrasing them into Arabic is exactly
what that hook is for.

Nothing here touches the evidence: the Arabic article text and its English
rendering stay in the citations in both languages.
"""
from __future__ import annotations

LANGS = ("en", "ar")
DEFAULT_LANG = "en"

STRINGS = {
    "en": {
        "answer": "Answer",
        "meaning": "What this means for you",
        "why": "Why (rule trace)",
        "next": "What to do next",
        "sources": "Sources",
        "no_rule_applies": "No rule applies to this question.",
        "no_rule_fired": "(no rule fired)",
        "none": "(none)",
        "unknown_answer": (
            "I do not know. Nothing in the regulation text I have, and no rule I can apply, answers this "
            "question. I will not guess: ask the programme coordinator or check the regulation directly."),
        "unknown_meaning": "No rule applied and no passage matched, so there is nothing to explain.",
        "unknown_next": "- Ask the programme coordinator, or add the passage to data/ if it exists.",
        "unknown_course": (
            "{code} is not a course in this regulation: the graph holds {n} courses and none of them has that "
            "code. I will not guess what its prerequisites are. Check the code, or ask the programme "
            "coordinator whether the course was added after the 2023 regulation."),
        "unknown_course_next": "- Check the course code, then ask again.",
        "blocked_prefix": "I cannot say yes to this. ",
        "no_source": "No source: the system refused to answer.",
        "no_action_info": "No action needed: this answer is information, not a check on your record.",
        "facts_used": "Values used",
        "fact_from_question": "stated in your question",
        "fact_from_record": "from the demo record",
        "fact_from_input": "given with the question",
        "fact_record_says": "your record says {value}",
        "facts_note_question": ("These values came from your question, not from the record, and they were "
                                 "used for this answer only."),
        "invalid_prefix": "I cannot answer this: ",
        "invalid_meaning": "Nothing was computed from that value and no rule was run on it.",
        "invalid_next": "- Send a value inside the range the regulation prints, and I will run the check.",
        "clarify_cgpa": "What is your CGPA? The classification is read from it against the table on p.14.",
        "clarify_cgpa_semester": ("A classification is read from the CGPA, not from one semester's GPA. "
                                   "What is your CGPA?"),
        "clarify_level": ("How many credit hours have you passed? That is what decides your level "
                          "(Art 12, p.10)."),
        "clarify_passed": "{code} needs {pre} first. Which courses have you passed?",
        "clarify_meaning": "One value is missing, and I will not guess it.",
        "clarify_next": "- Answer the question above and ask again; the rules run on your answer.",
        "ar_note": ("note: the Arabic frame and the Arabic rule sentences come from the templates. "
                    "CSC4103_LLM=1 with a client rewrites the prose more naturally; it never changes "
                    "the verdict, the numbers or the citations."),
        "lang_name": "English",
        "ui_lang_header": "Answer language",
        "ui_language": "Language",
        "ui_lang_help": "English is the default. Arabic rephrases the answer with the templates; the citations and the Arabic article text never change.",
        "ui_record": "Your record (optional)",
        "ui_record_caption": "Fill what you want checked. Anything left empty is reported as not known, never guessed.",
        "ui_cgpa": "CGPA at the start of the semester",
        "ui_credits": "Credit hours passed",
        "ui_hours": "Credit hours registered this semester",
        "ui_attendance": "Attendance in the course (%)",
        "ui_passed": "Courses passed (comma separated codes)",
        "ui_ask": "Ask about the regulation",
        "ui_button": "Ask",
        "ui_clear": "Clear",
        "ui_examples": "Example questions",
        "ui_empty": "Type a question first, then press Ask.",
        "ui_error": "The system could not answer this question:",
        "ui_technical": "Technical detail",
        "ui_graph": "Graph: {courses} courses, {edges} prerequisite edges. Index: {chunks} chunks.",
        "ui_badge_answer": "answered",
        "ui_badge_blocked": "blocked by a rule",
        "ui_badge_unknown": "not in the regulation",
        "ui_badge_invalid": "value rejected",
        "ui_badge_clarify": "needs one value",
        "ui_stated": "Values used",
        "ui_stated_hint": "Where each number in the answer came from.",
        "ui_by_model": "Explanation written by the model",
        "ui_by_template": "Explanation written by the templates",
        "ui_passages": "Retrieved passages",
        "ui_score": "score {score}, covers {coverage} of the question",
        "ui_passages_tech": "Retrieval scores (technical)",
        "badge_part": "{role}: {model} ({status})",
        "badge_role_analysis": "analysis", "badge_role_explain": "wording",
        "badge_role_critic": "review",
        "badge_ok": "wrote it", "badge_skipped": "skipped", "badge_failed": "failed",
        "badge_passed": "passed", "badge_changed": "changed", "badge_rejected": "rejected",
        "badge_note": "Which model did what, and what the review made of it.",
    },
    "ar": {
        "answer": "الإجابة",
        "meaning": "معنى ده ليك",
        "why": "ليه (تتبع القواعد)",
        "next": "تعمل إيه بعد كده",
        "sources": "المصادر",
        "no_rule_applies": "مفيش قاعدة بتنطبق على السؤال ده.",
        "no_rule_fired": "(مفيش قاعدة اشتغلت)",
        "none": "(مفيش)",
        "unknown_answer": (
            "مش عارف. مفيش نص في اللائحة اللي عندي ولا قاعدة أقدر أطبقها تجاوب على السؤال ده. مش هخمّن: "
            "اسأل منسق البرنامج أو راجع اللائحة."),
        "unknown_meaning": "مفيش قاعدة انطبقت ولا نص اتطابق، فمفيش حاجة أشرحها.",
        "unknown_next": "- اسأل منسق البرنامج، أو ضيف النص في data/ لو موجود.",
        "unknown_course": (
            "{code} مش مقرر في اللائحة دي: الجراف فيه {n} مقرر ومفيش فيهم الكود ده. مش هخمّن متطلباته. "
            "راجع الكود، أو اسأل منسق البرنامج إذا كان المقرر اتضاف بعد لائحة 2023."),
        "unknown_course_next": "- راجع كود المقرر، وبعدها اسأل تاني.",
        "blocked_prefix": "مش أقدر أقول أيوه لكده. ",
        "no_source": "مفيش مصدر: النظام رفض يجاوب.",
        "no_action_info": "مفيش إجراء مطلوب: الإجابة دي معلومة، مش فحص لسجلك.",
        "facts_used": "القيم اللي اتستخدمت",
        "fact_from_question": "من سؤالك",
        "fact_from_record": "من السجل التجريبي",
        "fact_from_input": "اتكتبت مع السؤال",
        "fact_record_says": "السجل بيقول {value}",
        "facts_note_question": ("القيم المكتوب جنبها «من سؤالك» جاية من السؤال مش من السجل، "
                                 "واتستخدمت في الإجابة دي بس."),
        "invalid_prefix": "مش هقدر أجاوب على ده: ",
        "invalid_meaning": "مفيش حاجة اتحسبت من القيمة دي، ومفيش قاعدة اشتغلت عليها.",
        "invalid_next": "- ابعت قيمة جوّه المدى اللي اللائحة كتباه، وأنا أفحصها.",
        "clarify_cgpa": "كام الـCGPA بتاعك؟ التقدير بيتقرأ منه على جدول ص.14.",
        "clarify_cgpa_semester": ("التقدير بيتقرأ من الـCGPA مش من معدل فصل واحد. كام الـCGPA بتاعك؟"),
        "clarify_level": "عدّيت كام ساعة معتمدة؟ ده اللي بيحدد مستواك (المادة 12، ص.10).",
        "clarify_passed": "{code} محتاج {pre} الأول. إيه المقررات اللي عدّيتها؟",
        "clarify_meaning": "ناقص رقم واحد، ومش هخمّنه.",
        "clarify_next": "- جاوب على السؤال اللي فوق واسأل تاني؛ القواعد بتمشي على إجابتك.",
        "ar_note": ("ملاحظة: الإطار ونصوص القواعد بالعربي من قوالب المحرك نفسها. CSC4103_LLM=1 مع "
                    "client بيصيغ النص طبيعي أكتر، ومش بيغيّر الحكم ولا الأرقام ولا الاستشهادات."),
        "lang_name": "العربية",
        "ui_lang_header": "لغة الإجابة",
        "ui_language": "اللغة",
        "ui_lang_help": "الإنجليزي هو الافتراضي. العربي بيعيد صياغة الإجابة بالقوالب الجاهزة؛ الاقتباسات ونص المواد بالعربي ما بيتغيروش.",
        "ui_record": "بياناتك (اختياري)",
        "ui_record_caption": "املا اللي عايز يتفحص. أي خانة تسيبها فاضية بتتحسب مجهولة، ومش بتخمّن.",
        "ui_cgpa": "الـCGPA في بداية الفصل",
        "ui_credits": "الساعات المعتمدة اللي عدّيتها",
        "ui_hours": "الساعات المسجلة الفصل ده",
        "ui_attendance": "نسبة الحضور في المقرر (٪)",
        "ui_passed": "الكورسات اللي عدّيتها (أكواد مفصولة بفاصلة)",
        "ui_ask": "اسأل عن اللائحة",
        "ui_button": "اسأل",
        "ui_clear": "امسح",
        "ui_examples": "أمثلة أسئلة",
        "ui_empty": "اكتب سؤال الأول وبعدها دوس اسأل.",
        "ui_error": "النظام مش قادر يجاوب على السؤال ده:",
        "ui_technical": "تفاصيل تقنية",
        "ui_graph": "الجراف: {courses} مقرر، و{edges} متطلب سابق. الفهرس: {chunks} جزء.",
        "ui_badge_answer": "إجابة",
        "ui_badge_blocked": "ممنوع بقاعدة",
        "ui_badge_unknown": "مش موجود في اللائحة",
        "ui_badge_invalid": "قيمة مرفوضة",
        "ui_badge_clarify": "ناقص رقم واحد",
        "ui_stated": "القيم اللي اتستخدمت",
        "ui_stated_hint": "كل رقم في الإجابة جاي منين.",
        "ui_by_model": "الشرح مكتوب بالموديل",
        "ui_by_template": "الشرح مكتوب بالقوالب الجاهزة",
        "ui_passages": "النصوص اللي اتجابت",
        "ui_score": "الدرجة {score}، وبيغطي {coverage} من السؤال",
        "ui_passages_tech": "درجات الاسترجاع (تفاصيل تقنية)",
        "badge_part": "{role}: {model} ({status})",
        "badge_role_analysis": "التحليل", "badge_role_explain": "الصياغة",
        "badge_role_critic": "المراجعة",
        "badge_ok": "كتب", "badge_skipped": "اتخطّت", "badge_failed": "فشلت",
        "badge_passed": "عدّت", "badge_changed": "عدّلت", "badge_rejected": "رفضت التعديل",
        "badge_note": "مين عمل إيه، والمراجعة شافت إيه.",
    },
}


def t(lang: str, key: str, **kwargs) -> str:
    """One string, in the requested language, falling back to English."""
    table = STRINGS.get(lang) or STRINGS[DEFAULT_LANG]
    text = table.get(key, STRINGS[DEFAULT_LANG].get(key, key))
    return text.format(**kwargs) if kwargs else text


# What each student value is called in the "values used" block. The field names are the ones
# `rules.Facts` uses, so the block can never drift from the engine.
FACT_LABELS = {
    "en": {
        "cgpa": "CGPA", "semester_gpa": "semester GPA", "credits_passed": "credit hours passed",
        "level": "level", "registered_hours": "credit hours registered",
        "attendance": "attendance", "semesters_completed": "regular semesters completed",
        "warnings_consecutive": "consecutive warnings", "warnings_total": "warnings in total",
        "remaining_to_graduate": "credit hours left to graduate", "passed": "passed",
        "failed": "courses failed", "stated_grades": "course grades", "semester": "semester",
        "first_semester": "first semester at the faculty",
        "hours_more": "credit hours in the projection", "average_grade": "assumed grade average",
        "target_band": "classification aimed at", "field_training_done": "field training",
    },
    "ar": {
        "cgpa": "الـCGPA", "semester_gpa": "معدل الفصل", "credits_passed": "الساعات المعتمدة المتعدّية",
        "level": "المستوى", "registered_hours": "الساعات المسجلة",
        "attendance": "الحضور", "semesters_completed": "الفصول النظامية اللي خلصتها",
        "warnings_consecutive": "إنذارات متتالية", "warnings_total": "إجمالي الإنذارات",
        "remaining_to_graduate": "الساعات الباقية للتخرج", "passed": "متعدّي",
        "failed": "مقررات راسبة", "stated_grades": "تقديرات مقررات", "semester": "الفصل",
        "first_semester": "أول فصل في الكلية",
        "hours_more": "الساعات في الحساب الافتراضي", "average_grade": "المعدل المفترض",
        "target_band": "التقدير المستهدف", "field_training_done": "التدريب الميداني",
    },
}


def _num(value) -> str:
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return str(value)


def scale_sentence(lang: str, field_name: str, value, scale: dict) -> str:
    """Why a value cannot be used, in one sentence, with the article that sets the scale."""
    label = fact_label(lang, field_name)
    shown = _num(value)
    floats = isinstance(scale["low"], float) or isinstance(scale["high"], float)
    low = f"{scale['low']:.2f}" if floats else f"{scale['low']:g}"
    high = f"{scale['high']:.2f}" if floats else f"{scale['high']:g}"
    if lang == "ar":
        return (f"{label} {shown} بره المقياس اللي اللائحة كتبته: {scale['why_ar']} "
                f"({scale['source']})، والمدى من {low} لـ{high}.")
    return (f"{label} {shown} is outside the scale this regulation prints: {scale['why_en']} "
            f"({scale['source']}), so the range is {low} to {high}.")


def fact_label(lang: str, field_name: str) -> str:
    table = FACT_LABELS.get(lang) or FACT_LABELS[DEFAULT_LANG]
    return table.get(field_name) or FACT_LABELS[DEFAULT_LANG].get(field_name, field_name)
