from fastapi import APIRouter, Depends

from app.config import settings
from app.db import TenantDB
from app.security import CurrentUser, current_user
from app.tools import attendance, fees, students

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard")
def dashboard(user: CurrentUser = Depends(current_user)):
    """The cards reuse the chat tools, so both always show the same numbers."""
    today = settings.today()
    month = {"month": today.strftime("%Y-%m"), "limit": 5}

    db = TenantDB(user.institute_id)
    counts = students.student_count(db, {}, today)
    pending = fees.pending_fees(db, {"limit": 5}, today)
    overdue = fees.pending_fees(db, {"limit": 1, "overdue_only": True}, today)
    collected = fees.collections(db, month, today)
    present = attendance.attendance_summary(db, month, today)

    return {
        "month": collected["summary"]["month"],
        "students": counts["summary"]["students"],
        "batches": counts["summary"]["batches"],
        "pending": pending["summary"]["total_pending"],
        "overdue": overdue["summary"]["total_pending"],
        "collected": collected["summary"]["total"],
        "attendance": present["summary"]["percent"],
        "top_pending": {"columns": pending["columns"], "rows": pending["rows"]},
        "batch_attendance": {"columns": present["columns"], "rows": present["rows"]},
    }
