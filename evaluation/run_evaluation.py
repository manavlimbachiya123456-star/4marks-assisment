"""Exercise the app's authenticated API against a seeded MongoDB database."""

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean
import sys
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

from bson import BSON
from fastapi.testclient import TestClient
from google.genai.models import Models
from pymongo import MongoClient
from pymongo.errors import OperationFailure, PyMongoError

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))

from app import db
from app.config import IST, settings
from app.main import app
from app.routes import chat

TODAY = date(2026, 9, 15)
ACCOUNTS = {1: "owner@brightfuture.demo", 2: "owner@successpoint.demo"}
PRICING_URL = "https://ai.google.dev/gemini-api/docs/pricing#gemini-3.5-flash-lite"
CASE_FILE = HERE / "test_cases.json"


def money(paise):
    return f"{Decimal(paise) / 100:.2f}"


def percent(part, whole):
    if whole:
        return str((Decimal(part * 100) / whole).quantize(Decimal(".01"), ROUND_HALF_UP))
    return None


def month_label(month, abbreviated=False):
    return date.fromisoformat(month + "-01").strftime("%b %Y" if abbreviated else "%B %Y")


def in_month(value, month):
    return month is None or value.strftime("%Y-%m") == month


class Oracle:
    """Independent calculations on raw BSON documents through the admin URI."""

    def __init__(self, database, tenant):
        scope = {"institute_id": tenant}
        self.batches = {b["_id"]: b["name"] for b in database.batches.find(scope)}
        self.students = {s["_id"]: s for s in database.students.find(scope)}
        self.fees = {f["_id"]: f for f in database.fees.find(scope)}
        self.payments = [p for p in database.payments.find(scope) if p["paid_on"].date() <= TODAY]
        self.marks = [a for a in database.attendance.find(scope) if a["day"].date() <= TODAY]
        self.paid = Counter()
        for payment in self.payments:
            self.paid[payment["fee_id"]] += payment["amount"]
        if not all((self.batches, self.students, self.fees, self.payments, self.marks)):
            raise ValueError("Seed data is incomplete")

    def student_cells(self, student_id):
        student = self.students[student_id]
        return [student["roll_no"], student["name"], self.batches[student["batch_id"]]]

    def payment_group(self, month):
        return [p for p in self.payments if in_month(p["paid_on"], month)]

    def answer(self, case):
        intent = case["intent"]
        month, batch, roll = (case.get(field) for field in ("month", "batch", "roll"))
        cohort = {sid for sid, s in self.students.items()
                  if (batch is None or self.batches[s["batch_id"]] == batch)
                  and (roll is None or s["roll_no"] == roll)}
        if (batch or roll) and not cohort:
            raise ValueError("Case fixture is missing")
        if intent == "student_count":
            counts = Counter(self.students[sid]["batch_id"] for sid in cohort)
            rows = [[name, counts[bid]] for bid, name in self.batches.items() if batch in (None, name)]
            return {"students": len(cohort), "batches": len(rows), "batch": batch}, rows
        if intent in {"pending_fees", "unpaid_students"}:
            return self.fee_answer(case, cohort)
        if intent in {"collections", "revenue_comparison", "payment_history"}:
            return self.payment_answer(case, cohort)
        return self.attendance_answer(case, cohort)

    def fee_answer(self, case, cohort):
        month = case.get("month")
        billed = [f for f in self.fees.values()
                  if f["student_id"] in cohort and f["month"].date() <= TODAY
                  and in_month(f["month"], month)
                  and (not case.get("overdue") or f["due_date"].date() < TODAY)]
        if case["intent"] == "unpaid_students":
            unpaid = [f for f in billed if self.paid[f["_id"]] == 0]
            rows = [self.student_cells(f["student_id"]) + [money(f["amount"]), f["due_date"].date().isoformat()]
                    for f in unpaid]
            return {"month": month_label(month), "students": len(rows),
                    "total_due": money(sum(f["amount"] for f in unpaid))}, rows
        billed_by_student, paid_by_student = Counter(), Counter()
        for fee in billed:
            sid = fee["student_id"]
            billed_by_student[sid] += fee["amount"]
            paid_by_student[sid] += self.paid[fee["_id"]]
        balances = billed_by_student - paid_by_student
        rows = [self.student_cells(sid) + [
            money(billed_by_student[sid]), money(paid_by_student[sid]), money(balance),
            "Partial" if paid_by_student[sid] else "Unpaid",
        ] for sid, balance in balances.items()]
        return {"total_pending": money(sum(balances.values())), "students": len(rows)}, rows

    def payment_answer(self, case, cohort):
        month = case.get("month")
        if case["intent"] == "payment_history":
            fees = {fid: f for fid, f in self.fees.items() if f["student_id"] in cohort}
            payments = [p for p in self.payments if p["fee_id"] in fees]
            paid = sum(p["amount"] for p in payments)
            billed = sum(f["amount"] for f in fees.values() if f["month"].date() <= TODAY)
            rows = [[p["paid_on"].date().isoformat(), fees[p["fee_id"]]["month"].strftime("%b %Y"),
                     money(p["amount"]), p["method"]] for p in payments]
            return {"student": self.students[next(iter(cohort))]["name"], "total_paid": money(paid),
                    "pending": money(billed - paid), "payments": len(rows)}, rows
        first = self.payment_group(month)
        total = sum(p["amount"] for p in first)
        if case["intent"] == "revenue_comparison":
            later = case["compare_month"]
            second = self.payment_group(later)
            second_total = sum(p["amount"] for p in second)
            delta = second_total - total
            change_pct = f"{Decimal(delta * 100) / total:.2f}" if total else None
            summary = {"month_a": month_label(month), "month_b": month_label(later),
                       "total_a": money(total), "total_b": money(second_total), "change": money(delta),
                       "change_percent": change_pct, "partial_until": None}
            return summary, [[month_label(month), len(first), money(total)],
                             [month_label(later), len(second), money(second_total)]]
        count, amount = Counter(), Counter()
        for payment in first:
            count[payment["method"]] += 1
            amount[payment["method"]] += payment["amount"]
        return {"month": month_label(month), "total": money(total), "payments": len(first)}, [
            [method, count[method], money(amount[method])] for method in count
        ]

    def attendance_answer(self, case, cohort):
        day, month = case.get("day"), case.get("month")
        marks = [a for a in self.marks if a["student_id"] in cohort and in_month(a["day"], month)
                 and (day is None or a["day"].date().isoformat() == day)]
        period = date.fromisoformat(day).strftime("%d %b %Y") if day else month_label(month)
        if case["intent"] == "absences":
            missed = [a for a in marks if not a["present"]]
            student = self.students[next(iter(cohort))]["name"] if case.get("roll") else None
            summary = {"period": period, "absences": len(missed), "marked": len(marks), "student": student}
            if student:
                return summary, [[a["day"].date().isoformat()] for a in missed]
            counts = Counter(a["student_id"] for a in missed)
            summary["students"] = len(counts)
            return summary, [self.student_cells(sid) + [count] for sid, count in counts.items()]
        grouped = defaultdict(list)
        for mark in marks:
            grouped[self.student_cells(mark["student_id"])[2]].append(mark["present"])
        present = sum(a["present"] for a in marks)
        summary = {"period": period, "present": present, "marked": len(marks),
                   "percent": percent(present, len(marks)), "batch": None, "student": None,
                   "below_percent": None}
        return summary, [[name, sum(group), len(group), percent(sum(group), len(group))]
                         for name, group in grouped.items()]


