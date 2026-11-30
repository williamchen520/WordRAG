# sdd_experiment — AI 辅助开发下的变更感知 SDD 管线

> ⚠️ **实验目录（V11.135 / WO-12 结论）**：本管线审计的是 `generated/` 下的桩产物，
> **不覆盖 `web_service/` 的真实接口**；ACC-002 只做“测试函数存在性”检查，不证明
> 验收测试真的调用了接口。不要把这里的绿当成主项目的接口回归。

规则的事实源是 `policy/rules.json`，不是这份文档。本文只说明怎么跑。

## 一条闭环

```bash
cd sdd_experiment

python -m sdd.cli check        # 契约语义 diff，破坏性变更 exit 2
python -m sdd.cli preflight    # delta 自检：结构 / 申报 / 负向验收
python -m sdd.cli context      # 装配上下文，带预算与裁剪
python -m sdd.cli apply        # 生成 → 审计 → 落盘 → 推进基线
python -m sdd.cli verify       # 审计工作区产物，违规 exit 3
python -m sdd.cli rules        # 列出机器可执行的规则包
```

`apply` 在两类阻断下都不写盘：契约破坏性变更（exit 2）、规则审计不通过（exit 3）。
`apply --force` 只放行前者，后者仍然拦住——`--force` 不能绕过规则。

## 三个事实源

| 文件 | 作用 | 谁消费 |
| --- | --- | --- |
| `contract/etymology-api.json` | 接口契约，语义真相 | diff / 影响分析 |
| `delta/current.json` | 本次增量 + 可执行验收用例 | 上下文装配 / 规则求值 |
| `policy/rules.json` | 规则包：id / kind / severity / params / fix | 规则引擎 / Agent |

## Agent 适配

`config/sdd.config.json` 的 `agent` 段决定谁来生成：

- `kind: local`：内置确定性实现，`mode` 可取 `compliant` / `sloppy` / `nondeterministic`，用于验证门禁本身；
- `kind: command`：接真实模型，命令读 prompt 路径、输出 JSON 产物列表：

```bash
export SDD_AGENT_CMD="python my_llm_agent.py"
python -m sdd.cli apply
```

管线不关心模型是谁，只关心产物是否满足规则。判定环节（diff / guard）永不调用模型。

## 验证

```bash
python -m pytest sdd/tests -q     # 49 个单测
python run_ai_experiment.py       # 六组对照实验，沙箱运行，产出 evidence/
```

## 目录

```
policy/rules.json      规则包（机器可执行）
delta/current.json     机器可读增量规格
sdd/rules.py           规则引擎（确定性求值）
sdd/delta.py           增量规格解析
sdd/context.py         上下文装配（预算 / 裁剪）
sdd/agent.py           Agent 适配器（可替换）
sdd/guard.py           产物审计
sdd/cli.py             命令入口
```
