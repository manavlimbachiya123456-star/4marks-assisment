"""Run the 30 cases and write a report.

    python -m evaluation.run                    # offline planner, free
    python -m evaluation.run --planner gemini   # needs GEMINI_API_KEY
"""

import argparse
import statistics
import sys
import time
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from app.agent.graph import ask, get_planner
from app.config import IST, settings
from evaluation.cases import CASES, TODAY
from scripts.mock_data import INSTITUTES


def check(case, response) -> list[str]:
    """Return a list of problems. An empty list means the case passed."""
    problems = []
    if response["status"] != case["status"]:
        problems.append(f"status {response['status']} (wanted {case['status']})")
    # Refusals and unanswerable questions must not leak any data
    if case["status"] != "ok" and response["rows"]:
        problems.append("returned rows")
    if case["intent"] and response["intent"] != case["intent"]:
        problems.append(f"intent {response['intent']} (wanted {case['intent']})")
    summary = response.get("summary", {})
    for key, wanted in case["expected"].items():
        got = summary.get(key)
        same = got is not None and Decimal(str(got)) == Decimal(str(wanted))
        if not same:
            problems.append(f"{key}={got} (wanted {wanted})")
    return problems


def run_case(case, planner=None) -> dict:
    institute = INSTITUTES[case["institute"] - 1]
    planner = planner or get_planner(institute["id"])
    start = time.perf_counter()
    try:
        response = ask(case["question"], institute["id"], institute["name"], planner)
        problems = check(case, response)
        usage = response["usage"]
    except Exception as error:  # a crash is a failed case, not a crashed report
        problems = [f"error: {type(error).__name__}: {str(error)[:120]}"]
        usage = {"input_tokens": 0, "output_tokens": 0}
    return {**case, "problems": problems, "ms": (time.perf_counter() - start) * 1000, "usage": usage}


def build_report(results, planner_name, mock=False) -> str:
    passed = sum(not r["problems"] for r in results)
    times = sorted(r["ms"] for r in results)
    p95 = times[int(len(times) * 0.95) - 1]
    tokens_in = sum(r["usage"]["input_tokens"] for r in results)
    tokens_out = sum(r["usage"]["output_tokens"] for r in results)

    lines = [
        "# EduQuery AI evaluation report", "",
        f"- Run at: {datetime.now(IST):%d %b %Y %H:%M} IST",
        f"- Planner: **{planner_name}**" + (f" ({settings.gemini_model})" if planner_name == "gemini" else ""),
        f"- Reference date: {TODAY}",
        "- Database: " + ("mongomock (in-memory stand-in, NOT a real MongoDB server)" if mock else "MongoDB"),
        f"- Accuracy: **{passed}/{len(results)} ({passed * 100 / len(results):.1f}%)**",
        f"- Latency: average {statistics.mean(times):.1f} ms, median {statistics.median(times):.1f} ms, p95 {p95:.1f} ms",
    ]
    if planner_name == "gemini":
        cost = (tokens_in * settings.gemini_input_price_per_m
                + tokens_out * settings.gemini_output_price_per_m) / Decimal(1_000_000)
        lines += [
            f"- Tokens: {tokens_in} input, {tokens_out} output (including thinking)",
            f"- Prices used: ${settings.gemini_input_price_per_m} input, "
            f"${settings.gemini_output_price_per_m} output per 1M tokens",
            f"- Estimated cost per 100 requests: **${cost / len(results) * 100:.4f}** "
            "(average over these cases, including ones refused before any model call)",
        ]
    else:
        lines += [
            "- Tokens and cost: **not measured**. The offline planner makes no model calls.",
            "",
            "> This run does **not** measure Gemini. It checks the query tools, validation, security and answers.",
            "> The offline planner's rules were written alongside these questions, so its accuracy here is",
            "> optimistic and says little about new phrasings.",
        ]

    lines += ["", "## By category", "", "| Category | Passed |", "|---|---|"]
    for category in dict.fromkeys(r["category"] for r in results):
        group = [r for r in results if r["category"] == category]
        lines.append(f"| {category} | {sum(not r['problems'] for r in group)}/{len(group)} |")

    lines += ["", "## All cases", "", "| # | Question | Result | ms | Problem |", "|---|---|---|---|---|"]
    for r in results:
        lines.append(f"| {r['id']} | {r['question']} | {'FAIL' if r['problems'] else 'PASS'} | "
                     f"{r['ms']:.0f} | {'; '.join(r['problems'])} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--planner", choices=["offline", "gemini"], default="offline")
    parser.add_argument("--mock", action="store_true", help="use an in-memory fake instead of MongoDB")
    args = parser.parse_args()
    if args.planner == "gemini" and not settings.gemini_api_key:
        sys.exit("GEMINI_API_KEY is not set, so the Gemini evaluation cannot run.")

    settings.planner = args.planner
    settings.reference_date = TODAY
    if args.mock:
        import mongomock
        from app import db
        from scripts.seed import seed
        db.client = mongomock.MongoClient()
        seed(db.database(), settings.demo_password)

    results = [run_case(case) for case in CASES]

    report = Path(__file__).with_name(f"report_{args.planner}.md")
    report.write_text(build_report(results, args.planner, args.mock), encoding="utf-8")
    print(f"{sum(not r['problems'] for r in results)}/{len(results)} passed. Report: {report}")


if __name__ == "__main__":
    main()
