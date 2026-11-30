"""命令行入口：python -m sdd.cli <命令>。

命令面按「谁消费」划分：
- init / check / plan / apply / report：人看，同时输出 JSON 供流水线消费；
- preflight / context / verify / rules：给 Agent 与 CI 用，输出结构化契约。

退出码：0 通过，2 契约破坏性变更阻断，3 规则审计阻断。
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
from typing import Any, Sequence

from .agent import Artifact, build_agent
from .config import PipelineConfig
from .context import build_bundle, write_bundle
from .contract import ContractModel, load_contract
from .delta import Delta, empty_delta, load_delta
from .diff import BREAKING, Change, diff_contract, summarize
from .generator import RegenerationResult
from .guard import GuardReport, read_artifacts_from_disk, run_guards
from .impact import TargetPlan, analyze_impact, delta_targets
from .report import (
    build_audit,
    latest_report,
    render_guard_section,
    render_report,
    write_artifacts,
)
from .rules import RulePack, evaluate, summarize_violations
from .snapshot import (
    build_snapshot,
    contract_state,
    generator_state,
    load_snapshot,
    save_snapshot,
)
from .utils import fingerprint, write_text

EXIT_OK = 0
EXIT_BREAKING = 2
EXIT_GUARD = 3


def _load_models(config: PipelineConfig) -> dict[str, ContractModel]:
    return {spec.id: load_contract(spec, config.root) for spec in config.contracts}


def _load_pack(config: PipelineConfig) -> RulePack:
    assert config.policy is not None
    return RulePack.load(config.policy)


def _load_delta(config: PipelineConfig) -> Delta:
    assert config.delta_path is not None
    if not config.delta_path.exists():
        return empty_delta()
    return load_delta(config.delta_path)


def _analyse(config: PipelineConfig) -> tuple[dict[str, ContractModel], list[Change]]:
    models = _load_models(config)
    snapshot = load_snapshot(config)
    changes: list[Change] = []
    for spec in config.contracts:
        changes.extend(
            diff_contract(spec.id, contract_state(snapshot, spec.id), models[spec.id])
        )
    return models, changes


def _baseline_generator(config: PipelineConfig) -> dict[str, str] | None:
    if not config.baseline.exists():
        return None
    try:
        return generator_state(load_snapshot(config))
    except (ValueError, OSError):  # pragma: no cover - 坏基线的兜底
        return None


def _gate(config: PipelineConfig, changes: list[Change]) -> str:
    if config.fail_on_breaking and any(c.level == BREAKING for c in changes):
        return "BLOCKED"
    return "PASS"


def _plans(
    config: PipelineConfig, changes: list[Change], delta: Delta
) -> list[TargetPlan]:
    return analyze_impact(changes, config, delta_targets(delta, config))


def _generate(
    config: PipelineConfig,
    bundle_prompt: str,
    plans: list[TargetPlan],
    models: dict[str, ContractModel],
    delta: Delta,
    pack: RulePack,
    *,
    check_idempotency: bool,
) -> tuple[list[Artifact], dict[str, str]]:
    agent = build_agent(config)
    artifacts = agent.generate(
        bundle_prompt=bundle_prompt, plans=plans, models=models, delta=delta, pack=pack
    )
    rerun: dict[str, str] = {}
    if check_idempotency:
        again = agent.generate(
            bundle_prompt=bundle_prompt, plans=plans, models=models, delta=delta, pack=pack
        )
        rerun = {artifact.path: fingerprint(artifact.content) for artifact in again}
    return artifacts, rerun


def _guard(
    config: PipelineConfig,
    artifacts: Sequence[Artifact],
    plans: list[TargetPlan],
    models: dict[str, ContractModel],
    delta: Delta,
    changes: list[Change],
    pack: RulePack,
    bundle: dict[str, Any] | None,
    rerun: dict[str, str] | None = None,
) -> GuardReport:
    return run_guards(
        artifacts,
        plans=plans,
        delta=delta,
        changes=changes,
        bundle=bundle,
        pack=pack,
        models=models,
        config=config,
        baseline_generator=_baseline_generator(config),
        rerun_fingerprints=rerun,
    )


def _subset(pack: RulePack, kinds: set[str]) -> RulePack:
    return replace(pack, rules=tuple(r for r in pack.rules if r.kind in kinds))


def cmd_init(args: argparse.Namespace, config: PipelineConfig) -> int:
    models = _load_models(config)
    save_snapshot(config, build_snapshot(models.values(), config))
    print(f"Baseline written: {config.baseline.relative_to(config.root)}")
    print(f"Contracts: {', '.join(models)}")
    print(f"Generator: {config.agent.id}@{config.agent.version} (model={config.agent.model})")
    return EXIT_OK


def cmd_check(args: argparse.Namespace, config: PipelineConfig) -> int:
    models, changes = _analyse(config)
    delta = _load_delta(config)
    plans = _plans(config, changes, delta)
    gate = _gate(config, changes)
    payload = {
        "gate": gate,
        "summary": summarize(changes),
        "changes": [c.as_dict() for c in changes],
        "impacted_targets": [p.as_dict() for p in plans],
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(render_report(changes, plans, [], config, gate))
    return EXIT_BREAKING if gate == "BLOCKED" else EXIT_OK


def cmd_plan(args: argparse.Namespace, config: PipelineConfig) -> int:
    _, changes = _analyse(config)
    delta = _load_delta(config)
    pack = _load_pack(config)
    plans = _plans(config, changes, delta)
    print(
        json.dumps(
            {
                "summary": summarize(changes),
                "delta": delta.as_dict(),
                "allowed_write_paths": list(pack.scope_allow),
                "denied_write_paths": list(pack.scope_deny),
                "impacted_targets": [p.as_dict() for p in plans],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return EXIT_OK


def cmd_preflight(args: argparse.Namespace, config: PipelineConfig) -> int:
    _, changes = _analyse(config)
    delta = _load_delta(config)
    pack = _subset(
        _load_pack(config),
        {"delta_structure", "delta_covers_changes", "negative_acceptance"},
    )
    report = run_guards(
        [],
        plans=_plans(config, changes, delta),
        delta=delta,
        changes=changes,
        bundle=None,
        pack=pack,
        models=_load_models(config),
        config=config,
    )
    if args.json:
        print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
    else:
        print(render_guard_section(report))
    return report.exit_code()


def cmd_context(args: argparse.Namespace, config: PipelineConfig) -> int:
    models, changes = _analyse(config)
    delta = _load_delta(config)
    pack = _load_pack(config)
    plans = _plans(config, changes, delta)
    bundle = build_bundle(delta, changes, models, plans, pack)
    json_path, prompt_path = write_bundle(config, bundle)

    violations = evaluate(_subset(pack, {"context_budget"}), {"bundle": bundle.as_dict()})
    gate = "BLOCKED" if any(v.blocking for v in violations) else "PASS"

    if args.prompt:
        print(bundle.prompt)
    else:
        print(
            json.dumps(
                {
                    "gate": gate,
                    **bundle.as_dict(),
                    "violations": [v.as_dict() for v in violations],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    if not args.quiet:
        print(
            f"\ncontext: {json_path.relative_to(config.root)}  "
            f"prompt: {prompt_path.relative_to(config.root)}",
            flush=True,
        )
    return EXIT_GUARD if violations else EXIT_OK


def cmd_rules(args: argparse.Namespace, config: PipelineConfig) -> int:
    pack = _load_pack(config)
    payload = {
        "version": pack.version,
        "profile": pack.profile,
        "scope": {"allow": list(pack.scope_allow), "deny": list(pack.scope_deny)},
        "budget": pack.budget,
        "rules": [r.as_dict() for r in pack.rules],
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return EXIT_OK
    print(f"profile={pack.profile}  rules={len(pack.rules)}")
    for rule in pack.rules:
        print(f"  {rule.id:<10} {rule.severity:<5} {rule.kind:<24} {rule.title}")
    return EXIT_OK


def cmd_apply(args: argparse.Namespace, config: PipelineConfig) -> int:
    models, changes = _analyse(config)
    delta = _load_delta(config)
    pack = _load_pack(config)
    plans = _plans(config, changes, delta)
    gate = _gate(config, changes)

    if not changes and not plans:
        print("No contract changes since baseline. Nothing to regenerate.")
        return EXIT_OK

    if gate == "BLOCKED" and not args.force:
        text = (
            render_report(changes, plans, [], config, gate)
            + "\n\n## 规则审计\n\n_未执行：契约门禁先阻断。_\n"
        )
        report_path, audit_path = write_artifacts(config, text, build_audit(changes, plans, [], gate))
        print("BLOCKED: breaking contract changes detected. No files regenerated.")
        print(f"  report: {report_path.relative_to(config.root)}")
        print(f"  audit:  {audit_path.relative_to(config.root)}")
        print("Use --force only after explicitly accepting the breaking change.")
        return EXIT_BREAKING

    bundle = build_bundle(delta, changes, models, plans, pack)
    write_bundle(config, bundle)
    check_idem = config.agent.kind == "local" or args.check_idempotency
    artifacts, rerun = _generate(
        config,
        bundle.prompt,
        plans,
        models,
        delta,
        pack,
        check_idempotency=check_idem,
    )
    guard = _guard(
        config, artifacts, plans, models, delta, changes, pack, bundle.as_dict(), rerun
    )

    applied_gate = "PASS (forced)" if gate == "BLOCKED" else "PASS"
    results = [
        RegenerationResult(a.path, "regenerated", a.target_id) for a in artifacts
    ]
    text = render_report(changes, plans, results, config, applied_gate) + render_guard_section(guard)
    audit = build_audit(changes, plans, results, applied_gate)
    audit.update(
        {
            "delta": delta.as_dict(),
            "generator": build_agent(config).identity,
            "context": bundle.as_dict(),
            "guard": guard.as_dict(),
        }
    )

    if guard.blocking:
        report_path, audit_path = write_artifacts(config, text, audit)
        print(f"GUARD BLOCKED: {len(guard.blocking)} rule violation(s). No files written.")
        print(f"  report: {report_path.relative_to(config.root)}")
        print(f"  audit:  {audit_path.relative_to(config.root)}")
        print(json.dumps(guard.repairs(), ensure_ascii=False, indent=2))
        return EXIT_GUARD

    for artifact in artifacts:
        write_text(config.root / artifact.path, artifact.content)
    save_snapshot(config, build_snapshot(models.values(), config))
    report_path, audit_path = write_artifacts(config, text, audit)

    counts = summarize(changes)
    print(
        f"Applied: {len(changes)} change(s) {counts}, {len(artifacts)} artifact(s) written, "
        f"guard {guard.gate}."
    )
    print(f"  baseline: {config.baseline.relative_to(config.root)}")
    print(f"  context:  {(config.context_dir / 'context.json').relative_to(config.root)}")
    print(f"  report:   {report_path.relative_to(config.root)}")
    print(f"  audit:    {audit_path.relative_to(config.root)}")
    return EXIT_OK


def cmd_verify(args: argparse.Namespace, config: PipelineConfig) -> int:
    models, changes = _analyse(config)
    delta = _load_delta(config)
    pack = _load_pack(config)
    plans = _plans(config, changes, delta)

    if args.from_agent:
        bundle = build_bundle(delta, changes, models, plans, pack)
        artifacts, rerun = _generate(
            config,
            bundle.prompt,
            plans,
            models,
            delta,
            pack,
            check_idempotency=config.agent.kind == "local",
        )
        ctx_payload: dict[str, Any] | None = bundle.as_dict()
    else:
        artifacts = read_artifacts_from_disk(config, plans, args.changed_file or ())
        rerun = None
        ctx_payload = None

    report = _guard(
        config, artifacts, plans, models, delta, changes, pack, ctx_payload, rerun
    )
    if args.json:
        print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
    else:
        print("⚠️ 本工具审计的是 generated/ 桩，不覆盖 web_service；"
              "ACC-002 只检查测试函数存在性。")
        print(render_guard_section(report))
    return report.exit_code()


def cmd_report(args: argparse.Namespace, config: PipelineConfig) -> int:
    path = latest_report(config)
    if path is None:
        print("No change report yet. Run `check` or `apply` first.")
        return 1
    print(path.read_text(encoding="utf-8"))
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sdd",
        description="AI 辅助开发下的变更感知 SDD 管线（契约驱动 + 机器可执行规则）",
    )
    parser.add_argument("--config", type=Path, default=None, help="Path to sdd.config.json")
    parser.add_argument("--root", type=Path, default=None, help="Repo root (default: cwd)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="建立基线（含生成者身份）").set_defaults(func=cmd_init)

    check = sub.add_parser("check", help="契约语义 diff（只读）")
    check.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    check.set_defaults(func=cmd_check)

    sub.add_parser("plan", help="输出影响计划与允许写作用域").set_defaults(func=cmd_plan)

    preflight = sub.add_parser("preflight", help="delta 自检（结构 / 申报 / 负向验收）")
    preflight.add_argument("--json", action="store_true")
    preflight.set_defaults(func=cmd_preflight)

    context = sub.add_parser("context", help="装配并落盘 Agent 上下文")
    context.add_argument("--prompt", action="store_true", help="直接打印可投喂的 prompt")
    context.add_argument("--quiet", action="store_true", help="不打印落盘路径")
    context.set_defaults(func=cmd_context)

    rules = sub.add_parser("rules", help="列出机器可执行的规则包")
    rules.add_argument("--json", action="store_true")
    rules.set_defaults(func=cmd_rules)

    apply_cmd = sub.add_parser("apply", help="生成 → 审计 → 落盘 → 推进基线")
    apply_cmd.add_argument("--force", action="store_true", help="放行破坏性契约变更")
    apply_cmd.add_argument(
        "--check-idempotency", action="store_true", help="外部 Agent 也强制跑两次比对"
    )
    apply_cmd.set_defaults(func=cmd_apply)

    verify = sub.add_parser("verify", help="审计工作区产物是否合规")
    verify.add_argument("--json", action="store_true")
    verify.add_argument("--from-agent", action="store_true", help="先调用 Agent 再审计")
    verify.add_argument(
        "--changed-file",
        action="append",
        default=[],
        help="额外纳入审计的文件（可重复），供 CI 传入 git diff 结果",
    )
    verify.set_defaults(func=cmd_verify)

    sub.add_parser("report", help="打印最近一份变更报告").set_defaults(func=cmd_report)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = PipelineConfig.load(args.config, args.root)
    return args.func(args, config)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
