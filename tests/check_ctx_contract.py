"""check_ctx_contract.py —— ctx 的「模块↔模块」契约检查（回归集合第 7 项）

背景（2026-10-16 架构评审实测出来的真洞）：
  无头回归里那 124（现 128）项「关键接口」只钉**模板引用的名字**（目的是防白屏），
  不钉**模块↔模块的调用**。后果已实测：把 `switchTab` 改名（`ai-module.js` 提供、
  `family-module.js` 以 `if (ctx.switchTab)` 守卫调用）→ **整轮回归 exit 0、全绿**，
  点词族里的词只是不切标签页，不报错不白屏 —— 纯静默失效。

本脚本把「谁依赖谁」冻结成快照 `tests/ctx_peer_contract.json`，任何漂移都必须先看见：
  - 提供方改名 / 删除导出 → 变红（并指出是哪 个模块 的 哪个名字 不见了）
  - 新增跨模块依赖 → 也变红（依赖面扩大是要人复核的事，不该悄悄发生）
  - 出现「悬空读」（读了没人提供）→ 变红（真实事故：同名局部变量遮蔽）

分析逻辑**不在本文件里**，统一来自 `measure_ctx_surface.py`（同一件事只许一份实现）。
重建快照（人工复核依赖面之后）：
    ./venv_rag/Scripts/python.exe tests/measure_ctx_surface.py --freeze

用法（仓库根目录）：退出码 0 = 通过；1 = 有问题。
    ./venv_rag/Scripts/python.exe tests/check_ctx_contract.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import measure_ctx_surface as M  # noqa: E402

say = print


def main():
    ok = True
    say('=== ctx 契约：模块↔模块依赖 ===')

    try:
        with open(M.SNAPSHOT, 'r', encoding='utf-8') as fh:
            snap = json.load(fh)
    except FileNotFoundError:
        say('  FAIL 快照不存在：%s' % os.path.relpath(M.SNAPSHOT, M.ROOT))
        say('       先跑 tests/measure_ctx_surface.py --freeze 生成（并人工复核依赖面）')
        return 1

    res = M.analyze()
    now = {f: dict(sorted(d.items())) for f, d in sorted(res['peer'].items()) if d}
    was = snap.get('peer_deps', {})

    if now == was:
        say('  OK   %d 个消费模块 / %d 个依赖点，与快照逐字一致' % (
            len(now), sum(len(v) for v in now.values())))
    else:
        ok = False
        gone, changed = [], []
        for f, d in sorted(was.items()):
            cur = now.get(f, {})
            for nm, prov in sorted(d.items()):
                if nm not in cur:
                    gone.append('%s 依赖的 %s（原提供者 %s）现在读不到了' % (f, nm, prov))
                elif cur[nm] != prov:
                    changed.append('%s 依赖的 %s：提供者 %s → %s' % (f, nm, prov, cur[nm]))
        added = []
        for f, d in sorted(now.items()):
            for nm, prov in sorted(d.items()):
                if nm not in was.get(f, {}):
                    added.append('%s 新增依赖 %s（提供者 %s）' % (f, nm, prov))
        for line in gone:
            say('  FAIL 提供方改名或删除了导出 → ' + line)
        for line in changed:
            say('  FAIL 提供者变了 → ' + line)
        for line in added:
            say('  FAIL 依赖面扩大（需人工复核后重新 --freeze）→ ' + line)
        say('  （提示：若这是有意的改动，复核后跑 measure_ctx_surface.py --freeze 更新快照）')

    say('\n=== ctx 契约：悬空读必须为空 ===')
    if res['dangling']:
        ok = False
        say('  FAIL 读了但没有任何文件提供（同名局部变量遮蔽？名字拼错？）: ' + ', '.join(res['dangling']))
    else:
        say('  OK   无悬空读')

    # V11.97：接线三连。真实事故 —— etymologyTreeModule 只做了前两步，
    # 模块逻辑全对、ctx 上也有键，可**模板只看 setup 的 return**，
    # 于是界面上什么都没发生：不报错、不白屏，只有第 36 节那类专门写的断言才照得出来。
    say('\n=== ctx 契约：模块接线三连（建出来 → 合进 ctx → 摊进 setup return） ===')
    w = M.wiring()
    if not w['created']:
        ok = False
        say('  FAIL 没从 app.js 里解析出任何模块工厂（写法变了？守卫已瞎）')
    elif w['not_merged']:
        ok = False
        for n in w['not_merged']:
            say('  FAIL %s 建了但没合进 ctx（别的模块读不到它）' % n)
    elif w['not_spread']:
        ok = False
        for n in w['not_spread']:
            say('  FAIL %s 合进了 ctx 却没摊进 setup 的 return（模板看不见 → 界面静默无变化）' % n)
    else:
        say('  OK   %d 个工厂三步齐全（进 ctx %d / 进 return %d）' % (
            len(w['created']), len(w['merged']), len(w['spread'])))

    say('\n=== ctx 契约：hub 依赖规模（不设阈值，只报数，防止悄悄膨胀） ===')
    hub_pts = sum(len(res['hub'][f]) for f in res['files'])
    hub_mods = len([f for f in res['files'] if res['hub'][f]])
    say('  读 app.js 核心 ref/方法: %d 个点 / %d 个模块' % (hub_pts, hub_mods))
    baseline = snap.get('hub_baseline')
    if baseline and baseline != hub_pts:
        say('  （与快照基线 %d 不同 —— 只提示，不算失败）' % baseline)

    say('\n结论：' + ('通过' if ok else '有问题（见上）'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
