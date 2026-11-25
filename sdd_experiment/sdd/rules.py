"""机器可执行的规则引擎：规则来自 policy/rules.json，求值完全确定性，输出结构化违规与修复指令。

设计要点：
1. 规则不是文档，是数据：id / kind / severity / params / fix 全部可被程序读取。
2. 求值不调用任何模型：同样的输入永远得到同样的结论，可审计、可复现。
3. 违规输出面向消费方是 Agent，而不只是人：每条违规都带 action + hint 形式的修复指令。

ctx 约定（由 guard.py 装配，键全部为普通 JSON 结构，便于单独测试）：
    artifacts / plans / allow / deny / bundle / delta / changes /
    model_fields / generator / baseline_generator / fingerprints / rerun_fingerprints / test_names
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator

from .utils import read_json
from .delta import test_name_for

BLOCK = "block"
WARN = "warn"
PROVENANCE_MARKER = "SDD-PROVENANCE:"

DELTA_CHANGES = ("added", "modified", "removed")


def match_glob(path: str, pattern: str) -> bool:
    """简化 glob：`**` 跨目录，`*` 不跨目录，`?` 单字符。

    与 fnmatch 的差别是有意为之——`*.md` 只应命中根目录文件，不应命中 `docs/x.md`，
    否则写作用域规则会因为通配过宽而形同虚设。
    """
    if pattern in ("**", "*"):
        return True if pattern == "**" else "/" not in path
    parts: list[str] = ["^"]
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "*":
            if pattern[i : i + 2] == "**":
                parts.append(".*")
                i += 2
                if i < len(pattern) and pattern[i] == "/":
                    i += 1
                continue
            parts.append("[^/]*")
        elif ch == "?":
            parts.append("[^/]")
        else:
            parts.append(re.escape(ch))
        i += 1
    parts.append("$")
    return re.match("".join(parts), path) is not None


@dataclass(frozen=True)
class Rule:
    id: str
    kind: str
    severity: str
    params: dict[str, Any]
    fix: dict[str, Any]
    title: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "severity": self.severity,
            "title": self.title,
            "params": self.params,
            "fix": self.fix,
        }


@dataclass(frozen=True)
class RulePack:
    version: int
    profile: str
    rules: tuple[Rule, ...]
    scope_allow: tuple[str, ...]
    scope_deny: tuple[str, ...]
    budget: dict[str, int]

    @property
    def blocking_ids(self) -> list[str]:
        return [r.id for r in self.rules if r.severity == BLOCK]

    def by_id(self, rule_id: str) -> Rule | None:
        return next((r for r in self.rules if r.id == rule_id), None)

    def prompt_lines(self) -> list[str]:
        """把规则压成极简指令行，供上下文装配使用（不是给人读的说明书）。"""
        lines = []
        for rule in self.rules:
            hint = str(rule.fix.get("hint", ""))
            lines.append(f"- [{rule.id}] ({rule.severity}) {rule.title}: {hint}")
        return lines

    @classmethod
    def load(cls, path: Path) -> "RulePack":
        raw: dict[str, Any] = read_json(path)
        if raw.get("version") != 1:
            raise ValueError(f"Unsupported rule pack version: {raw.get('version')!r}")
        rules = tuple(
            Rule(
                id=item["id"],
                kind=item["kind"],
                severity=item.get("severity", BLOCK),
                params=dict(item.get("params", {})),
                fix=dict(item.get("fix", {})),
                title=item.get("title", ""),
            )
            for item in raw.get("rules", [])
        )
        if not rules:
            raise ValueError("Rule pack must declare at least one rule")
        scope = raw.get("scope", {}) or {}
        return cls(
            version=1,
            profile=str(raw.get("profile", "default")),
            rules=rules,
            scope_allow=tuple(scope.get("allow", ["**"])),
            scope_deny=tuple(scope.get("deny", [])),
            budget={k: int(v) for k, v in (raw.get("budget") or {}).items()},
        )


@dataclass
class Violation:
    rule_id: str
    kind: str
    severity: str
    title: str
    message: str
    subject: str = ""
    evidence: dict[str, Any] = field(default_factory=dict)
    fix: dict[str, Any] = field(default_factory=dict)

    @property
    def blocking(self) -> bool:
        return self.severity == BLOCK

    def as_dict(self) -> dict[str, Any]:
        action = str(self.fix.get("action", ""))
        hint = str(self.fix.get("hint", ""))
        return {
            "rule_id": self.rule_id,
            "kind": self.kind,
            "severity": self.severity,
            "title": self.title,
            "subject": self.subject,
            "message": self.message,
            "evidence": self.evidence,
            "fix": {"action": action, "hint": hint},
            "instruction": f"{action}: {hint}".strip(": "),
        }


Findings = list[tuple[str, str, dict[str, Any]]]


def _context_budget(rule: Rule, ctx: dict[str, Any]) -> Findings:
    limit = int(rule.params.get("max_chars", 0) or 0)
    used = int((ctx.get("bundle") or {}).get("chars", 0))
    if not limit or used <= limit:
        return []
    sections = sorted(
        (ctx.get("bundle") or {}).get("sections", []), key=lambda s: -int(s.get("chars", 0))
    )[:3]
    return [
        (
            "context",
            f"上下文 {used} 字符，超出预算 {limit}",
            {"used": used, "limit": limit, "over_by": used - limit, "largest": sections},
        )
    ]


def _write_scope(rule: Rule, ctx: dict[str, Any]) -> Findings:
    allow = list(ctx.get("allow") or ["**"])
    deny = list(ctx.get("deny") or [])
    planned = {str(p.get("path")) for p in ctx.get("plans", [])}
    require_in_plan = bool(rule.params.get("require_in_plan", True))
    out: Findings = []
    for artifact in ctx.get("artifacts", []):
        path = str(artifact.get("path", ""))
        if not path:
            continue
        hits = [p for p in deny if match_glob(path, p)]
        if hits:
            out.append((path, f"命中禁止写入的路径规则 {hits[0]}", {"pattern": hits[0]}))
            continue
        if not any(match_glob(path, pattern) for pattern in allow):
            out.append((path, "不在允许写入的作用域内", {"allow": allow}))
            continue
        if require_in_plan and path not in planned:
            out.append(
                (path, "不在本次影响集内，属于越界修改", {"planned": sorted(planned)})
            )
    return out


def _provenance(rule: Rule, ctx: dict[str, Any]) -> Findings:
    marker = str(rule.params.get("marker", PROVENANCE_MARKER))
    head = int(rule.params.get("head_chars", 600))
    out: Findings = []
    for artifact in ctx.get("artifacts", []):
        path = str(artifact.get("path", ""))
        content = str(artifact.get("content", ""))
        head_text = content[:head]
        if marker not in head_text:
            out.append((path, "缺少生成溯源标记", {"marker": marker}))
            continue
        line = next((ln for ln in head_text.splitlines() if marker in ln), "")
        missing = [key for key in ("delta=", "generator=") if key not in line]
        if missing:
            out.append((path, "溯源标记缺少字段", {"line": line.strip(), "missing": missing}))
    return out


_FIELD_RE = re.compile(r"^    ([A-Za-z_][A-Za-z0-9_]*)\s*:", re.MULTILINE)


def _schema_strict(rule: Rule, ctx: dict[str, Any]) -> Findings:
    model_fields: dict[str, dict[str, Any]] = ctx.get("model_fields") or {}
    forbid_extra = bool(rule.params.get("forbid_extra_fields", True))
    forbid_missing = bool(rule.params.get("forbid_missing_required", True))
    out: Findings = []
    for artifact in ctx.get("artifacts", []):
        if artifact.get("kind") != "model":
            continue
        path = str(artifact.get("path", ""))
        spec = model_fields.get(path)
        if not spec:
            continue
        declared = set(spec.get("declared", []))
        required = set(spec.get("required", []))
        present = set(_FIELD_RE.findall(str(artifact.get("content", ""))))
        if forbid_extra:
            for name in sorted(present - declared):
                out.append(
                    (path, f"契约未声明的字段 {name}（疑似模型自行补齐）", {"field": name})
                )
        if forbid_missing:
            for name in sorted(required - present):
                out.append((path, f"缺少契约要求的必填字段 {name}", {"field": name}))
    return out


def _acceptance_cases(delta: dict[str, Any]) -> Iterator[tuple[str, dict[str, Any]]]:
    for op in delta.get("operations", []):
        for case in op.get("acceptance", []):
            yield str(op.get("operation", "")), case


def _negative_acceptance(rule: Rule, ctx: dict[str, Any]) -> Findings:
    minimum = int(rule.params.get("min_negative_cases", 1))
    out: Findings = []
    for op in (ctx.get("delta") or {}).get("operations", []):
        if op.get("change") not in ("added", "modified"):
            continue
        negatives = [c for c in op.get("acceptance", []) if c.get("kind") == "negative"]
        if len(negatives) < minimum:
            out.append(
                (
                    f"operation:{op.get('operation')}",
                    f"变动的操作只有 {len(negatives)} 条负向用例，要求至少 {minimum} 条",
                    {"count": len(negatives), "required": minimum},
                )
            )
    return out


def _acceptance_coverage(rule: Rule, ctx: dict[str, Any]) -> Findings:
    prefix = str(rule.params.get("test_prefix", "test_accept_"))
    names = set(ctx.get("test_names") or [])
    out: Findings = []
    for op_name, case in _acceptance_cases(ctx.get("delta") or {}):
        case_id = str(case.get("id", ""))
        if not case_id:
            continue
        fn = test_name_for(case_id, prefix)
        if fn not in names:
            out.append(
                (
                    f"operation:{op_name}",
                    f"用例 {case_id} 没有对应的可执行测试 {fn}",
                    {"case_id": case_id, "expected_test": fn},
                )
            )
    return out


def _delta_structure(rule: Rule, ctx: dict[str, Any]) -> Findings:
    delta = ctx.get("delta") or {}
    out: Findings = []
    operations = delta.get("operations") or []
    if not operations:
        out.append((str(delta.get("id", "delta")), "增量规格没有声明任何操作", {}))
        return out
    seen_ids: set[str] = set()
    for op in operations:
        name = str(op.get("operation", ""))
        change = str(op.get("change", ""))
        if change not in DELTA_CHANGES:
            out.append(
                (f"operation:{name}", f"未定义的变更类型 {change!r}", {"allowed": list(DELTA_CHANGES)})
            )
        for case in op.get("acceptance", []):
            case_id = str(case.get("id", ""))
            if case_id in seen_ids:
                out.append((f"case:{case_id}", "用例 id 重复", {}))
            seen_ids.add(case_id)
            expect = case.get("expect")
            if not isinstance(expect, int) or expect <= 0:
                out.append(
                    (
                        f"case:{case_id}",
                        "expect 必须是正整数状态码，散文式验收无法执行",
                        {"expect": expect},
                    )
                )
            if case.get("kind") == "negative" and not str(case.get("reason", "")).strip():
                out.append((f"case:{case_id}", "负向用例必须写明拒绝理由", {}))
    return out


def _delta_covers_changes(rule: Rule, ctx: dict[str, Any]) -> Findings:
    delta = ctx.get("delta") or {}
    declared: set[str] = set()
    for op in delta.get("operations", []):
        if op.get("operation"):
            declared.add(f"operation:{op['operation']}")
        for schema in op.get("schemas", []) or []:
            declared.add(f"schema:{schema}")
    out: Findings = []
    for change in ctx.get("changes", []):
        target = str(change.get("target", ""))
        if target and target not in declared:
            out.append(
                (
                    target,
                    f"契约已变动（{change.get('kind', '')}）但 delta 未申报",
                    {"kind": change.get("kind", ""), "declared": sorted(declared)},
                )
            )
    return out


def _idempotent(rule: Rule, ctx: dict[str, Any]) -> Findings:
    current: dict[str, str] = ctx.get("fingerprints") or {}
    rerun: dict[str, str] = ctx.get("rerun_fingerprints") or {}
    if not rerun:
        return []
    out: Findings = []
    for path in sorted(set(current) | set(rerun)):
        if current.get(path) != rerun.get(path):
            out.append(
                (
                    path,
                    "同一上下文的两次生成结果不一致，生成不可复现",
                    {"first": current.get(path), "second": rerun.get(path)},
                )
            )
    return out


def _generator_drift(rule: Rule, ctx: dict[str, Any]) -> Findings:
    current = ctx.get("generator") or {}
    baseline = ctx.get("baseline_generator") or {}
    if not baseline:
        return []
    if (current.get("id"), current.get("version")) == (baseline.get("id"), baseline.get("version")):
        return []
    return [
        (
            "generator",
            "生成者身份已变化，本次产物不应用于判定契约语义变更",
            {"current": current, "baseline": baseline},
        )
    ]


EVALUATORS: dict[str, Callable[[Rule, dict[str, Any]], Findings]] = {
    "context_budget": _context_budget,
    "write_scope": _write_scope,
    "provenance_required": _provenance,
    "schema_strict": _schema_strict,
    "negative_acceptance": _negative_acceptance,
    "acceptance_coverage": _acceptance_coverage,
    "delta_structure": _delta_structure,
    "delta_covers_changes": _delta_covers_changes,
    "idempotent_generation": _idempotent,
    "generator_drift": _generator_drift,
}


def evaluate(pack: RulePack, ctx: dict[str, Any]) -> list[Violation]:
    """对上下文求值整包规则，返回结构化违规清单（顺序稳定）。"""
    violations: list[Violation] = []
    for rule in pack.rules:
        evaluator = EVALUATORS.get(rule.kind)
        if evaluator is None:
            violations.append(
                Violation(
                    rule_id=rule.id,
                    kind=rule.kind,
                    severity=WARN,
                    title=rule.title,
                    message=f"规则类型 {rule.kind!r} 没有对应求值器",
                    subject="policy",
                    fix={"action": "fix_rule_pack", "hint": "在 rules.EVALUATORS 注册求值器"},
                )
            )
            continue
        for subject, message, evidence in evaluator(rule, ctx):
            violations.append(
                Violation(
                    rule_id=rule.id,
                    kind=rule.kind,
                    severity=rule.severity,
                    title=rule.title,
                    message=message,
                    subject=subject,
                    evidence=evidence,
                    fix=rule.fix,
                )
            )
    return violations


def summarize_violations(violations: list[Violation]) -> dict[str, Any]:
    blocking = [v for v in violations if v.blocking]
    by_rule: dict[str, int] = {}
    for v in violations:
        by_rule[v.rule_id] = by_rule.get(v.rule_id, 0) + 1
    return {
        "total": len(violations),
        "blocking": len(blocking),
        "warnings": len(violations) - len(blocking),
        "by_rule": by_rule,
        "gate": "BLOCKED" if blocking else ("PASS (warnings)" if violations else "PASS"),
    }
