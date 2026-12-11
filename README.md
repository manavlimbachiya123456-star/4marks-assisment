# EduQuery AI - Ask Your CRM

Coaching institute owners ask questions about fees, payments, attendance and students in
English, Hindi or Hinglish, and get an answer with a small table.

**Stack:** React, Vite, Tailwind, FastAPI, LangGraph, Gemini, MongoDB (PyMongo), JWT, Pydantic

## Setup

You need Python 3.11+, Node 20.19+ and MongoDB: either a free [Atlas](https://www.mongodb.com/atlas) cluster
or [MongoDB Community Server](https://www.mongodb.com/try/download/community) on your computer.

```bash
# 1. Settings
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"   # paste into JWT_SECRET
# set MONGO_ADMIN_URI and MONGO_APP_URI (the defaults suit a local server)

# 2. Backend
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m scripts.seed             # creates the data and indexes
uvicorn app.main:app --reload      # http://localhost:8000/docs

# 3. Frontend (second terminal)
cd frontend
npm install
npm run dev                        # http://localhost:5173
```

**Atlas:** add your IP under *Network Access*, then create two database users: one with *read and write*
access for `MONGO_ADMIN_URI`, and one with *only read* access for `MONGO_APP_URI`.

Demo accounts (password `Demo@123`):

| Institute | Email |
|---|---|
| Bright Future Academy | owner@brightfuture.demo |
| Success Point Classes | owner@successpoint.demo |

### Planner modes
- `gemini`: used automatically when `GEMINI_API_KEY` is set.
- `offline`: a keyword-based fallback so the project runs without a key. It only understands direct phrasings.

> **About the model.** The project was designed for Gemini 2.5 Flash. Google's deprecation page says that from
> 1 December 2026 requests to `gemini-2.5-flash` are routed to `gemini-3.5-flash-lite`, so that is the default.
> Change `GEMINI_MODEL` to use another one.

## Architecture

```
React  ->  FastAPI  ->  LangGraph  ->  query tools  ->  TenantDB  ->  MongoDB (read-only user)
                           |
                        Gemini (only turns the question into a QueryPlan)
```

| Step | File | What it does |
|---|---|---|
| Understand | `agent/guard.py` | Detects language, refuses obvious unsafe requests before any model call |
| Plan | `agent/gemini_planner.py` | Structured output: intent plus a few typed parameters |
| Validate | `agent/graph.py` | Checks month, batch, student and filters; asks for clarification |
| Execute | `tools/` | Runs one of 8 fixed query functions |
| Answer | `agent/answer.py` | Fills a sentence template with database values |

Answers come from templates, not from a second model call, so numbers cannot be invented and each
question costs at most one model call. The model can still pick the wrong tool or filter, so the
answer sentence always says which period it covers.

```
backend/   app/ (agent, tools, routes), scripts/, evaluation/, tests/
frontend/  src/ (pages, components)
docs/      demo script
```

## Definitions

"Today" is `REFERENCE_DATE`, or the current date in Asia/Kolkata if it is empty. Money is `Decimal` in Python and whole paise (integers) in MongoDB.

| Term | Meaning |
|---|---|
| Billed fee | A monthly fee whose month has started |
| Paid | Payments against that fee made on or before today |
| Pending | Billed minus paid |
| Overdue | Pending, and the due date (10th of the month) is before today |
| Partial | Something paid, but less than billed |
| Unpaid student | Paid **nothing** for that month (partial payers are not included) |
| Collection / revenue | Money received in a calendar month, whichever month's fee it was for |
| Attendance % | Present / marked days x 100, rounded to 2 places. Unmarked days are ignored |

With the default date (15 Sep), pending and overdue are equal because every billed due date has passed.

## Features
Login with two institutes, dashboard, chat with suggested questions and tables, clarification follow-ups,
pending/overdue fees, collections, unpaid students, attendance and absences, student and batch counts,
month comparison, payment history, Hindi and Hinglish.

## Security

- Passwords are hashed with bcrypt. JWTs expire after 60 minutes.
- `institute_id` comes only from the signed token. The chat request rejects unknown fields.
- Every read goes through `TenantDB`, which adds the institute filter and has no write methods.
- The app should connect with a read-only database user (`MONGO_APP_URI`).
- 3 second query time limit, at most 50 rows in chat answers.
- The model never writes queries. Its output is validated by Pydantic with extra fields forbidden.
- User text is never used as a Mongo query operator or regex.

**Weaker than the PostgreSQL design:** MongoDB here has no row-level security and no foreign keys.
Institute isolation depends on the backend using `TenantDB`; a new query that skips it would not be stopped.
The read-only user can read every collection, including password hashes. A local server without
authentication has no read-only protection at all.

## Testing and evaluation

```bash
cd backend
pytest                                      # in-memory fake, no server needed
python -m evaluation.run                    # writes evaluation/report_offline.md
python -m evaluation.run --planner gemini   # writes evaluation/report_gemini.md (uses your key)
python -m evaluation.holdout                # unseen phrasings, intent only
python -m evaluation.run --mock             # run without a MongoDB server

# Test against a real server (uses a separate eduquery_test database).
# PowerShell: $env:TEST_MONGO_URI="mongodb://localhost:27017"; pytest
TEST_MONGO_URI=mongodb://localhost:27017 pytest
```

See [evaluation/SUMMARY.md](backend/evaluation/SUMMARY.md). Gemini has **not** been evaluated yet.

## Privacy
With Gemini on, your question text (which may contain student names), the institute name, batch names and
today's date are sent to Google. Query results are not sent. Free-tier API data may be used by Google to
improve its products, so check the terms before using real student data.

## Assumptions
- One owner login per institute, one batch per student, one fee per student per month.
- The seed data covers 1 July to 15 September 2026, with classes Monday to Saturday.

## Limitations
- Totals are added up in Python after reading the documents. Fine for this data size, not for very large institutes.
- Periods are one month or one day. No weeks, quarters, years or date ranges.
- Only clarification gets follow-up context; there is no chat memory and history is not saved.
- No login rate limiting, refresh tokens, user management or audit log.
- The token is kept in `sessionStorage`, which a script injected into the page could read.
- Hindi sentences are translated, but table headings stay in English.

## Deployment
1. Create an Atlas cluster with the two users described above.
2. Set the variables from `.env.example` in your host. Use a new `JWT_SECRET`. Remove or change the demo accounts.
3. Run `python -m scripts.seed` only for a demo; it replaces the data.
4. Backend: `uvicorn app.main:app --host 0.0.0.0 --port $PORT` behind HTTPS. Add rate limiting.
5. Frontend: `VITE_API_URL=https://your-api npm run build`, then serve `dist/`. Set `CORS_ORIGINS` to that address.
