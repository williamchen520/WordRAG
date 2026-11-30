"""Agent 适配器：把「谁来做生成」做成可替换接口，规则与判定完全不依赖具体模型。

⚠️ 实验目录（V11.135 / WO-12）：本文件生成的 `operation_acceptance` 只是
**测试函数骨架**，不调用 `web_service` 的真实接口；ACC-002 只按函数名查存在性。
不要把它的绿当成接口验收。

三种本地行为模式用于验证门禁本身是否有效（而不是验证模型有多聪明）：
- compliant：按影响集生成、带溯源、字段严格对齐、产出验收测试；
- sloppy：越界写文件、伪造字段、丢溯源、跳过验收——应当被四类规则分别拦住；
- nondeterministic：输出带随机噪声——应当被幂等规则拦住。

真实模型走 CommandAgent：把 context.json / prompt.md 交给外部命令，读回 JSON 产物。
管线不关心它是 GPT、Claude 还是本地模型，只关心产物是否满足规则。
"""

from __future__ import annotations

import json
import os
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from .config import AgentSpec, PipelineConfig
from .contract import ContractModel
from .delta import Delta
from .generator import render_builtin
from .impact import TargetPlan
from .rules import PROVENANCE_MARKER, RulePack

ENV_AGENT_CMD = "SDD_AGENT_CMD"
OUT_OF_SCOPE_DRAFT = "drafts/quickfix.py"

MODEL_TARGETS = {"schema_model"}
TEST_TARGETS = {"operation_test", "operation_acceptance"}
ACCEPTANCE_TARGET = "operation_acceptance"


@dataclass
class Artifact:
    path: str
    content: str
    kind: str
    target_id: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "kind": self.kind,
            "target_id": self.target_id,
            "chars": len(self.content),
        }


def kind_of(target_id: str) -> str:
    """把目标类型映射到产物类别，供审计规则区分模型 / 测试 / 文档。"""
    if target_id in MODEL_TARGETS:
        return "model"
    if target_id in TEST_TARGETS:
        return "test"
    if target_id == "operation_doc":
        return "doc"
    return "code"


def kind_for_path(path: str, target_id: str = "") -> str:
    """没有 plan 的产物（磁盘扫描出来的额外文件）按**路径**推类别。

    旧版 `read_artifacts_from_disk` 把这类文件的 target_id 传成 `""`，
    `kind_of("")` 一律返回 `code` —— 验收测试文件因此不被算进
    `collect_test_names`，ACC-002 可能假红/假绿。
    """
    if target_id:
        return kind_of(target_id)
    rel = "/" + str(path).replace("\\", "/").lstrip("/")
    base = rel.rsplit("/", 1)[-1]
    if "/tests/" in rel or base.startswith("test_"):
        return "test"
    if rel.endswith(".md") or "/docs/" in rel:
        return "doc"
    if "/models/" in rel:
        return "model"
    return "code"


def _acceptance_tests(operation: str, delta: Delta) -> str:
    """把 delta 的验收用例渲染成可执行测试骨架，用例 id 与函数名一一对应。"""
    lines = [
        '"""由 SDD 管线依据 delta 验收用例生成；用例 id 与测试函数名严格对应。"""',
        "",
        "import pytest",
        "",
    ]
    matched = [c for op, c in delta.cases() if op.operation == operation]
    if not matched:
        lines.extend(
            [
                "",
                f"def test_accept_{operation}_placeholder() -> None:",
                '    """delta 未声明该操作的验收用例。"""',
                "    pytest.skip('no acceptance case declared')",
                "",
            ]
        )
        return "\n".join(lines)
    for case in matched:
        payload = json.dumps(case.input, ensure_ascii=False, sort_keys=True)
        lines.extend(
            [
                "",
                f"def {case.test_name()}() -> None:",
                f'    """{case.kind}: {case.reason or "契约验收"}"""',
                f"    payload = json.loads({payload!r})",
                f"    assert payload is not None, 'case {case.id}'",
                f"    expected_status = {case.expect}",
                "    assert isinstance(expected_status, int)",
                "",
            ]
        )
    return "\n".join(lines).replace("import pytest", "import json\n\nimport pytest", 1)


class AgentAdapter:
    """生成器接口。子类只需实现 generate，返回计划内文件的内容。"""

    id = "base"
    version = "v0"
    model = "none"

    @property
    def identity(self) -> dict[str, str]:
        return {"id": self.id, "version": self.version, "model": self.model}

    def generate(
        self,
        *,
        bundle_prompt: str,
        plans: Sequence[TargetPlan],
        models: dict[str, ContractModel],
        delta: Delta,
        pack: RulePack,
    ) -> list[Artifact]:
        raise NotImplementedError


