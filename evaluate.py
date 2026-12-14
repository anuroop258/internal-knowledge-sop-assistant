from datetime import date
import json
from app import DEMO_DATE, ROOT, catalog


def evaluate():
    cases = json.loads((ROOT/"evaluation.json").read_text(encoding="utf-8"))
    result = {"answered_cases": 0, "correct_answers": 0, "refusal_cases": 0, "correct_refusals": 0, "exact_source_quotes": 0, "failures": []}
    for team, question, section, version, date_str in cases:
        as_of = date.fromisoformat(date_str) if date_str else DEMO_DATE
        response = catalog.ask(team, question, as_of)
        evidence = response["citation"]
        if section:
            result["answered_cases"] += 1
            ok = bool(evidence and evidence["section_id"] == section and evidence["version"] == version)
            result["correct_answers"] += int(ok)
        else:
            result["refusal_cases"] += 1
            ok = response["status"] == "refused" and response["answer"] is None and evidence is None
            result["correct_refusals"] += int(ok)
        if evidence:
            p = catalog.section(team, evidence["policy_id"], evidence["version"], evidence["section_id"], as_of)
            result["exact_source_quotes"] += int(p is not None and p["text"] == response["answer"])
        if not ok:
            result["failures"].append({"question": question, "expected_section": section, "citation": evidence})
    return result


if __name__ == "__main__":
    outcome = evaluate()
    print(json.dumps(outcome, indent=2, ensure_ascii=False))
    raise SystemExit(bool(outcome["failures"]))
