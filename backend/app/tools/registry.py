"""The only queries the AI is allowed to run."""

from app.tools import attendance, fees, students

TOOLS = {
    "pending_fees": fees.pending_fees,
    "unpaid_students": fees.unpaid_students,
    "collections": fees.collections,
    "revenue_comparison": fees.revenue_comparison,
    "payment_history": fees.payment_history,
    "attendance_summary": attendance.attendance_summary,
    "absences": attendance.absences,
    "student_count": students.student_count,
}