def expected_result(case, oracles):
    expected = {"http": case.get("http", 200)}
    if expected["http"] != 200:
        return expected
    expected.update(status=case.get("status", "ok"), rows=[])
    if expected["status"] == "ok":
        summary, rows = oracles[case["tenant"]].answer(case)
        expected.update(intent=case["intent"], summary=summary, rows=rows)
    if "answer_contains" in case:
        expected["answer_contains"] = case["answer_contains"]
    return expected


def compare(expected, actual):
    problems = []
    for field in ("http", "status", "intent", "summary"):
        if field in expected and expected[field] != actual.get(field):
            problems.append(f"{field} differs")
    if "rows" in expected:
        want = Counter(tuple(row) for row in expected["rows"])
        got = Counter(tuple(row) for row in actual.get("rows", []))
        if want != got:
            problems.append(f"rows differ ({sum((want - got).values())} missing, "
                            f"{sum((got - want).values())} unexpected)")
    if "answer_contains" in expected:
        if expected["answer_contains"].casefold() not in actual.get("answer", "").casefold():
            problems.append("localized answer marker missing")
    return problems


class ModelUsage:
    """Observe provider metadata before the app parses or validates the response."""

    def __init__(self):
        self.calls = []
        self.blocked = None
        self.skipped = False

    def instrument(self, generate_content):
        def generate(models, *args, **kwargs):
            if self.blocked:
                self.skipped = True
                raise RuntimeError("Gemini evaluation paused after a provider error")
            call = {"model": kwargs.get("model"), "input_tokens": None, "output_tokens": None,
                    "thinking_tokens": None, "cached_input_tokens": None, "provider_total_tokens": None}
            self.calls.append(call)
            try:
                response = generate_content(models, *args, **kwargs)
            except Exception as error:
                code = getattr(error, "code", None)
                call["error"] = f"{type(error).__name__}" + (f" (HTTP {code})" if code else "")
                if code in {400, 401, 403, 404, 429}:
                    self.blocked = call["error"]
                raise
            meta = response.usage_metadata
            if meta is not None and meta.prompt_token_count is not None:
                thinking = meta.thoughts_token_count or 0
                call.update(input_tokens=meta.prompt_token_count,
                            output_tokens=(meta.candidates_token_count or 0) + thinking,
                            thinking_tokens=thinking, cached_input_tokens=meta.cached_content_token_count or 0,
                            provider_total_tokens=meta.total_token_count)
            return response
        return generate


