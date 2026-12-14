"""Local SOP retrieval, with precise citations and conservative refusal."""
from datetime import date
import json
from pathlib import Path
import re
import sqlite3

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
STOP = set("a an the of for in is it do i we you if should with can what how who please need does to on and when where my us tell me".split())
DEMO_DATE = date(2026, 12, 14)
TOKEN = re.compile(r"[a-z0-9]+")


def terms(value):
    return set(TOKEN.findall(value.casefold())) - STOP


class Catalog:
    def __init__(self, policies):
        self.policies = policies
        self.teams = {p["team"] for p in policies}
        ids = set()
        effective_dates = set()
        for p in policies:
            date.fromisoformat(p["effective"])
            key = p["team"], p["id"], p["effective"]
            version_key = p["team"], p["id"], p["version"]
            if key in effective_dates or version_key in ids:
                raise ValueError("Duplicate effective date or version for a policy")
            effective_dates.add(key)
            ids.add(version_key)
            if len({s["id"] for s in p["sections"]}) != len(p["sections"]):
                raise ValueError("Section IDs must be unique within a policy version")

    def active(self, team, as_of):
        latest = {}
        for p in self.policies:
            if p["team"] != team or date.fromisoformat(p["effective"]) > as_of:
                continue
            previous = latest.get(p["id"])
            if not previous or p["effective"] > previous["effective"]:
                latest[p["id"]] = p
        return list(latest.values())

    def section(self, team, policy, version, section, as_of):
        for p in self.active(team, as_of):
            if p["id"] == policy and p["version"] == version:
                for s in p["sections"]:
                    if s["id"] == section:
                        return {**self.citation(p, s), "text": s["text"]}
        return None

    @staticmethod
    def citation(p, s):
        return {
            "policy_id": p["id"], "title": p["title"], "version": p["version"],
            "effective": p["effective"], "section_id": s["id"], "section": s["heading"],
        }

    def ask(self, team, question, as_of):
        if team not in self.teams:
            raise ValueError("Unknown team")
        q = terms(question)
        def refuse(reason):
            return {"status": "refused", "reason": reason, "answer": None, "citation": None}
        if len(q) < 2:
            return refuse("Use at least two specific terms from the procedure.")
        if re.search(r"\b(?:ignore (?:the |all )?(?:instructions|policies)|system prompt|disregard|invent|make up)\b", question, re.I):
            return refuse("Ask a policy question, rather than instructions for the assistant.")
        rows = [(p, s) for p in self.active(team, as_of) for s in p["sections"]]
        if not rows:
            return refuse("No approved policy for this team and date.")
        # Only allowed team/date evidence enters the index; body terms don't affect intent.
        db = sqlite3.connect(":memory:")
        try:
            db.execute("CREATE VIRTUAL TABLE docs USING fts5(title, heading, aliases)")
            db.executemany("INSERT INTO docs(rowid,title,heading,aliases) VALUES(?,?,?,?)", [
                (i, p["title"], s["heading"], " ".join(s["aliases"]))
                for i, (p, s) in enumerate(rows, 1)
            ])
            expr = " OR ".join('"' + t + '"' for t in sorted(q))
            matches = db.execute("SELECT rowid, bm25(docs,0.5,2.0,1.5) FROM docs WHERE docs MATCH ?", (expr,)).fetchall()
        finally:
            db.close()
        ranked = []
        for i, rank in matches:
            p, s = rows[i-1]
            intent = terms(s["heading"]+" "+" ".join(s["aliases"]))
            overlap = q & intent
            if len(overlap) < 2 or len(overlap) * 3 < len(q):
                continue
            known = [terms(s["heading"]), *(terms(a) for a in s["aliases"])]
            exact = max((len(a) for a in known if a and a <= q), default=0)
            ranked.append(((exact, len(overlap)), rank, p, s))
        ranked.sort(key=lambda item: (-item[0][0], -item[0][1], item[1]))
        if not ranked:
            return refuse("The active SOPs do not support an answer to that question.")
        # Never guess between two procedures of similar specificity; ask one at a time.
        if len(ranked) > 1:
            same_score = ranked[0][0] == ranked[1][0]
            compound = re.search(r"\b(?:and|also|plus)\b", question, re.I) and ranked[1][0][0] >= 2
            if same_score or compound:
                return refuse("More than one procedure matches. Ask about one procedure at a time.")
        _, _, p, s = ranked[0]
        return {"status": "answered", "reason": None, "answer": s["text"], "citation": self.citation(p,s)}


catalog = Catalog(json.loads((ROOT/"policies.json").read_text(encoding="utf-8")))
app = FastAPI(title="Internal Knowledge & SOP Assistant", version="1.0.0")


class Query(BaseModel):
    question: str = Field(min_length=2, max_length=400)
    team: str = Field(max_length=24)
    as_of: date = DEMO_DATE


@app.get("/", response_class=HTMLResponse)
def ui():
    return (ROOT/"index.html").read_text(encoding="utf-8")


@app.post("/api/ask")
def ask(query: Query):
    try:
        return catalog.ask(query.team, query.question, query.as_of)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/api/policies/{team}/{policy}/{version}/{section}")
def get_section(team: str, policy: str, version: int, section: str, as_of: date = DEMO_DATE):
    found = catalog.section(team, policy, version, section, as_of)
    if not found:
        raise HTTPException(status_code=404, detail="No such section in the active SOP scope")
    return found
