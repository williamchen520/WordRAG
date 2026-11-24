"""管线配置的加载与校验，所有相对路径均相对实验目录解析。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .utils import read_json

DEFAULT_CONFIG_REL = "config/sdd.config.json"


@dataclass(frozen=True)
class AgentSpec:
    """生成者身份。identity 只取 id/version/model——行为模式不属于身份，换模式不算漂移。"""

    kind: str = "local"
    id: str = "local-ref"
    version: str = "v1"
    model: str = "none"
    mode: str = "compliant"

    def as_identity(self) -> dict[str, str]:
        return {"id": self.id, "version": self.version, "model": self.model}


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
    policy: Path | None = None
    delta_path: Path | None = None
    context_dir: Path | None = None
    agent: AgentSpec = AgentSpec()
    evidence_dir: Path | None = None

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

        agent_raw = raw.get("agent") or {}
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
            policy=base / raw.get("policy", "policy/rules.json"),
            delta_path=base / raw.get("delta", "delta/current.json"),
            context_dir=base / raw.get("context_dir", ".sdd/context"),
            evidence_dir=base / raw.get("evidence_dir", "evidence"),
            agent=AgentSpec(
                kind=str(agent_raw.get("kind", "local")),
                id=str(agent_raw.get("id", "local-ref")),
                version=str(agent_raw.get("version", "v1")),
                model=str(agent_raw.get("model", "none")),
                mode=str(agent_raw.get("mode", "compliant")),
            ),
        )
