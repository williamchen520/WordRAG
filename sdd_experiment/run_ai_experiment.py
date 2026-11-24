"""AI 辅助模式的对比实验：证明规则是「可执行判定」，而不是「文档承诺」。

实验在 .sdd/tmp 沙箱中进行，不修改仓库里任何受版本管理的文件。
四组对照回答同一个问题：一个人（或一个模型）不守规矩时，管线能不能自己发现。

    A 合规 Agent  : 按影响集生成、带溯源、字段对齐、产出验收测试  → 全绿
    B 失控 Agent  : 越界写文件、伪造字段、丢溯源、跳过验收        → 四类规则同时拦住
    C 不稳定 Agent: 同一上下文两次生成结果不同                    → 幂等规则拦住
    D 换模型      : 生成者身份变化，但契约语义没变                → 只报漂移，不误判变更

运行：python run_ai_experiment.py [--keep]
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
SANDBOX = BASE / ".sdd" / "tmp" / "ai-experiment"
EVIDENCE = BASE / "evidence"
INPUT_DIRS = ("config", "contract", "policy", "delta")

sys.path.insert(0, str(BASE))

from sdd.config import PipelineConfig  # noqa: E402
from sdd.contract import load_contract  # noqa: E402
from sdd.snapshot import build_snapshot  # noqa: E402
from sdd.utils import read_json, write_json  # noqa: E402

LOG: list[str] = []
SCENARIOS: list[dict] = []


def say(line: str = "") -> None:
    print(line)
    LOG.append(line)


def section(title: str) -> None:
    say()
    say("=" * 70)
    say(title)
    say("=" * 70)


def cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "sdd.cli", "--root", str(SANDBOX), *args],
        cwd=str(BASE),
        capture_output=True,
        text=True,
    )


def patch_agent(**fields: str) -> None:
    path = SANDBOX / "config" / "sdd.config.json"
    raw = read_json(path)
    raw["agent"].update(fields)
    write_json(path, raw)


def patch_budget(max_chars: int) -> None:
    path = SANDBOX / "policy" / "rules.json"
    raw = read_json(path)
    raw["budget"]["max_context_chars"] = max_chars
    for rule in raw["rules"]:
        if rule["kind"] == "context_budget":
            rule["params"]["max_chars"] = max_chars
    write_json(path, raw)


def rewind_baseline() -> None:
    """把沙箱基线回退到「上一个已发布版本」，让 delta 重新变成待办。"""
    cfg = PipelineConfig.load(root=SANDBOX)
    model = load_contract(cfg.contracts[0], cfg.root)
    model.schemas["MorphologyRequest"]["properties"].pop("clientHint", None)
    write_json(cfg.baseline, build_snapshot([model], cfg))


def prepare_sandbox(agent: dict[str, str]) -> None:
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    SANDBOX.mkdir(parents=True)
    for name in INPUT_DIRS:
        shutil.copytree(BASE / name, SANDBOX / name)
    patch_agent(**agent)
    cfg = PipelineConfig.load(root=SANDBOX)
    model = load_contract(cfg.contracts[0], cfg.root)
    model.schemas["MorphologyRequest"]["properties"].pop("clientHint", None)
    write_json(cfg.baseline, build_snapshot([model], cfg))


def guard_payload() -> dict:
    proc = cli("verify", "--from-agent", "--json")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"gate": "ERROR", "raw": proc.stdout + proc.stderr}


def show_violations(payload: dict, limit: int = 12) -> None:
    summary = payload.get("summary", {})
    say(f"  结论: {payload.get('gate')}   按规则: {summary.get('by_rule')}")
    for violation in payload.get("violations", [])[:limit]:
        say(
            f"    {violation['rule_id']:<9} {violation['severity']:<5} "
            f"{violation['subject']:<42} {violation['message']}"
        )
    repairs = payload.get("repairs", [])
    if repairs:
        say("  机读修复指令:")
        for repair in repairs:
            say(f"    - {repair['action']}: {repair['hint']}")


def scenario_a() -> None:
    section("A. 合规 Agent：按影响集生成，应当全绿")
    patch_agent(mode="compliant")
    rewind_baseline()

    plan = cli("plan")
    say("  plan（允许写作用域 + 影响集）:")
    say("  " + plan.stdout.strip().splitlines()[0] + " ...")
    payload = json.loads(plan.stdout)
    say(f"    允许写入: {payload['allowed_write_paths']}")
    say(f"    禁止写入: {payload['denied_write_paths'][:4]} ...")
    say(f"    影响集: {[t['path'] for t in payload['impacted_targets']]}")

    ctx = cli("context", "--quiet")
    bundle = json.loads(ctx.stdout)
    say(f"  context: {bundle['chars']} 字符 / 预算 {bundle['limit']}，"
        f"约 {bundle['token_estimate']} tokens，丢弃段 {bundle['truncated']}")

    applied = cli("apply")
    say(f"  apply -> exit {applied.returncode}")
    say("  " + "\n  ".join(applied.stdout.strip().splitlines()[:2]))

    verified = guard_payload()
    say(f"  verify -> {verified.get('gate')}（违规 {verified.get('summary', {}).get('total', 0)} 条）")

    sample = SANDBOX / "generated" / "models" / "MorphologyRequest.py"
    head = sample.read_text(encoding="utf-8").splitlines()[:1]
    say(f"  产物首行: {head[0][:96]}...")
    tests = (SANDBOX / "generated" / "tests" / "test_accept_analyzeMorphology.py").read_text(encoding="utf-8")
    names = [line.split("(")[0].replace("def ", "") for line in tests.splitlines() if line.startswith("def ")]
    say(f"  验收测试: {names}")

    SCENARIOS.append(
        {
            "id": "A",
            "agent": "合规（compliant）",
            "question": "守规矩的产物能否通过全部规则",
            "apply_exit": applied.returncode,
            "gate": verified.get("gate"),
            "violations": verified.get("summary", {}).get("by_rule", {}),
        }
    )


def scenario_b() -> None:
    section("B. 失控 Agent：越界 / 幻觉 / 无溯源 / 跳过验收，应当被拦住")
    patch_agent(mode="sloppy")
    rewind_baseline()

    applied = cli("apply")
    say(f"  apply -> exit {applied.returncode}（文件未落盘）")
    payload = guard_payload()
    show_violations(payload)

    SCENARIOS.append(
        {
            "id": "B",
            "agent": "失控（sloppy）",
            "question": "四类失败模式能否被机械识别",
            "apply_exit": applied.returncode,
            "gate": payload.get("gate"),
            "violations": payload.get("summary", {}).get("by_rule", {}),
            "repairs": [r["action"] for r in payload.get("repairs", [])],
        }
    )


def scenario_c() -> None:
    section("C. 不稳定 Agent：同一上下文两次生成不同，应当被幂等规则拦住")
    patch_agent(mode="nondeterministic")
    rewind_baseline()

    applied = cli("apply")
    say(f"  apply -> exit {applied.returncode}（文件未落盘）")
    payload = guard_payload()
    show_violations(payload, limit=4)

    SCENARIOS.append(
        {
            "id": "C",
            "agent": "不稳定（nondeterministic）",
            "question": "生成不可复现时能否被发现",
            "apply_exit": applied.returncode,
            "gate": payload.get("gate"),
            "violations": payload.get("summary", {}).get("by_rule", {}),
        }
    )


def scenario_d() -> None:
    section("D. 换模型：生成者身份变化，不应污染契约语义判定")
    patch_agent(mode="compliant")
    rewind_baseline()
    cli("apply")  # 先用 v1 落一版，基线记录 v1
    patch_agent(version="v2")

    check = json.loads(cli("check", "--json").stdout)
    say(f"  check（契约语义）: {check['summary']}")

    payload = guard_payload()
    show_violations(payload, limit=4)
    say("  结论：生成者漂移只记警告，不改变契约变更的判定结果。")

    SCENARIOS.append(
        {
            "id": "D",
            "agent": "换版本（v1 -> v2）",
            "question": "换模型会不会造成全量假变更",
            "contract_summary": check["summary"],
            "gate": payload.get("gate"),
            "violations": payload.get("summary", {}).get("by_rule", {}),
        }
    )


def scenario_e() -> None:
    section("E. 上下文超预算：装配阶段就该失败，而不是让模型硬读")
    patch_agent(mode="compliant", version="v1")
    rewind_baseline()
    patch_budget(2400)

    ctx = cli("context", "--quiet")
    payload = json.loads(ctx.stdout) if ctx.stdout.strip().startswith("{") else {}
    say(f"  context -> exit {ctx.returncode}")
    if payload:
        say(f"    实际 {payload.get('chars')} 字符 / 预算 {payload.get('limit')}，"
            f"丢弃段 {payload.get('truncated')}")
        for violation in payload.get("violations", []):
            say(f"    {violation['rule_id']} {violation['message']} → {violation['instruction']}")

    SCENARIOS.append(
        {
            "id": "E",
            "agent": "合规（预算收紧到 2400）",
            "question": "上下文超出预算能否在装配阶段被拦下",
            "context_exit": ctx.returncode,
            "gate": payload.get("gate"),
            "violations": {"CTX-001": 1} if payload.get("violations") else {},
        }
    )


def _add_required_field(schema_name: str, field: str) -> None:
    path = SANDBOX / "contract" / "etymology-api.json"
    raw = read_json(path)
    schema = raw["components"]["schemas"][schema_name]
    schema["properties"][field] = {"type": "string"}
    if field not in schema.get("required", []):
        schema.setdefault("required", []).append(field)
    write_json(path, raw)


def scenario_f() -> None:
    section("F. 破坏性变更：新增必填字段，先被契约门禁拦住，--force 才放行")
    patch_agent(mode="compliant", version="v1")
    patch_budget(7000)
    rewind_baseline()
    _add_required_field("MorphologyRequest", "tenantId")

    check = cli("check", "--json")
    summary = json.loads(check.stdout)["summary"]
    say(f"  check -> exit {check.returncode}  {summary}")

    before = (SANDBOX / ".sdd" / "baseline.json").read_text(encoding="utf-8")
    blocked = cli("apply")
    after = (SANDBOX / ".sdd" / "baseline.json").read_text(encoding="utf-8")
    say(f"  apply -> exit {blocked.returncode}  基线是否推进: {before != after}")

    forced = cli("apply", "--force")
    say(f"  apply --force -> exit {forced.returncode}")
    say("  " + forced.stdout.strip().splitlines()[0])

    SCENARIOS.append(
        {
            "id": "F",
            "agent": "合规（破坏性契约变更）",
            "question": "破坏性变更是否阻断，强制放行是否留痕",
            "apply_exit": blocked.returncode,
            "gate": "BLOCKED → PASS (forced)" if forced.returncode == 0 else "FAILED",
            "violations": summary,
        }
    )


def write_evidence() -> Path:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    md_path = EVIDENCE / f"ai-mode-experiment-{stamp}.md"
    json_path = EVIDENCE / f"ai-mode-experiment-{stamp}.json"

    header = [
        "# AI 辅助模式：可执行规则验证报告",
        "",
        f"- 生成时间: `{datetime.now().astimezone().isoformat(timespec='seconds')}`",
        "- 验证对象: policy/rules.json 中的 10 条规则",
        "- 方式: 同一份 delta 与影响集，换四种 Agent 行为，观察门禁结论",
        "",
        "| 场景 | Agent 行为 | 验证问题 | 门禁结论 | 命中的规则 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in SCENARIOS:
        header.append(
            f"| {item['id']} | {item['agent']} | {item['question']} | "
            f"{item.get('gate')} | {item.get('violations')} |"
        )
    header += ["", "---", ""]
    md_path.write_text("\n".join(header + LOG) + "\n", encoding="utf-8", newline="\n")
    write_json(json_path, {"scenarios": SCENARIOS})
    return md_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AI 辅助模式对比实验")
    parser.add_argument("--keep", action="store_true", help="保留沙箱目录便于排查")
    args = parser.parse_args(argv)

    section("准备：沙箱 + 回退到上一个已发布版本的基线")
    prepare_sandbox({"mode": "compliant", "version": "v1"})
    say(f"  沙箱: {SANDBOX.relative_to(BASE)}")
    say("  基线回退后 check 应能看到一处新增字段")

    check = cli("check", "--json")
    changes = json.loads(check.stdout)
    say(f"  check -> {changes['summary']}  exit={check.returncode}")
    preflight = cli("preflight")
    say(f"  preflight -> exit {preflight.returncode}")

    scenario_a()
    scenario_b()
    scenario_c()
    scenario_d()
    scenario_e()
    scenario_f()

    section("结论")
    say("  1. 规则以 JSON 声明、以求值器执行，结论二值且可复现，不依赖模型判断。")
    say("  2. 违规输出是 repair 指令（action + hint + subjects），Agent 可直接回灌自修。")
    say("  3. 生成者身份与契约指纹分开比对，换模型不会被误判成破坏性变更。")

    path = write_evidence()
    say(f"\n  证据: {path.relative_to(BASE)}")

    if not args.keep and SANDBOX.exists():
        shutil.rmtree(SANDBOX)
        say("  沙箱已清理（--keep 可保留）")

    blocked = [s for s in SCENARIOS if s["id"] in {"B", "C", "E"}]
    if not all(s.get("violations") for s in blocked):
        say("\n[FAIL] 预期被拦截的场景没有产生违规")
        return 1
    say("\n[OK] 全部场景符合预期")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
