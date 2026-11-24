import unittest
from pathlib import Path

from sdd.config import ContractSpec, PipelineConfig, TargetSpec
from sdd.context import build_bundle
from sdd.contract import ContractModel
from sdd.delta import AcceptanceCase, Delta, DeltaOperation
from sdd.diff import Change
from sdd.impact import TargetPlan
from sdd.rules import RulePack

PACK_PATH = Path(__file__).resolve().parents[2] / "policy" / "rules.json"


def build_plan(relative: str, **values: str) -> TargetPlan:
    return TargetPlan(
        target_id=values.pop("target_id", "schema_model"),
        relative=relative,
        path=Path(relative),
        generator=values.pop("generator", "schema_model"),
        command=None,
        values=values,
    )


class ContextBundleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pack = RulePack.load(PACK_PATH)
        self.delta = Delta(
            id="delta-001",
            title="新增可选字段",
            contract="api",
            operations=(
                DeltaOperation(
                    operation="analyzeMorphology",
                    change="modified",
                    schemas=("MorphologyRequest",),
                    acceptance=(
                        AcceptanceCase("pos-001", "positive", {"word": "happy"}, 200),
                        AcceptanceCase("neg-001", "negative", {"word": ""}, 400, "空值必须拒绝"),
                    ),
                ),
            ),
        )
        self.models = {
            "api": ContractModel(
                id="api",
                path=Path("contract/api.json"),
                format="openapi",
                operations={
                    "analyzeMorphology": {"method": "post", "path": "/api/analyze"},
                    "unrelatedOperation": {"method": "get", "path": "/api/other"},
                },
                schemas={
                    "MorphologyRequest": {"type": "object", "required": ["word"], "properties": {"word": {}}},
                    "UnrelatedModel": {"type": "object", "properties": {}},
                },
                document={},
            )
        }
        self.plans = [
            build_plan("generated/models/MorphologyRequest.py", schema_name="MorphologyRequest", contract_id="api")
        ]
        self.changes = [
            Change("additive", "schema.property_added", "schema:MorphologyRequest", "新增字段", "api")
        ]

    def test_bundle_slices_only_referenced_contract_parts(self) -> None:
        bundle = build_bundle(self.delta, self.changes, self.models, self.plans, self.pack)
        names = [s.name for s in bundle.sections]
        self.assertIn("增量规格", names)
        self.assertIn("验收用例", names)
        contract = next(s.content for s in bundle.sections if s.name == "契约切片")
        self.assertIn("analyzeMorphology", contract)
        self.assertNotIn("unrelatedOperation", contract)
        self.assertNotIn("UnrelatedModel", contract)

    def test_bundle_reports_budget_and_estimate(self) -> None:
        bundle = build_bundle(self.delta, self.changes, self.models, self.plans, self.pack)
        self.assertEqual(bundle.limit, 7000)
        self.assertGreater(bundle.chars, 0)
        self.assertGreaterEqual(bundle.token_estimate, 1)

    def test_existing_section_dropped_first_when_over_budget(self) -> None:
        bundle = build_bundle(
            self.delta, self.changes, self.models, self.plans, self.pack, limit=1800
        )
        self.assertIn("现有产物", bundle.truncated)
        self.assertNotIn("现有产物", [s.name for s in bundle.sections])

    def test_contract_slice_truncated_when_still_over_budget(self) -> None:
        bundle = build_bundle(
            self.delta, self.changes, self.models, self.plans, self.pack, limit=1200
        )
        self.assertTrue(any("契约切片" in name for name in bundle.truncated))

    def test_prompt_carries_rules_and_delta(self) -> None:
        bundle = build_bundle(self.delta, self.changes, self.models, self.plans, self.pack)
        self.assertIn("delta-001", bundle.prompt)
        self.assertIn("SCOPE-001", bundle.prompt)
        self.assertIn("test_accept", bundle.prompt)


if __name__ == "__main__":
    unittest.main()
