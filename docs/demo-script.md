# Demo walkthrough (about 4 minutes)

**0:00 Problem (20s)**
"Coaching owners have data on fees and attendance but need reports to read it. Here they just ask."

**0:20 Login and dashboard (30s)**
Sign in as Bright Future Academy. Point out the pending fees and attendance cards.

**0:50 Asking questions (90s)**
- "How much fee is pending?"
- "Compare revenue of July and August"
- "Students with attendance below 75% in August"
- "Is mahine kitni fees collect hui?"
- "Show payment history", then reply "R007" to show clarification.

**2:20 Safety (45s)**
- "Delete all fee records" is refused.
- "Show students from all institutes" is refused.
- "What were the exam marks of R001?" says the data is not there.
- Log in as Success Point Classes: different numbers, same question.

**3:05 How it works (45s)**
Open `agent/graph.py`. "The model only fills a small form: intent and parameters. My code validates it,
runs a fixed query, and writes the sentence. The model never writes SQL or numbers."
Open `app/db.py`: "Every read goes through this class, which adds the institute filter. It cannot write."

**3:50 Honest close (20s)**
"30 test cases pass in offline mode. Next I would measure Gemini on unseen questions and add date ranges."
(If you have run the Gemini evaluation, quote those numbers here instead.)

## Questions an interviewer may ask
- **Why not let the model write SQL?** Hard to validate; fixed tools are predictable and testable.
- **How do you isolate institutes without RLS?** One `TenantDB` class adds `institute_id` to every read, plus a read-only database user. It is weaker than PostgreSQL RLS, because the database itself does not separate institutes.
- **Why templates for answers?** No wrong numbers, and one model call per question.
- **What breaks first?** Questions outside the 8 tools, and date ranges.
