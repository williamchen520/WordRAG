import unittest
from pathlib import Path

from sdd.config import ContractSpec, PipelineConfig, TargetSpec
from sdd.diff import BREAKING, Change
from sdd.impact import _match_target, analyze_impact


class ImpactTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = PipelineConfig(
            root=Path("/repo"),
            contracts=(
                ContractSpec(
                    id="api",
                    path="api.json",
                    format="openapi",
                    targets=(
                        TargetSpec("op", "operation:{operation_id}", "gen/{operation_id}.py", "operation_stub"),
                        TargetSpec("doc", "operation:{operation_id}", "docs/{operation_id}.md", "operation_doc"),
                        TargetSpec("schema", "schema:{schema_name}", "gen/{schema_name}.py", "schema_model"),
                    ),
                ),
            ),
            baseline=Path("/repo/.sdd/baseline.json"),
            reports_dir=Path("/repo/.sdd/reports"),
            audit_dir=Path("/repo/.sdd/audit"),
            changelog=Path("/repo/.sdd/CHANGELOG.md"),
        )

    def test_match_target_placeholders(self) -> None:
        self.assertEqual(_match_target("operation:{operation_id}", "operation:getWord"), {"operation_id": "getWord"})
        self.assertEqual(_match_target("schema:{schema_name}", "schema:User"), {"schema_name": "User"})
        self.assertEqual(_match_target("*", "anything"), {})
        self.assertIsNone(_match_target("schema:{schema_name}", "operation:getWord"))

    def test_change_fans_out_to_all_matching_targets(self) -> None:
        change = Change(
            level=BREAKING,
            kind="operation.parameter_added",
            target="operation:getWord",
            detail="new required param",
            contract_id="api",
            context={"method": "get", "path": "/words/{lemma}"},
        )
        plans = analyze_impact([change], self.config)
        paths = [p.relative for p in plans]
        self.assertEqual(paths, ["docs/getWord.md", "gen/getWord.py"])
        self.assertTrue(all(len(p.reasons) == 1 for p in plans))
        self.assertEqual(plans[1].values["method"], "get")

    def test_repeated_changes_merge_reasons(self) -> None:
        changes = [
            Change(BREAKING, "a", "schema:User", "a", "api"),
            Change(BREAKING, "b", "schema:User", "b", "api"),
        ]
        plans = analyze_impact(changes, self.config)
        self.assertEqual(len(plans), 1)
        self.assertEqual(len(plans[0].reasons), 2)

    def test_unmatched_change_creates_no_plan(self) -> None:
        change = Change(BREAKING, "x", "tag:words", "x", "api")
        self.assertEqual(analyze_impact([change], self.config), [])


if __name__ == "__main__":
    unittest.main()
