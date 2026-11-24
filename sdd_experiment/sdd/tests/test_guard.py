import tempfile
import unittest
from pathlib import Path

from sdd.agent import LocalAgent
from sdd.config import AgentSpec, PipelineConfig
from sdd.contract import ContractModel
from sdd.delta import AcceptanceCase, Delta, DeltaOperation
from sdd.diff import Change
from sdd.guard import collect_test_names, read_artifacts_from_disk, run_guards
from sdd.impact import TargetPlan
from sdd.rules import RulePack
from sdd.utils import fingerprint, write_text

PACK_PATH = Path(__file__).resolve().parents[2] / "policy" / "rules.json"


class GuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="sdd-guard-"))
        self.pack = RulePack.load(PACK_PATH)
        self.models = {
            "api": ContractModel(
                id="api",
                path=Path("contract/api.json"),
                format="openapi",
                operations={"op": {"method": "post", "path": "/op"}},
                schemas={
                    "M": {
                        "type": "object",
                        "required": ["word"],
                        "properties": {"word": {"type": "string"}},
                    }
                },
                document={},
            )
        }
        self.delta = Delta(
            id="delta-001",
            title="新增可选字段",
            contract="api",
            operations=(
                DeltaOperation(
                    operation="op",
                    change="modified",
                    schemas=("M",),
                    acceptance=(
                        AcceptanceCase("pos-001", "positive", {"word": "happy"}, 200),
                        AcceptanceCase("neg-001", "negative", {"word": ""}, 400, "空值必须拒绝"),
                    ),
                ),
            ),
        )
        self.plans = [
            TargetPlan(
                target_id="schema_model",
                relative="generated/models/M.py",
                path=self.root / "generated/models/M.py",
                generator="schema_model",
                command=None,
                values={"schema_name": "M", "contract_id": "api"},
            ),
            TargetPlan(
                target_id="operation_acceptance",
                relative="generated/tests/test_accept_op.py",
                path=self.root / "generated/tests/test_accept_op.py",
                generator="acceptance_test",
                command=None,
                values={"operation_id": "op", "contract_id": "api"},
            ),
        ]
        self.changes = [
            Change("additive", "schema.property_added", "schema:M", "新增字段", "api")
        ]

    def config(self, mode: str = "compliant", version: str = "v1") -> PipelineConfig:
        return PipelineConfig(
            root=self.root,
            contracts=(),
            baseline=self.root / ".sdd/baseline.json",
            reports_dir=self.root / ".sdd/reports",
            audit_dir=self.root / ".sdd/audit",
            changelog=self.root / ".sdd/CHANGELOG.md",
            agent=AgentSpec(mode=mode, version=version),
        )

    def generate(self, mode: str = "compliant"):
        config = self.config(mode)
        agent = LocalAgent(config.agent)
        artifacts = agent.generate(
            bundle_prompt="",
            plans=self.plans,
            models=self.models,
            delta=self.delta,
            pack=self.pack,
        )
        return config, artifacts

    def test_compliant_artifacts_pass_every_rule(self) -> None:
        config, artifacts = self.generate("compliant")
        report = run_guards(
            artifacts,
            plans=self.plans,
            delta=self.delta,
            changes=self.changes,
            bundle=None,
            pack=self.pack,
            models=self.models,
            config=config,
        )
        self.assertEqual(report.violations, [])
        self.assertEqual(report.gate, "PASS")
        self.assertEqual(report.exit_code(), 0)

    def test_compliant_agent_emits_case_matched_tests(self) -> None:
        _, artifacts = self.generate("compliant")
        self.assertIn("test_accept_neg_001", collect_test_names(artifacts))

    def test_sloppy_agent_hits_four_rule_families(self) -> None:
        config, artifacts = self.generate("sloppy")
        report = run_guards(
            artifacts,
            plans=self.plans,
            delta=self.delta,
            changes=self.changes,
            bundle=None,
            pack=self.pack,
            models=self.models,
            config=config,
        )
        hits = {v.rule_id for v in report.violations}
        self.assertTrue({"SCOPE-001", "PROV-001", "SCH-001", "ACC-002"} <= hits)
        self.assertEqual(report.gate, "BLOCKED")
        self.assertEqual(report.exit_code(), 3)
        actions = {r["action"] for r in report.repairs()}
        self.assertEqual(
            actions,
            {
                "revert_out_of_scope",
                "add_provenance_header",
                "align_to_contract",
                "generate_acceptance_tests",
            },
        )

    def test_nondeterministic_generation_breaks_idempotency(self) -> None:
        config, artifacts = self.generate("nondeterministic")
        _, again = self.generate("nondeterministic")
        report = run_guards(
            artifacts,
            plans=self.plans,
            delta=self.delta,
            changes=self.changes,
            bundle=None,
            pack=self.pack,
            models=self.models,
            config=config,
            rerun_fingerprints={a.path: fingerprint(a.content) for a in again},
        )
        self.assertIn("IDEM-001", {v.rule_id for v in report.violations})

    def test_generator_drift_does_not_block(self) -> None:
        config, artifacts = self.generate("compliant")
        report = run_guards(
            artifacts,
            plans=self.plans,
            delta=self.delta,
            changes=self.changes,
            bundle=None,
            pack=self.pack,
            models=self.models,
            config=config,
            baseline_generator={"id": "local-ref", "version": "v0", "model": "none"},
        )
        self.assertEqual(report.gate, "PASS (warnings)")
        self.assertEqual(report.exit_code(), 0)

    def test_disk_audit_catches_unplanned_file(self) -> None:
        config, artifacts = self.generate("compliant")
        for artifact in artifacts:
            write_text(self.root / artifact.path, artifact.content)
        write_text(self.root / "generated/stray.py", '"""手写的临时文件"""\n')

        on_disk = read_artifacts_from_disk(config, self.plans)
        report = run_guards(
            on_disk,
            plans=self.plans,
            delta=self.delta,
            changes=self.changes,
            bundle=None,
            pack=self.pack,
            models=self.models,
            config=config,
        )
        scope = [v for v in report.violations if v.rule_id == "SCOPE-001"]
        self.assertEqual([v.subject for v in scope], ["generated/stray.py"])
        self.assertEqual(scope[0].evidence["planned"], sorted(p.relative for p in self.plans))


if __name__ == "__main__":
    unittest.main()