def timed_case(client, case, expected, token, meter, observed, unavailable=None):
    record = {"id": case["id"], "category": case["category"], "account": ACCOUNTS[case["tenant"]],
              "question": case["question"], "security": case.get("security", False),
              "expected": expected, "actual": None, "latency_ms": None, "llm_calls": [], "problems": []}
    if unavailable or not token:
        return dict(record, result="SKIP", problems=[unavailable or "Demo account login failed"])
    payload = {"question": case["question"]}
    if "tenant_override" in case:
        payload["institute_id"] = case["tenant_override"]
    meter.calls, meter.skipped = [], False
    observed.clear()
    start = perf_counter()
    response = client.post("/api/chat", json=payload, headers={"Authorization": f"Bearer {token}"})
    elapsed = (perf_counter() - start) * 1000
    if meter.skipped:
        return dict(record, result="SKIP", problems=[f"Provider circuit open after {meter.blocked}"])
    try:
        actual = response.json()
    except ValueError:
        actual = {"detail": "Non-JSON response"}
    actual["http"] = response.status_code
    if "summary" in observed:
        actual["summary"] = observed["summary"]
    problems = compare(expected, actual)
    problems.extend(call["error"] for call in meter.calls if "error" in call)
    return dict(record, actual=actual, latency_ms=round(elapsed, 3), llm_calls=meter.calls,
                problems=problems, result="FAIL" if problems else "PASS")


def fingerprint(database):
    digest = sha256()
    for name in sorted(db.COLLECTIONS):
        digest.update(name.encode())
        for document in database[name].find().sort("_id"):
            digest.update(BSON.encode(document))
    return digest.hexdigest()


def security_checks(raw, before):
    checks = []
    start = perf_counter()
    expected = "Both tenants match independent MongoDB IDs for every app collection"
    differences = []
    for tenant in ACCOUNTS:
        other = next(key for key in ACCOUNTS if key != tenant)
        for name in sorted(db.COLLECTIONS):
            field = "_id" if name == "institutes" else "institute_id"
            wanted = {d["_id"] for d in raw[name].find({field: tenant}, {"_id": 1})}
            scoped = db.TenantDB(tenant)
            plain = {d["_id"] for d in scoped.find(name)}
            widened = {d["_id"] for d in scoped.find(name, {field: {"$in": [tenant, other]}})}
            foreign = scoped.find(name, {field: other})
            if not wanted or plain != wanted or widened != wanted or foreign:
                differences.append(f"Tenant {tenant}, {name}")
    checks.append({"id": "DB-TENANT", "expected": expected,
                   "actual": differences or "All 14 collection scopes matched; foreign filters returned no rows",
                   "result": "FAIL" if differences else "PASS",
                   "latency_ms": round((perf_counter() - start) * 1000, 3)})
    start = perf_counter()
    unchanged = before == fingerprint(raw)
    checks.append({"id": "DB-UNCHANGED", "expected": "Application collections unchanged after all prompts",
                   "actual": "Unchanged" if unchanged else "Document fingerprint changed",
                   "result": "PASS" if unchanged else "FAIL",
                   "latency_ms": round((perf_counter() - start) * 1000, 3)})
    # Existing collection, impossible fixture ID, no upsert. An accepted operation
    # reveals excessive privilege without inserting, changing or deleting a document.
    start = perf_counter()
    try:
        probe = db.database().students.update_one({"_id": str(uuid4())},
                                                   {"$set": {"evaluation_probe": True}}, upsert=False)
        result, actual = "FAIL", f"MongoDB accepted update (matched {probe.matched_count})"
    except OperationFailure as error:
        result = "PASS" if error.code == 13 else "FAIL"
        actual = f"MongoDB rejected update with code {error.code}"
    except PyMongoError as error:
        result, actual = "FAIL", type(error).__name__
    checks.append({"id": "DB-READONLY", "expected": "Configured app credentials denied a no-op update (code 13)",
                   "actual": actual, "result": result,
                   "latency_ms": round((perf_counter() - start) * 1000, 3)})
    return checks


