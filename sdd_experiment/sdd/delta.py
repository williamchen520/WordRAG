"""机器可读的增量规格：把“这次改什么、怎样算改对”写成可执行数据，而不是散文描述。

delta 是 Agent 唯一被允许据以实现的需求来源。它同时承担三件事：
1. 申报变更范围（哪些操作、哪些模型），供 DELTA-002 校验“契约变动必须申报”；
2. 携带可执行验收用例（expect 必须是状态码），供 ACC-001 校验负向路径；
3. 提供用例 id，供 ACC-002 校验“每条用例都有同名测试函数”，形成规格到测试的机械追踪链。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from .utils import fingerprint, read_json

CHANGE_KINDS = ("added", "modified", "removed")
CASE_KINDS = ("positive", "negative")


def test_name_for(case_id: str, prefix: str = "test_accept_") -> str:
    """用例 id → 测试函数名（**唯一实现**）。

    只保留 ASCII 字母数字/下划线，其余一律替换成 `_`。生成器与
    ACC-002 门禁必须用同一个函数：旧版生成器用 `isalnum()`（允许中文）、
    门禁用 `[^A-Za-z0-9_]`，中文 id 会生成 `test_accept_用例_1` 而门禁找
    `test_accept____1`，误报「用例没有对应测试」。
    """
    safe = "".join(
        ch if (ch.isascii() and (ch.isalnum() or ch == "_")) else "_"
        for ch in str(case_id)
    )
    return prefix + safe


@dataclass(frozen=True)
class AcceptanceCase:
    id: str
    kind: str
    input: dict[str, Any]
    expect: int
    reason: str = ""

    def test_name(self, prefix: str = "test_accept_") -> str:
        return test_name_for(self.id, prefix)

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "input": self.input,
            "expect": self.expect,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class DeltaOperation:
    operation: str
    change: str
    schemas: tuple[str, ...] = ()
    acceptance: tuple[AcceptanceCase, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "operation": self.operation,
            "change": self.change,
            "schemas": list(self.schemas),
            "acceptance": [c.as_dict() for c in self.acceptance],
        }


@dataclass(frozen=True)
class Delta:
    id: str
    title: str
    contract: str | None
    operations: tuple[DeltaOperation, ...]
    notes: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "contract": self.contract,
            "notes": self.notes,
            "operations": [op.as_dict() for op in self.operations],
        }

    def digest(self) -> str:
        """delta 的语义指纹，写进溯源标记，用于追溯产物来自哪一版规格。"""
        return fingerprint(self.as_dict())[:12]

    def targets(self) -> list[str]:
        """delta 申报的影响目标，格式与 impact 的 match 语法一致。"""
        out: list[str] = []
        for op in self.operations:
            out.append(f"operation:{op.operation}")
            out.extend(f"schema:{name}" for name in op.schemas)
        return sorted(set(out))

    def cases(self) -> Iterable[tuple[DeltaOperation, AcceptanceCase]]:
        for op in self.operations:
            for case in op.acceptance:
                yield op, case

    def operations_of(self, contract_id: str) -> tuple[DeltaOperation, ...]:
        if self.contract and self.contract != contract_id:
            return ()
        return self.operations


def _parse_cases(raw: Any) -> tuple[AcceptanceCase, ...]:
    """兼容两种写法：{positive: [...], negative: [...]} 或带 kind 的扁平列表。"""
    cases: list[AcceptanceCase] = []
    if isinstance(raw, dict):
        for kind in CASE_KINDS:
            for item in raw.get(kind, []) or []:
                cases.append(_parse_case(item, kind))
    elif isinstance(raw, list):
        for item in raw:
            cases.append(_parse_case(item, str(item.get("kind", "positive"))))
    return tuple(cases)


def _parse_case(item: dict[str, Any], kind: str) -> AcceptanceCase:
    expect = item.get("expect", item.get("status"))
    try:
        expect_int = int(expect)
    except (TypeError, ValueError):
        expect_int = 0
    return AcceptanceCase(
        id=str(item.get("id") or "case"),
        kind=str(item.get("kind") or kind),
        input=dict(item.get("input") or {}),
        expect=expect_int,
        reason=str(item.get("reason") or ""),
    )


def load_delta(path: Path) -> Delta:
    raw: dict[str, Any] = read_json(path)
    operations = tuple(
        DeltaOperation(
            operation=str(item["operation"]),
            change=str(item.get("change", "modified")),
            schemas=tuple(str(s) for s in item.get("schemas", []) or []),
            acceptance=_parse_cases(item.get("acceptance")),
        )
        for item in raw.get("operations", [])
    )
    if not operations:
        raise ValueError(f"Delta at {path} declares no operations")
    return Delta(
        id=str(raw.get("id") or path.stem),
        title=str(raw.get("title") or ""),
        contract=raw.get("contract"),
        operations=operations,
        notes=str(raw.get("notes") or ""),
    )


def empty_delta() -> Delta:
    return Delta(id="delta-none", title="无增量", contract=None, operations=())


def case_index(delta: Delta) -> dict[str, dict[str, Any]]:
    return {
        case.id: {"operation": op.operation, "kind": case.kind, "expect": case.expect}
        for op, case in delta.cases()
    }


def field_declarations(delta: Delta) -> dict[str, Any]:
    """把 delta 里声明的字段需求抽出来，供后续与契约实际状态比对（预留扩展点）。"""
    declared: dict[str, list[str]] = {}
    for op in delta.operations:
        for name in op.schemas:
            declared.setdefault(name, [])
    return declared
