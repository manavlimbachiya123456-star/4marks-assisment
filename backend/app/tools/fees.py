"""Fee and payment queries. Each filter is fixed here; the model only supplies values."""

from collections import defaultdict

from app.tools.common import (ZERO, date_range, from_paise, money, month_end, month_start,
                              paid_per_fee, previous_month, result, students_by_id, to_mongo_date)


def _billed_fees(db, today, month=None):
    query = {"month": {"$lte": to_mongo_date(today)}}
    if month:
        query = {"month": to_mongo_date(month)} if month <= today else {"_id": None}
    return db.find("fees", query)


def pending_fees(db, params, today):
    students = students_by_id(db, params)
    paid = paid_per_fee(db, today)
    month = month_start(params["month"]) if params.get("month") else None

    totals = defaultdict(lambda: {"billed": 0, "paid": 0, "pending": 0})
    for fee in _billed_fees(db, today, month):
        if fee["student_id"] not in students:
            continue
        if params.get("overdue_only") and fee["due_date"].date() >= today:
            continue
        total = totals[fee["student_id"]]
        total["billed"] += fee["amount"]
        total["paid"] += paid[fee["_id"]]
        total["pending"] += fee["amount"] - paid[fee["_id"]]

    owing = [(students[sid], t) for sid, t in totals.items() if t["pending"] > 0]
    owing.sort(key=lambda item: (-item[1]["pending"], item[0]["roll_no"]))

    rows = [[s["roll_no"], s["name"], s["batch"], money(from_paise(t["billed"])), money(from_paise(t["paid"])),
             money(from_paise(t["pending"])), "Partial" if t["paid"] else "Unpaid"] for s, t in owing]
    return result(
        {"total_pending": money(from_paise(sum(t["pending"] for _, t in owing))), "students": len(owing)},
        ["Roll", "Student", "Batch", "Billed", "Paid", "Pending", "Status"],
        rows, params["limit"],
    )


def unpaid_students(db, params, today):
    """Students who have paid nothing for one month's fee."""
    month = month_start(params["month"]) if params.get("month") else today.replace(day=1)
    students = students_by_id(db, params)
    paid = paid_per_fee(db, today)

    unpaid = [(students[f["student_id"]], f) for f in _billed_fees(db, today, month)
              if f["student_id"] in students and not paid[f["_id"]]]
    unpaid.sort(key=lambda item: item[0]["roll_no"])

    rows = [[s["roll_no"], s["name"], s["batch"], money(from_paise(f["amount"])),
             f["due_date"].date().isoformat()] for s, f in unpaid]
    return result(
        {"month": month.strftime("%B %Y"), "students": len(rows),
         "total_due": money(from_paise(sum(f["amount"] for _, f in unpaid)))},
        ["Roll", "Student", "Batch", "Amount due", "Due date"],
        rows, params["limit"],
    )


def _payments_in_month(db, month, today):
    """Money actually received during a calendar month."""
    return db.find("payments", {"paid_on": date_range(month, min(month_end(month), today))})


def _total(payments):
    return from_paise(sum(p["amount"] for p in payments)) if payments else ZERO


def collections(db, params, today):
    month = month_start(params["month"]) if params.get("month") else today.replace(day=1)
    payments = _payments_in_month(db, month, today)

    by_method = defaultdict(list)
    for payment in payments:
        by_method[payment["method"]].append(payment)

    return result(
        {"month": month.strftime("%B %Y"), "total": money(_total(payments)), "payments": len(payments)},
        ["Method", "Payments", "Amount"],
        [[method, len(group), money(_total(group))] for method, group in sorted(by_method.items())],
    )


def revenue_comparison(db, params, today):
    this_month = today.replace(day=1)
    later = month_start(params["compare_month"]) if params.get("compare_month") else this_month
    earlier = month_start(params["month"]) if params.get("month") else previous_month(later)
    earlier, later = sorted([earlier, later])

    first, second = _payments_in_month(db, earlier, today), _payments_in_month(db, later, today)
    total_a, total_b = _total(first), _total(second)
    change = total_b - total_a

    summary = {
        "month_a": earlier.strftime("%B %Y"), "total_a": money(total_a),
        "month_b": later.strftime("%B %Y"), "total_b": money(total_b),
        "change": money(change),
        "change_percent": money(change * 100 / total_a) if total_a else None,
        # The current month is still running, so say so
        "partial_until": today.strftime("%d %b") if later == this_month and today < month_end(later) else None,
    }
    return result(summary, ["Month", "Payments", "Collected"],
                  [[summary["month_a"], len(first), money(total_a)],
                   [summary["month_b"], len(second), money(total_b)]])


def payment_history(db, params, today):
    fees = {f["_id"]: f for f in db.find("fees", {"student_id": params["student_id"]})}
    payments = db.find("payments", {"fee_id": {"$in": list(fees)}, "paid_on": {"$lte": to_mongo_date(today)}})
    payments.sort(key=lambda p: p["paid_on"], reverse=True)

    total_paid = _total(payments)
    billed = from_paise(sum(f["amount"] for f in fees.values() if f["month"].date() <= today))

    rows = [[p["paid_on"].date().isoformat(), fees[p["fee_id"]]["month"].strftime("%b %Y"),
             money(from_paise(p["amount"])), p["method"]] for p in payments]
    return result(
        {"student": params["student_name"], "total_paid": money(total_paid),
         "pending": money(billed - total_paid), "payments": len(rows)},
        ["Paid on", "Fee month", "Amount", "Method"],
        rows, params["limit"],
    )
