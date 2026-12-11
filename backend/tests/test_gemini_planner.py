"""Tests the Gemini code path with a fake client. No network, no key."""

from datetime import date
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.agent.gemini_planner import GeminiPlanner
from app.agent.graph import ask
from app.agent.plan import QueryPlan


def fake_client(text):
    meta = SimpleNamespace(prompt_token_count=300, candidates_token_count=20, thoughts_token_count=5)
    models = SimpleNamespace(generate_content=lambda **kwargs: SimpleNamespace(text=text, usage_metadata=meta))
    return SimpleNamespace(models=models)


def test_structured_output_and_tokens():
    planner = GeminiPlanner(fake_client('{"intent": "student_count"}'))
    plan, usage = planner.plan("kitne students?", date(2026, 9, 15), "X", ["A"])
    assert plan.intent == "student_count"
    assert usage == {"input_tokens": 300, "output_tokens": 25}


@pytest.mark.parametrize("bad", [
    '{"intent": "run_sql", "sql": "DELETE FROM fees"}',
    '{"intent": "student_count", "institute_id": 2}',
    '{"intent": "pending_fees", "limit": 100000}',
])
def test_bad_model_output_is_rejected(bad):
    with pytest.raises(ValidationError):
        QueryPlan.model_validate_json(bad)


def test_tricked_model_still_cannot_see_other_institute():
    """Even if the model asks for a student of another institute, nothing is found."""
    from evaluation.cases import students
    own = {s["name"] for s in students(1)}
    other = next(s["name"] for s in students(2) if s["name"] not in own)

    planner = GeminiPlanner(fake_client('{"intent": "payment_history", "student": "%s"}' % other))
    response = ask("history please", 1, "Bright Future Academy", planner)
    assert response["status"] == "unanswerable" and response["rows"] == []
