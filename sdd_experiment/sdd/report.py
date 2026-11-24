"""生成可读的 Markdown 变更报告与机器可读的 JSON 审计记录。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import PipelineConfig
from .diff import ADDITIVE, BREAKING, Change, summarize
from .generator import RegenerationResult
from .impact import TargetPlan
from .utils import write_json, write_text


def _escape(cell: Any) -> str:
    return str(cell).replace("|", "\\|").replace("\n", " ")


def _table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines.extend("| " + " | ".join(_escape(c) for c in row) + " |" for row in rows)
    return lines


def render_report(
    changes: list[Change],
    plans: list[TargetPlan],
    results: list[RegenerationResult],
    config: PipelineConfig,
    gate: str,
) -> str:
    counts = summarize(changes)
    breaking = [c for c in changes if c.level == BREAKING]
    additive = [c for c in changes if c.level == ADDITIVE]
    informational = [c for c in changes if c.level not in (BREAKING, ADDITIVE)]

    lines = [
        "# SDD 契约变更报告",
        "",
        f"- 生成时间: `{datetime.now().astimezone().isoformat(timespec='seconds')}`",
        f"- 契约数量: {len(config.contracts)}",
        f"- 变更统计: 破坏性 **{counts.get(BREAKING, 0)}** / 新增 {counts.get(ADDITIVE, 0)} / 信息 {counts.get('informational', 0)}",
        f"- 受影响目标: {len(plans)}",
        f"- 门禁结果: **{gate}**",
        "",
        "## 破坏性变更",
        "",
    ]
    if breaking:
        lines.extend(
            _table(
                ["目标", "规则", "说明", "契约"],
                [[c.target, c.kind, c.detail, c.contract_id] for c in breaking],
            )
        )
    else:
        lines.append("_无_")

    lines.extend(["", "## 新增与信息变更", ""])
    other = additive + informational
    if other:
        lines.extend(
            _table(
                ["级别", "目标", "规则", "说明"],
                [[c.level, c.target, c.kind, c.detail] for c in other],
            )
        )
    else:
        lines.append("_无_")

    lines.extend(["", "## 影响清单", ""])
    if plans:
        lines.extend(
            _table(
                ["目标文件", "生成器", "触发变更数", "主要原因"],
                [
                    [
                        p.relative,
                        p.generator or p.command or "-",
                        len(p.reasons),
                        "; ".join(c.kind for c in p.reasons[:3]),
                    ]
                    for p in plans
                ],
            )
        )
    else:
        lines.append("_无_")

    lines.extend(["", "## 再生结果", ""])
    if results:
        lines.extend(
            _table(
                ["目标文件", "状态", "详情"],
                [[r.path, r.status, r.detail] for r in results],
            )
        )
    else:
        lines.append("_无_")

    lines.append("")
    return "\n".join(lines)


def render_guard_section(report: Any) -> str:
    """规则审计段：违规清单 + 机读修复指令，便于 Agent 与 CI 同时消费。"""
    lines = [
        "",
        "## 规则审计",
        "",
        f"- 求值规则数: {report.checks}",
        f"- 结论: **{report.gate}**",
        "",
    ]
    if report.violations:
        lines.extend(
            _table(
                ["规则", "级别", "对象", "说明", "修复动作"],
                [
                    [
                        v.rule_id,
                        v.severity,
                        v.subject,
                        v.message,
                        v.fix.get("action", ""),
                    ]
                    for v in report.violations
                ],
            )
        )
        lines.extend(
            [
                "",
                "### 机读修复指令",
                "",
                "```json",
                json.dumps(report.repairs(), ensure_ascii=False, indent=2),
                "```",
            ]
        )
    else:
        lines.append("_无违规_")
    return "\n".join(lines)


def build_audit(
    changes: list[Change],
    plans: list[TargetPlan],
    results: list[RegenerationResult],
    gate: str,
) -> dict[str, Any]:
    return {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "gate": gate,
        "summary": summarize(changes),
        "changes": [c.as_dict() for c in changes],
        "impacted_targets": [p.as_dict() for p in plans],
        "regeneration": [r.as_dict() for r in results],
    }


def write_artifacts(
    config: PipelineConfig, report: str, audit: dict[str, Any]
) -> tuple[Path, Path]:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    report_path = config.reports_dir / f"change-{stamp}.md"
    audit_path = config.audit_dir / f"audit-{stamp}.json"
    write_text(report_path, report)
    write_json(audit_path, audit)

    header = "# SDD Changelog\n"
    existing = config.changelog.read_text(encoding="utf-8") if config.changelog.exists() else header
    entry = (
        f"\n## {audit['created_at']} — {audit['gate']}\n\n"
        f"- 变更: {audit['summary']}\n"
        f"- 受影响目标: {len(audit['impacted_targets'])}\n"
        f"- 报告: `{report_path.relative_to(config.root)}`\n"
    )
    write_text(config.changelog, existing.rstrip() + "\n" + entry)
    return report_path, audit_path


def latest_report(config: PipelineConfig) -> Path | None:
    if not config.reports_dir.exists():
        return None
    reports = sorted(config.reports_dir.glob("change-*.md"))
    return reports[-1] if reports else None
