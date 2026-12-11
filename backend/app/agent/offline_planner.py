"""A small keyword-based planner, used when there is no Gemini API key.

It lets the app and tests run for free. It is NOT as capable as Gemini and only
understands fairly direct phrasings.
"""

import re
from datetime import date

from app.agent.guard import detect_language
from app.agent.plan import QueryPlan
from app.tools.common import previous_month

MONTH_NAMES = ["january", "february", "march", "april", "may", "june", "july", "august",
               "september", "october", "november", "december"]
HINDI_MONTHS = {"जुलाई": "july", "अगस्त": "august", "सितंबर": "september", "सितम्बर": "september"}

# Hindi words are mapped to English keywords so the rules below stay simple
HINDI_WORDS = {
    "फीस": "fees", "बकाया": "pending", "बाकी": "pending", "उपस्थिति": "attendance", "हाज़िरी": "attendance",
    "हाजिरी": "attendance", "अनुपस्थित": "absent", "छात्र": "students", "विद्यार्थी": "students",
    "बच्चे": "students", "कितने": "how many", "महीने": "month", "इस": "this", "पिछले": "last",
    "भुगतान": "payment", "जमा": "collected",
}
NOT_AVAILABLE = r"\b(marks?|results?|exams?|tests?|scores?|rank|teachers?|faculty|salar\w+|expense\w*|profit|" \
                r"predict\w*|forecast\w*|next month|week|year|quarter|yesterday|why|address|phone|parents?|timetable|homework|weather)\b"


def _find_months(text: str, today: date) -> list[str]:
    found = []
    for match in re.finditer(r"\b(" + "|".join(MONTH_NAMES) + r")\b(?:\s+(20\d{2}))?", text):
        number = MONTH_NAMES.index(match.group(1)) + 1
        # A month name without a year means the most recent such month
        year = int(match.group(2)) if match.group(2) else today.year - (number > today.month)
        found.append(f"{year}-{number:02d}")

    this_month = today.replace(day=1)
    if re.search(r"\b(this month|current month|is mahine|iss mahine)\b", text):
        found.append(this_month.strftime("%Y-%m"))
    if re.search(r"\b(last month|previous month|pichh?le mahine)\b", text):
        found.append(previous_month(this_month).strftime("%Y-%m"))
    return list(dict.fromkeys(found))


def _find_batch(text: str, batches: list[str]) -> str | None:
    for batch in batches:
        if batch.lower() in text:
            return batch
    for batch in batches:  # short forms such as "JEE" or "NEET"
        first = batch.split()[0].lower()
        if first not in ("class", "foundation") and re.search(rf"\b{first}\b", text):
            return batch
    return None


def _find_student(text: str, students: list[str]) -> str | None:
    roll = re.search(r"\br\d{3}\b", text)
    if roll:
        return roll.group().upper()
    for name in students:  # full name first
        if name.lower() in text:
            return name
    for first in {name.split()[0] for name in students}:
        if re.search(rf"\b{first.lower()}\b", text):
            return first
    # "history of Zoya Khan": a name we do not know, so the answer can say "not found"
    match = re.search(r"\b(?:history of|payments? of) ([a-z]+ [a-z]+)", text)
    return match.group(1).title() if match else None


class OfflinePlanner:
    def __init__(self, student_names: list[str]):
        self.student_names = student_names

    def plan(self, question: str, today: date, institute: str, batches: list[str]):
        language = detect_language(question)
        text = question.lower()
        for hindi, english in {**HINDI_MONTHS, **HINDI_WORDS}.items():
            text = text.replace(hindi, f" {english} ")
        text = re.sub(r"\s+", " ", text)
        return self._plan(text, language, today, batches), {"input_tokens": 0, "output_tokens": 0}

    def _plan(self, text, language, today, batches):
        months = _find_months(text, today)
        fields = {
            "language": language,
            "month": months[0] if months else None,
            "batch": _find_batch(text, batches),
            "student": _find_student(text, self.student_names),
        }

        def plan(intent, **extra):
            return QueryPlan(intent=intent, **{**fields, **extra})

        def has(pattern):
            return re.search(pattern, text) is not None

        if has(NOT_AVAILABLE):
            return plan("unanswerable")

        if has(r"\b(absent|absences?|gair ?haazir|missed class|nahi aay[ae])"):
            day = re.search(r"\b20\d{2}-\d{2}-\d{2}\b", text)
            when = day.group() if day else today.isoformat() if has(r"\b(today|aaj)\b") else None
            return plan("absences", date=when)
        if has(r"\b(attendance|haziri|hajri)\b"):
            below = re.search(r"(?:below|less than|under) (\d{1,3})|(\d{1,3}) ?(?:%|percent) se kam", text)
            value = float(below.group(1) or below.group(2)) if below else None
            return plan("attendance_summary", below_percent=value if value is None or value <= 100 else None)

        if has(r"\b(compare|comparison|vs|versus|growth)\b"):
            first = months[0] if months else None
            second = months[1] if len(months) > 1 else None
            if first and not second:
                first, second = first, today.strftime("%Y-%m")
            return plan("revenue_comparison", month=first, compare_month=second)
        if has(r"\b(not paid|haven'?t paid|hasn'?t paid|unpaid|nahi (di|diya|bhari|bhara|jama))"):
            return plan("unpaid_students")
        if has(r"\b(history|payments? of|has .* paid|did .* pay|ne kitn[ai] .*(diya|pay|bhara))"):
            if not fields["student"]:
                return plan("clarify", clarification_question="Which student? Give a name or roll number.")
            return plan("payment_history")
        if has(r"\b(pending|overdue|dues?|outstanding|baki|baaki|defaulters?|yet to be (collected|received|paid))\b"):
            return plan("pending_fees", overdue_only=has(r"\boverdue\b"))
        if has(r"\b(collect\w*|revenue|received|income|earn\w*|aaya|aaye|kamai)\b"):
            return plan("collections")
        if has(r"\b(how many|number of|count|total|kitne|list)\b.*\b(students?|batch\w*|bacche|bachche)\b") \
                or has(r"\b(students?|bacche|bachche)\b.*\b(kitne|count)\b"):
            return plan("student_count")
        if has(r"\b(fees?|payments?|money|paise|paisa)\b"):
            return plan("clarify", clarification_question=
                        "Do you want pending fees, money collected, or a student's payment history?")
        return plan("unanswerable")
