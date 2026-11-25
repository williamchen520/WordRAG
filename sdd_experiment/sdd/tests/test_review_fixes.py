# -*- coding: utf-8 -*-
"""2026-11-26 代码审核修复的回归用例（SDD 管线）。

覆盖四件会「看起来绿、其实没判」的事：
  1. `pattern` 新增必须判破坏性（旧版返回零变更）；
  2. `enum` 从无到有是收窄（旧版判 additive）；
  3. 磁盘扫描出的验收测试必须被标成 `test`（旧版一律 `code`）；
  4. `allow_exec=false` 必须拦住 agent.kind=command（旧版只拦 per-target 命令）。

文件用 unittest（本仓库 venv 没装 pytest），与 sdd/tests 其它用例一致。
"""

import unittest
from pathlib import Path

from sdd.agent import CommandAgent, kind_for_path
from sdd.config import AgentSpec, PipelineConfig
from sdd.contract import ContractModel
from sdd.delta import test_name_for
from sdd.diff import ADDITIVE, BREAKING, diff_contract
from sdd.guard import read_artifacts_from_disk
from sdd.impact import TargetPlan

ROOT = Path(__file__).resolve().parents[2]


def _model(schema):
    return ContractModel(id="c", path=Path("x"), format="openapi",
                         operations={}, schemas={"M": schema}, document={})


class ReviewFixTests(unittest.TestCase):
    def test_pattern_addition_is_breaking(self):
        before = {"operations": {}, "schemas": {
            "M": {"type": "object", "properties": {"name": {"type": "string"}}}}}
        after = _model({"type": "object", "properties": {
            "name": {"type": "string", "pattern": "^[a-z]+$"}}})
        changes = diff_contract("c", before, after)
        self.assertTrue(
            any(c.level == BREAKING and c.kind == "schema.constraint_tightened"
                for c in changes), changes)

    def test_enum_from_absent_is_breaking(self):
        before = {"operations": {}, "schemas": {
            "M": {"type": "object", "properties": {"name": {"type": "string"}}}}}
        after = _model({"type": "object", "properties": {
            "name": {"type": "string", "enum": ["a", "b"]}}})
        changes = diff_contract("c", before, after)
        self.assertTrue(
            any(c.level == BREAKING and c.kind == "schema.enum_added"
                for c in changes), changes)

    def test_enum_value_added_to_existing_enum_is_additive(self):
        before = {"operations": {}, "schemas": {
            "M": {"type": "object", "properties": {
                "name": {"type": "string", "enum": ["a"]}}}}}
        after = _model({"type": "object", "properties": {
            "name": {"type": "string", "enum": ["a", "b"]}}})
        changes = diff_contract("c", before, after)
        self.assertTrue(
            any(c.level == ADDITIVE and c.kind == "schema.enum_value_added"
                for c in changes), changes)

    def test_kind_for_path_infers_test_and_doc(self):
        self.assertEqual(kind_for_path("generated/tests/test_accept_x.py"), "test")
        self.assertEqual(kind_for_path("generated/docs/x.md"), "doc")
        self.assertEqual(kind_for_path("generated/models/M.py"), "model")
        self.assertEqual(kind_for_path("drafts/patch.py"), "code")

    def test_disk_scan_marks_acceptance_test_as_test(self):
        config = PipelineConfig.load(ROOT / "config" / "sdd.config.json")
        relative = "generated/tests/test_accept_analyzeMorphology.py"
        plan = TargetPlan(target_id="operation_test", relative=relative,
                          path=config.root / relative, generator="operation_test",
                          command=None, values={})
        artifacts = read_artifacts_from_disk(config, [plan])
        by_path = {a.path: a for a in artifacts}
        self.assertEqual(by_path[relative].kind, "test")

    def test_test_name_is_single_ascii_implementation(self):
        self.assertEqual(test_name_for("用例-1"), "test_accept____1")
        self.assertEqual(test_name_for("pos-001"), "test_accept_pos_001")

    def test_command_agent_honours_allow_exec_false(self):
        agent = CommandAgent(AgentSpec(kind="command"), "python", allow_exec=False)
        with self.assertRaises(RuntimeError) as ctx:
            agent.generate(bundle_prompt="", plans=[], models={},
                           delta=None, pack=None)
        self.assertIn("allow_exec", str(ctx.exception))
