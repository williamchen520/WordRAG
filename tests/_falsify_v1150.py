# -*- coding: utf-8 -*-
"""V11.50 假绿检验：AI「词素切分」段不许空标题、不许假报已提供。

要证明的事：
  A 空标题会红     —— 撤掉「有内容才打标题」，22.5% 那个空洞立刻回来
                     （旧判据是「容器是否非空」，而 etymology_detail 100% 非空）；
  B 旧判据会红     —— 把【数据边界】改回容器真值，缺数据就不再写进缺失清单；
  C 词素详情会红   —— 让渲染跳过 etymology_detail 那一半，morpholex 的
                     词素数 / PRS / 切分 全部消失（这是唯一真正有内容的部分）；
  D 恒空会红       —— 让渲染恒返回空列表，有数据的词也拿不到这一段；
  E 恒缺会红       —— 把边界判据写成恒 False，有数据的词被说成没有（反向撒谎）；
  F 空 form 会红   —— 让 form 是空串也渲染，凭空的词素会混进 prompt；
  G 丢键会红       —— 从 MORPH_DETAIL_KEYS 里摘掉 segmentation，
                     只剩切分数据的词就整段消失。

外加一条**反向约束**：坏源码 + 把对应判据注释掉，那条消息必须消失。
消息还在 = 红的是别处，这条判据本来就在空转。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1150.py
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

MSG_EMPTYHDR = '根本没有词素数据，prompt 里却打了「词素切分」标题'
MSG_NOMISSING = '【数据边界】却没把它列为缺失'
MSG_NOBLOCK = 'prompt 里却没有「词素切分」段'
MSG_FAKEMISS = '却被写进【数据边界】的缺失里'
MSG_EDKEYS = 'nmorph / prs_signature 没被渲染出来'
MSG_FORMEMPTY = 'form 是空串却渲染出了内容行'
MSG_SEG = 'segmentation 键没被渲染出来'

FORWARD = [
    (
        'A 撤掉「有内容才打标题」（空标题回来了）',
        'ai',
        "                if morph_lines:\n"
        "                    word_part.append(\"\\n\" + MORPH_BLOCK_HEADER)\n"
        "                    word_part.extend(morph_lines)\n",
        "                word_part.append(\"\\n\" + MORPH_BLOCK_HEADER)\n"
        "                if morph_lines:\n"
        "                    word_part.extend(morph_lines)\n",
        MSG_EMPTYHDR,
    ),
    (
        'B 【数据边界】改回旧判据（容器是否非空）',
        'ai',
        "                                      ('词素切分', bool(morph_lines)),\n",
        "                                      ('词素切分',\n"
        "                                       bool(morphemes_by_source\n"
        "                                            or etym_detail_by_source)),\n",
        MSG_NOMISSING,
    ),
    (
        'C 渲染跳过 etymology_detail 那一半（morpholex 全丢）',
        'ai',
        "        for m_src, ed in (etym_detail_by_source or {}).items():\n",
        "        for m_src, ed in ({} or {}).items():\n",
        MSG_EDKEYS,
    ),
    (
        'D 渲染恒返回空列表（有数据的词也拿不到这一段）',
        'ai',
        "            if bits:\n"
        "                lines.append(f\"  {m_src}：{', '.join(bits)}\")\n"
        "        return lines\n",
        "            if bits:\n"
        "                lines.append(f\"  {m_src}：{', '.join(bits)}\")\n"
        "        return []\n",
        MSG_NOBLOCK,
    ),
    (
        'E 边界判据恒 False（有数据也被说成没有）',
        'ai',
        "                                      ('词素切分', bool(morph_lines)),\n",
        "                                      ('词素切分', False),\n",
        MSG_FAKEMISS,
    ),
    (
        'F form 是空串也照渲染（凭空的词素混进 prompt）',
        'ai',
        "            forms = [m.get('form', '') for m in mlist if m.get('form')]\n",
        "            forms = [m.get('form', '') for m in mlist]\n",
        MSG_FORMEMPTY,
    ),
    (
        'G 从识别键里摘掉 segmentation',
        'ai',
        "MORPH_DETAIL_KEYS = ('nmorph', 'prs_signature', 'segmentation')\n",
        "MORPH_DETAIL_KEYS = ('nmorph', 'prs_signature')\n",
        MSG_SEG,
    ),
]


def run_ai_guard():
    """跑 AI 上下文守卫（本版唯一需要覆盖的回归）。"""
    r = subprocess.run([PY, 'tests/check_ai_context.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.50 假绿检验：AI「词素切分」不许空标题 / 不许假报已提供')
    print('=' * 74)

    problems = 0
    problems += run_checks(FORWARD, FILES, 'check_ai_context', runner=run_ai_guard)

    print()
    problems += reverse_checks(
        [('H 坏源码（无条件打标题）+ 把「不许有空标题」那条判据注释掉', [
            ('ai',
             "                if morph_lines:\n"
             "                    word_part.append(\"\\n\" + MORPH_BLOCK_HEADER)\n"
             "                    word_part.extend(morph_lines)\n",
             "                word_part.append(\"\\n\" + MORPH_BLOCK_HEADER)\n"
             "                if morph_lines:\n"
             "                    word_part.extend(morph_lines)\n"),
            ('guard',
             "        check(body is None,\n"
             "              '根本没有词素数据，prompt 里却打了「词素切分」标题：%s' % w)\n",
             "        # （假绿检验：故意放宽这条判据）\n"),
        ], MSG_EMPTYHDR)],
        dict(FILES, guard=GUARD), 'check_ai_context（反向约束）',
        runner=run_ai_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
