"""基线快照的持久化：把操作与模型拆成两级语义指纹。"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .config import PipelineConfig
from .contract import ContractModel
from .utils import fingerprint, read_json, write_json

SNAPSHOT_VERSION = 2
SUPPORTED_VERSIONS = (1, 2)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def build_snapshot(models: Iterable[ContractModel], config: PipelineConfig) -> dict[str, Any]:
    relative_paths = {spec.id: spec.path for spec in config.contracts}
    contracts: dict[str, Any] = {}
    for model in models:
        contracts[model.id] = {
            "path": relative_paths.get(model.id, model.path.name),
            "operations": {
                key: {"fingerprint": fingerprint(value), "meta": value}
                for key, value in model.operations.items()
            },
            "schemas": {
                key: {"fingerprint": fingerprint(value), "meta": value}
                for key, value in model.schemas.items()
            },
        }
    return {
        "version": SNAPSHOT_VERSION,
        "created_at": _utc_now(),
        "generator": config.agent.as_identity(),
        "contracts": contracts,
    }


def generator_state(snapshot: dict[str, Any]) -> dict[str, Any] | None:
    """基线里记录的生成者身份；v1 快照没有这一块，返回 None 表示无可比对象。"""
    value = snapshot.get("generator")
    return dict(value) if isinstance(value, dict) else None


def save_snapshot(config: PipelineConfig, snapshot: dict[str, Any]) -> None:
    write_json(config.baseline, snapshot)


def load_snapshot(config: PipelineConfig) -> dict[str, Any]:
    if not config.baseline.exists():
        raise FileNotFoundError(
            f"No baseline at {config.baseline}. Run `python -m sdd.cli init` first."
        )
    snapshot = read_json(config.baseline)
    if snapshot.get("version") not in SUPPORTED_VERSIONS:
        raise ValueError(f"Unsupported snapshot version: {snapshot.get('version')!r}")
    return snapshot


def snapshot_exists(config: PipelineConfig) -> bool:
    return config.baseline.exists()


def contract_state(snapshot: dict[str, Any], contract_id: str) -> dict[str, Any]:
    """Return the normalised operation/schema state for one contract."""
    entry = (snapshot.get("contracts") or {}).get(contract_id) or {}
    return {
        "operations": {
            key: value.get("meta", {}) for key, value in (entry.get("operations") or {}).items()
        },
        "schemas": {
            key: value.get("meta", {}) for key, value in (entry.get("schemas") or {}).items()
        },
    }


def state_from_model(model: ContractModel) -> dict[str, Any]:
    return {"operations": model.operations, "schemas": model.schemas}


def empty_state() -> dict[str, Any]:
    return {"operations": {}, "schemas": {}}
