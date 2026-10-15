#!/usr/bin/env python3
"""
test_vocab_sync.py —— 单词本同步后端（V11.11 / V11.14 修订）回归测试

解决的问题：
    同步后端此前只有对话里临时敲的验证命令，换一个会话 / 换一个助手就没了，
    谁都不敢确定改动到底有没有破坏已有行为。本文件把验收标准固化下来，
    WorkBuddy 和 VS Code + CodeBuddy 两边跑同一条命令、看同一份结果。

用法（必须用项目自带虚拟环境，里面才有 flask）：
    & f:/etymology-rag/venv_rag/Scripts/python.exe tests/test_vocab_sync.py

退出码：0 = 全部通过；1 = 有用例失败。

覆盖范围：
    注册 / 登录 / 重复注册 / 错口令 / 无或假 token / 整表 upsert /
    后写覆盖 / settings 合并语义 / 登出失效

注意：
    --user-db 只在 web_api.py 的 __main__ 里解析，import 时不生效，
    所以这里必须显式调用 vocab_sync.set_db_path() 指向临时库。
"""

import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import vocab_sync  # noqa: E402

_DB = os.path.join(tempfile.gettempdir(), 'etymology_vocab_user_test.db')
if os.path.exists(_DB):
    try:
        os.remove(_DB)
    except OSError:
        pass
vocab_sync.set_db_path(_DB)

import web_api  # noqa: E402  （必须在 set_db_path 之后导入）

_RESULTS = []


def check(name, cond, detail=''):
    _RESULTS.append((bool(cond), name, detail))
    flag = 'PASS' if cond else 'FAIL'
    line = '  [%s] %s' % (flag, name)
    if detail:
        line += '  -> ' + str(detail)
    print(line)


