"""The structured query plan. This is all the language model is able to produce."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MONTH = r"^20\d{2}-(0[1-9]|1[0-2])$"
DAY = r"^20\d{2}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$"

Intent = Literal[
    "pending_fees", "unpaid_students", "collections", "revenue_comparison", "payment_history",
    "attendance_summary", "absences", "student_count",
    "clarify", "unanswerable", "unsafe",
]


class QueryPlan(BaseModel):
    # extra="forbid": there is no field for institute_id or SQL, and none can be added
    model_config = ConfigDict(extra="forbid")

    intent: Intent
    language: Literal["en", "hi", "hinglish"] = "en"
    month: str | None = Field(None, pattern=MONTH, description="YYYY-MM")
    compare_month: str | None = Field(None, pattern=MONTH, description="Second month for comparison")
    date: str | None = Field(None, pattern=DAY, description="YYYY-MM-DD")
    batch: str | None = Field(None, max_length=60)
    student: str | None = Field(None, max_length=80, description="Student name or roll number")
    below_percent: float | None = Field(None, ge=0, le=100)
    overdue_only: bool = False
    limit: int | None = Field(None, ge=1, le=50)
    clarification_question: str | None = Field(None, max_length=200)
