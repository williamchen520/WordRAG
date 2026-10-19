# -*- coding: utf-8 -*-
"""V11.59 假绿检验：引用条目被截断时**必须报数**。

要证明的事（每条改坏都必须让守卫 §15 变红）：
  A 统计里不数「每类 5 条」砍掉的            —— dropped_per_type 恒 0，
                                                边界里那半句话永远不出现（V11.59 的原症状）；
  B `any()` 只判「总数」                     —— 只被 per-type 截断时整段边界消失；
  C 边界里不写「每类 5 条」                  —— 报了数、没报原因，AI 不知道为什么少；
  D 边界里不写「总数 20 条」                  —— 同上，「一个词吃满 20 条」看不出来；
  E 两个上限写回局部字面量                   —— 第二份实现（铁律 1），改常量不改用法；
  F citations 不再带 `truncated`             —— 旧调用方读 `c['truncated']` 直接 KeyError；
  G 「总数满就停」的判据丢了（`>=` → `>`）    —— 一个词就能挤到 21 条，上限形同虚设；
  H 饿死这个词报 0                            —— 「有类型一条都没进」这件事被瞒掉。

外加一条**反向约束**：
  I 坏源码（A：不数 per-type）+ 删掉守卫 §15.3 那条「砍掉 4 条」的断言，
    那条消息必须消失 —— 消息还在 = 红的是别处（铁律 34），这条判据本来就在空转。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1159.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'ai': os.path.join(ROOT, 'web_service', 'ai_helper.py'),
}
GUARD = os.path.join(ROOT, 'tests', 'check_ai_context.py')

# ⚠️ 每条 marker 都用**唯一串**（铁律 39），已在文件末尾留 `grep -c` 的核对记录。
#    B 落在 15.2：整段边界消失 → 「没截断却渲染了边界」不会响，响的是
#    「小样本 citations 条数不对」吗？不是 —— B 只影响 truncated 判据，
#    所以第一个响的是 15.2 的 `render(st) == []` 反向那条……实测见运行输出。
MSG_PT_CUT = 'per-type 砍掉 4 条没数对'
MSG_PT_WHY = 'per-type 截断没在边界里说清「每类 5 条」'
MSG_TT_WHY = 'total 截断没在边界里说清「总数 20」'
MSG_TT_CUT = 'total 砍掉 10 条没数对'
MSG_CONST = '「每类 N 条」的上限不是从常量读的'   # 唯一串，不带 total 那条
MSG_TRUNC_KEY = 'citations 的每条都必须带 truncated'
MSG_STARVE = '第二个词的关系类型全被饿死'
MSG_STARVE_TEXT = '「有类型一条都没进引用列表」没在边界里说明'

# A：统计里不数 per-type 砍掉（V11.59 的原始症状：砍了不说）
PT_OLD = ("                    if count >= CITATION_CAP_PER_TYPE:\n"
          "                        drop_pt += 1\n"
          "                        continue\n")
PT_BAD = ("                    if count >= CITATION_CAP_PER_TYPE:\n"
          "                        continue   # （假绿检验：砍了不数）\n")
# B：truncated 只看总数 —— 只被 per-type 截断时整段边界消失。
# ⚠️ 必须带上前一行（`'dropped': dropped,`）做锚点：单看 `'truncated': dropped > 0,`
#    会命中 **2 处** —— docstring 那行（16 空格）里也含 12 空格版的子串（铁律 39 的变体：
#    缩进不同的同名行会互相包含）。
TRUNC_OLD = ("            'dropped': dropped,\n"
             "            'truncated': dropped > 0,\n")
TRUNC_BAD = ("            'dropped': dropped,\n"
             "            'truncated': drop_total > 0,   "
             "# （假绿检验：只认总数）\n")
# C：边界里不写「每类 5 条」
WHY_PT_OLD = ("            reasons.append(f\"每个关系类型最多 {cap_pt} 条\"\n"
              "                           f\"（砍掉 {stats['dropped_per_type']} 条）\")\n")
WHY_PT_BAD = ("            pass   # （假绿检验：per-type 那条原因不写了）\n")
# D：边界里不写「总数 20 条」
WHY_TT_OLD = ("            reasons.append(f\"总数最多 {cap_total} 条\"\n"
              "                           f\"（砍掉 {stats['dropped_total']} 条）\")\n")
WHY_TT_BAD = ("            pass   # （假绿检验：total 那条原因不写了）\n")
# E：两个上限写回局部字面量（第二份实现）
CAP_OLD = ("        cap_per_type = CITATION_CAP_PER_TYPE\n"
           "        cap_total = CITATION_CAP_TOTAL\n")
CAP_BAD = ("        cap_per_type = 5   # （假绿检验：写回字面量）\n"
           "        cap_total = 20\n")
# F：citations 不再带 truncated。
# ⚠️ 必须带上 `'relation_type': rel_type,` 做锚点：`'truncated': False,` 在源码里还有
#    空输入分支那一行（`'dropped_total': 0, 'dropped': 0, 'truncated': False,`），
#    而 `replace(old, new, 1)` 只换**第一处**，会打偏。
KEY_OLD = ("                        'relation_type': rel_type,\n"
           "                        'truncated': False,\n")
KEY_BAD = ("                        'relation_type': rel_type,\n"
           "                        # （假绿检验：不再带 truncated 键）\n")
# G：`>=` → `>` ，一个词能挤到 21 条
GE_OLD = ("                    if kept >= CITATION_CAP_TOTAL:\n"
          "                        hit_total = True\n")
GE_BAD = ("                    if kept > CITATION_CAP_TOTAL:   "
          "# （假绿检验：`>=` 改成 `>`）\n"
          "                        hit_total = True\n")
# H：饿死报 0
STARVE_OLD = "            'types_starved': max(0, types_total - len(got)),\n"
STARVE_BAD = ("            'types_starved': 0,   "
              "# （假绿检验：饿死这件事瞒掉）\n")

# ⚠️ G 的落点在 `_build_citations` 里**也**有一模一样的 `if len(out) >= cap_total`，
#    这里改的是 `_build_citation_stats` 里那行，两处文本不同（`kept` vs `len(out)`），
#    所以 GE_OLD 是唯一的 —— 见末尾核对注释。

FORWARD = [
    ('A 统计里不数「每类 5 条」砍掉的（砍了不说 = 本版原症状）',
     'ai', PT_OLD, PT_BAD, MSG_PT_CUT),
    ('B `truncated` 只判总数（只被 per-type 截断时边界整段消失）',
     'ai', TRUNC_OLD, TRUNC_BAD, MSG_PT_WHY),
    ('C 边界里不写「每类 5 条」（报了数、不报原因）',
     'ai', WHY_PT_OLD, WHY_PT_BAD, MSG_PT_WHY),
    ('D 边界里不写「总数 20 条」',
     'ai', WHY_TT_OLD, WHY_TT_BAD, MSG_TT_WHY),
    ('E 两个上限写回局部字面量（第二份实现，铁律 1）',
     'ai', CAP_OLD, CAP_BAD, MSG_CONST),
    ('F citations 不再带 `truncated` 键（旧调用方 KeyError）',
     'ai', KEY_OLD, KEY_BAD, MSG_TRUNC_KEY),
    ('G 「总数满就停」的判据丢了（`>=` → `>`，一个词挤到 21 条）',
     'ai', GE_OLD, GE_BAD, MSG_TT_CUT),
    ('H 饿死类型数报 0（「有类型一条都没进」被瞒掉）',
     'ai', STARVE_OLD, STARVE_BAD, MSG_STARVE),
]

MSG_PT_CUT_ASSERT = 'per-type 砍掉 4 条没数对'
# 反向约束：坏源码（A）+ 删掉守卫 §15.3 那条「砍掉 4 条」的断言。
# ⚠️ 被删的片段必须与守卫**现在**的形状**逐字节**一致 —— 第一次写成 4 空格缩进，
#    实际是 10 空格，GUARD_RELAX 一处都没删掉，于是「删了判据消息还在」被误判成判据空转。
#    这种"假的反向约束"和假绿一样危险：它会让你以为已经证明过了。
GUARD_RELAX = (
    "    check(st['dropped_per_type'] == 4,\n"
    "          'per-type 砍掉 4 条没数对：%r（应 9−5=4）' % (st['dropped_per_type'],))\n")
GUARD_RELAX_NEW = "    pass  # （假绿检验：故意放宽这条判据）\n"


def run_ai_guard():
    r = subprocess.run([PY, 'tests/check_ai_context.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.59 假绿检验：引用条目截断必须报数')
    print('=' * 74)

    # ⚠️ red_marker 要给准（铁律 48）：check_ai_context 的失败标志是 '失败 '。
    problems = run_checks(FORWARD, FILES, 'check_ai_context',
                          runner=run_ai_guard, red_marker='失败 ')

    print()
    problems += reverse_checks(
        [('I 坏源码（A：不数 per-type）+ 删掉守卫 §15.3 那条「砍掉 4 条」断言', [
            ('ai', PT_OLD, PT_BAD),
            ('guard', GUARD_RELAX, GUARD_RELAX_NEW),
        ], MSG_PT_CUT_ASSERT)],
        dict(FILES, guard=GUARD), 'check_ai_context（反向约束）',
        runner=run_ai_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())

# ── marker 唯一性核对（写这份文件时实跑，`grep -c -F` 对 tests/check_ai_context.py）──
#   'per-type 砍掉 4 条没数对'                        → 1
#   'per-type 截断没在边界里说清「每类 5 条」'         → 1
#   'total 截断没在边界里说清「总数 20」'              → 1
#   'total 砍掉 10 条没数对'                          → 1
#   '「每类 N 条」的上限不是从常量读的'                → 1   ← 刻意收窄
#   '上限不是从常量读的'                              → 2   ← 太泛，不用（铁律 39）
#   'citations 的每条都必须带 truncated'              → 1
#   '第二个词的关系类型全被饿死'                       → 1
#   '「有类型一条都没进引用列表」没在边界里说明'        → 1
