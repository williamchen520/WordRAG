# -*- coding: utf-8 -*-
"""V11.61 假绿检验：`detect_question_type` 的判据与配置必须是真的。

要证明的事（每条改坏都必须让 `check_question_type.py` 变红）：

  A 判据退回「第一个命中胜出」      —— `story` 又抢走 `history`（改前的真遮蔽）；
  B 编译时把正则 `re.escape` 掉      —— 4 条正则又退回字面，`给我几个句子`→general；
  C `_compile_question_patterns` 逆序 —— 跨度平局时的择一规则变了（顺序是设计）；
  D `句子` 改回 `给我.*句`            —— 「用 take 造几个句子」又落 general；
  E `(?:…|…)` 改回单向               —— 「上下文在 什么意思 之前」又落 definition；
  F `except re.error` 放宽成 `Exception` —— 兜底还在，但**只兜一种错**的意图丢了；
  G fallback 不记错误原因             —— 记了「谁」但不记「为什么」（等于没报数）；
  H 表里加一条大写关键词              —— 问题已被 lower，大写条目永远匹配不上。

外加一条**反向约束**：
  I 坏源码（A）+ 删掉守卫 §5.1 里 `story ⊂ history` 那条断言，
    那条消息必须消失 —— 消息还在 = 红的是别处（铁律 34），这条判据本来就在空转。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1161.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'ai': os.path.join(ROOT, 'web_service', 'ai_helper.py'),
}
GUARD = os.path.join(ROOT, 'tests', 'check_question_type.py')

# ⚠️ 每条 marker 都用**唯一串**（铁律 39）；末尾留了逐条 grep 的核对记录。
MSG_HISTORY = 'story ⊂ history'
MSG_SENTENCE_EXAMPLE = '原 `给我.*句` 子串下必死'
MSG_ORDER = '§2.4 顺序完全一致'
MSG_SENTENCE_NOT_GIVE = '同上，且句首不是「给我」'
MSG_CONTEXT_ORDER = '上下文在 什么意思 之前'
MSG_EXCEPT = '§3.8 编译器里真的有'
MSG_REASON = '§3.5 记录里带错误原因'
MSG_UPPER = '§4.1 关键词全小写'

# ---- A：判据退回「第一个命中胜出」（V11.61 修掉的原始 bug）----
# ⚠️ 不能删 `best_span = span` 那一行（`best_span` 会变成只读一次但没更新 → 行为等价，
#    但更像「改没了」）；这里只改**条件**，让后续命中永不覆盖第一处（铁律 52）。
SPAN_OLD = "            if span > best_span:          # 严格大于 → 跨度平局时保留先出现的那条\n"
SPAN_BAD = ("            if best_type is None:   "
            "# （假绿检验：第一个命中之后不再覆盖 = 旧的「第一个胜出」）\n")

# ---- B：编译时把正则当字面（`re.escape`）----
ESC_OLD = "                pat = re.compile(kw)\n"
ESC_BAD = ("                pat = re.compile(re.escape(kw))   "
           "# （假绿检验：把正则当子串）\n")

# ---- C：预编译顺序反转 ----
ORDER_OLD = "    for q_type, kws in question_types.items():\n"
ORDER_BAD = ("    for q_type, kws in reversed(list(question_types.items())):   "
             "# （假绿检验：顺序反了，平局择一规则变了）\n")

# ---- D：`句子` 改回 `给我.*句` ----
# ⚠️ 这三条（D/E/H）改的是**列表字面量中间的一段**，末尾**绝对不能加 `#` 注释** ——
#    第一版加了，结果 `'example'` 后面的 `],` 也被注释进同一行，整个文件变成 SyntaxError：
#    守卫不是「红」，是 `import` 就崩、退出码 1 却没有 `FAIL`（铁律 52 的又一次）。
SENT_OLD = "'例子', '句子', 'example'"
SENT_BAD = "'例子', '给我.*句', 'example'"

# ---- E：双向正则改回单向 ----
CTX_OLD = "'(?:什么意思.*上下文|上下文.*什么意思)'"
CTX_BAD = "'什么意思.*上下文'"

# ---- F：`except re.error` 放宽成 `Exception`（兜底还在，但只兜一种错的意图丢了）----
EXC_OLD = "            except re.error as e:\n"
EXC_BAD = ("            except Exception as e:   "
           "# （假绿检验：将来 KeyError 也会被当成「正则写错了」）\n")

# ---- G：fallback 不记错误原因 ----
RSN_OLD = "                fallback.append((q_type, kw, str(e)))\n"
RSN_BAD = ("                fallback.append((q_type, kw, ''))   "
           "# （假绿检验：只记谁，不记为什么）\n")

# ---- H：表里加一条大写关键词 ----
UP_OLD = "'disambiguation', 'wsd', 'which meaning'"
UP_BAD = "'disambiguation', 'wsd', 'WSD', 'which meaning'"

FORWARD = [
    ('A 判据退回「第一个命中胜出」（`story` 又抢走 `history`）',
     'ai', SPAN_OLD, SPAN_BAD, MSG_HISTORY),
    ('B 编译时把正则 `re.escape` 掉（4 条正则退回字面）',
     'ai', ESC_OLD, ESC_BAD, MSG_SENTENCE_EXAMPLE),
    ('C `_compile_question_patterns` 逆序（跨度平局的择一规则变了）',
     'ai', ORDER_OLD, ORDER_BAD, MSG_ORDER),
    ('D `句子` 改回 `给我.*句`（句首必须是「给我」）',
     'ai', SENT_OLD, SENT_BAD, MSG_SENTENCE_NOT_GIVE),
    ('E 双向正则改回单向（「上下文在前」又漏）',
     'ai', CTX_OLD, CTX_BAD, MSG_CONTEXT_ORDER),
    ('F `except re.error` 放宽成 `Exception`（只兜一种错的意图丢了）',
     'ai', EXC_OLD, EXC_BAD, MSG_EXCEPT),
    ('G fallback 不记错误原因（只记谁，不记为什么）',
     'ai', RSN_OLD, RSN_BAD, MSG_REASON),
    ('H 表里加一条大写关键词（问题已 lower，永远匹配不上）',
     'ai', UP_OLD, UP_BAD, MSG_UPPER),
]

# 反向约束：坏源码（A）+ 删掉守卫 §5.1 里 `story ⊂ history` 那条断言。
# ⚠️ 被删的片段必须与守卫**现在**的形状逐字节一致；删完循环体里还剩 `got = ...`，
#    不会变成空块（铁律 52：改坏不能是「改没了」）。
GUARD_RELAX = (
    "        ok(got == expect, '§5.1 [%s] %r → %s（期望 %s）' % (why, q[:34], got, expect))\n")
GUARD_RELAX_NEW = "        pass  # （假绿检验：故意放宽这条判据）\n"


def run_guard():
    r = subprocess.run([PY, 'tests/check_question_type.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.61 假绿检验：detect_question_type 的判据与配置必须是真的')
    print('=' * 74)

    problems = run_checks(FORWARD, FILES, 'check_question_type',
                          runner=run_guard, red_marker='FAIL ')

    print()
    problems += reverse_checks(
        [('I 坏源码（A）+ 删掉守卫 §5.1 那条 `story ⊂ history` 断言', [
            ('ai', SPAN_OLD, SPAN_BAD),
            ('guard', GUARD_RELAX, GUARD_RELAX_NEW),
        ], MSG_HISTORY)],
        dict(FILES, guard=GUARD), 'check_question_type（反向约束）',
        runner=run_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())

# ── marker 唯一性核对（写这份文件时实跑，`grep -c -F` 对 tests/check_question_type.py）──
#   'story ⊂ history'            → 1
#   '原 `给我.*句` 子串下必死'     → 1
#   '§2.4 顺序完全一致'           → 1
#   '同上，且句首不是「给我」'      → 1
#   '上下文在 什么意思 之前'        → 1
#   '§3.8 编译器里真的有'          → 1
#   '§3.5 记录里带错误原因'         → 1
#   '§4.1 关键词全小写'            → 1
