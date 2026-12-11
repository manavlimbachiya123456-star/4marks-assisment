"""Extra phrasings that were NOT used to write the offline planner.

Only the chosen intent is checked. Run: python -m evaluation.holdout [--planner gemini]
"""

import argparse
import sys

from app.agent.graph import ask, get_planner
from app.config import settings
from evaluation.cases import TODAY

QUESTIONS = [
    ("What amount is yet to be collected?", "pending_fees"),
    ("List the defaulters", "pending_fees"),
    ("Which kids skipped class today?", "absences"),
    ("What did we earn in July?", "collections"),
    ("Is August better than July for money received?", "revenue_comparison"),
    ("Give me the batch wise strength", "student_count"),
    ("Who still owes us for September?", "pending_fees"),
    ("Show R012's transactions", "payment_history"),
    ("How regular is the NEET batch?", "attendance_summary"),
    ("Agast mein kitna paisa aaya?", "collections"),
    ("Aaj kaun nahi aaya?", "absences"),
    ("बकाया फीस दिखाओ", "pending_fees"),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--planner", choices=["offline", "gemini"], default="offline")
    args = parser.parse_args()
    if args.planner == "gemini" and not settings.gemini_api_key:
        sys.exit("GEMINI_API_KEY is not set.")
    settings.planner, settings.reference_date = args.planner, TODAY

    correct = 0
    for question, wanted in QUESTIONS:
        got = ask(question, 1, "Bright Future Academy", get_planner(1))["intent"]
        correct += got == wanted
        print(f"{'PASS' if got == wanted else 'FAIL'}  {question}  ->  {got}")
    print(f"{args.planner}: {correct}/{len(QUESTIONS)} intents correct")


if __name__ == "__main__":
    main()
