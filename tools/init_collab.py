#!/usr/bin/env python3
"""
init_collab.py —— 给任意仓库一键装好「人 + WorkBuddy + VS Code/CodeBuddy」协作机制

背景：
    这套机制（AGENTS.md 契约 + docs/HANDOFF.md 交接板）在 etymology-rag 上跑通了，
    但它不该在每个新项目里手抄一遍——手抄会漏、会走样、会把已经踩过的坑再踩一次。
    本脚本把机制固化为模板，一条命令生成到目标仓库。

生成什么：
    1. AGENTS.md          给所有 AI 助手的通用契约（它们会自动读仓库根目录这个文件）
    2. docs/HANDOFF.md    交接板：状态表 / 文件锁 / 任务卡 / 交接日志

设计取舍：
    - 只用标准库，任何 Python 3 都能跑，不依赖目标项目的环境
    - 默认**不覆盖**已存在的文件（怕冲掉别人的劳动成果），要覆盖必须显式 --force
    - 生成的是"骨架 + 已经踩过的坑"，项目 specifics 由使用者填空（占位符见下）
    - 模板里的规则来自真实事故，不是拍脑袋：
        * 临时脚本进 tests/ 不放根目录 —— 根目录的临时文件会被 Undo 连带删除（真实丢过 211 行验证器）
        * 开工/中途都要写时间戳日志 —— 否则人分不清"在跑"和"卡死"（真实误判过一次）
        * 交接日志只追加 —— 两个人同时改同一张表会互相冲掉（真实发生过）
        * 起服务前先查版本 —— 端口上有过旧版本僵尸进程（真实踩过）

用法：
    python tools/init_collab.py --target f:/科研助手 --name "科研助手智能体" --branch main
    python tools/init_collab.py --target . --name "XX项目" --branch feature/xxx --force

生成后要做的事：
    1. 把 AGENTS.md 里的「硬约束」「验证」「已知坑」三节填成本项目的实情（模板里是通用骨架）
    2. 在 HANDOFF.md 的待办队列里立第一张任务卡
    3. 开工前 git commit 一次
"""

import argparse
import os
import sys

