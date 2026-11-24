import unittest
from pathlib import Path

from sdd.rules import (
    BLOCK,
    PROVENANCE_MARKER,
    RulePack,
    evaluate,
    match_glob,
    summarize_violations,
)

PACK_PATH = Path(__file__).resolve().parents[2] / "policy" / "rules.json"


def rule_ids(violations) -> set[str]:
    return {v.rule_id for v in violations}


class GlobTests(unittest.TestCase):
    def test_double_star_crosses_directories(self) -> None:
        self.assertTrue(match_glob("generated/models/M.py", "generated/**"))
        self.assertFalse(match_glob("other/models/M.py", "generated/**"))

    def test_single_star_stays_in_directory(self) -> None:
        self.assertTrue(match_glob("README.md", "*.md"))
        self.assertFalse(match_glob("docs/README.md", "*.md"))

    def test_question_mark_is_single_char(self) -> None:
        self.assertTrue(match_glob("a.py", "?.py"))
        self.assertFalse(match_glob("ab.py", "?.py"))


class RulePackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pack = RulePack.load(PACK_PATH)

    def test_pack_loads_declared_rules(self) -> None:
        self.assertEqual(self.pack.profile, "ai-assisted")
        self.assertEqual(len(self.pack.rules), 10)
        self.assertIn("SCOPE-001", self.pack.blocking_ids)

    def test_prompt_lines_are_compact_instructions(self) -> None:
        lines = self.pack.prompt_lines()
        self.assertEqual(len(lines), len(self.pack.rules))
        self.assertTrue(all(line.startswith("- [") for line in lines))


class EvaluatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pack = RulePack.load(PACK_PATH)

    def ctx(self, **overrides):
        base = {
            "artifacts": [],
            "plans": [],
            "allow": list(self.pack.scope_allow),
            "deny": list(self.pack.scope_deny),
            "bundle": {"chars": 100},
            "delta": {"id": "d1", "operations": []},
            "changes": [],
            "model_fields": {},
            "generator": {"id": "g", "version": "v1", "model": "none"},
            "baseline_generator": None,
            "fingerprints": {},
            "rerun_fingerprints": {},
            "test_names": [],
        }
        base.update(overrides)
        return base

    def test_context_budget_blocks_over_limit(self) -> None:
        found = evaluate(self.pack, self.ctx(bundle={"chars": 99999, "sections": []}))
        self.assertIn("CTX-001", rule_ids(found))

    def test_scope_flags_denied_and_unplanned_paths(self) -> None:
        artifacts = [
            {"path": "drafts/x.py", "content": "", "kind": "code"},
            {"path": "generated/models/M.py", "content": "", "kind": "model"},
        ]
        found = evaluate(self.pack, self.ctx(artifacts=artifacts, plans=[{"path": "generated/models/M.py"}]))
        scope = [v for v in found if v.rule_id == "SCOPE-001"]
        self.assertEqual(len(scope), 1)
        self.assertEqual(scope[0].subject, "drafts/x.py")

    def test_provenance_requires_identity_fields(self) -> None:
        artifacts = [
            {"path": "generated/a.py", "content": f'"""{PROVENANCE_MARKER} delta=d1"""', "kind": "code"},
        ]
        found = evaluate(self.pack, self.ctx(artifacts=artifacts, plans=[{"path": "generated/a.py"}]))
        prov = [v for v in found if v.rule_id == "PROV-001"]
        self.assertEqual(len(prov), 1)
        self.assertEqual(prov[0].evidence["missing"], ["generator="])

    def test_schema_strict_detects_hallucinated_field(self) -> None:
        content = "class M:\n    word: str\n    ghost: str\n"
        found = evaluate(
            self.pack,
            self.ctx(
                artifacts=[{"path": "generated/models/M.py", "content": content, "kind": "model"}],
                plans=[{"path": "generated/models/M.py"}],
                model_fields={"generated/models/M.py": {"declared": ["word"], "required": ["word"]}},
            ),
        )
        sch = [v for v in found if v.rule_id == "SCH-001"]
        self.assertEqual([v.evidence["field"] for v in sch], ["ghost"])

    def test_negative_acceptance_requires_case(self) -> None:
        delta = {
            "id": "d1",
            "operations": [
                {"operation": "op", "change": "modified", "schemas": [], "acceptance": [
                    {"id": "p1", "kind": "positive", "expect": 200, "reason": ""}
                ]},
            ],
        }
        found = evaluate(self.pack, self.ctx(delta=delta))
        self.assertIn("ACC-001", rule_ids(found))

    def test_acceptance_coverage_maps_case_to_test(self) -> None:
        delta = {
            "id": "d1",
            "operations": [
                {"operation": "op", "change": "modified", "schemas": [], "acceptance": [
                    {"id": "neg-1", "kind": "negative", "expect": 400, "reason": "拒绝"}
                ]},
            ],
        }
        missing = evaluate(self.pack, self.ctx(delta=delta))
        self.assertIn("ACC-002", rule_ids(missing))
        covered = evaluate(self.pack, self.ctx(delta=delta, test_names=["test_accept_neg_1"]))
        self.assertNotIn("ACC-002", rule_ids(covered))

    def test_delta_structure_rejects_prose_acceptance(self) -> None:
        delta = {
            "id": "d1",
            "operations": [
                {"operation": "op", "change": "tweaked", "schemas": [], "acceptance": [
                    {"id": "x", "kind": "negative", "expect": "400 左右", "reason": ""}
                ]},
            ],
        }
        found = [v for v in evaluate(self.pack, self.ctx(delta=delta)) if v.rule_id == "DELTA-001"]
        self.assertEqual(len(found), 3)

    def test_delta_must_cover_contract_changes(self) -> None:
        delta = {"id": "d1", "operations": [{"operation": "op", "change": "modified", "schemas": ["M"], "acceptance": []}]}
        covered = evaluate(
            self.pack,
            self.ctx(delta=delta, changes=[{"target": "schema:M", "kind": "schema.property_added", "level": "additive"}]),
        )
        self.assertNotIn("DELTA-002", rule_ids(covered))
        uncovered = evaluate(
            self.pack,
            self.ctx(delta=delta, changes=[{"target": "schema:Other", "kind": "schema.property_added", "level": "additive"}]),
        )
        self.assertIn("DELTA-002", rule_ids(uncovered))

    def test_idempotency_compares_two_runs(self) -> None:
        found = evaluate(
            self.pack,
            self.ctx(fingerprints={"a.py": "1"}, rerun_fingerprints={"a.py": "2"}),
        )
        self.assertIn("IDEM-001", rule_ids(found))

    def test_generator_drift_is_warning_only(self) -> None:
        found = evaluate(
            self.pack,
            self.ctx(baseline_generator={"id": "g", "version": "v0", "model": "none"}),
        )
        drift = [v for v in found if v.rule_id == "GEN-001"]
        self.assertEqual(len(drift), 1)
        self.assertFalse(drift[0].blocking)
        self.assertEqual(summarize_violations(drift)["gate"], "PASS (warnings)")


class ViolationPayloadTests(unittest.TestCase):
    def test_violation_exposes_repair_instruction(self) -> None:
        pack = RulePack.load(PACK_PATH)
        ctx = {
            "artifacts": [{"path": "drafts/x.py", "content": "", "kind": "code"}],
            "plans": [],
            "allow": list(pack.scope_allow),
            "deny": list(pack.scope_deny),
        }
        violation = [v for v in evaluate(pack, ctx) if v.rule_id == "SCOPE-001"][0]
        payload = violation.as_dict()
        self.assertEqual(payload["severity"], BLOCK)
        self.assertEqual(payload["fix"]["action"], "revert_out_of_scope")
        self.assertTrue(payload["instruction"].startswith("revert_out_of_scope:"))


if __name__ == "__main__":
    unittest.main()
