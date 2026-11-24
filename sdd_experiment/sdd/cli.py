"""命令行入口：python -m sdd.cli <命令>，提供 init / check / plan / apply / report。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .config import PipelineConfig
from .contract import ContractModel, load_contract
from .diff import BREAKING, Change, diff_contract, summarize
from .generator import RegenerationResult, regenerate
from .impact import TargetPlan, analyze_impact
from .report import build_audit, latest_report, render_report, write_artifacts
from .snapshot import build_snapshot, contract_state, load_snapshot, save_snapshot


def _load_models(config: PipelineConfig) -> dict[str, ContractModel]:
    return {spec.id: load_contract(spec, config.root) for spec in config.contracts}


def _analyse(
    config: PipelineConfig,
) -> tuple[dict[str, ContractModel], list[Change]]:
    models = _load_models(config)
    snapshot = load_snapshot(config)
    changes: list[Change] = []
    for spec in config.contracts:
        changes.extend(
            diff_contract(spec.id, contract_state(snapshot, spec.id), models[spec.id])
        )
    return models, changes


def _gate(config: PipelineConfig, changes: list[Change]) -> str:
    if config.fail_on_breaking and any(c.level == BREAKING for c in changes):
        return "BLOCKED"
    return "PASS"


def _payload(
    changes: list[Change],
    plans: list[TargetPlan],
    results: list[RegenerationResult],
    gate: str,
) -> dict[str, Any]:
    return {
        "gate": gate,
        "summary": summarize(changes),
        "changes": [c.as_dict() for c in changes],
        "impacted_targets": [p.as_dict() for p in plans],
        "regeneration": [r.as_dict() for r in results],
    }


def cmd_init(args: argparse.Namespace, config: PipelineConfig) -> int:
    models = _load_models(config)
    save_snapshot(config, build_snapshot(models.values(), config))
    print(f"Baseline written: {config.baseline.relative_to(config.root)}")
    print(f"Contracts: {', '.join(models)}")
    return 0


def cmd_check(args: argparse.Namespace, config: PipelineConfig) -> int:
    models, changes = _analyse(config)
    plans = analyze_impact(changes, config)
    results = regenerate(plans, models, config, apply=False)
    gate = _gate(config, changes)
    payload = _payload(changes, plans, results, gate)
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(render_report(changes, plans, results, config, gate))
    return 2 if gate == "BLOCKED" else 0


def cmd_plan(args: argparse.Namespace, config: PipelineConfig) -> int:
    _, changes = _analyse(config)
    plans = analyze_impact(changes, config)
    print(
        json.dumps(
            {
                "summary": summarize(changes),
                "impacted_targets": [p.as_dict() for p in plans],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_apply(args: argparse.Namespace, config: PipelineConfig) -> int:
    models, changes = _analyse(config)
    if not changes:
        print("No contract changes since baseline. Nothing to regenerate.")
        return 0

    plans = analyze_impact(changes, config)
    gate = _gate(config, changes)
    results: list[RegenerationResult] = []

    if gate == "BLOCKED" and not args.force:
        report_path, audit_path = write_artifacts(
            config,
            render_report(changes, plans, results, config, gate),
            build_audit(changes, plans, results, gate),
        )
        print("BLOCKED: breaking contract changes detected. No files regenerated.")
        print(f"  report: {report_path.relative_to(config.root)}")
        print(f"  audit:  {audit_path.relative_to(config.root)}")
        print("Use --force only after explicitly accepting the breaking change.")
        return 2

    results = regenerate(plans, models, config, apply=True)
    save_snapshot(config, build_snapshot(models.values(), config))
    applied_gate = "PASS (forced)" if gate == "BLOCKED" else "PASS"
    report_path, audit_path = write_artifacts(
        config,
        render_report(changes, plans, results, config, applied_gate),
        build_audit(changes, plans, results, applied_gate),
    )
    counts = summarize(changes)
    print(
        f"Applied: {len(changes)} change(s) {counts}, {len(results)} target(s) "
        f"({sum(1 for r in results if r.status == 'regenerated')} regenerated)."
    )
    print(f"  baseline: {config.baseline.relative_to(config.root)}")
    print(f"  report:   {report_path.relative_to(config.root)}")
    print(f"  audit:    {audit_path.relative_to(config.root)}")
    return 0


def cmd_report(args: argparse.Namespace, config: PipelineConfig) -> int:
    path = latest_report(config)
    if path is None:
        print("No change report yet. Run `check` or `apply` first.")
        return 1
    print(path.read_text(encoding="utf-8"))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sdd",
        description="Change-aware, contract-driven SDD pipeline",
    )
    parser.add_argument("--config", type=Path, default=None, help="Path to sdd.config.json")
    parser.add_argument("--root", type=Path, default=None, help="Repo root (default: cwd)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Create the baseline snapshot").set_defaults(func=cmd_init)

    check = sub.add_parser("check", help="Diff contracts against baseline (read-only)")
    check.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    check.set_defaults(func=cmd_check)

    sub.add_parser("plan", help="Print the impact plan as JSON").set_defaults(func=cmd_plan)

    apply = sub.add_parser("apply", help="Regenerate impacted targets and advance baseline")
    apply.add_argument("--force", action="store_true", help="Override the breaking-change gate")
    apply.set_defaults(func=cmd_apply)

    sub.add_parser("report", help="Print the most recent change report").set_defaults(func=cmd_report)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = PipelineConfig.load(args.config, args.root)
    return args.func(args, config)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