AGENTS_TMPL = """# AGENTS.md —— 给所有 AI 编码助手的通用契约

本文件是**仓库级规则**，任何 AI 助手（WorkBuddy / CodeBuddy / Cursor / Copilot）在本仓库工作时都必须遵守。
它的存在只有一个目的：**让每个新会话用最小的上下文开始干活**，避免为了理解代码把整个仓库读一遍。

---

## 0. 三十秒了解这个项目

{PROJECT_NAME}

```
（在这里写 3-8 行目录结构，只列最重要的）
```

---

## 1. 硬约束（违反即回滚）

| # | 约束 |
|---|---|
| 1 | **永不改动 `{MAIN_BRANCH}` 分支**（若它就是开发主线则改为：只在 `{BRANCH}` 上开发）。 |
| 2 | **不要提交** 数据目录 / 日志 / 虚拟环境 / 任何大文件。已在 .gitignore 或保持 untracked。 |
| 3 | **改版本号要同步所有出现版本号的文件**（列出来：）。 |
| 4 | **不要把新功能堆进已经很大的主文件**。新功能一律走独立模块。 |
| 5 | **不要擅自更换构建方式 / 模块规范**（例如从全局挂载改成 ES Module）。 |
| 6 | 中文注释、中文文档。 |

> 待补：把上面每条替换成本项目的实情。约束写得越具体，AI 犯错越少。

---

## 2. 开工三步（必做）

```powershell
git pull                      # 1 先同步，避免和另一边的改动打架
```

1. 读 `docs/HANDOFF.md` —— 看「当前状态」「锁」「待办队列」，**领一张任务卡**。
2. 读与你任务相关的文档段落。**不要为了理解项目去通读代码。**

> 为什么强调这个：曾经有一次会话为了找一个丢失的功能，把整个仓库读进了上下文，
> 累计 25 万 token，最后模型开始输出裸的 `<tool_call>` 标记而不是真正调用工具，
> 任务卡死且**不报任何错**。根因就是上下文过大。

**开工即写日志**：领到卡的第一件事，是在 HANDOFF.md 的交接日志追加一行
`<时间> · <谁> · 开始 Tn`。**中途每完成一项验收也追加一行。**
原因：没有时间戳，人看着面板上的进度计数**分不清"在跑"和"卡死"**，
曾经因此误判并按下 Undo，把正在进行的工作连同临时文件一起删掉了。

---

## 3. 收工三步（必做）

1. **跑验证**（见第 5 节），把结果写进交接日志。
2. **更新 `docs/HANDOFF.md`**：移动任务卡、释放锁。
   **交接日志只追加，不要改写别人的行**；要改状态表先在锁表登记。
3. **提交并推送**：

```powershell
git add -A
git commit -m "..."     # 中文，说明改了什么、验了什么、没验什么
git push origin {BRANCH}
```

---

## 4. 上下文控制规则（防卡死）

- 一次任务**最多改 5 个文件**；超过就拆成两次。
- 一次会话只做**一件事**。做完开新会话。
- **模型要固定，不要用 Auto。**
- 一旦看到输出里出现**裸的 `<tool_call>`、`<arg_value>` 这类标记而没有真实动作**：
  **立刻 Stop → Undo → 开新会话**。**等待不会恢复**，因为系统认为那一轮已"成功结束"，
  不会触发任何报错路径。
- 动手前先 `git commit` 一次，保证随时可回滚。
- **临时诊断脚本一律写进 `tests/`**，不要写仓库根目录的 `_xxx.js` / `_xxx.py`。
  根目录的临时文件会出现在"待确认改动"列表里，一旦按 Undo 就被**连同删除**。
  记住：**能被 Undo 删掉的东西，就不算交付物。**

---

## 5. 验证

```
（在这里写本项目的验证命令，要求：一条命令、有退出码、两边跑同一条）
```

- 退出码 0 = 通过；1 = 有问题。
- **没有可自动化的部分要诚实声明**（例如"视觉渲染需要人眼，机验已到顶"）。

---

## 6. 已知坑（踩过的，别再踩）

| 坑 | 说明 |
|---|---|
| 起服务前先确认版本 | 端口上可能有上一次留下的旧进程，不确认会拿旧版本当新版本验收。 |
| 探针猜错接口名会造假阴性 | 验证脚本用错方法名会得到"没结果"的假失败，也会漏掉真问题。写完先核一遍真实导出名。 |
| 函数写了没导出 | 等于死代码，调用方拿不到。 |
| 引用了没定义的函数 | 会导致运行时报错甚至整站白屏。新增引用务必确认函数体存在。 |
| 配置文件编码 | 例如 .gitignore 若被存成 UTF-16，git 会当二进制处理，**规则静默失效**。改完必须用 `git status` 确认生效。 |

---

## 7. 三方分工

| 谁 | 擅长 | 典型任务 |
|---|---|---|
| **WorkBuddy（对话侧）** | 跨文件分析、文档、路线图、一次性生成完整新模块、跑脚本批量回归 | 定位问题来源、写文档、新建独立模块 |
| **VS Code + CodeBuddy** | 实机验证（浏览器/运行界面）、UI 细节微调、逐文件 Keep/Undo、终端跑服务看实时日志 | 页面真渲染、间距颜色调整 |
| **你（人）** | 决策、验收 | 选路线、点确认 |

**协作介质是仓库文件，不是聊天记录。** 详见 `docs/HANDOFF.md`。

**能力前提**：领任务前先确认自己有没有完成任务所需的工具。
没有就**不要领**，并在卡片里写明"需要 XX 工具"——谎报完成比不做更糟。
"""

