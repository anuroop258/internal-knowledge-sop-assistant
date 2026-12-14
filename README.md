# Internal Knowledge & SOP Assistant

An evidence-first, local Q&A demo built with Python, FastAPI and SQLite FTS5. The synthetic SOP corpus covers Operations, Finance and IT. No model key, embeddings service or paid account is required.

## Run

Requires Python 3.10+ with SQLite FTS5. From the project directory:

```sh
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. Interactive API docs: http://127.0.0.1:8000/docs.

Try **When do I escalate a shipment delay?** in Operations. The reference date of December 14, 2026 returns a 24-hour rule from OPS-101 v2. Change the date to August 1, 2025 to see the 48-hour rule from v1. Ask Operations about Finance's refund rule to see an out-of-scope refusal.

```sh
curl -X POST http://127.0.0.1:8000/api/ask -H 'Content-Type: application/json' -d '{"team":"operations","question":"When do I escalate a shipment delay?","as_of":"2026-12-14"}'
```

## How it works

1. Select the latest effective version of each policy in the chosen team as of the supplied date. The demo date is fixed by default so the examples are reproducible; clients can select any valid date.
2. Index only those sections. FTS5 collects candidate sections and calculates BM25, while intent matching weighs specific headings and aliases above broad matches. Refuse ambiguous queries or weak matches.
3. Return verbatim policy text with the document ID, version, section, and effective date. The citation opens the original scoped excerpt. There is no generated policy text and the assistant does not take any actions.

Update the demo corpus by editing `policies.json` and restarting. Each policy version is a full replacement; use a new effective date and version number. Omitted sections are no longer active after that date.

## Verification

```sh
python -m unittest -v
python evaluate.py
```

Recorded results are in `evaluation-results.json` and `test-results.txt`. The 30 questions are a fixed, hand-authored acceptance set against synthetic policies, not a blind production benchmark. They cover exact citations, historical version selection, wrong-team queries, unsupported questions, and ambiguity. Alias-based retrieval may miss unfamiliar paraphrases. Team selection is a demo filter, not user identity or production access control. Do not insert private company documents without adding authentication and authorization.
