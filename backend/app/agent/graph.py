"""The LangGraph workflow.

    understand -> plan -> validate -> execute -> answer

Any step can finish early by setting state["response"].
"""

import logging
import re
from datetime import date
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from app.agent.answer import MESSAGES, write_answer
from app.agent.guard import detect_language, is_unsafe
from app.agent.plan import QueryPlan
from app.config import settings
from app.db import TenantDB
from app.tools.registry import TOOLS

log = logging.getLogger(__name__)


# Which filters each tool really applies. Anything else is rejected, because
# silently ignoring a filter would give a confident but wrong number.
FILTERS = {
    "pending_fees": {"month", "batch", "student", "overdue_only"},
    "unpaid_students": {"month", "batch"},
    "collections": {"month"},
    "revenue_comparison": {"month", "compare_month"},
    "payment_history": {"student"},
    "attendance_summary": {"month", "date", "batch", "student", "below_percent"},
    "absences": {"month", "date", "batch", "student"},
    "student_count": {"batch"},
}


class State(TypedDict, total=False):
    # inputs
    question: str
    institute_id: int  # set by the backend from the login token only
    institute_name: str
    planner: Any
    # filled in by the nodes
    language: str
    plan: QueryPlan
    params: dict
    data: dict
    usage: dict
    response: dict


def reply(status: str, answer: str, **extra) -> dict:
    return {"response": {"status": status, "answer": answer, "columns": [], "rows": [], **extra}}


def understand(state: State):
    language = detect_language(state["question"])
    if is_unsafe(state["question"], state["institute_name"]):
        return {"language": language, **reply("refused", MESSAGES["unsafe"][language])}
    return {"language": language}


def make_plan(state: State):
    batches = _batch_names(TenantDB(state["institute_id"]))
    plan, usage = state["planner"].plan(state["question"], settings.today(), state["institute_name"], batches)
    return {"plan": plan, "usage": usage, "language": plan.language}


def _batch_names(db) -> list[str]:
    return [b["name"] for b in sorted(db.find("batches"), key=lambda b: b["_id"])]


def _find_students(db, wanted: str) -> list[dict]:
    """Match a roll number, a full name, or part of a name, within this institute."""
    # Plain string comparison in Python, so user text is never treated as a Mongo query or regex
    wanted = wanted.strip().lower()
    students = sorted(db.find("students"), key=lambda s: s["roll_no"])
    for field in ("roll_no", "name"):
        matches = [s for s in students if s[field].lower() == wanted]
        if matches:
            return matches
    return [s for s in students if wanted in s["name"].lower()][:10]


def validate(state: State):
    """Check every parameter against real data before running anything."""
    plan, language = state["plan"], state["language"]

    if plan.intent == "unsafe":
        return reply("refused", MESSAGES["unsafe"][language])
    if plan.intent == "unanswerable":
        return reply("unanswerable", MESSAGES["unanswerable"][language])
    if plan.intent == "clarify":
        return reply("clarify", plan.clarification_question or "Could you give a little more detail?")

    asked = {name for name in ("month", "compare_month", "date", "batch", "student", "below_percent", "overdue_only")
             if getattr(plan, name) not in (None, False)}
    extra = asked - FILTERS[plan.intent]
    if extra:
        names = ", ".join(sorted(extra)).replace("_", " ")
        return reply("unanswerable", f"I can't filter that kind of question by {names} yet.")

    params = {
        "month": plan.month, "compare_month": plan.compare_month, "date": None,
        "below_percent": plan.below_percent, "overdue_only": plan.overdue_only,
        "limit": min(plan.limit or settings.max_rows, settings.max_rows),
    }
    today = settings.today()

    db = TenantDB(state["institute_id"])
    # Do not answer "₹0" for periods we simply have no data for
    months = [fee["month"] for fee in db.find("fees")]
    if not months:
        return reply("unanswerable", "There is no fee data yet.")
    first = min(months).date()
    earliest, latest = first.strftime("%Y-%m"), today.strftime("%Y-%m")

    if plan.date:
        try:
            params["date"] = date.fromisoformat(plan.date)
        except ValueError:
            return reply("clarify", "That date does not exist. Which date do you mean?")
    for month in (plan.month, plan.compare_month, plan.date and plan.date[:7]):
        if month and not earliest <= month <= latest:
            return reply("unanswerable", f"I only have data from {first:%B %Y} to {today:%B %Y}.")

    if plan.batch:
        wanted = plan.batch.strip().lower()
        batch = next((b for b in db.find("batches") if b["name"].lower() == wanted), None)
        if batch is None:
            return reply("clarify", f"I could not find that batch. Your batches are: {', '.join(_batch_names(db))}.")
        params["batch_id"], params["batch_name"] = batch["_id"], batch["name"]

    if plan.student:
        matches = _find_students(db, plan.student)
        if not matches:
            return reply("unanswerable", "I could not find that student in your institute.")
        if len(matches) > 1:
            options = ", ".join(f"{m['name']} ({m['roll_no']})" for m in matches)
            return reply("clarify", f"Which student do you mean? {options}")
        params["student_id"], params["student_name"] = matches[0]["_id"], matches[0]["name"]

    if plan.intent == "payment_history" and "student_id" not in params:
        return reply("clarify", "Which student? Give a name or roll number.")
    return {"params": params}


def execute(state: State):
    tool = TOOLS[state["plan"].intent]
    data = tool(TenantDB(state["institute_id"]), state["params"], settings.today())
    data["overdue_only"] = state["params"]["overdue_only"]
    return {"data": data}


def answer(state: State):
    data, intent = state["data"], state["plan"].intent
    return reply("ok", write_answer(intent, data, state["language"]),
                 columns=data["columns"], rows=data["rows"], summary=data["summary"])


def build_graph():
    graph = StateGraph(State)
    steps = [("understand", understand), ("plan", make_plan), ("validate", validate),
             ("execute", execute), ("answer", answer)]
    for name, step in steps:
        graph.add_node(f"{name}_step", step)

    graph.add_edge(START, "understand_step")
    for (name, _), (next_name, _) in zip(steps, steps[1:]):
        graph.add_conditional_edges(
            f"{name}_step",
            lambda state, target=f"{next_name}_step": END if state.get("response") else target,
            [f"{next_name}_step", END],
        )
    graph.add_edge("answer_step", END)
    return graph.compile()


agent = build_graph()


def get_planner(institute_id: int):
    if settings.planner_name() == "gemini":
        from app.agent.gemini_planner import GeminiPlanner
        return GeminiPlanner()

    from app.agent.offline_planner import OfflinePlanner
    return OfflinePlanner([s["name"] for s in TenantDB(institute_id).find("students")])


def ask(question: str, institute_id: int, institute_name: str, planner=None) -> dict:
    state = agent.invoke({
        "question": question, "institute_id": institute_id, "institute_name": institute_name,
        "planner": planner or get_planner(institute_id),
    })
    response = state["response"]
    response["intent"] = state["plan"].intent if state.get("plan") else None
    response["usage"] = state.get("usage", {"input_tokens": 0, "output_tokens": 0})
    return response
