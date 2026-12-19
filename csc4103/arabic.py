"""Arabic rendering of the deterministic answers, with no language model involved.

The engine decides the verdict, the numbers and the citations in English; this
module rewrites those sentences in Arabic. It never invents a value: every Arabic
template is matched against the English sentence the engine produced and reuses
the captured numbers, course codes and page references exactly as they are. When
a sentence has no Arabic template yet, the English sentence is returned unchanged
rather than a broken translation.

What stays as it is: the regulation's own Arabic article text, the page numbers,
the course codes and every number. The rule is paraphrased in Arabic and cited to
its page; the quoted article text is never rewritten.
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# rule messages
# ---------------------------------------------------------------------------
MESSAGES = [
    # R1
    (r"^(\d+) passed credit hours put the student in level (\d) \((\w+)\)\.$",
     "الطالب في المستوى {1} ({2}) لأن عدد الساعات المعتمدة اللي عدّاها {0} ساعة."),
    # R2
    (r"^The warning threshold does not apply to the student's first semester at the faculty\.$",
     "حد الإنذار مش بيتطبق على أول فصل للطالب في الكلية."),
    (r"^(\w[\w ]*) ([\d.]+) is below ([\d.]+): the student is warned, placed under academic probation, "
     r"and may register only (\d+) credit hours\.$",
     "الـ{0} {1} أقل من {2}: الطالب بيتعرض لإنذار أكاديمي وبيتحط تحت الملاحظة، ومسموح له يسجل {3} ساعة "
     "معتمدة بس."),
    (r"^(\w[\w ]*) ([\d.]+) is at or above ([\d.]+): no warning, no probation\.$",
     "الـ{0} {1} عند {2} أو أعلى: مفيش إنذار ولا ملاحظة."),
    # R3
    (r"^The maximum load depends on the CGPA at the start of the semester: .*$",
     "الحد الأقصى للساعات بيعتمد على الـCGPA في بداية الفصل: ٢١ ساعة من ٣٫٠٠ وأعلى، ١٨ ساعة من ٢٫٠٠ لأقل من "
     "٣٫٠٠، ١٥ ساعة من ١٫٠٠ لأقل من ٢٫٠٠، ١٢ ساعة أقل من ١٫٠٠. الطالب الجديد في أول فصل بياخد ١٨ ساعة، "
     "والحد الأدنى ٩ ساعات."),
    (r"^The maximum load depends on the CGPA at the start of the semester, which I was not told\.$",
     "الحد الأقصى للساعات بيعتمد على الـCGPA في بداية الفصل، وانت مديتنيش الـCGPA."),
    (r"^The maximum load for this student is (\d+) credit hours\.$",
     "الحد الأقصى للساعات للطالب ده {0} ساعة معتمدة."),
    (r"^(\d+) registered hours exceed the cap of (\d+) for this student\.$",
     "الساعات المسجلة ({0}) أكتر من الحد الأقصى ({1}) للطالب ده."),
    (r"^(\d+) registered hours are within the cap of (\d+)\.$",
     "الساعات المسجلة ({0}) في حدود الحد الأقصى ({1})."),
    # R4
    (r"^(\d+) registered hours meet the minimum of (\d+)\.$",
     "الساعات المسجلة ({0}) بتغطي الحد الأدنى ({1})."),
    (r"^(\d+) hours are below the minimum of (\d+)\. That is allowed only when fewer than (\d+) hours are "
     r"left to graduate, and I was not told how many are left\.$",
     "الساعات ({0}) أقل من الحد الأدنى ({1}). ده مسموح بس لو فاضل أقل من {2} ساعة على التخرج، وانت "
     "مديتنيش فاضل كام ساعة."),
    (r"^(\d+) hours are below (\d+), but only (\d+) hours remain to graduate, so the minimum does not bind\.$",
     "الساعات ({0}) أقل من {1}، بس فاضل {2} ساعة بس على التخرج، فالحد الأدنى مش ملزم هنا."),
    (r"^(\d+) hours are below the minimum of (\d+), and (\d+) hours still remain to graduate\.$",
     "الساعات ({0}) أقل من الحد الأدنى ({1})، ولسه فاضل {2} ساعة على التخرج."),
    # R5
    (r"^(\d+) hours exceed the summer maximum of (\d+)\.$",
     "الساعات ({0}) أكتر من الحد الأقصى للفصل الصيفي ({1})."),
    (r"^(\d+) hours are within the summer maximum of (\d+)\.$",
     "الساعات ({0}) في حدود الحد الأقصى للفصل الصيفي ({1})."),
    # R6
    (r"^(\w{3}\d{4}) is not a course in this regulation, so I cannot check its prerequisites\.$",
     "{0} مش مقرر في اللائحة دي، فمش أقدر أفحص متطلباته."),
    (r"^(\w{3}\d{4}) has (\d+) direct prerequisite\(s\), but I was not told which courses the student has "
     r"passed, so I cannot check them\.$",
     "{0} ليه {1} متطلب سابق مباشر، بس انت مديتنيش الكورسات اللي عدّيتها، فمش أقدر أفحصهم."),
    (r"^(\w{3}\d{4}) has no recorded prerequisite, so it can be registered directly\.$",
     "{0} مفيش له متطلب سابق مسجل، فينفع يتسجل على طول."),
    (r"^(\w{3}\d{4}) cannot be registered: ([\w, ]+) (?:is|are) not passed\.$",
     "{0} مش ينفع يتسجل: {1} لسه متعدّاش."),
    (r"^All (\d+) direct prerequisites of (\w{3}\d{4}) are passed\.$",
     "كل المتطلبات السابقة المباشرة لـ{1} ({0}) متعدّية."),
    # R7
    (r"^Field training opens after (\d+) passed credit hours, half of the (\d+) needed for the degree; it runs "
     r"six weeks at 5 hours a week and carries no credit hours\.$",
     "التدريب الميداني بيفتح بعد {0} ساعة معتمدة (نص الـ{1} بتاعة الدرجة)؛ مدته ست أسابيع بخمس ساعات "
     "أسبوعيًا ومش محسوب بساعات معتمدة."),
    (r"^(\d+) passed hours reach the (\d+) needed for field training\.$",
     "الساعات اللي عدّيتها ({0}) وصلت لـ{1} المطلوبة للتدريب الميداني."),
    (r"^Field training needs (\d+) passed credit hours; the student has (\d+)\.$",
     "التدريب الميداني محتاج {0} ساعة معتمدة متعدّية؛ الطالب عنده {1}."),
    # R8
    (r"^The graduation project opens at level 4 with (\d+) passed credit hours, 70 per cent of the degree, and "
     r"is registered in the autumn or spring semester\.$",
     "مشروع التخرج بيفتح في المستوى الرابع بعد {0} ساعة معتمدة (٧٠٪ من الدرجة)، وبيتسجل في الخريف أو الربيع."),
    (r"^Eligible for the graduation project: level (\d) with (\d+) passed hours\.$",
     "مؤهل لمشروع التخرج: المستوى {0} بعدد {1} ساعة متعدّية."),
    # R9
    (r"^(\d+)% attendance is below the (\d+)% required; the student can be barred from the final exam and "
     r"recorded F\.$",
     "الحضور {0}٪ أقل من {1}٪ المطلوبة؛ الطالب ممكن يتحرم من الامتحان النهائي ويتسجل فيه F."),
    (r"^(\d+)% attendance meets the (\d+)% requirement\.$",
     "الحضور {0}٪ بيغطي المطلوب ({1}٪)."),
    # R10
    (r"^Graduation needs (\d+) credit hours with a CGPA of at least ([\d.]+), all the zero-credit courses "
     r"passed, at least (\d+) regular semesters, and the field training\.$",
     "التخرج محتاج {0} ساعة معتمدة وCGPA {1} على الأقل، ونجاح في كل المقررات اللي من غير ساعات، و{2} فصول "
     "دراسية على الأقل، والتدريب الميداني."),
    (r"^All the graduation conditions in Article 17 are met\.$",
     "كل شروط التخرج في المادة ١٧ متحققة."),
    # R11
    (r"^Under Article 21 the student is dismissed: (\d+) consecutive warnings and (\d+) in total\.$",
     "بالمادة ٢١ الطالب بيتفصل: {0} إنذارات متتالية و{1} إجمالًا."),
    (r"^One more warning reaches the dismissal line \((\d+) consecutive or (\d+) in total\)\.$",
     "إنذار واحد كمان ويوصل لحد الفصل ({0} متتالية أو {1} إجمالًا)."),
    (r"^(\d+) consecutive and (\d+) total warnings are below the dismissal line\.$",
     "{0} إنذارات متتالية و{1} إجمالًا، وده أقل من حد الفصل."),
    # R12
    (r"^(\d+) course code\(s\) disagree with the level and semester in the tables: (.*)$",
     "{0} كود مقرر مش متوافق مع المستوى والفصل اللي في الجداول: {1}"),
    (r"^All (\d+) course codes agree with the level and semester in the tables\.$",
     "كل أكواد المقررات ({0}) متوافقة مع المستوى والفصل اللي في الجداول."),
    # R14
    (r"^Stated course grades: (\d+) count as passed, (\d+) do not\.$",
     "تقديرات المقررات اللي ذكرتها: {0} متعدّي و{1} مش متعدّي."),
    # R15
    (r"^Level (\d) \((\w+)\) is the level used for this check\. The (\d+) passed hours give level "
     r"(\d), so the two do not agree; the level above is the one that was given\.$",
     "المستوى {0} ({1}) هو اللي اتستخدم في الفحص، بس {2} ساعة متعدّية بتدي المستوى {3}، فالاتنين مش "
     "متفقين، والمستوى اللي فوق هو اللي اتقال."),
    (r"^Level (\d) \((\w+)\) is the level used for this check\.$",
     "المستوى {0} ({1}) هو اللي اتستخدم في الفحص."),
]

MESSAGE_PREFIXES = [
    (r"^Not eligible for the graduation project yet: (.*)\.$",
     "لسه مش مؤهل لمشروع التخرج: {0}."),
    (r"^Not eligible to graduate yet: (.*)\.$",
     "لسه مش مؤهل للتخرج: {0}."),
    (r"^Every condition I could check holds, but I was not told: (.*)\.$",
     "كل شرط قدرت أفحصه متحقق، بس انت مديتنيش: {0}."),
]

# fragments that appear inside a joined sentence
FRAGMENTS = [
    (r"the student is in level (\d) and the project is for level 4",
     "الطالب في المستوى {0} والمشروع للمستوى الرابع"),
    (r"(\d+) passed hours are below the (\d+) needed", "الساعات اللي عدّيتها {0} أقل من {1} المطلوبة"),
    (r"(\d+) of (\d+) credit hours passed", "{0} من {1} ساعة معتمدة متعدّية"),
    (r"CGPA ([\d.]+) against the ([\d.]+) minimum", "الـCGPA {0} مقابل الحد الأدنى {1}"),
    (r"(\d+) of (\d+) regular semesters completed", "{0} من {1} فصول دراسية منتظمة"),
    (r"field training done", "التدريب الميداني متعمل"),
    (r"field training not done", "التدريب الميداني لسه متعملش"),
    (r"credit hours passed", "الساعات المعتمدة اللي عدّتها"),
    (r"semesters completed", "عدد الفصول اللي خلصتها"),
]

# ---------------------------------------------------------------------------
# premises (the WHY trace)
# ---------------------------------------------------------------------------
PREMISES = [
    (r"^the student passed (\d+) credit hours$", "الطالب عدّى {0} ساعة معتمدة"),
    (r"^Freshman 0-<26, Sophomore 26-<62, Junior 62-<96, Senior 96-<136$",
     "المستوى الأول ٠-أقل من ٢٦، التاني ٢٦-أقل من ٦٢، التالت ٦٢-أقل من ٩٦، الرابع ٩٦-١٣٦"),
    (r"^this is the student's first semester at the faculty$", "ده أول فصل للطالب في الكلية"),
    (r"^the rule applies to any semester other than the first$", "القاعدة بتنطبق على أي فصل غير الأول"),
    (r"^(CGPA|semester GPA) at the start of the semester is ([\d.]+)$",
     "الـ{0} في بداية الفصل {1}"),
    (r"^below ([\d.]+) means a warning and probation at the minimum load \((\d+) h\)$",
     "أقل من {0} معناه إنذار وملاحظة على الحد الأدنى للساعات ({1} ساعة)"),
    (r"^a student under observation also has his load cut to the minimum$",
     "الطالب اللي تحت الملاحظة ساعاته بتتقص للحد الأدنى"),
    (r"^(CGPA|semester GPA) is ([\d.]+)$", "الـ{0} هو {1}"),
    (r"^the warning line is ([\d.]+)$", "حد الإنذار {0}"),
    (r"^the cap is 21 / 18 / 15 / 12 hours by CGPA band$", "الحد الأقصى ٢١ / ١٨ / ١٥ / ١٢ ساعة حسب شريحة الـCGPA"),
    (r"^the minimum is (\d+) credit hours$", "الحد الأدنى {0} ساعة معتمدة"),
    (r"^CGPA ([\d.]+) or above gives a cap of (\d+) credit hours$",
     "CGPA {0} وأعلى بيدي حد أقصى {1} ساعة معتمدة"),
    (r"^CGPA ([\d.]+) to under ([\d.]+) gives a cap of (\d+) credit hours$",
     "CGPA من {0} لأقل من {1} بيدي حد أقصى {2} ساعة معتمدة"),
    (r"^CGPA below ([\d.]+) gives a cap of (\d+) credit hours$",
     "CGPA أقل من {0} بيدي حد أقصى {1} ساعة معتمدة"),
    (r"^(R\d+) already capped the load at (\d+) hours$", "{0} كان قيّد الساعات على {1} ساعة"),
    (r"^the student registered (\d+) credit hours$", "الطالب سجّل {0} ساعة معتمدة"),
    (r"^(\d+) hours registered$", "{0} ساعة مسجلة"),
    (r"^(\d+) hours registered in the summer semester$", "{0} ساعة مسجلة في الفصل الصيفي"),
    (r"^minimum (\d+), waived only if fewer than (\d+) hours remain$",
     "الحد الأدنى {0}، ومش ملزم لو فاضل أقل من {1} ساعة"),
    (r"^(\d+) hours left to graduate$", "فاضل {0} ساعة على التخرج"),
    (r"^the minimum may be crossed when fewer than (\d+) hours remain$",
     "الحد الأدنى ممكن يتعدّى لو فاضل أقل من {0} ساعة"),
    (r"^the summer maximum is (\d+) credit hours$", "الحد الأقصى للصيف {0} ساعة معتمدة"),
    (r"^(\w{3}\d{4}) was not found among the (\d+) courses$", "{0} مش موجود بين {1} مقرر"),
    (r"^no passed courses were given$", "انت مديتنيش الكورسات اللي عدّيتها"),
    (r"^a course may not be taken before its prerequisites are passed$",
     "المقرر مينفعش يتاخد قبل ما المتطلبات السابقة تتعدّى"),
    (r"^no incoming prerequisite edge for (\w{3}\d{4})$", "مفيش متطلب سابق مسجل لـ{0}"),
    (r"^(\w{3}\d{4}) (.+) is a direct prerequisite of (\w{3}\d{4})$", "{0} {1} متطلب سابق مباشر لـ{2}"),
    (r"^(\w{3}\d{4}) is passed$", "{0} متعدّي"),
    (r"^field training may start after 50 per cent of the degree, i\.e\. (\d+) hours$",
     "التدريب الميداني يبدأ بعد ٥٠٪ من الدرجة، يعني {0} ساعة"),
    (r"^it is 5 hours over six weeks and carries no credit hours$",
     "خمس ساعات على ست أسابيع ومش محسوب بساعات معتمدة"),
    (r"^(\d+) credit hours passed$", "{0} ساعة معتمدة متعدّية"),
    (r"^the project needs level 4 and (\d+) hours$", "المشروع محتاج المستوى الرابع و{0} ساعة"),
    (r"^it is registered in the main semesters$", "بيتسجل في الفصول الأساسية"),
    (r"^level (\d+) from (\d+) passed hours$", "المستوى {0} من {1} ساعة متعدّية"),
    (r"^the project needs level 4 and 70 per cent of the degree, i\.e\. (\d+) hours$",
     "المشروع محتاج المستوى الرابع و٧٠٪ من الدرجة، يعني {0} ساعة"),
    (r"^attendance is (\d+) per cent$", "الحضور {0}٪"),
    (r"^(\d+) per cent of teaching hours are required$", "المطلوب {0}٪ من ساعات التدريس"),
    (r"^(\d+) credit hours and CGPA ([\d.]+)$", "{0} ساعة معتمدة وCGPA {1}"),
    (r"^all zero-credit courses must be passed$", "كل المقررات اللي من غير ساعات لازم تنجح"),
    (r"^at least (\d+) regular semesters$", "{0} فصول دراسية منتظمة على الأقل"),
    (r"^field training must be completed$", "التدريب الميداني لازم يخلص"),
    (r"^all five graduation conditions must hold$", "شروط التخرج الخمسة لازم كلها تتحقق"),
    (r"^(\d+) consecutive warnings, (\d+) in total$", "{0} إنذارات متتالية و{1} إجمالًا"),
    (r"^four consecutive or six separate warnings mean dismissal$",
     "أربع إنذارات متتالية أو ستة منفصلة معناها فصل"),
    (r"^the line is four consecutive or six separate warnings$",
     "الحد هو أربع إنذارات متتالية أو ستة منفصلة"),
    (r"^checked all (\d+) course codes$", "اتفحص كل أكواد المقررات ({0})"),
    (r"^the thousands digit is the level and the hundreds digit is the semester$",
     "رقم الآلاف هو المستوى ورقم المئات هو الفصل"),
    # R13
    (r"^the CGPA at the start of the semester is ([\d.]+)$", "الـCGPA في بداية الفصل {0}"),
    (r"^the graduation minimum CGPA is ([\d.]+)$", "الحد الأدنى للـCGPA للتخرج {0}"),
    # R14
    (r"^(\w{3}\d{4}) is stated with grade (\S+) = ([\d.]+) points, which counts as passed$",
     "{0} مكتوب إن تقديره {1} ({2} نقطة)، فهو متعدّي"),
    (r"^(\w{3}\d{4}) is stated with grade (\S+) = ([\d.]+) points, which does not count as passed$",
     "{0} مكتوب إن تقديره {1} ({2} نقطة)، فهو مش متعدّي"),
    (r"^(\w{3}\d{4}) is stated with grade (\S+), which is not a final grade$",
     "{0} مكتوب إن تقديره {1}، وده مش تقدير نهائي"),
    (r"^a grade of D- \(([\d.]+) points\) is the lowest pass, and F is zero$",
     "أقل تقدير ناجح هو D- ({0} نقطة)، وF بصفر"),
    # R15
    (r"^the student states level (\d)$", "الطالب بيقول إنه في المستوى {0}"),
    (r"^the regulation defines four levels, Freshman to Senior$",
     "اللائحة فيها أربع مستويات، من الأول للرابع"),
    (r"^the (\d+) passed hours give level (\d)$", "{0} ساعة متعدّية بتدي المستوى {1}"),
]

SOURCES = [
    (r"^student input$", "من إدخال الطالب"),
    (r"^stated in the question$", "من السؤال نفسه"),
    (r"^the demo record$", "من السجل التجريبي"),
    (r"^course graph$", "من جراف المقررات"),
    (r"^course graph, p\.(\d+)$", "من جراف المقررات، ص.{0}"),
    (r"^derived by (R\d+), p\.(\d+)$", "مشتقة من {0}، ص.{1}"),
]

NEXT = {
    "R2": "سجّل {cap} ساعة معتمدة كحد أقصى الفصل ده، وكلّم مرشدك الأكاديمي عن خطة تعويض؛ الإنذار بيتسجل "
          "على الفصل مش على المقرر.",
    "R3": "شيل أو أجّل كورسات لحد ما توصل للحد الأقصى لشريحتك، وبعدها راجع الساعات تاني.",
    "R4": "ضيف كورسات لحد الحد الأدنى، إلا لو فاضل أقل من ٩ ساعات على التخرج.",
    "R5": "انقل الساعات الزيادة لفصل عادي؛ الفصل الصيفي محدود بـ٩ ساعات.",
    "R6": "سجّل المتطلب السابق الناقص الأول، عدّيه، وبعدها سجّل المقرر ده في فصل لاحق.",
    "R7": "التدريب الميداني بيفتح عند ٦٨ ساعة متعدّية؛ عدّ ساعاتك قبل ما تقدم.",
    "R8": "مشروع التخرج بيفتح في المستوى الرابع بعد ٩٦ ساعة متعدّية.",
    "R9": "الحضور أقل من ٧٥٪ بيعرّضك للحرمان من الامتحان النهائي؛ كلّم منسق المقرر حالًا.",
    "R10": "اقفل الشروط اللي فوق قبل ما تقدم على التخرج.",
    "R11": "أربع إنذارات متتالية أو ستة إجمالًا معناها فصل؛ اسأل مرشدك عن طريق الفرصة الأخيرة في المادة ٢١(٣).",
    "R13": "شوف شريحة ص.١٤ اللي تقديرك واقف فيها: الحد الأقصى للساعات (المادة ٨(١)، ص.٨)، وحد الإنذار "
           "(المادة ١٦(٥)، ص.١٤)، والحد الأدنى للتخرج (المادة ١٧(١)، ص.١٦) كلهم ماشيين عليها.",
    "R14": "المقرر اللي تقديره F أو W أو Abs مش متعدّي، فلازم تدرسه تاني؛ والباقي بيتحسب في المتطلبات السابقة.",
    "R15": "مستواك بيمشي على الساعات المتعدّية (المادة ١٢، ص.١٠)؛ لو الاتنين مختلفين كلّم شؤون الطلاب.",
}

NO_ACTION = "مفيش إجراء مطلوب: الإجابة دي معلومة، مش فحص لسجلك."
NOTHING_TO_FIX = "مفيش حاجة تتصلح من ناحية القواعد. راجع الفحص تاني لما الـCGPA أو الساعات المتعدّية تتغير."

MEANING = {
    "block": "ده بيمنع الطلب: {msg}",
    "fail": "لسه مش متحقق: {msg}",
    "warn": "خد بالك: {msg}",
    "unknown": "مش أقدر أكمّل الفحص: {msg}",
}


_BAND = [
    (r"^(\d+\.\d+) and above$", "{0} فأكثر"),
    (r"^below (\d+\.\d+)$", "أقل من {0}"),
    (r"^(\d+\.\d+) to under (\d+\.\d+)$", "من {0} لأقل من {1}"),
]

_R13_OK = re.compile(
    r"^CGPA ([\d.]+) falls in the band (.+?), whose general classification is (.+?) \((.+?)\)\. "
    r"It is at or above the ([\d.]+) line, so there is no warning and the graduation CGPA condition "
    r"is met\.$")
_R13_LOW = re.compile(
    r"^CGPA ([\d.]+) falls in the band (.+?), whose general classification is (.+?) \((.+?)\)\. "
    r"It is below the ([\d.]+) line, so the student is warned, placed under probation with the load "
    r"cut to (\d+) hours, and the graduation CGPA condition is not met\.$")
_R13_BAND_PREMISE = re.compile(r"^(.+?) \((.+?)\) covers (.+)$")


def band(text: str) -> str:
    """The classification band, in Arabic, from the English the engine prints."""
    got = _apply(_BAND, text.strip())
    return got if got is not None else text


def _apply(table, text: str):
    for pattern, arabic in table:
        m = re.match(pattern, text)
        if m:
            groups = [g if g is not None else "" for g in m.groups()]
            try:
                return arabic.format(*groups)
            except (IndexError, KeyError):
                return arabic
    return None


def fragments(text: str) -> str:
    """Translate the known fragments inside a joined sentence, leave the rest."""
    out = text
    for pattern, arabic in FRAGMENTS:
        def repl(m, arabic=arabic):
            return arabic.format(*[g if g is not None else "" for g in m.groups()])
        out = re.sub(pattern, repl, out)
    return out


def message(text: str) -> str:
    # R13 is the one message with a band inside it, and the band has its own Arabic wording
    m = _R13_OK.match(text)
    if m:
        return (f"الـCGPA {m.group(1)} في شريحة {band(m.group(2))}، وتقديره العام {m.group(3)} "
                f"({m.group(4)}). وهو عند {m.group(5)} أو أعلى، فمفيش إنذار وشرط الـCGPA للتخرج متحقق.")
    m = _R13_LOW.match(text)
    if m:
        return (f"الـCGPA {m.group(1)} في شريحة {band(m.group(2))}، وتقديره العام {m.group(3)} "
                f"({m.group(4)}). وهو أقل من {m.group(5)}، فالطالب بيتعرض لإنذار وبيتحط تحت الملاحظة مع "
                f"خفض الساعات لـ{m.group(6)} ساعة، وشرط الـCGPA للتخرج مش متحقق.")
    got = _apply(MESSAGES, text)
    if got is not None:
        return got
    got = _apply(MESSAGE_PREFIXES, text)
    if got is not None:
        return fragments(got)
    return text


def premise(text: str) -> str:
    m = _R13_BAND_PREMISE.match(text)
    if m and (" covers " in text):
        return f"{m.group(1)} ({m.group(2)}) بتشمل {band(m.group(3))}"
    got = _apply(PREMISES, text)
    return got if got is not None else text


def meaning(status: str, message_en: str, blocks: bool) -> str:
    msg = message(message_en)
    if status == "fail" and blocks:
        return MEANING["block"].format(msg=msg)
    if status == "fail":
        return MEANING["fail"].format(msg=msg)
    if status == "warn":
        return MEANING["warn"].format(msg=msg)
    if status == "unknown":
        return MEANING["unknown"].format(msg=msg)
    return msg


def next_step(rule_id: str, cap: int) -> str:
    return NEXT.get(rule_id, "").format(cap=cap)


def trace_line(outcome) -> list:
    """The WHY block in Arabic: same facts, same sources, same numbers."""
    lines = [f"{outcome.rule_id} {title(outcome.rule_id, outcome.title)} -> {outcome.status.upper()} "
             f"(المادة {outcome.article}، ص.{outcome.page})"]
    for p in outcome.premises:
        lines.append(f"    لأن {premise(p.text)}   [{source(p.source)}]")
    for k, v in outcome.derived.items():
        lines.append(f"    مشتق {k} = {v}   (من {outcome.rule_id}، ص.{outcome.page})")
    lines.append(f"    إذن: {message(outcome.message)}")
    return lines


# ---------------------------------------------------------------------------
# course cards and graph answers
# ---------------------------------------------------------------------------
REQ_TYPES = [
    ("Major requirement (AI) - compulsory", "متطلب تخصص (ذكاء اصطناعي) - إجباري"),
    ("Major requirement (AI) - elective", "متطلب تخصص (ذكاء اصطناعي) - اختياري"),
    ("Major requirement (CS) - compulsory", "متطلب تخصص (علوم حاسب) - إجباري"),
    ("Major requirement (CS) - elective", "متطلب تخصص (علوم حاسب) - اختياري"),
    ("Major requirement (DS) - compulsory", "متطلب تخصص (علوم بيانات) - إجباري"),
    ("Major requirement (DS) - elective", "متطلب تخصص (علوم بيانات) - اختياري"),
    ("Major requirement (IT) - compulsory", "متطلب تخصص (تكنولوجيا معلومات) - إجباري"),
    ("Major requirement (IT) - elective", "متطلب تخصص (تكنولوجيا معلومات) - اختياري"),
    ("College requirement", "متطلب كلية"),
    ("University requirement", "متطلب جامعي"),
]


def req_type(text: str) -> str:
    for en, ar in REQ_TYPES:
        if text.strip().lower() == en.lower():
            return ar
    return text


def course_card(c) -> str:
    """The one-course answer in Arabic, from the graph's own fields."""
    bits = [f"من ص.{c.page or '—'}، المقرر {c.code}: {c.code} - {c.title_ar or c.title_en}"]
    if c.level:
        bits.append(f"المستوى {c.level}")
    if c.semester:
        bits.append(f"الفصل {c.semester}")
    if c.credit_h is not None:
        bits.append(f"{c.credit_h} ساعة معتمدة")
    line = "، ".join(bits) + "."
    if c.requirement_type:
        line += f" نوع المتطلب: {req_type(c.requirement_type)}."
    if c.programmes:
        line += f" البرامج: {'; '.join(c.programmes)}."
    return line


