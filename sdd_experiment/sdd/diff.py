"""契约相对基线快照的语义差异分析，区分破坏性、新增与信息级变更。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from .contract import ContractModel
from .utils import canonical_json

BREAKING = "breaking"
ADDITIVE = "additive"
INFO = "informational"


@dataclass
class Change:
    level: str
    kind: str
    target: str
    detail: str
    contract_id: str
    before: Any = None
    after: Any = None
    context: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "level": self.level,
            "kind": self.kind,
            "target": self.target,
            "detail": self.detail,
            "contract_id": self.contract_id,
            "context": self.context,
        }


def _schema_ref(schema: dict[str, Any]) -> str:
    return str(schema.get("$ref") or schema.get("type") or "any")


def _compare_schema(
    before: dict[str, Any] | None, after: dict[str, Any] | None, label: str
) -> list[tuple[str, str, str, Any, Any]]:
    """Compare two normalised schema fragments.

    Returns tuples of (level, kind, detail, before_value, after_value).
    """
    b = before or {}
    a = after or {}
    found: list[tuple[str, str, str, Any, Any]] = []

    def emit(level: str, kind: str, detail: str, bv: Any = None, av: Any = None) -> None:
        found.append((level, kind, detail, bv, av))

    if b.get("$ref") or a.get("$ref"):
        if b.get("$ref") != a.get("$ref"):
            emit(
                BREAKING,
                "schema.ref_changed",
                f"{label}: 引用从 {b.get('$ref')} 变为 {a.get('$ref')}",
                b.get("$ref"),
                a.get("$ref"),
            )
    else:
        if b.get("type") != a.get("type"):
            emit(
                BREAKING,
                "schema.type_changed",
                f"{label}: 类型从 {b.get('type')} 变为 {a.get('type')}",
                b.get("type"),
                a.get("type"),
            )
        if b.get("format") != a.get("format"):
            emit(
                BREAKING,
                "schema.format_changed",
                f"{label}: format 从 {b.get('format')} 变为 {a.get('format')}",
                b.get("format"),
                a.get("format"),
            )

    b_enum = set(b.get("enum") or [])
    a_enum = set(a.get("enum") or [])
    b_has_enum = "enum" in b
    a_has_enum = "enum" in a
    if a_has_enum and not b_has_enum:
        # 从「无枚举」到「有枚举」是**收窄**：以前什么字符串都收，现在只收白名单。
        emit(
            BREAKING,
            "schema.enum_added",
            f"{label}: 新增枚举约束（值域收窄）",
            None,
            sorted(a_enum),
        )
    elif b_has_enum and not a_has_enum:
        emit(
            ADDITIVE,
            "schema.enum_removed",
            f"{label}: 移除枚举约束（值域放宽）",
            sorted(b_enum),
            None,
        )
    else:
        removed_enum = b_enum - a_enum
        added_enum = a_enum - b_enum
        if removed_enum:
            emit(
                BREAKING,
                "schema.enum_value_removed",
                f"{label}: 枚举值移除 {sorted(removed_enum)}",
                sorted(removed_enum),
                None,
            )
        if added_enum:
            emit(
                ADDITIVE,
                "schema.enum_value_added",
                f"{label}: 枚举值新增 {sorted(added_enum)}",
                None,
                sorted(added_enum),
            )

    b_req = set(b.get("required") or [])
    a_req = set(a.get("required") or [])
    added_req = a_req - b_req
    removed_req = b_req - a_req
    if added_req:
        emit(
            BREAKING,
            "schema.required_added",
            f"{label}: 新增必填字段 {sorted(added_req)}",
            None,
            sorted(added_req),
        )
    if removed_req:
        emit(
            ADDITIVE,
            "schema.required_removed",
            f"{label}: 放宽必填字段 {sorted(removed_req)}",
            sorted(removed_req),
            None,
        )

    b_props = b.get("properties") or {}
    a_props = a.get("properties") or {}
    for name in sorted(set(a_props) - set(b_props)):
        emit(ADDITIVE, "schema.property_added", f"{label}: 新增字段 {name}", None, name)
    for name in sorted(set(b_props) - set(a_props)):
        emit(BREAKING, "schema.property_removed", f"{label}: 移除字段 {name}", name, None)
    for name in sorted(set(b_props) & set(a_props)):
        found.extend(_compare_schema(b_props[name], a_props[name], f"{label}.{name}"))

    if "items" in b or "items" in a:
        found.extend(_compare_schema(b.get("items"), a.get("items"), f"{label}[]"))

    # 数值约束：新增上限/下限都算收紧（旧版只在「两边都有」时比，新增 minLength
    # 或 maxLength 会完全看不见）。
    for key in ("minLength", "minimum", "exclusiveMinimum", "minItems"):
        if key in a and key not in b:
            emit(BREAKING, "schema.constraint_tightened",
                 f"{label}: 新增 {key}={a[key]}", None, a[key])
        elif key in b and key not in a:
            emit(ADDITIVE, "schema.constraint_loosened",
                 f"{label}: 移除 {key}={b[key]}", b[key], None)
        elif key in b and a[key] > b[key]:
            emit(BREAKING, "schema.constraint_tightened",
                 f"{label}: {key} 收紧 {b[key]} → {a[key]}", b[key], a[key])
        elif key in b and a[key] < b[key]:
            emit(ADDITIVE, "schema.constraint_loosened",
                 f"{label}: {key} 放宽 {b[key]} → {a[key]}", b[key], a[key])
    for key in ("maxLength", "maximum", "exclusiveMaximum", "maxItems"):
        if key in a and key not in b:
            emit(BREAKING, "schema.constraint_tightened",
                 f"{label}: 新增 {key}={a[key]}", None, a[key])
        elif key in b and key not in a:
            emit(ADDITIVE, "schema.constraint_loosened",
                 f"{label}: 移除 {key}={b[key]}", b[key], None)
        elif key in b and a[key] < b[key]:
            emit(BREAKING, "schema.constraint_tightened",
                 f"{label}: {key} 收紧 {b[key]} → {a[key]}", b[key], a[key])
        elif key in b and a[key] > b[key]:
            emit(ADDITIVE, "schema.constraint_loosened",
                 f"{label}: {key} 放宽 {b[key]} → {a[key]}", b[key], a[key])

    # pattern / multipleOf：旧版 normalize 保留了、diff 却不看 —— 新增一条
    # pattern 是实打实的破坏性变更（实测返回 0 条变更）。
    for key in ("pattern", "multipleOf"):
        if key in a and key not in b:
            emit(BREAKING, "schema.constraint_tightened",
                 f"{label}: 新增 {key}={a[key]!r}", None, a[key])
        elif key in b and key not in a:
            emit(ADDITIVE, "schema.constraint_loosened",
                 f"{label}: 移除 {key}={b[key]!r}", b[key], None)
        elif key in b and a[key] != b[key]:
            emit(BREAKING, "schema.constraint_changed",
                 f"{label}: {key} 变化 {b[key]!r} → {a[key]!r}", b[key], a[key])

    # additionalProperties 缺省是 True（OpenAPI/JSON Schema 默认）。
    b_ap = b.get("additionalProperties", True)
    a_ap = a.get("additionalProperties", True)
    if b_ap != a_ap:
        if a_ap is False:
            emit(BREAKING, "schema.additional_properties_forbidden",
                 f"{label}: 禁止额外字段（收窄）", b_ap, a_ap)
        else:
            emit(ADDITIVE, "schema.additional_properties_allowed",
                 f"{label}: 允许额外字段（放宽）", b_ap, a_ap)

    if b.get("_description") != a.get("_description"):
        emit(INFO, "schema.docs_changed", f"{label}: 描述文本变化", b.get("_description"), a.get("_description"))

    return found


def _compare_operation(
    contract_id: str, op_id: str, before: dict[str, Any], after: dict[str, Any]
) -> list[Change]:
    changes: list[Change] = []
    ctx = {"method": after.get("method"), "path": after.get("path")}
    target = f"operation:{op_id}"

    def add(
        level: str,
        kind: str,
        detail: str,
        bv: Any = None,
        av: Any = None,
    ) -> None:
        changes.append(
            Change(
                level=level,
                kind=kind,
                target=target,
                detail=detail,
                contract_id=contract_id,
                before=bv,
                after=av,
                context=dict(ctx),
            )
        )

    def add_schema_changes(b: Any, a: Any, label: str) -> None:
        for level, kind, detail, bv, av in _compare_schema(b, a, label):
            add(level, kind, detail, bv, av)

    b_params = {f"{p.get('in')}:{p.get('name')}": p for p in before.get("parameters") or []}
    a_params = {f"{p.get('in')}:{p.get('name')}": p for p in after.get("parameters") or []}
    for key in sorted(set(a_params) - set(b_params)):
        p = a_params[key]
        add(
            BREAKING if p.get("required") else ADDITIVE,
            "operation.parameter_added",
            f"参数 {key} 新增（required={p.get('required')}）",
            None,
            p,
        )
    for key in sorted(set(b_params) - set(a_params)):
        add(BREAKING, "operation.parameter_removed", f"参数 {key} 移除", b_params[key], None)
    for key in sorted(set(b_params) & set(a_params)):
        bp, ap = b_params[key], a_params[key]
        if ap.get("required") and not bp.get("required"):
            add(BREAKING, "operation.parameter_required", f"参数 {key} 变为必填", bp, ap)
        add_schema_changes(bp.get("schema"), ap.get("schema"), f"参数 {key}")

    b_body = before.get("requestBody")
    a_body = after.get("requestBody")
    if b_body is None and a_body is not None:
        add(
            BREAKING if a_body.get("required") else ADDITIVE,
            "operation.request_body_added",
            f"请求体新增（required={a_body.get('required')}）",
            None,
            a_body,
        )
    elif b_body is not None and a_body is None:
        add(BREAKING, "operation.request_body_removed", "请求体移除", b_body, None)
    elif b_body is not None and a_body is not None:
        if a_body.get("required") and not b_body.get("required"):
            add(BREAKING, "operation.request_body_required", "请求体变为必填", b_body, a_body)
        add_schema_changes(b_body.get("schema"), a_body.get("schema"), "请求体")

    b_resp = before.get("responses") or {}
    a_resp = after.get("responses") or {}
    for status in sorted(set(b_resp) - set(a_resp)):
        add(BREAKING, "operation.response_removed", f"响应 {status} 移除", b_resp[status], None)
    for status in sorted(set(a_resp) - set(b_resp)):
        add(ADDITIVE, "operation.response_added", f"响应 {status} 新增", None, a_resp[status])
    for status in sorted(set(b_resp) & set(a_resp)):
        b_r, a_r = b_resp[status], a_resp[status]
        add_schema_changes(b_r.get("schema"), a_r.get("schema"), f"响应 {status}")
        if b_r.get("description") != a_r.get("description"):
            add(INFO, "operation.response_docs_changed", f"响应 {status} 描述变化", b_r.get("description"), a_r.get("description"))

    if canonical_json(before.get("security")) != canonical_json(after.get("security")):
        add(BREAKING, "operation.security_changed", "安全要求变化", before.get("security"), after.get("security"))

    for key in ("_summary", "_description", "_tags"):
        if canonical_json(before.get(key)) != canonical_json(after.get(key)):
            add(INFO, "operation.docs_changed", f"{key} 文档字段变化", before.get(key), after.get(key))

    if not changes and canonical_json(before) != canonical_json(after):
        add(INFO, "operation.modified", "操作存在未归类的语义变化")
    return changes


def diff_contract(
    contract_id: str, before_state: dict[str, Any], after_model: ContractModel
) -> list[Change]:
    before_ops = before_state.get("operations") or {}
    before_schemas = before_state.get("schemas") or {}
    changes: list[Change] = []

    for op_id, after in after_model.operations.items():
        target = f"operation:{op_id}"
        if op_id not in before_ops:
            changes.append(
                Change(
                    level=ADDITIVE,
                    kind="operation.added",
                    target=target,
                    detail=f"新增操作 {after.get('method')} {after.get('path')}",
                    contract_id=contract_id,
                    after=after,
                    context={"method": after.get("method"), "path": after.get("path")},
                )
            )
        else:
            changes.extend(_compare_operation(contract_id, op_id, before_ops[op_id], after))

    for op_id in sorted(set(before_ops) - set(after_model.operations)):
        changes.append(
            Change(
                level=BREAKING,
                kind="operation.removed",
                target=f"operation:{op_id}",
                detail=f"移除操作 {op_id}",
                contract_id=contract_id,
                before=before_ops[op_id],
                context={
                    "method": before_ops[op_id].get("method"),
                    "path": before_ops[op_id].get("path"),
                },
            )
        )

    for name, after in after_model.schemas.items():
        target = f"schema:{name}"
        if name not in before_schemas:
            changes.append(
                Change(
                    level=ADDITIVE,
                    kind="schema.added",
                    target=target,
                    detail=f"新增模型 {name}",
                    contract_id=contract_id,
                    after=after,
                )
            )
        else:
            for level, kind, detail, bv, av in _compare_schema(before_schemas[name], after, f"schema {name}"):
                changes.append(
                    Change(
                        level=level,
                        kind=kind,
                        target=target,
                        detail=detail,
                        contract_id=contract_id,
                        before=bv,
                        after=av,
                    )
                )

    for name in sorted(set(before_schemas) - set(after_model.schemas)):
        changes.append(
            Change(
                level=BREAKING,
                kind="schema.removed",
                target=f"schema:{name}",
                detail=f"移除模型 {name}",
                contract_id=contract_id,
                before=before_schemas[name],
            )
        )

    return changes


def summarize(changes: Iterable[Change]) -> dict[str, int]:
    counts = {BREAKING: 0, ADDITIVE: 0, INFO: 0}
    for change in changes:
        counts[change.level] = counts.get(change.level, 0) + 1
    return counts