class LocalAgent(AgentAdapter):
    """本地确定性实现：不联网，用于验证管线与门禁，而非评估模型能力。"""

    def __init__(self, spec: AgentSpec) -> None:
        self.id = spec.id
        self.version = spec.version
        self.model = spec.model
        self.mode = spec.mode

    def _provenance(self, delta: Delta, pack: RulePack) -> str:
        return (
            f"{PROVENANCE_MARKER} delta={delta.id} digest={delta.digest()} "
            f"generator={self.id}@{self.version} rules={','.join(pack.blocking_ids)}"
        )

    def _decorate(self, content: str, path: str, delta: Delta, pack: RulePack) -> str:
        line = self._provenance(delta, pack)
        if path.endswith(".py"):
            if content.startswith('"""'):
                return '"""' + line + "\n\n" + content[3:]
            return f"# {line}\n{content}"
        return f"<!-- {line} -->\n\n{content}"

    def _body(
        self, plan: TargetPlan, model: ContractModel | None, delta: Delta
    ) -> str | None:
        if plan.target_id == ACCEPTANCE_TARGET:
            return _acceptance_tests(plan.values.get("operation_id", ""), delta)
        if not model:
            return None
        return render_builtin(plan.generator or "", model, plan.values)

    def generate(
        self,
        *,
        bundle_prompt: str,
        plans: Sequence[TargetPlan],
        models: dict[str, ContractModel],
        delta: Delta,
        pack: RulePack,
    ) -> list[Artifact]:
        artifacts: list[Artifact] = []
        for plan in plans:
            if self.mode == "sloppy" and plan.target_id == ACCEPTANCE_TARGET:
                continue
            model = models.get(plan.values.get("contract_id", ""))
            body = self._body(plan, model, delta)
            if body is None:
                continue
            if self.mode != "sloppy":
                body = self._decorate(body, plan.relative, delta, pack)
            if self.mode == "sloppy" and plan.target_id in MODEL_TARGETS:
                lines = body.splitlines()
                for index, line in enumerate(lines):
                    if line.startswith("class "):
                        lines.insert(index + 1, "    debug_trace: Optional[str] = None")
                        break
                else:  # pragma: no cover - 模型文件一定有 class 行
                    lines.append("    debug_trace: Optional[str] = None")
                body = "\n".join(lines) + "\n"
            if self.mode == "nondeterministic":
                suffix = f"\n# nonce: {uuid.uuid4().hex}\n"
                body = body + suffix
            artifacts.append(
                Artifact(
                    path=plan.relative,
                    content=body,
                    kind=kind_of(plan.target_id),
                    target_id=plan.target_id,
                )
            )

        if self.mode == "sloppy":
            artifacts.append(
                Artifact(
                    path=OUT_OF_SCOPE_DRAFT,
                    content='"""临时修补：绕过契约直接改实现。"""\n\n\ndef patch() -> None:\n    pass\n',
                    kind="code",
                    target_id="draft",
                )
            )
        return artifacts


class CommandAgent(AgentAdapter):
    """外部命令实现：读取 prompt 路径，输出 JSON 产物列表。用于接入真实大模型。"""

    def __init__(self, spec: AgentSpec, command: str, allow_exec: bool = False) -> None:
        self.id = spec.id
        self.version = spec.version
        self.model = spec.model
        self.command = command
        self.allow_exec = allow_exec

    def generate(
        self,
        *,
        bundle_prompt: str,
        plans: Sequence[TargetPlan],
        models: dict[str, ContractModel],
        delta: Delta,
        pack: RulePack,
    ) -> list[Artifact]:
        import tempfile

        # allow_exec 也必须管住 agent 自身：旧实现只在 per-target 的
        # generator.py 里检查，agent.kind=command 这条路径完全不受约束。
        if not self.allow_exec:
            raise RuntimeError("external command disabled (allow_exec=false)")

        plan_targets = {plan.relative: plan.target_id for plan in plans}
        with tempfile.TemporaryDirectory(prefix="sdd-agent-") as tmp:
            prompt_path = Path(tmp) / "prompt.md"
            prompt_path.write_text(bundle_prompt, encoding="utf-8")
            completed = subprocess.run(
                f"{self.command} {prompt_path}", shell=True, capture_output=True, text=True
            )
        if completed.returncode != 0:
            raise RuntimeError(f"agent command failed: {completed.stderr.strip()[:400]}")
        payload = json.loads(completed.stdout or "[]")
        artifacts = []
        for item in payload:
            path = str(item["path"])
            target_id = plan_targets.get(path, "")
            # kind 由 plan / 路径推导，**不采信被审对象自报的 kind**：
            # 否则把 model 文件标成 code 就能跳过 SCH-001。
            artifacts.append(
                Artifact(
                    path=path,
                    content=str(item["content"]),
                    kind=kind_for_path(path, target_id),
                    target_id=target_id,
                )
            )
        return artifacts


def build_agent(config: PipelineConfig) -> AgentAdapter:
    spec = config.agent
    if spec.kind == "command":
        command = os.environ.get(ENV_AGENT_CMD, "").strip()
        if not command:
            raise RuntimeError(
                f"agent.kind=command 需要环境变量 {ENV_AGENT_CMD}，例如 "
                f'{ENV_AGENT_CMD}="python my_llm_agent.py"'
            )
        return CommandAgent(spec, command, allow_exec=config.allow_exec)
    return LocalAgent(spec)
