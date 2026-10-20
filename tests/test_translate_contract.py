#!/usr/bin/env python3
"""
test_translate_contract.py —— /api/translate 接口契约回归测试（V11.19）

解决的问题（用户 2026-10-16 报的现象：「英文翻译不出中文」）：
    `POST /api/translate` 在 AI（本地 Ollama）翻译失败时，会静默退回一个
    只有 33 个词条的迷你词典；词典没命中就把**原文英文原样当翻译返回**，
    并且 HTTP 状态码仍是 200、source 标成 'local_dictionary'。
    前端拿到 data.translation 就渲染到「中文翻译」的位置上 ——
    于是用户看到英文出现在中文栏里，现象就是「翻译不出中文」。
    真实日志证据（logs/app_20261016.log）：
        10:21:14 | WARNING | AI翻译失败，使用词典兜底: ⚠️ 翻译超时，请稍后重试。
        10:21:14 | POST /api/translate | 状态:200 | 耗时:62192.1ms

本测试固化修复后的契约：
    1. AI 成功            -> 200 + source=ai_qwen + success=True + 中文
    2. AI 失败 且 词典未命中 -> **不得**把英文当翻译返回；必须明确失败
    3. AI 失败 但 词典/词库命中 -> 允许返回已有的中文（这是真兜底，不是撒谎）。
       ⚠️ V11.65 起 `happy` 会先被 ECDICT 词条直查接走（`source='ecdict'`），
       所以这里只断言「出中文 + 来源是 ecdict/local_dictionary」，
       另加一条「把 ECDICT 关掉后迷你词典仍能兜住」—— 否则那 34 条会变成死配置
    4. AI_HELPER 为 None   -> 同 2/3 处理
    5. 边界：空文本
    6. 超时/存活配置：单次翻译的超时上限要够冷启动，且请求要带 keep_alive

用法（必须用项目自带虚拟环境，里面才有 flask）：
    & f:/etymology-rag/venv_rag/Scripts/python.exe tests/test_translate_contract.py

退出码：0 = 全部通过；1 = 有用例失败。
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import web_api  # noqa: E402
from _isolation import tm_off   # noqa: E402

# V11.68：/api/translate 会写回翻译记忆，桩的假译文会污染后面的用例
# （实测 source 从 ai_qwen 变 tm、该 503 的地方变 200）。契约测试只测契约，
# 所以整份文件都关掉 TM —— 隔离逻辑只有一份，在 tests/_isolation.py。
tm_off()

_RESULTS = []


def check(name, cond, detail=''):
    _RESULTS.append((bool(cond), name, detail))
    flag = 'PASS' if cond else 'FAIL'
    line = '  [%s] %s' % (flag, name)
    if detail:
        line += '  -> ' + str(detail)
    print(line)


def has_chinese(s):
    return any('\u4e00' <= ch <= '\u9fff' for ch in str(s))


SENTENCE = 'Experiencing the effect of favourable fortune; favored by fortune or luck.'
DICT_WORD = 'happy'          # 在迷你词典里
DICT_EXPECT = '快乐的'


class FakeAIOk:
    model = 'fake-model'

    def translate(self, text, source_lang='en', target_lang='zh'):
        return '好运带来的影响；受到好运或幸运的眷顾。'


class FakeAITimeout:
    """模拟真实场景：Ollama 冷启动 + 长文本，超过 requests 的 timeout。"""
    model = 'fake-model'

    def translate(self, text, source_lang='en', target_lang='zh'):
        return '⚠️ 翻译超时，请稍后重试。'


class FakeAIBoom:
    model = 'fake-model'

    def translate(self, text, source_lang='en', target_lang='zh'):
        raise RuntimeError('connection reset by peer')


def call(text):
    client = web_api.app.test_client()
    resp = client.post('/api/translate', json={'text': text})
    try:
        body = resp.get_json() or {}
    except Exception:
        body = {}
    return resp.status_code, body


def with_ai(helper, fn):
    old = web_api.AI_HELPER
    web_api.AI_HELPER = helper
    try:
        return fn()
    finally:
        web_api.AI_HELPER = old


def main():
    print('=' * 62)
    print('翻译接口契约回归  (API %s)' % getattr(web_api, 'API_VERSION', '?'))
    print('=' * 62)

    # ---- 1. AI 正常：应返回中文 ----
    print('\n[1] AI 翻译成功')
    code, body = with_ai(FakeAIOk(), lambda: call(SENTENCE))
    check('状态码 200', code == 200, code)
    check("source == 'ai_qwen'", body.get('source') == 'ai_qwen', body.get('source'))
    check('translation 含中文', has_chinese(body.get('translation', '')), body.get('translation'))
    check('success 为真', body.get('success') is not False, body.get('success'))

    # ---- 2. AI 超时 且 词典未命中：不得把英文当翻译 ----
    print('\n[2] AI 超时 + 迷你词典未命中（用户报的现象就出在这里）')
    code, body = with_ai(FakeAITimeout(), lambda: call(SENTENCE))
    tr = body.get('translation', '')
    check('不得原样返回英文当翻译', tr.strip() != SENTENCE.strip(),
          'translation=%r' % tr[:60])
    check('不得把词条判为「命中了本地词典」',
          body.get('source') != 'local_dictionary', body.get('source'))
    check('必须明确标记失败（success=False 或 非 200 状态码）',
          (body.get('success') is False) or (code != 200),
          'code=%s success=%s' % (code, body.get('success')))

    # ---- 3. AI 异常 且 词典未命中 ----
    print('\n[3] AI 抛异常 + 迷你词典未命中')
    code, body = with_ai(FakeAIBoom(), lambda: call(SENTENCE))
    tr = body.get('translation', '')
    check('不得原样返回英文当翻译', tr.strip() != SENTENCE.strip(), 'translation=%r' % tr[:60])
    check('必须明确标记失败',
          (body.get('success') is False) or (code != 200),
          'code=%s success=%s' % (code, body.get('success')))

    # ---- 4. AI 不可用时，真兜底仍应给中文 ----
    #
    # V11.65 改了这条的**判据形状**，原因要写清楚：`happy` 现在会先被
    # ECDICT 词条直查接走（`source='ecdict'`），返回的是词典体
    # `a. 快乐的, 幸福的, 愉快的, 恰当的`，而不是迷你词典那句 `快乐的`。
    #
    # 旧判据钉死 `translation == DICT_EXPECT`，等于把「**AI 挂了也要出中文**」
    # 这件能力，和「**由哪一层出的**」混成一条 —— 能力没退化，判据却红了。
    # （这是「改判据」还是「掩盖回归」的分界：能力本身必须另有一条断言盯着，
    #   所以下面既断言「必须中文」，又单独断言「把 ECDICT 关掉后迷你词典仍能兜住」。）
    print('\n[4] AI 不可用时的真兜底（能力：必须出中文，不许原样返回英文）')
    for label, helper in (('AI_HELPER=None', None), ('AI 超时', FakeAITimeout())):
        code, body = with_ai(helper, lambda: call(DICT_WORD))
        tr = body.get('translation') or ''
        check('%s : happy 必须给出中文' % label, has_chinese(tr), tr)
        check('%s : 不许把英文原样当翻译' % label, tr.strip().lower() != DICT_WORD, tr)
        check('%s : 来源必须是 ecdict 或 local_dictionary' % label,
              body.get('source') in ('ecdict', 'local_dictionary'),
              body.get('source'))

    # 子用例：把 ECDICT 关掉 → 迷你词典必须**仍然**兜得住。
    # 不加这条，第 ①b 层就等于把 34 条迷你词典变成死配置：
    # 日常全部走 ECDICT，谁也不会发现它们坏了（铁律 36：死代码启用前要重读签名）。
    import db_switch
    import ecdict as ecdict_query
    ecdict_query.set_ecdict_db(db_switch.OFF)
    try:
        code, body = with_ai(None, lambda: call(DICT_WORD))
        check('ECDICT 关掉后 : happy 仍由迷你词典兜住',
              body.get('source') == 'local_dictionary'
              and body.get('translation') == DICT_EXPECT,
              '%s / %s' % (body.get('source'), body.get('translation')))
    finally:
        ecdict_query.set_ecdict_db(None)

    # ---- 5. 空文本边界 ----
    print('\n[5] 空文本')
    code, body = with_ai(FakeAIOk(), lambda: call('   '))
    check('空文本安全返回', code == 200 and 'translation' in body,
          'code=%s body=%s' % (code, list(body.keys())))

    # ---- 6. 超时上限 / 存活配置 ----
    print('\n[6] 超时上限与模型存活（冷启动场景）')
    t = getattr(web_api, 'TRANSLATE_TIMEOUT', None)
    if t is None:
        check('web_api 暴露 TRANSLATE_TIMEOUT', False,
              '未定义：无法断言冷启动是否还够时间')
    else:
        check('TRANSLATE_TIMEOUT >= 180s（冷启动加载模型约需 45~55s）',
              t >= 180, 'TRANSLATE_TIMEOUT=%s' % t)

    ka = getattr(web_api, 'TRANSLATE_KEEP_ALIVE', None)
    check('TRANSLATE_KEEP_ALIVE 已配置（避免每次空闲后重新加载模型）',
          bool(ka), 'TRANSLATE_KEEP_ALIVE=%r' % ka)

    # ---- 汇总 ----
    total = len(_RESULTS)
    failed = [n for ok, n, _ in _RESULTS if not ok]
    print('\n' + '=' * 62)
    print('结果: %d/%d 通过' % (total - len(failed), total))
    if failed:
        print('失败用例:')
        for n in failed:
            print('  - %s' % n)
    print('=' * 62)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