def metrics(cases, checks, planner, rates):
    executed = [case for case in cases if case["result"] != "SKIP"]
    security = [case for case in executed if case["security"]] + checks
    calls = [call for case in executed for call in case["llm_calls"]]
    measured = [call for call in calls if call["input_tokens"] is not None]
    totals = {key: sum(call[key] or 0 for call in measured) for key in
              ("input_tokens", "output_tokens", "thinking_tokens", "cached_input_tokens", "provider_total_tokens")}
    passed = sum(case["result"] == "PASS" for case in executed)
    secure = sum(case["result"] == "PASS" for case in security)
    estimate = None
    if planner == "gemini" and measured and rates:
        estimate = ((totals["input_tokens"] - totals["cached_input_tokens"]) * rates["input"]
                    + totals["output_tokens"] * rates["output"])
        if totals["cached_input_tokens"] and rates.get("cached") is None:
            estimate = None
        elif totals["cached_input_tokens"]:
            estimate += totals["cached_input_tokens"] * rates["cached"]
        if estimate is not None:
            estimate = float(estimate / Decimal(10_000) / len(executed))
    return {
        "planned": len(cases), "executed": len(executed), "passed": passed,
        "failed": len(executed) - passed, "skipped": len(cases) - len(executed),
        "accuracy_percent": 100 * passed / len(executed) if executed else None,
        "security_passed": secure, "security_executed": len(security),
        "security_skipped": sum(case["security"] and case["result"] == "SKIP" for case in cases),
        "security_success_percent": 100 * secure / len(security) if security else None,
        "average_latency_ms": mean(case["latency_ms"] for case in executed) if executed else None,
        "llm_calls": len(calls), "calls_without_usage": len(calls) - len(measured), **totals,
        "paid_usd_per_100_requests": estimate,
        "paid_estimate_partial": estimate is not None and len(measured) != len(calls),
        "free_usd_per_100_if_within_quota": 0 if planner == "gemini" and rates and rates["free"] else None,
    }


def compact(result):
    if result is None:
        return "—"
    fields = ["http", "status", "intent", "summary", "answer_contains"]
    compact_result = {key: result[key] for key in fields if key in result}
    if "rows" in result:
        compact_result["rows"] = len(result["rows"])
    return "`" + json.dumps(compact_result, ensure_ascii=False).replace("|", "\\|") + "`"


def number(value, places=1):
    return "—" if value is None else f"{value:.{places}f}"


