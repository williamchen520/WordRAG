"""契约加载与语义归一化；仅保留有语义的字段，描述类字段归入下划线前缀键。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import ContractSpec

HTTP_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
CONSTRAINT_KEYS = (
    "minLength",
    "maxLength",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "minItems",
    "maxItems",
    "multipleOf",
    "pattern",
)


@dataclass
class ContractModel:
    id: str
    path: Path
    format: str
    operations: dict[str, dict[str, Any]]
    schemas: dict[str, dict[str, Any]]
    document: dict[str, Any]


def normalize_schema(schema: Any, doc: dict[str, Any]) -> dict[str, Any]:
    """Flatten a JSON-schema fragment, resolving local refs to their names."""
    if not isinstance(schema, dict):
        return {}
    if "$ref" in schema:
        return {"$ref": str(schema["$ref"]).rsplit("/", 1)[-1]}

    out: dict[str, Any] = {}
    for key in ("type", "format"):
        if key in schema:
            out[key] = schema[key]
    if "enum" in schema:
        out["enum"] = sorted(str(v) for v in schema["enum"])
    for key in CONSTRAINT_KEYS:
        if key in schema:
            out[key] = schema[key]
    if "properties" in schema and isinstance(schema["properties"], dict):
        out["properties"] = {
            name: normalize_schema(value, doc) for name, value in schema["properties"].items()
        }
    if "required" in schema:
        out["required"] = sorted(str(v) for v in schema["required"])
    if "items" in schema:
        out["items"] = normalize_schema(schema["items"], doc)
    if isinstance(schema.get("additionalProperties"), bool):
        out["additionalProperties"] = schema["additionalProperties"]
    if "description" in schema:
        out["_description"] = schema["description"]
    return out


def _schema_from_content(content: Any, doc: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(content, dict):
        return None
    for media in content.values():
        if isinstance(media, dict) and "schema" in media:
            return normalize_schema(media["schema"], doc)
    return None


def _extract_operations(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    operations: dict[str, dict[str, Any]] = {}
    global_security = doc.get("security", [])
    for path, path_item in (doc.get("paths") or {}).items():
        if not isinstance(path_item, dict):
            continue
        for method, raw in path_item.items():
            if method.lower() not in HTTP_METHODS or not isinstance(raw, dict):
                continue
            op_id = str(raw.get("operationId") or f"{method.lower()}:{path}")
            params = []
            for param in raw.get("parameters") or []:
                if not isinstance(param, dict):
                    continue
                params.append(
                    {
                        "name": str(param.get("name", "")),
                        "in": str(param.get("in", "query")),
                        "required": bool(param.get("required", False)),
                        "schema": normalize_schema(param.get("schema", {}), doc),
                    }
                )
            params.sort(key=lambda p: (p["in"], p["name"]))

            body = raw.get("requestBody")
            request_body = None
            if isinstance(body, dict):
                request_body = {
                    "required": bool(body.get("required", False)),
                    "schema": _schema_from_content(body.get("content"), doc),
                }

            responses: dict[str, Any] = {}
            for status, resp in (raw.get("responses") or {}).items():
                if not isinstance(resp, dict):
                    continue
                responses[str(status)] = {
                    "description": resp.get("description", ""),
                    "schema": _schema_from_content(resp.get("content"), doc),
                }

            operations[op_id] = {
                "method": method.lower(),
                "path": str(path),
                "_summary": raw.get("summary", ""),
                "_description": raw.get("description", ""),
                "_tags": sorted(str(t) for t in (raw.get("tags") or [])),
                "parameters": params,
                "requestBody": request_body,
                "responses": responses,
                "security": raw.get("security", global_security),
            }
    return operations


def _extract_schemas(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    components = doc.get("components") or {}
    schemas = components.get("schemas") or {}
    return {
        str(name): normalize_schema(value, doc)
        for name, value in schemas.items()
        if isinstance(value, dict)
    }


def _load_document(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml  # type: ignore
        except ImportError as exc:  # pragma: no cover - depends on environment
            raise RuntimeError(
                "YAML contracts require PyYAML. Install it with `pip install PyYAML`, "
                "or use a JSON OpenAPI document instead."
            ) from exc
        loaded = yaml.safe_load(text)
    else:
        loaded = json.loads(text)
    if not isinstance(loaded, dict):
        raise ValueError(f"Contract root must be an object: {path}")
    return loaded


def load_contract(spec: ContractSpec, root: Path) -> ContractModel:
    path = root / spec.path
    doc = _load_document(path)
    return ContractModel(
        id=spec.id,
        path=path,
        format=spec.format,
        operations=_extract_operations(doc),
        schemas=_extract_schemas(doc),
        document=doc,
    )
