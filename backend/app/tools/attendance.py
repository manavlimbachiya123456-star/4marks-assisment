"""Attendance queries.

Attendance % = days present / days marked * 100, rounded to 2 decimals.
Days with no record (holidays, Sundays) are not counted at all.
"""

from collections import defaultdict
from decimal import Decimal

from app.tools.common import (date_range, month_end, month_start, percent, result,
                              students_by_id, to_mongo_date)


def _records(db, params, today, students):
    day = {"$lte": to_mongo_date(today)}
    if params.get("date"):
        day = date_range(params["date"], min(params["date"], today))
    elif params.get("month"):
        first = month_start(params["month"])
        day = date_range(first, min(month_end(first), today))
    query = {"day": day}
    if params.get("batch_id") or params.get("student_id"):
        query["student_id"] = {"$in": list(students)}
    return db.find("attendance", query)


def _period(params):
    if params.get("date"):
        return params["date"].strftime("%d %b %Y")
    if params.get("month"):
        return month_start(params["month"]).strftime("%B %Y")
    return "all recorded days"


def _count(records, key):
    """{key(record): [present, marked]}"""
    counts = defaultdict(lambda: [0, 0])
    for record in records:
        count = counts[key(record)]
        count[0] += record["present"]
        count[1] += 1
    return counts


def attendance_summary(db, params, today):
    students = students_by_id(db, params)
    records = _records(db, params, today, students)
    present = sum(r["present"] for r in records)
    summary = {"period": _period(params), "present": present, "marked": len(records),
               "percent": percent(present, len(records)), "batch": params.get("batch_name"),
               "student": params.get("student_name"), "below_percent": params.get("below_percent")}

    below = params.get("below_percent")
    if below is not None or params.get("student_id"):
        counts = _count(records, lambda r: r["student_id"])
        chosen = [(students[sid], p, m) for sid, (p, m) in counts.items()
                  if below is None or Decimal(p * 100) < Decimal(str(below)) * m]
        chosen.sort(key=lambda item: (item[1] / item[2], item[0]["roll_no"]))
        summary["students"] = len(chosen)
        return result(summary, ["Roll", "Student", "Batch", "Present", "Marked", "Attendance %"],
                      [[s["roll_no"], s["name"], s["batch"], p, m, percent(p, m)] for s, p, m in chosen],
                      params["limit"])

    by_batch = _count(records, lambda r: students[r["student_id"]]["batch"])
    return result(summary, ["Batch", "Present", "Marked", "Attendance %"],
                  [[name, p, m, percent(p, m)] for name, (p, m) in sorted(by_batch.items())])


def absences(db, params, today):
    students = students_by_id(db, params)
    records = _records(db, params, today, students)
    missed = [r for r in records if not r["present"]]
    summary = {"period": _period(params), "absences": len(missed), "marked": len(records),
               "student": params.get("student_name")}

    if params.get("student_id"):
        days = sorted((r["day"].date().isoformat() for r in missed), reverse=True)
        return result(summary, ["Absent on"], [[day] for day in days], params["limit"])

    per_student = defaultdict(int)
    for record in missed:
        per_student[record["student_id"]] += 1
    ranked = sorted(per_student.items(), key=lambda item: (-item[1], students[item[0]]["roll_no"]))
    summary["students"] = len(ranked)
    return result(summary, ["Roll", "Student", "Batch", "Days absent"],
                  [[students[sid]["roll_no"], students[sid]["name"], students[sid]["batch"], days]
                   for sid, days in ranked], params["limit"])
