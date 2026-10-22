#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V11.95 守卫：MT 复读（runaway）—— 译文像采样循环就不许进翻译记忆。

## 为什么要有这个守卫

2026-10-22 实测事故（`biology`）：qwen2.5 把 1,048 字符的词源文本翻成 **2,557** 字符，
`原始印欧语` 重复 **180** 次（原文 7 次），铺满一屏。更糟的是它**进了 TM**，
而 TM 的纪律是「已有的行不覆盖」→ 之后每次访问都 `source=tm` 命中坏行，
**模型再也没机会翻对**。关掉 TM 重翻两次都正常（439 / 472 字符、7–8 次），
所以那是**偶发采样事故**，不是这个词必然翻错。

能坏的地方只有三处，本文件逐一钉住：

 §1 **判据本身判错**。正常译文必须不被判红（否则翻译会大面积失败），
    复读必须被判红（否则拦不住）。五个夹具覆盖：正常短句、正常长句、
    长度不变但窗口重复、真实事故形状、空值。
 §2 **判据有了但没接上**。`remember()` 必须在 **INSERT 之前**调用它 ——
    写在后面等于没写（行已经进库了）。
 §3 **接了但拦不住**。真造一条复读译文，`remember()` 必须返回 `(False, 'runaway')`
    且库里 **0 行**。
 §4 **调用点把坏译文直接返回给用户**。`web_api.api_translate` 必须在
    `tm_store.remember(` **之前**也判一次（重试一次，仍复读按失败返回）——
    只拦入库不拦展示，用户照样看到一屏重复。
 §5 **阈值跟真实分布脱节**。正常中/英长度比实测 0.17–0.41，事故 2.44；
    阈值必须落在两者之间，否则不是误伤就是漏判。

用法：
    ./venv_rag/Scripts/python.exe tests/check_tm_runaway.py