def graph_answer(intent: str, code: str, graph) -> dict:
    """Arabic version of the graph answers: prerequisites, chain, unlocks."""
    def name(c):
        if not graph.has(c):
            return c
        course = graph.courses[c]
        return f"{c} {course.title_ar or course.title_en}"

    if intent == "prereq":
        pre = graph.direct_prereqs(code)
        if not pre:
            text = (f"{name(code)} مفيش له متطلب سابق مسجل في اللائحة، فينفع يتسجل لوحده.")
        else:
            lines = [f"المتطلبات السابقة المباشرة لـ{name(code)}:"]
            for p in pre:
                tag = "مسجل" if p["kind"] == "documented" else "من خطة الدراسة بس"
                page = str(p["page"]).replace("p.", "ص.") if p["page"] else "من غير صفحة"
                lines.append(f"- {name(p['code'])} ({tag}، {page})")
            if graph.dangling.get(code):
                lines.append(f"- و{', '.join(graph.dangling[code])}، مكتوب كمتطلب سابق بس مش مقرر في "
                             f"اللائحة دي")
            text = "\n".join(lines)
        cites = [f"{p['page']}, course {p['code']}" for p in pre if p["page"]]
        return {"text": text, "citations": cites}

    if intent == "chain":
        return {"text": f"سلسلة المتطلبات الكاملة لـ{name(code)} لحد المقررات الأساسية:\n"
                        + "\n".join(graph.chain_tree(code)), "citations": []}

    if intent == "unlocks":
        up = graph.unlocks(code)
        if not up:
            text = f"مفيش مقرر في اللائحة بيذكر {code} كمتطلب سابق، فهو مش بيفتح أي مقرر."
        else:
            lines = [f"{name(code)} متطلب سابق، مباشرة أو بسلسلة، لـ{len(up)} مقرر:"]
            for depth, c in up:
                lines.append(f"- {'  ' * (depth - 1)}{name(c)} (خطوة {depth})")
            text = "\n".join(lines)
        return {"text": text, "citations": []}

    return {"text": "", "citations": []}


