from datetime import date
from fastapi.testclient import TestClient
import unittest
from app import Catalog, app, catalog
from evaluate import evaluate


class SOPTest(unittest.TestCase):
    def setUp(self):
        self.api = TestClient(app)

    def ask(self, question, team="operations", as_of="2026-12-14"):
        r = self.api.post("/api/ask", json={"question": question, "team": team, "as_of": as_of})
        self.assertEqual(r.status_code, 200)
        return r.json()

    def test_current_version_and_citation(self):
        d = self.ask("How do I handle a shipment delay?")
        c = d["citation"]
        self.assertEqual(c["version"], 2)
        self.assertIn("24 hours", d["answer"])
        src = self.api.get("/api/policies/operations/OPS-101/2/carrier-delay").json()
        self.assertEqual(src["text"], d["answer"])

    def test_historical_version(self):
        self.assertIn("48 hours", self.ask("Shipment delay?", as_of="2025-12-31")["answer"])

    def test_effective_boundary(self):
        self.assertIn("24 hours", self.ask("Shipment delay?", as_of="2026-01-01")["answer"])

    def test_superseded_citation_is_not_current(self):
        self.assertEqual(self.api.get("/api/policies/operations/OPS-101/1/carrier-delay").status_code, 404)

    def test_document_route_requires_correct_team(self):
        self.assertEqual(self.api.get("/api/policies/it/FIN-201/1/refund").status_code, 404)

    def test_scope_does_not_leak(self):
        r = self.ask("When does customer refund approval apply?")
        self.assertEqual(r["status"], "refused")
        self.assertIsNone(r["citation"])

    def test_unsupported_refusal(self):
        r = self.ask("What is the emergency dental insurance rate?")
        self.assertIsNone(r["answer"])

    def test_compound_refusal(self):
        r = self.ask("How do I handle a shipment delay and inventory mismatch?")
        self.assertEqual(r["status"], "refused")

    def test_validation(self):
        self.assertEqual(self.api.post("/api/ask", json={"question":"late delivery","team":"other"}).status_code, 422)
        self.assertEqual(self.api.post("/api/ask", json={"question":"late delivery","team":"operations","as_of":"invalid"}).status_code, 422)

    def test_conflicting_corpus_rejected(self):
        with self.assertRaises(ValueError):
            Catalog([catalog.policies[0], catalog.policies[0]])

    def test_interface(self):
        r = self.api.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Internal Knowledge", r.text)

    def test_fixed_acceptance_set(self):
        r = evaluate()
        self.assertFalse(r["failures"], r["failures"])
        self.assertEqual(r["exact_source_quotes"], r["answered_cases"])


if __name__ == "__main__":
    unittest.main()
