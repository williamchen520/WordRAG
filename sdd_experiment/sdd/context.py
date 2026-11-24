"""上下文装配：把 delta 切成 Agent 真正需要的那一段，而不是把整个仓库塞进去。

人类读规格可以跳读、可以靠默契补背景；模型不行——它只能看到被装配进上下文的内容，
而上下文越长越不准。所以装配是有预算、有优先级、可裁剪的工程动作，不是「把文件拼起来」。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .config import PipelineConfig
from .contract import ContractModel
from .delta import Delta
from .impact import TargetPlan
from .rules import RulePack
from .utils import write_json, write_text

DEFAULT_LIMIT = 7000
EXISTING_FILE_CHARS = 700


@dataclass
class Section:
    name: str
    content: str
    droppable: bool = False


@dataclass
class ContextBundle:
    delta_id: str
    sections: tuple[Section, ...]
    limit: int
    chars: int
    token_estimate: int
    truncated: tuple[str, ...]
    prompt: str

    def as_dict(self, include_content: bool = False) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "delta_id": self.delta_id,
            "chars": self.chars,
            "limit": self.limit,
            "token_estimate": self.token_estimate,
            "truncated": list(self.truncated),
            "sections": [
                {
                    "name": s.name,
                    "chars": len(s.content),
                    **({"content": s.content} if include_content else {}),
                }
                for s in self.sections
            ],
        }
        return payload


def _contract_slice(
    delta: Delta, models: dict[str, ContractModel]
) -> str:
    """只切出 delta 提到的操作与模型，未提及的契约部分不进上下文。"""
    payload: dict[str, Any] = {}
    for contract_id, model in models.items():
        ops = delta.operations_of(contract_id)
        if not ops:
            continue
        entry: dict[str, Any] = {"operations": {}, "schemas": {}}
        for op in ops:
            if op.operation in model.operations:
                entry["operations"][op.operation] = model.operations[op.operation]
            for schema in op.schemas:
                if schema in model.schemas:
                    entry["schemas"][schema] = model.schemas[schema]
        if entry["operations"] or entry["schemas"]:
            payload[contract_id] = entry
    return json.dumps(payload, indent=2, ensure_ascii=False)


def _acceptance_section(delta: Delta) -> str:
    lines = ["| case | 操作 | 类型 | expect | 理由 |", "| --- | --- | --- | --- | --- |"]
    for op, case in delta.cases():
        lines.append(
            f"| {case.id} | {op.operation} | {case.kind} | {case.expect} | {case.reason or '-'} |"
        )
    return "\n".join(lines)


def _existing_section(plans: Iterable[TargetPlan]) -> str:
    chunks: list[str] = []
    for plan in plans:
        if not plan.path.exists():
            continue
        try:
            text = plan.path.read_text(encoding="utf-8")
        except OSError:  # pragma: no cover - 文件被占用等异常
            continue
        if len(text) > EXISTING_FILE_CHARS:
            text = text[:EXISTING_FILE_CHARS] + "\n... <已截断>"
        chunks.append(f"### {plan.relative}\n```\n{text.rstrip()}\n```")
        if len(chunks) >= 3:
            break
    return "\n\n".join(chunks)


def _scope_section(plans: Iterable[TargetPlan], pack: RulePack) -> str:
    lines = ["允许写入：", *[f"- {pattern}" for pattern in pack.scope_allow]]
    lines += ["", "禁止写入：", *[f"- {pattern}" for pattern in pack.scope_deny]]
    lines += ["", "本次影响集（只允许改这些文件）："]
    lines += [f"- {plan.relative}" for plan in plans] or ["- （空）"]
    return "\n".join(lines)


def _render_prompt(bundle_sections: Iterable[Section], delta: Delta) -> str:
    parts = [
        f"# 增量实现任务 {delta.id}",
        "",
        f"> {delta.title}" if delta.title else "",
        "",
        "只有满足下列结构化验收用例的实现才算完成；规则由机器求值，违反即阻断。",
        "",
    ]
    for section in bundle_sections:
        parts.extend([f"## {section.name}", "", section.content.rstrip(), ""])
    return "\n".join(parts)


def _measure(sections: Iterable[Section]) -> int:
    return sum(len(s.name) + len(s.content) + 8 for s in sections)


def build_bundle(
    delta: Delta,
    changes: list[Any],
    models: dict[str, ContractModel],
    plans: list[TargetPlan],
    pack: RulePack,
    *,
    limit: int | None = None,
) -> ContextBundle:
    budget = int(limit or pack.budget.get("max_context_chars", DEFAULT_LIMIT))
    change_lines = [
        f"- {c.target}: {c.level}/{c.kind} — {c.detail}" for c in changes
    ] or ["- 无（契约与基线一致）"]

    sections: list[Section] = [
        Section("规则（违反即阻断）", "\n".join(pack.prompt_lines())),
        Section("写作用域", _scope_section(plans, pack)),
        Section("契约变更", "\n".join(change_lines)),
        Section("增量规格", json.dumps(delta.as_dict(), indent=2, ensure_ascii=False)),
        Section("契约切片", _contract_slice(delta, models)),
        Section("验收用例", _acceptance_section(delta)),
        Section("现有产物", _existing_section(plans), droppable=True),
    ]

    truncated: list[str] = []
    current = list(sections)
    for section in list(current):
        if _measure(current) <= budget:
            break
        if section.droppable and section in current:
            current.remove(section)
            truncated.append(section.name)

    if _measure(current) > budget:
        for section in current:
            if section.name != "契约切片":
                continue
            overflow = _measure(current) - budget
            keep = max(0, len(section.content) - overflow - 200)
            if keep < len(section.content):
                section.content = section.content[:keep] + "\n... <因预算截断>"
                truncated.append("契约切片(部分)")
            break

    prompt = _render_prompt(current, delta)
    return ContextBundle(
        delta_id=delta.id,
        sections=tuple(current),
        limit=budget,
        chars=_measure(current),
        token_estimate=max(1, _measure(current) // 3),
        truncated=tuple(truncated),
        prompt=prompt,
    )


def write_bundle(config: PipelineConfig, bundle: ContextBundle) -> tuple[Path, Path]:
    json_path = config.context_dir / "context.json"
    prompt_path = config.context_dir / "prompt.md"
    write_json(json_path, bundle.as_dict(include_content=True))
    write_text(prompt_path, bundle.prompt)
    return json_path, prompt_path
