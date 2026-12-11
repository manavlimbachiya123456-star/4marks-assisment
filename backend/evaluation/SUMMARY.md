# Evaluation summary

| What | Result |
|---|---|
| 30 required cases, offline planner, mongomock | 30/30 (see `report_offline.md`) |
| pytest, mongomock | 63 passed, 1 skipped (read-only user check) |
| Tests against a real MongoDB server | **Not run** |
| Gemini accuracy, latency, tokens, cost | **Not run: no API key was available** |

- The offline planner's rules were written alongside the 30 questions, so 30/30 is not a measure of language
  understanding. On 12 phrasings it was not written for, it first got 4 right (6 after two fixes).
- Latency with mongomock says nothing about real database speed.

## Run it for real
```bash
python -m evaluation.run                    # your MongoDB
python -m evaluation.run --planner gemini   # your MongoDB and Gemini key; records tokens and cost
```
Confirm the token prices in `.env` on Google's pricing page first.
