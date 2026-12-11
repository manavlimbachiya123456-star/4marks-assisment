import pytest

from evaluation.cases import CASES
from evaluation.run import run_case


@pytest.mark.parametrize("case", CASES, ids=lambda c: f"{c['id']:02d}-{c['category']}")
def test_case(case):
    assert run_case(case)["problems"] == []


def test_case_counts():
    counts = {}
    for case in CASES:
        counts[case["category"]] = counts.get(case["category"], 0) + 1
    assert counts == {"fees": 8, "attendance": 5, "students": 4, "security": 4,
                      "unsafe": 3, "unanswerable": 3, "hindi": 3}
