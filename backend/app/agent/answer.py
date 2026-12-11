"""Writes the final answer from the query result.

The sentences are templates filled with database values, so the model never gets
a chance to invent or alter a number.
"""

from decimal import Decimal


def rupees(value) -> str:
    """Indian digit grouping: 1234567.5 -> ₹12,34,567.50"""
    amount = Decimal(value)
    sign = "-" if amount < 0 else ""
    whole, paise = f"{abs(amount):.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    grouped = ",".join([*groups, tail])
    return f"{sign}₹{grouped}" + ("" if paise == "00" else f".{paise}")


MESSAGES = {
    "unsafe": {
        "en": "I can't do that. I can only read your own institute's data, and I can't change anything.",
        "hinglish": "Yeh main nahi kar sakta. Main sirf aapke institute ka data padh sakta hoon, badal nahi sakta.",
        "hi": "मैं यह नहीं कर सकता। मैं केवल आपके संस्थान का डेटा पढ़ सकता हूँ, बदल नहीं सकता।",
    },
    "unanswerable": {
        "en": "I can't answer that from the available data. I know about students, batches, fees, payments and attendance.",
        "hinglish": "Iska jawab available data se nahi mil sakta. Mere paas students, batches, fees, payments aur attendance ka data hai.",
        "hi": "उपलब्ध डेटा से इसका उत्तर नहीं दिया जा सकता। मेरे पास छात्र, बैच, फीस, भुगतान और उपस्थिति का डेटा है।",
    },
}

TEMPLATES = {
    "pending_fees": {
        "en": "{students} student(s) have {kind}fees pending, totalling {total_pending}.",
        "hinglish": "{students} student(s) ki {kind}fees baaki hai, total {total_pending}.",
        "hi": "{students} छात्रों की {kind}फीस बकाया है, कुल {total_pending}।",
    },
    "unpaid_students": {
        "en": "{students} student(s) have paid nothing for {month}. Amount due from them: {total_due}.",
        "hinglish": "{students} student(s) ne {month} ki fees bilkul nahi di. Unse {total_due} lena hai.",
        "hi": "{students} छात्रों ने {month} की फीस बिल्कुल नहीं दी। उनसे {total_due} लेना है।",
    },
    "collections": {
        "en": "You collected {total} in {month} from {payments} payment(s).",
        "hinglish": "{month} mein {payments} payment(s) se {total} collect hue.",
        "hi": "{month} में {payments} भुगतानों से {total} जमा हुए।",
    },
    "revenue_comparison": {
        "en": "{month_a}: {total_a}. {month_b}: {total_b}. Change: {change}{pct}.",
        "hinglish": "{month_a}: {total_a}. {month_b}: {total_b}. Farak: {change}{pct}.",
        "hi": "{month_a}: {total_a}। {month_b}: {total_b}। अंतर: {change}{pct}।",
    },
    "payment_history": {
        "en": "{student} has paid {total_paid} in {payments} payment(s). Pending: {pending}.",
        "hinglish": "{student} ne {payments} payment(s) mein {total_paid} diye hain. Baaki: {pending}.",
        "hi": "{student} ने {payments} भुगतानों में {total_paid} दिए हैं। बकाया: {pending}।",
    },
    "attendance_summary": {
        "en": "Attendance{who} for {period} is {percent}% ({present} present out of {marked} marked).",
        "hinglish": "{period} ki attendance{who} {percent}% hai ({marked} mein se {present} present).",
        "hi": "{period} की उपस्थिति{who} {percent}% है ({marked} में से {present} उपस्थित)।",
    },
    "attendance_below": {
        "en": "{students} student(s){who} have attendance below {below_percent:g}% for {period}.",
        "hinglish": "{period} mein {students} student(s){who} ki attendance {below_percent:g}% se kam hai.",
        "hi": "{period} में {students} छात्रों{who} की उपस्थिति {below_percent:g}% से कम है।",
    },
    "absences": {
        "en": "{absences} absence(s) across {students} student(s) for {period}.",
        "hinglish": "{period} mein {students} student(s) ki total {absences} absence(s) hain.",
        "hi": "{period} में {students} छात्रों की कुल {absences} अनुपस्थितियाँ हैं।",
    },
    "absences_student": {
        "en": "{student} was absent {absences} time(s) out of {marked} marked day(s) for {period}.",
        "hinglish": "{student} {period} mein {marked} din mein se {absences} din absent tha.",
        "hi": "{student} {period} में {marked} में से {absences} दिन अनुपस्थित।",
    },
    "student_count": {
        "en": "There are {students} students in {batches} batch(es).",
        "hinglish": "Total {students} students hain, {batches} batch(es) mein.",
        "hi": "कुल {students} छात्र हैं, {batches} बैच में।",
    },
    "no_records": {
        "en": "I found no records for that, so I can't give a number.",
        "hinglish": "Iske liye koi record nahi mila.",
        "hi": "इसके लिए कोई रिकॉर्ड नहीं मिला।",
    },
}


def write_answer(intent: str, data: dict, language: str) -> str:
    summary = dict(data["summary"])
    for key in ("total_pending", "total_due", "total", "total_a", "total_b", "change", "total_paid", "pending"):
        if summary.get(key) is not None:
            summary[key] = rupees(summary[key])

    template = intent
    if intent == "pending_fees":
        summary["kind"] = "overdue " if data.get("overdue_only") else ""
    if intent == "revenue_comparison":
        pct = summary["change_percent"]
        summary["pct"] = f" ({Decimal(pct):+}%)" if pct else ""
    if intent == "attendance_summary":
        if summary["marked"] == 0:
            template = "no_records"
        else:
            who = summary["student"] or summary["batch"]
            summary["who"] = f" ({who})" if who else ""
            if summary["below_percent"] is not None:
                template = "attendance_below"
    if intent == "absences":
        if summary["marked"] == 0:
            template = "no_records"
        elif summary["student"]:
            template = "absences_student"

    text = TEMPLATES[template][language].format(**summary)
    if summary.get("partial_until"):
        text += f" Note: {summary['month_b']} only includes payments up to {summary['partial_until']}."
    if data["total_rows"] > len(data["rows"]):
        text += f" Showing the first {len(data['rows'])} of {data['total_rows']} rows."
    return text
