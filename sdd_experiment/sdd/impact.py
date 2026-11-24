"""把语义变更解析为需要再生的具体代码、测试与文档目标。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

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


def analyze_impact(changes: list[Change], config: PipelineConfig) -> list[TargetPlan]:
    specs = {spec.id: spec for spec in config.contracts}
    plans: dict[tuple[str, str], TargetPlan] = {}

    for change in changes:
        spec = specs.get(change.contract_id)
        if spec is None:
            continue
        for target in spec.targets:
            matched = _match_target(target.match, change.target)
            if matched is None:
                continue
            values: dict[str, str] = {
                **matched,
                "contract_id": change.contract_id,
                **{k: str(v) for k, v in change.context.items()},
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
            plan.reasons.append(change)

    return sorted(plans.values(), key=lambda p: p.relative)
