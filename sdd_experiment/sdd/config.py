"""管线配置的加载与校验，所有相对路径均相对实验目录解析。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .utils import read_json

DEFAULT_CONFIG_REL = "config/sdd.config.json"


@dataclass(frozen=True)
class TargetSpec:
    id: str
    match: str
    path: str
    generator: str | None = None
    command: str | None = None


@dataclass(frozen=True)
class ContractSpec:
    id: str
    path: str
    format: str
    targets: tuple[TargetSpec, ...]


@dataclass
class PipelineConfig:
    root: Path
    contracts: tuple[ContractSpec, ...]
    baseline: Path
    reports_dir: Path
    audit_dir: Path
    changelog: Path
    fail_on_breaking: bool = True
    allow_exec: bool = False
    generators: dict[str, str] | None = None

    def resolve(self, relative: str) -> Path:
        return self.root / relative

    @classmethod
    def load(cls, config_path: Path | None = None, root: Path | None = None) -> "PipelineConfig":
        base = (root or Path.cwd()).resolve()
        path = (config_path or (base / DEFAULT_CONFIG_REL)).resolve()
        raw: dict[str, Any] = read_json(path)
        if raw.get("version") != 1:
            raise ValueError(f"Unsupported SDD config version: {raw.get('version')!r}")

        contracts: list[ContractSpec] = []
        for item in raw.get("contracts", []):
            targets = tuple(
                TargetSpec(
                    id=t["id"],
                    match=t["match"],
                    path=t["path"],
                    generator=t.get("generator"),
                    command=t.get("command"),
                )
                for t in item.get("targets", [])
            )
            contracts.append(
                ContractSpec(
                    id=item["id"],
                    path=item["path"],
                    format=item.get("format", "openapi"),
                    targets=targets,
                )
            )
        if not contracts:
            raise ValueError("Config must declare at least one contract")

        return cls(
            root=base,
            contracts=tuple(contracts),
            baseline=base / raw.get("baseline", ".sdd/baseline.json"),
            reports_dir=base / raw.get("reports_dir", ".sdd/reports"),
            audit_dir=base / raw.get("audit_dir", ".sdd/audit"),
            changelog=base / raw.get("changelog", ".sdd/CHANGELOG.md"),
            fail_on_breaking=bool(raw.get("fail_on_breaking", True)),
            allow_exec=bool(raw.get("allow_exec", False)),
            generators=dict(raw.get("generators", {})),
        )