HANDOFF_TMPL = """# 交接板（HANDOFF）—— {PROJECT_NAME}

> **三方（WorkBuddy / VS Code+CodeBuddy / 人）共用的唯一事实来源。**
> 协作介质是**这个文件**，不是任何一边的聊天记录。
>
> - **开工前**：读「0 当前状态」+「1 锁」+「2 待办队列」，领一张卡，并在「1 锁」登记，
>   然后在「5 交接日志」**追加一行带时间戳的开工记录**。
> - **进行中**：每完成一项验收就追加一行。没有时间戳，人无法区分"在跑"和"卡死"。
> - **收工前**：移动任务卡、填日志、释放锁、commit + push。
> - **交接日志只追加**，不要改写别人的行。要改状态表先在锁表登记。

---

## 0. 当前状态（一眼看完）

| 项 | 值 |
|---|---|
| 版本 | （填） |
| 分支 | `{BRANCH}`（`{MAIN_BRANCH}` 分支的处理约定：） |
| HEAD | 以 `git log -1` 为准（**不要写死哈希**，必然过时） |
| 后端状态 | （填，含回归测试结果） |
| 前端/界面状态 | （填，**重点写：哪些没被人眼看过**） |
| 当前占用 | 无 |

**一句话**：（当前最该做的事是什么）

---

## 1. 锁（防止两边同时改同一批文件）

开工前登记，收工后删掉。同一批文件同一时间只允许一方持有。

| 文件 / 目录 | 占用方 | 用途 | 登记时间 |
|---|---|---|---|
| （空） | | | |

> **本文件（HANDOFF.md）本身也要登记锁。** 交接日志区是唯一例外——它只追加，天然安全。

---

## 2. 待办队列（按优先级）

<!-- 卡片模板（复制用）
### Tn · 标题

- **归属**：WorkBuddy / VS Code + CodeBuddy / 未定
- **能力前提**：需要什么工具？（没有浏览器工具就别领浏览器验证类任务）
- **状态**：待领 / 进行中 / 阻塞中（原因） / 完成
- **涉及文件**：
- **目标**：
- **验收清单**：（逐项可勾选）
- **完成标准**：
-->

### T1 · （第一张卡）

- **归属**：未定
- **能力前提**：
- **状态**：待领
- **涉及文件**：
- **目标**：
- **验收清单**：
  1.
- **完成标准**：

---

## 3. 已完成

| 版本/日期 | 内容 | 验证方式 |
|---|---|---|

---

## 4. 已知坑

见 `AGENTS.md` 第 6 节（不在这里重复，避免两处失同步）。

---

## 5. 交接日志（**只追加**）

### （模板）时间 · 谁

- 领了哪张卡、做了什么、验了什么、**没验什么**
- 交给下一步：
"""


def main(argv=None):
    ap = argparse.ArgumentParser(description='给仓库装好三方协作机制（AGENTS.md + HANDOFF.md）')
    ap.add_argument('--target', required=True, help='目标仓库根目录')
    ap.add_argument('--name', required=True, help='项目名')
    ap.add_argument('--branch', default='main', help='开发分支名')
    ap.add_argument('--main-branch', dest='main_branch', default=None,
                    help='受保护的主分支名（默认与 --branch 相同）')
    ap.add_argument('--force', action='store_true', help='覆盖已存在的 AGENTS.md / HANDOFF.md')
    a = ap.parse_args(argv or sys.argv[1:])

    target = os.path.abspath(a.target)
    if not os.path.isdir(target):
        print('目标目录不存在：%s' % target)
        return 1

    main_branch = a.main_branch or a.branch
    ctx = {
        'PROJECT_NAME': a.name,
        'BRANCH': a.branch,
        'MAIN_BRANCH': main_branch,
    }

    jobs = [
        (os.path.join(target, 'AGENTS.md'), AGENTS_TMPL),
        (os.path.join(target, 'docs', 'HANDOFF.md'), HANDOFF_TMPL),
    ]

    done, skipped = [], []
    for path, tmpl in jobs:
        d = os.path.dirname(path)
        if d and not os.path.isdir(d):
            os.makedirs(d, exist_ok=True)
        if os.path.exists(path) and not a.force:
            skipped.append(path)
            continue
        body = tmpl.format(**ctx)
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(body)
        done.append(path)

    print('=' * 58)
    print('协作机制已装入：%s' % target)
    print('=' * 58)
    for p in done:
        print('  [生成] %s' % os.path.relpath(p, target))
    for p in skipped:
        print('  [跳过] %s（已存在；要覆盖加 --force）' % os.path.relpath(p, target))
    if done:
        print()
        print('接下来必须做的三件事：')
        print('  1. 填 AGENTS.md 的「硬约束」「验证」「已知坑」——模板只是通用骨架')
        print('  2. 在 HANDOFF.md 待办队列里立第一张任务卡')
        print('  3. git commit 一次再开始改代码')
    return 0


if __name__ == '__main__':
    sys.exit(main())