"""
import inspect
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import tm_store      # noqa: E402

PASS = [0]
FAIL = []


def ok(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)
        print('   x ' + msg)


def sec(title):
    print('\n' + title)


#: 真实事故的形状：原文 1,048 字符（7 次 Proto-Indo-European），
#: 译文 2,557 字符（180 次「原始印欧语」）。这里按同一比例合成，不依赖网络。
SRC_ACCIDENT = ('Etymology tree Proto-Indo-European *gʷeyh₃-der. Ancient Greek βίος (bíos) '
                + 'Proto-Indo-European *leǵ- Proto-Indo-European *-os ' * 7
                + 'The modern Greek βιολογία is borrowed from the English term and French '
                  'biologie via international scientific vocabulary. Piecewise doublet of zoology.')
DST_ACCIDENT = '词源树 原始印欧语 *gʷeyh₃-der。古希腊语 βίος (bíos) ' + '原始印欧语 *-i-eh₂ ' * 180


# ---------------------------------------------------------------- §1 判据自检
def check_predicate():
    sec('§1 判据自检：正常的别判红，复读的必须判红')
    L = tm_store.looks_runaway

    ok(not L('生物学', 'biology'), '§1.1 短句正常译文不判红（biology → 生物学）')
    ok(not L('这是一段完全正常的中文译文，说了三件事，长度比原文短。',
             'This is a perfectly normal English sentence that says three things.'),
       '§1.2 普通句子不判红')

    # 长但合法：原文 1000 字符、译文 1200 字符（比值 1.2 < 1.8），逐句不同
    src_long = ' '.join('Sentence number %d about etymology and morphology.' % i
                        for i in range(20))
    dst_long = ''.join('第%d句：关于词源学与形态学的说明。' % i for i in range(60))
    ok(len(dst_long) > 900 and not L(dst_long, src_long),
       '§1.3 长译文只要没有复读就不判红（比值 %.2f）' % (len(dst_long) / max(1, len(src_long))))

    ok(L(DST_ACCIDENT, SRC_ACCIDENT),
       '§1.4 真实事故形状判红（原文 %d / 译文 %d）' % (len(SRC_ACCIDENT), len(DST_ACCIDENT)))

    # 长度没过线，但窗口在循环里打转 —— 窗口法必须独立生效
    # （重复单元 13 字符 × 14 = 182 字符：比 max(200, 1.8*182+60) 小，长度判据抓不到）
    loop = '同一个短句在这里重复出现。' * 14
    ok(len(loop) < max(tm_store.RUNAWAY_MIN_LEN, int(tm_store.RUNAWAY_RATIO * len(loop)) + 60),
       '§1.5a 夹具前提：这条长度判据抓不到（%d 字符）' % len(loop))
    ok(L(loop, loop), '§1.5b 长度判据抓不到时，窗口重复判据仍判红')

    ok(not L('', 'anything') and not L(None, 'x') and not L('有内容', None),
       '§1.6 空值 / None 不判红（不抛异常）')


# ---------------------------------------------------------------- §2 写入口接上了
def check_hooked():
    sec('§2 remember() 在 INSERT 之前调用判据（写在后面等于没写）')
    src = inspect.getsource(tm_store.remember)
    pos_guard = src.find('looks_runaway')
    pos_insert = src.find('INSERT INTO')
    ok(pos_guard > 0, '§2.1 remember() 里调用了 looks_runaway')
    ok(pos_guard > 0 and pos_insert > 0 and pos_guard < pos_insert,
       '§2.2 调用位置在 INSERT 之前（guard %d / insert %d）' % (pos_guard, pos_insert))
    ok("'runaway'" in src, "§2.3 拒绝理由字面量是 'runaway'（能标不删）")


# ---------------------------------------------------------------- §3 真拦得住
def check_blocks():
    sec('§3 真造一条复读译文：必须拒绝，且库里 0 行')
    d = tempfile.mkdtemp(prefix='tm_runaway_')
    p = os.path.join(d, 'tm.db')
    okk, why = tm_store.ensure_schema(p)
    ok(okk, '§3.1 临时库建表成功（%s）' % (why or 'ok'))

    wrote, reason = tm_store.remember(SRC_ACCIDENT, DST_ACCIDENT, 'ai_qwen',
                                      model='qwen2.5', path=p)
    ok((not wrote) and reason == 'runaway',
       '§3.2 复读译文被拒绝（written=%s reason=%s）' % (wrote, reason))

    st = tm_store.stats(p)
    ok(st['rows'] == 0, '§3.3 库里 0 行（实际 %d）' % st['rows'])

    # 正常译文必须照常写入 —— 否则这道闸门把翻译功能一起关掉了
    wrote2, reason2 = tm_store.remember('a small garden tool', '一种带弯刀片的小园艺工具',
                                        'ai_qwen', model='qwen2.5', path=p)
    ok(wrote2, '§3.4 正常译文不受影响（written=%s reason=%s）' % (wrote2, reason2))
    ok(tm_store.stats(p)['rows'] == 1, '§3.5 正常译文确实进库（1 行）')
    ok(tm_store.stats(p)['runtime']['skipped_runaway'] >= 1,
       '§3.6 计数器 skipped_runaway 有记账（能观测）')


# ---------------------------------------------------------------- §4 调用点也拦
def check_callsite():
    sec('§4 api_translate 在写回之前也判一次（只拦入库 = 用户照样看到一屏重复）')
    sys.path.insert(0, os.path.join(ROOT, 'web_service'))
    import web_api  # noqa: E402
    src = inspect.getsource(web_api.api_translate)
    # 锚要带 `if not ...(`：文档字符串里也提到 `tm_store.looks_runaway`，
    # 只找裸名字会让「把判断改成恒真」这种变异蒙混过去（实测踩到）。
    pos_guard = src.find('if not tm_store.looks_runaway(')
    pos_remember = src.find('tm_store.remember(')
    ok(pos_guard > 0, '§4.1 调用点判了复读（if not tm_store.looks_runaway(…)）')
    ok(pos_guard > 0 and pos_remember > 0 and pos_guard < pos_remember,
       '§4.2 判定在写回之前（guard %d / remember %d）' % (pos_guard, pos_remember))
    ok('for _attempt in (1, 2)' in src, '§4.3 有「重试一次」的结构（for _attempt in (1, 2)）')
    ok('复读循环' in src, '§4.4 两次都复读时给出人话原因（含「复读循环」）')


# ---------------------------------------------------------------- §5 阈值对得上
def check_thresholds():
    sec('§5 阈值与真实分布对得上（否则不是误伤就是漏判）')
    ok(0.41 < tm_store.RUNAWAY_RATIO < 2.44,
       '§5.1 比值阈值 %.2f 落在「正常上限 0.41」与「事故 2.44」之间'
       % tm_store.RUNAWAY_RATIO)
    ok(tm_store.RUNAWAY_WIN >= 16 and tm_store.RUNAWAY_WIN_HITS >= 3,
       '§5.2 窗口判据不至于过松（win=%d hits>%d）'
       % (tm_store.RUNAWAY_WIN, tm_store.RUNAWAY_WIN_HITS))
    ok(tm_store.RUNAWAY_MIN_LEN >= 100,
       '§5.3 绝对长度门槛 >= 100（避免短句被比值判据误伤）')


def main():
    print('=' * 74)
    print('V11.95 守卫：MT 复读（runaway）')
    print('=' * 74)
    check_predicate()
    check_hooked()
    check_blocks()
    check_callsite()
    check_thresholds()
    print('\n' + '=' * 74)
    if FAIL:
        print('FAIL %d 项 / PASS %d 项' % (len(FAIL), PASS[0]))
        for m in FAIL:
            print('  - ' + m)
        return 1
    print('PASS %d 项，全绿' % PASS[0])
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