def main():
    print('=' * 62)
    print('单词本同步后端回归  (API %s)' % getattr(web_api, 'API_VERSION', '?'))
    print('临时库: %s' % _DB)
    print('=' * 62)

    if not getattr(web_api, 'VOCAB_SYNC_AVAILABLE', False):
        print('  [FAIL] vocab_sync 蓝图未挂载，后续用例无意义')
        return 1

    c = web_api.app.test_client()
    H = lambda t: {'X-Vocab-Token': t}  # noqa: E731

    # --- 1 注册 ---
    r = c.post('/api/vocab/auth/register', json={'name': 'u1', 'pass': 'pass123'})
    j = r.get_json()
    check('注册成功并返回 token', j.get('ok') and len(j.get('token') or '') > 20,
          'token 长度 %d' % len(j.get('token') or ''))
    tok = j.get('token')

    # --- 2 弱口令 ---
    r = c.post('/api/vocab/auth/register', json={'name': 'u9', 'pass': 'p1'})
    check('弱口令被拒（少于 4 位）', not r.get_json().get('ok'), r.get_json().get('error'))

    # --- 3 重复注册 ---
    r = c.post('/api/vocab/auth/register', json={'name': 'u1', 'pass': 'pass123'})
    check('重复注册被拒', not r.get_json().get('ok') and r.status_code == 409,
          r.get_json().get('error'))

    # --- 4 登录 / 错口令 ---
    r = c.post('/api/vocab/auth/login', json={'name': 'u1', 'pass': 'pass123'})
    check('正确口令可登录', r.get_json().get('ok'))

    r = c.post('/api/vocab/auth/login', json={'name': 'u1', 'pass': 'wrongxx'})
    check('错误口令被拒', not r.get_json().get('ok') and r.status_code == 401,
          r.get_json().get('error'))

    # --- 5 鉴权 ---
    check('无 token 访问 /state 返回 401', c.get('/api/vocab/state').status_code == 401)
    check('假 token 访问 /state 返回 401',
          c.get('/api/vocab/state', headers=H('bogus-token')).status_code == 401)

    # --- 6 整表 upsert（words 是以单词为键的对象，不是数组）---
    words1 = {
        'abandon': {'word': 'abandon', 'phonetic': '/əˈbændən/', 'meaning': '放弃',
                    'deckId': 'd1', 'ef': 2.5, 'reviewCount': 3},
        'beneath': {'word': 'beneath', 'phonetic': '/bɪˈniːθ/', 'meaning': '在下方',
                    'deckId': 'd1', 'ef': 2.36, 'reviewCount': 1},
    }
    r = c.post('/api/vocab/sync',
               json={'decks': {'d1': {'name': '考研核心', 'planDays': 30}},
                     'words': words1,
                     'settings': {'activeDeckId': 'd1', 'theme': 'light'}},
               headers=H(tok))
    j = r.get_json()
    check('同步 2 词 1 词表', j.get('ok') and j.get('saved', {}).get('words') == 2,
          j.get('saved'))

    st = c.get('/api/vocab/state', headers=H(tok)).get_json()
    got = st.get('words', {})
    check('回读词数与词表正确', len(got) == 2 and list(st.get('decks', {}).keys()) == ['d1'],
          '词数=%d 词表=%s' % (len(got), list(st.get('decks', {}).keys())))
    check('字段原样回读（音标/释义/deckId/ef）',
          got.get('abandon', {}).get('phonetic') == '/əˈbændən/'
          and got.get('abandon', {}).get('meaning') == '放弃'
          and got.get('abandon', {}).get('deckId') == 'd1'
          and got.get('abandon', {}).get('ef') == 2.5,
          got.get('abandon'))

    # --- 7 后写覆盖 ---
    words2 = {
        'abandon': {'word': 'abandon', 'phonetic': '/əˈbændən/', 'meaning': '放弃',
                    'deckId': 'd1', 'ef': 1.4, 'reviewCount': 9},
        'commit': {'word': 'commit', 'phonetic': '/kəˈmɪt/', 'meaning': '承诺',
                   'deckId': 'd1'},
    }
    c.post('/api/vocab/sync', json={'decks': {'d1': {'name': '考研核心', 'planDays': 60}},
                                    'words': words2, 'settings': {}},
           headers=H(tok))
    st2 = c.get('/api/vocab/state', headers=H(tok)).get_json()
    ab = st2.get('words', {}).get('abandon', {})
    check('后写覆盖生效（ef 2.5 -> 1.4，reviewCount 3 -> 9）',
          ab.get('ef') == 1.4 and ab.get('reviewCount') == 9, ab)
    check('新增词被追加（共 3 词）', len(st2.get('words', {})) == 3,
          len(st2.get('words', {})))

    # --- 8 settings 合并语义（V11.14 修订）---
    s = st2.get('settings', {})
    check('推空对象不清空已有设置',
          s.get('activeDeckId') == 'd1' and s.get('theme') == 'light', s)

    c.post('/api/vocab/sync', json={'decks': {}, 'words': {},
                                    'settings': {'activeDeckId': 'd2'}}, headers=H(tok))
    s2 = c.get('/api/vocab/state', headers=H(tok)).get_json().get('settings', {})
    check('推部分键只覆盖对应键，其余保留',
          s2.get('activeDeckId') == 'd2' and s2.get('theme') == 'light', s2)

    # --- 9 登出 ---
    check('登出成功', c.post('/api/vocab/logout', headers=H(tok)).get_json().get('ok'))
    check('登出后旧 token 立即失效',
          c.get('/api/vocab/state', headers=H(tok)).status_code == 401)

    # --- 汇总 ---
    failed = [r for r in _RESULTS if not r[0]]
    print('-' * 62)
    print('共 %d 项，通过 %d，失败 %d' % (len(_RESULTS), len(_RESULTS) - len(failed), len(failed)))
    if failed:
        print('失败项：')
        for _, name, detail in failed:
            print('  - %s  %s' % (name, detail))
    print('=' * 62)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
