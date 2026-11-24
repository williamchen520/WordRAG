"""变更感知 SDD 管线实验（针对 Etymology RAG 形态学/词族 API）。

实验在独立的 sdd_experiment/ 目录内运行，不修改任何生产代码、版本号或既有测试。
流程：建立基线 -> 非破坏性变更再生 -> 破坏性变更门禁拦截 -> 还原到干净状态。

运行方式（在仓库根目录）：
    python sdd_experiment/run_experiment.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
CONFIG = ROOT / "config" / "sdd.config.json"
SPEC = ROOT / "contract" / "etymology-api.json"
BASELINE = ROOT / ".sdd" / "baseline.json"


def run(*args: str) -> subprocess.CompletedProcess[str]:
    """在实验目录内调用管线命令。"""
    cmd = [
        sys.executable,
        "-m",
        "sdd.cli",
        "--root",
        str(ROOT),
        "--config",
        str(CONFIG),
        *args,
    ]
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)


def check_json() -> dict:
    proc = run("check", "--json")
    if proc.returncode not in (0, 2):
        raise RuntimeError(f"check 失败: {proc.stderr or proc.stdout}")
    return json.loads(proc.stdout)


def mutate(fn) -> None:
    doc = json.loads(SPEC.read_text(encoding="utf-8"))
    fn(doc)
    SPEC.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def section(title: str) -> None:
    print(f"\n{'=' * 68}\n{title}\n{'=' * 68}")


def main() -> int:
    original_spec = SPEC.read_text(encoding="utf-8")
    if BASELINE.exists():
        original_baseline = BASELINE.read_text(encoding="utf-8")
    else:
        original_baseline = None

    try:
        section("1. 建立基线")
        print(run("init").stdout.strip())
        clean = check_json()
        print(f"初始 diff: {clean['summary']} / 门禁={clean['gate']}")

        section("2. 新增可选字段（非破坏性）")
        mutate(
            lambda doc: doc["components"]["schemas"]["MorphologyRequest"]["properties"].update(
                {"clientHint": {"type": "string", "description": "可选客户端提示"}}
            )
        )
        additive = check_json()
        print(f"check: {additive['summary']} / 门禁={additive['gate']}")
        print(f"影响目标: {[t['path'] for t in additive['impacted_targets']]}")
        print(run("apply").stdout.strip())
        generated = sorted((ROOT / "generated").rglob("*.*")) if (ROOT / "generated").exists() else []
        print(f"再生文件数: {len(generated)}")

        section("3. 文档字段变更（信息级，扇出三个目标）")
        mutate(
            lambda doc: doc["paths"]["/api/analyze_morphology"]["post"].update(
                {"summary": "基于分类槽的构词法分析（含同槽词）"}
            )
        )
        info = check_json()
        print(f"check: {info['summary']} / 门禁={info['gate']}")
        print(f"影响目标: {[t['path'] for t in info['impacted_targets']]}")
        print(run("apply").stdout.strip())

        section("4. 新增必填字段（破坏性）")
        baseline_before_breaking = BASELINE.read_text(encoding="utf-8")

        def add_required(doc) -> None:
            schema = doc["components"]["schemas"]["MorphologyRequest"]
            schema["properties"]["tenantId"] = {"type": "string"}
            schema["required"].append("tenantId")

        mutate(add_required)
        breaking = check_json()
        print(f"check: {breaking['summary']} / 门禁={breaking['gate']}")
        for change in breaking["changes"]:
            if change["level"] == "breaking":
                print(f"  - [{change['kind']}] {change['target']}: {change['detail']}")

        blocked = run("apply")
        print(f"apply（未授权）: exit={blocked.returncode}")
        print(blocked.stdout.strip())
        baseline_unchanged = BASELINE.read_text(encoding="utf-8") == baseline_before_breaking
        print(f"基线未被推进: {baseline_unchanged}")

        evidence_dir = ROOT / "evidence"
        evidence_dir.mkdir(exist_ok=True)
        reports = sorted((ROOT / ".sdd" / "reports").glob("change-*.md"))
        if reports:
            shutil.copy(reports[-1], evidence_dir / "blocked-breaking-change.txt")

        section("5. 显式接受破坏性变更")
        forced = run("apply", "--force")
        print(f"apply --force: exit={forced.returncode}")
        print(forced.stdout.strip())

        assert clean["gate"] == "PASS" and not clean["summary"]["breaking"]
        assert additive["gate"] == "PASS" and additive["summary"]["additive"] >= 1
        assert info["gate"] == "PASS" and info["summary"]["informational"] >= 1
        assert len(info["impacted_targets"]) == 3
        assert breaking["gate"] == "BLOCKED" and breaking["summary"]["breaking"] >= 1
        assert blocked.returncode == 2 and baseline_unchanged
        assert forced.returncode == 0

        print("\n实验通过：非破坏性变更增量再生；破坏性变更被拦截，需 --force 显式放行。")
        return 0
    finally:
        # 还原到干净状态，保证提交内容可重复验证。
        SPEC.write_text(original_spec, encoding="utf-8")
        if original_baseline is None:
            if BASELINE.exists():
                BASELINE.unlink()
        else:
            BASELINE.write_text(original_baseline, encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
