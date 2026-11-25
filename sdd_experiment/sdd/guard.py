"""生成后审计：把规则包作用到真实产物上，输出违规清单与可直接回灌给 Agent 的修复指令。

与 check 的分工：
- check 看「规格之间的语义差」，判定的是契约层面的破坏性变更；
- guard 看「产物是否合规」，判定的是生成行为有没有越界、有没有幻觉、是否可复现。

两者都输出 JSON，都不调用模型，都能以退出码驱动 CI 或 Agent 自循环。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

from .agent import Artifact, kind_for_path
from .config import PipelineConfig
from .contract import ContractModel
from .delta import Delta
from .impact import TargetPlan
from .rules import RulePack, Violation, evaluate, summarize_violations
from .utils import fingerprint

TEST_DEF_RE = re.compile(r"^def (test_[A-Za-z0-9_]+)\s*\(", re.MULTILINE)
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".git", ".sdd"}


@dataclass
class GuardReport:
    violations: list[Violation]
    artifacts: list[Artifact]
    checks: int

    @property
    def blocking(self) -> list[Violation]:
        return [v for v in self.violations if v.blocking]

    @property
    def gate(self) -> str:
        summary = summarize_violations(self.violations)
        return str(summary["gate"])

    def repairs(self) -> list[dict[str, Any]]:
        """去重后的修复指令：Agent 可以直接按顺序执行，不必解析自然语言叙述。"""
        seen: set[tuple[str, str]] = set()
        out: list[dict[str, Any]] = []
        for violation in self.violations:
            key = (violation.rule_id, str(violation.fix.get("action", "")))
            if key in seen:
                continue
            seen.add(key)
            out.append(
                {
                    "rule_id": violation.rule_id,
                    "action": violation.fix.get("action", ""),
                    "hint": violation.fix.get("hint", ""),
                    "subjects": [
                        v.subject for v in self.violations if v.rule_id == violation.rule_id
                    ],
                }
            )
        return out

    def as_dict(self) -> dict[str, Any]:
        return {
            "gate": self.gate,
            "summary": summarize_violations(self.violations),
            "checks": self.checks,
            "artifacts": [a.as_dict() for a in self.artifacts],
            "violations": [v.as_dict() for v in self.violations],
            "repairs": self.repairs(),
        }

    def exit_code(self) -> int:
        return 3 if self.blocking else 0


def model_fields(
    models: dict[str, ContractModel], plans: Sequence[TargetPlan]
) -> dict[str, dict[str, Any]]:
    """抽出每个模型文件应当包含的字段集合，供 schema 严格性规则比对。"""
    out: dict[str, dict[str, Any]] = {}
    for plan in plans:
        if plan.target_id != "schema_model":
            continue
        model = models.get(plan.values.get("contract_id", ""))
        if model is None:
            continue
        schema = model.schemas.get(plan.values.get("schema_name", "")) or {}
        props = schema.get("properties") or {}
        out[plan.relative] = {
            "declared": sorted(props),
            "required": sorted(schema.get("required") or []),
        }
    return out


def collect_test_names(artifacts: Iterable[Artifact]) -> set[str]:
    names: set[str] = set()
    for artifact in artifacts:
        if artifact.kind == "test":
            names.update(TEST_DEF_RE.findall(artifact.content))
    return names


def _plan_roots(plans: Sequence[TargetPlan]) -> list[str]:
    roots: list[str] = []
    for plan in plans:
        head = plan.relative.split("/", 1)[0]
        if "/" in plan.relative and head not in roots:
            roots.append(head)
    return roots


def read_artifacts_from_disk(
    config: PipelineConfig, plans: Sequence[TargetPlan], extra_paths: Sequence[str] = ()
) -> list[Artifact]:
    """按影响集与目录根扫描真实文件，用于审计 Agent 交付后的工作区状态。"""
    by_path = {plan.relative: plan.target_id for plan in plans}
    seen: set[str] = set()
    artifacts: list[Artifact] = []

    def add(relative: str, target_id: str) -> None:
        if relative in seen:
            return
        path = config.root / relative
        if not path.is_file():
            return
        try:
            content = path.read_text(encoding="utf-8")
        except OSError:  # pragma: no cover - 权限等异常
            return
        seen.add(relative)
        artifacts.append(
            Artifact(path=relative, content=content,
                     kind=kind_for_path(relative, target_id), target_id=target_id)
        )

    for plan in plans:
        add(plan.relative, plan.target_id)

    for root in _plan_roots(plans):
        base = config.root / root
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            if SKIP_DIRS & set(path.parts):
                continue
            relative = path.relative_to(config.root).as_posix()
            add(relative, by_path.get(relative, ""))

    for relative in extra_paths:
        add(relative, by_path.get(relative, ""))

    return artifacts


def run_guards(
    artifacts: Sequence[Artifact],
    *,
    plans: Sequence[TargetPlan],
    delta: Delta,
    changes: Sequence[Any],
    bundle: dict[str, Any] | None,
    pack: RulePack,
    models: dict[str, ContractModel],
    config: PipelineConfig,
    generator: dict[str, str] | None = None,
    baseline_generator: dict[str, str] | None = None,
    rerun_fingerprints: dict[str, str] | None = None,
) -> GuardReport:
    current_fp = {a.path: fingerprint(a.content) for a in artifacts}
    ctx: dict[str, Any] = {
        "artifacts": [{"path": a.path, "content": a.content, "kind": a.kind} for a in artifacts],
        "plans": [{"path": p.relative, "target": p.target_id} for p in plans],
        "allow": list(pack.scope_allow),
        "deny": list(pack.scope_deny),
        "bundle": bundle or {},
        "delta": delta.as_dict(),
        "changes": [
            {"target": c.target, "kind": c.kind, "level": c.level} for c in changes
        ],
        "model_fields": model_fields(models, plans),
        "generator": generator or config.agent.as_identity(),
        "baseline_generator": baseline_generator,
        "fingerprints": current_fp,
        "rerun_fingerprints": rerun_fingerprints or {},
        "test_names": sorted(collect_test_names(artifacts)),
    }
    violations = evaluate(pack, ctx)
    return GuardReport(violations=violations, artifacts=list(artifacts), checks=len(pack.rules))