TITLES = {
    "R1": "المستوى بعدد الساعات المتعدّية",
    "R2": "الإنذار الأكاديمي والملاحظة",
    "R3": "الحد الأقصى للساعات",
    "R4": "الحد الأدنى للساعات",
    "R5": "الحد الأقصى للفصل الصيفي",
    "R6": "لازم المتطلبات السابقة تتعدّى الأول",
    "R7": "الالتحاق بالتدريب الميداني",
    "R8": "الالتحاق بمشروع التخرج",
    "R9": "الحضور للامتحان النهائي",
    "R10": "شروط التخرج",
    "R11": "خطر الفصل والفرصة الأخيرة",
    "R12": "كود المقرر متوافق مع المستوى والفصل",
    "R13": "التقدير العام من الـCGPA",
    "R14": "تقدير مقرر مذكور في السؤال",
    "R15": "المستوى اللي ذكره الطالب",
}


def title(rule_id: str, english: str) -> str:
    return TITLES.get(rule_id, english)


def source(text: str) -> str:
    got = _apply(SOURCES, text)
    if got is not None:
        return got
    m = re.match(r"^Art (.+), p\.(\d+)$", text)
    if m:
        return f"المادة {m.group(1)}، ص.{m.group(2)}"
    return text


def source_line(text: str) -> str:
    """One line of the Sources block: page first, then what it is."""
    m = re.match(r"^p\.(\d+), Article ([\w().-]+)(?: - .*)?$", text)
    if m:
        return f"ص.{m.group(1)}، المادة {m.group(2)}"
    m = re.match(r"^p\.(\d+), course (\w{3}\d{4})(?: - .*)?$", text)
    if m:
        return f"ص.{m.group(1)}، مقرر {m.group(2)}"
    m = re.match(r"^p\.(\d+), (.*)$", text)
    if m:
        return f"ص.{m.group(1)}، {m.group(2)}"
    return text