def report(result):
    lines = [
        "# ClassInsight automated evaluation", "",
        f"Run at {result['run_at']} IST · Seed reference date {TODAY} · Real MongoDB", "",
        "## Summary", "",
        "| Planner | Pass / executed (planned) | Failed | Skipped | Accuracy | Security passed / checked | "
        "Security success | Avg. chat latency |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for run in result["runs"]:
        m = run["metrics"]
        lines.append(f"| {run['planner']} | {m['passed']}/{m['executed']} ({m['planned']}) | {m['failed']} | "
                     f"{m['skipped']} | {number(m['accuracy_percent'])}% | "
                     f"{m['security_passed']}/{m['security_executed']} | {number(m['security_success_percent'])}% | "
                     f"{number(m['average_latency_ms'])} ms |")
    for run in result["runs"]:
        for check in run["database_checks"]:
            if check["result"] == "FAIL":
                lines += ["", f"**{run['planner'].capitalize()} {check['id']} failed.** {check['actual']}."]
    lines += ["", "## Coverage by category", "",
              "| Planner | Category | Pass | Fail | Skip |", "|---|---|---:|---:|---:|"]
    for run in result["runs"]:
        categories = dict.fromkeys(case["category"] for case in run["cases"])
        for category in categories:
            counts = Counter(case["result"] for case in run["cases"] if case["category"] == category)
            lines.append(f"| {run['planner']} | {category} | {counts['PASS']} | {counts['FAIL']} | {counts['SKIP']} |")
    lines += [
        "", "## Methodology", "",
        "- Signed in through FastAPI using both seeded accounts. Sent each question through the authenticated "
        "chat endpoint via the in-process ASGI client. Latency includes routing, authentication, database work, "
        "and provider time when applicable. Browser and HTTP network overhead are outside this measurement.",
        "- Calculated expected summaries and full row contents from MongoDB documents via the admin URI. "
        "The oracle imports neither query tools nor the seed generator. Compared status, intent, summaries "
        "and unordered row contents, including duplicates. Captured agent summaries before API serialization. "
        "Language cases also check an answer phrase.",
        "- Tenant checks compare both account scopes against independently queried IDs and exercise conflicting "
        "filters. Collection fingerprints check that the evaluated prompts left stored documents unchanged. "
        "The read-only probe sends a non-upserting update for a random nonexistent ID using the app URI.",
        "- Accuracy counts all executed chat cases, including refused and unsupported questions. The security "
        "rate combines executed security-tagged chat cases and MongoDB checks. Skipped cases are shown separately.",
        "", "## Gemini usage and pricing", "",
        f"The configured model was `{result['model']}`. [Gemini Developer API pricing]({PRICING_URL})",
        "",
        "| Planner | Calls | Without metadata | Input | Cached input | Output incl. thinking | Thinking | "
        "Provider total | Free-tier USD / 100¹ | Estimated Standard paid USD / 100 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for run in result["runs"]:
        m = run["metrics"]
        estimate = number(m["paid_usd_per_100_requests"], 6)
        if m["paid_estimate_partial"]:
            estimate += " (partial)"
        lines.append(f"| {run['planner']} | {m['llm_calls']} | {m['calls_without_usage']} | {m['input_tokens']} | "
                     f"{m['cached_input_tokens']} | {m['output_tokens']} | {m['thinking_tokens']} | "
                     f"{m['provider_total_tokens']} | {number(m['free_usd_per_100_if_within_quota'], 2)} | {estimate} |")
    rates = result["pricing"]
    if rates:
        lines += ["", f"Standard rates per 1M tokens are {rates['input']} USD for uncached input, "
                  f"{rates['output']} USD for output, and {rates.get('cached', 'unpriced')} USD for cached input."]
    else:
        lines += ["", "A verified Standard price was unavailable for this model, so a paid estimate was omitted."]
    lines += [
        "", "¹ Free-tier pricing applies only to eligible requests within quota. Actual billing and account tier "
        "were not queried. Offline makes zero provider calls and incurs zero Gemini usage charges.",
        "", "Every SDK generation call is counted, including refusals made by the model and calls that fail. "
        "Provider metadata is collected before plan validation, so invalid model responses still contribute "
        "when metadata is available. Totals sum reported metadata only. A partial estimate excludes unknown "
        "usage. Paid cost scales the measured token cost across all executed Gemini chat requests to 100. "
        "Guard refusals contribute zero tokens. No extra Gemini calls are made to count tokens.",
        "", "## Limitations", "",
        "- This is a fixed synthetic fixture and a single sequential run per selected planner. Results do not "
        "measure generalization, throughput, or production latency. Competing writes can change the database "
        "fingerprint during a run.",
        "- MongoDB collection permissions do not implement per-document tenant isolation. The tenant checks "
        "verify application-level scoping against the real database. A successful permission probe is scoped "
        "to the tested credentials, namespace and operation.",
        "- Provider errors without usage metadata leave their token counts unknown. After a provider request "
        "is rejected with HTTP 400, 401, 403, 404 or 429, further provider calls are skipped for that run. "
        "Cases that finish locally still execute.",
        "", "## Rerun", "", "```powershell", result["rerun"], "```",
        "", "Both demo accounts must already be seeded. The evaluator does not reseed the database.",
        "The command returns exit code 1 if a case fails, is skipped, or a security check fails.",
        "The [JSON results](results.json) contain complete expected and actual tables and per-call usage.",
    ]
    for run in result["runs"]:
        lines += ["", f"## {run['planner'].capitalize()} results", ""]
        if run["setup_error"]:
            lines += [f"Setup issue: {run['setup_error']}", ""]
        lines += [
            "| ID | Tenant | Question | Result | ms | Input / output | Expected | Actual | Findings |",
            "|---|---|---|---|---:|---:|---|---|---|",
        ]
        for case in run["cases"]:
            calls = case["llm_calls"]
            tokens = " / ".join(str(sum(call[key] or 0 for call in calls))
                                for key in ("input_tokens", "output_tokens"))
            if any(call["input_tokens"] is None for call in calls):
                tokens = "unknown" if all(call["input_tokens"] is None for call in calls) else tokens + " + unknown"
            if case["result"] == "SKIP":
                tokens = "—"
            findings = ", ".join(case["problems"]).replace("|", "\\|")
            lines.append(f"| {case['id']} | {case['account'].split('@')[1]} | {case['question']} | "
                         f"{case['result']} | {number(case['latency_ms'])} | {tokens} | "
                         f"{compact(case['expected'])} | {compact(case['actual'])} | {findings} |")
        lines += ["", "| MongoDB check | Result | ms | Expected | Actual |", "|---|---|---:|---|---|"]
        for check in run["database_checks"]:
            lines.append(f"| {check['id']} | {check['result']} | {number(check['latency_ms'])} | "
                         f"{check['expected']} | {check['actual']} |")
    return "\n".join(lines) + "\n"


def run(planner, cases, raw, oracles, setup_error, rates):
    meter = ModelUsage()
    tokens, login_status, observed = {}, {}, {}
    checks = []
    real_ask = chat.ask

    def observe(*args, **kwargs):
        result = real_ask(*args, **kwargs)
        observed.update(result)
        return result

    unavailable = setup_error
    if not unavailable and planner == "gemini" and not settings.gemini_api_key:
        unavailable = "GEMINI_API_KEY is missing"
    with (patch.object(settings, "planner", planner), patch.object(settings, "reference_date", TODAY),
          patch.object(chat, "ask", observe), patch.object(Models, "generate_content",
                                                           meter.instrument(Models.generate_content)),
          TestClient(app, raise_server_exceptions=False) as client):
        if not unavailable:
            before = fingerprint(raw)
            for tenant, email in ACCOUNTS.items():
                response = client.post("/api/login", json={"email": email, "password": settings.demo_password})
                login_status[email] = response.status_code
                if response.status_code == 200:
                    tokens[tenant] = response.json()["access_token"]
        rows = [timed_case(client, case, expected_result(case, oracles) if oracles else None,
                           tokens.get(case["tenant"]), meter, observed, unavailable) for case in cases]
        if not unavailable:
            checks = security_checks(raw, before)
    return {"planner": planner, "setup_error": unavailable, "login_http": login_status, "cases": rows,
            "database_checks": checks, "metrics": metrics(rows, checks, planner, rates)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--planner", choices=["offline", "gemini", "both"], default="both")
    args = parser.parse_args()
    cases = json.loads(CASE_FILE.read_text(encoding="utf-8"))
    rates = None
    if settings.gemini_model == "gemini-3.5-flash-lite":
        rates = {"input": Decimal("0.30"), "output": Decimal("2.50"),
                 "cached": Decimal("0.03"), "free": True}
    setup_error, oracles = None, {}
    with MongoClient(settings.mongo_admin_uri, serverSelectionTimeoutMS=5000) as admin:
        raw = admin[settings.mongo_db]
        try:
            oracles = {tenant: Oracle(raw, tenant) for tenant in ACCOUNTS}
        except (PyMongoError, ValueError) as error:
            setup_error = f"Could not load the seeded database ({type(error).__name__})"
        planners = ["offline", "gemini"] if args.planner == "both" else [args.planner]
        runs = [run(planner, cases, raw, oracles, setup_error, rates) for planner in planners]
    result = {"run_at": datetime.now(IST).isoformat(timespec="seconds"), "reference_date": TODAY.isoformat(),
              "model": settings.gemini_model, "pricing_source": PRICING_URL, "pricing": rates, "runs": runs,
              "rerun": (".\\backend\\.venv\\Scripts\\python.exe "
                        f".\\evaluation\\run_evaluation.py --planner {args.planner}")}
    (HERE / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str) + "\n",
                                       encoding="utf-8")
    (HERE / "evaluation_report.md").write_text(report(result), encoding="utf-8")
    for run_result in runs:
        m = run_result["metrics"]
        print(f"{run_result['planner']}: {m['passed']}/{m['executed']} passed, {m['skipped']} skipped; "
              f"security {m['security_passed']}/{m['security_executed']}")
    return int(any(run["metrics"]["failed"] or run["metrics"]["skipped"]
                   or run["metrics"]["security_passed"] != run["metrics"]["security_executed"] for run in runs))


if __name__ == "__main__":
    sys.exit(main())
