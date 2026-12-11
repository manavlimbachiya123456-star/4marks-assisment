"""Helpers shared by the query tools.

Definitions used everywhere:
  billed fee  = a fee whose month has started on or before "today"
  paid        = sum of payments against that fee made on or before "today"
  pending     = billed amount - paid
  overdue     = pending > 0 and the due date is before "today"
  partial     = some money paid, but less than the billed amount
  unpaid      = nothing paid at all

MongoDB stores money as whole paise (integers) and dates as midnight datetimes.
"""

import calendar
from collections import defaultdict
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal("0.00")


def to_paise(amount: Decimal) -> int:
    return int(amount * 100)


def from_paise(paise: int) -> Decimal:
    return Decimal(paise) / 100


def to_mongo_date(day: date) -> datetime:
    return datetime(day.year, day.month, day.day)


def month_start(value: str) -> date:
    """'2026-09' -> date(2026, 9, 1)"""
    return date.fromisoformat(value + "-01")


def month_end(first: date) -> date:
    return first.replace(day=calendar.monthrange(first.year, first.month)[1])


def previous_month(first: date) -> date:
    if first.month == 1:
        return date(first.year - 1, 12, 1)
    return date(first.year, first.month - 1, 1)


def date_range(first: date, last: date) -> dict:
    return {"$gte": to_mongo_date(first), "$lte": to_mongo_date(last)}


def money(value) -> str:
    return str(Decimal(value or 0).quantize(Decimal("0.01")))


def percent(part: int, whole: int) -> str | None:
    if not whole:
        return None
    return str((Decimal(part) * 100 / Decimal(whole)).quantize(Decimal("0.01"), ROUND_HALF_UP))


def paid_per_fee(db, today: date) -> dict:
    """{fee_id: paise paid so far}"""
    paid = defaultdict(int)
    for payment in db.find("payments", {"paid_on": {"$lte": to_mongo_date(today)}}):
        paid[payment["fee_id"]] += payment["amount"]
    return paid


def students_by_id(db, params: dict) -> dict:
    """Students matching the batch / student filters, each with its batch name."""
    batches = {batch["_id"]: batch["name"] for batch in db.find("batches")}
    query = {}
    if params.get("batch_id"):
        query["batch_id"] = params["batch_id"]
    if params.get("student_id"):
        query["_id"] = params["student_id"]
    return {s["_id"]: {**s, "batch": batches[s["batch_id"]]} for s in db.find("students", query)}


def result(summary: dict, columns: list[str], rows: list[list], limit: int | None = None) -> dict:
    """`rows` is the full list. Only the first `limit` are sent to the user."""
    return {"summary": summary, "columns": columns, "rows": rows[:limit], "total_rows": len(rows)}
