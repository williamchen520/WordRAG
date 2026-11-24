"""把语义变更解析为需要再生的具体代码、测试与文档目标。

除了契约 diff 推出的影响面，还会并入 delta 主动申报的目标——因为「需求要求生成什么」
和「契约上恰好变了什么」并不总是同一集合，只按 diff 推会漏掉验收测试这类目标。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from .config import PipelineConfig, TargetSpec
from .diff import Change


class _Values(dict[str, str]):
    def __missing__(self, key: str) -> str:  # pragma: no cover - defensive
        return ""


@dataclass
class TargetPlan:
    target_id: str
    relative: str
    path: Path
    generator: str | None
    command: str | None
    values: dict[str, str]
    reasons: list[Change] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "target": self.target_id,
            "path": self.relative,
            "generator": self.generator,
            "reason_count": len(self.reasons),
            "reasons": [c.as_dict() for c in self.reasons],
        }


def _format(template: str, values: dict[str, str]) -> str:
    return template.format_map(_Values(values))


def _match_target(match: str, change_target: str) -> dict[str, str] | None:
    """Return placeholder values when a change matches a target rule."""
    if match in ("*", "contract"):
        return {}
    if "{" not in match:
        return {} if match == change_target else None
    prefix, _, placeholder = match.partition(":")
    if not placeholder or not change_target.startswith(f"{prefix}:"):
        return None
    name = change_target.split(":", 1)[1]
    return {placeholder.strip("{}"): name}


def analyze_impact(
    changes: list[Change],
    config: PipelineConfig,
    extra_targets: Sequence[tuple[str, str]] = (),
) -> list[TargetPlan]:
    """changes 推出影响面；extra_targets 是 (目标标识, 契约 id) 形式的主动申报目标。"""
    specs = {spec.id: spec for spec in config.contracts}
    plans: dict[tuple[str, str], TargetPlan] = {}

    def place(change_target: str, contract_id: str, reason: Change | None) -> None:
        spec = specs.get(contract_id)
        if spec is None:
            return
        for target in spec.targets:
            matched = _match_target(target.match, change_target)
            if matched is None:
                continue
            values: dict[str, str] = {
                **matched,
                "contract_id": contract_id,
                **({k: str(v) for k, v in reason.context.items()} if reason else {}),
            }
            relative = _format(target.path, values)
            command = _format(target.command, values) if target.command else None
            key = (target.id, relative)
            plan = plans.get(key)
            if plan is None:
                plan = TargetPlan(
                    target_id=target.id,
                    relative=relative,
                    path=config.root / relative,
                    generator=target.generator,
                    command=command,
                    values=values,
                )
                plans[key] = plan
            if reason is not None:
                plan.reasons.append(reason)

    for change in changes:
        place(change.target, change.contract_id, change)
    for target_str, contract_id in extra_targets:
        place(target_str, contract_id, None)

    return sorted(plans.values(), key=lambda p: p.relative)


def delta_targets(delta: Any, config: PipelineConfig) -> list[tuple[str, str]]:
    """把 delta 申报的目标转成影响分析可消费的形式。"""
    default_contract = delta.contract or (config.contracts[0].id if config.contracts else "")
    return [(target, default_contract) for target in delta.targets()]
