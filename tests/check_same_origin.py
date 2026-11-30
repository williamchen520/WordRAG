#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""同源写操作守卫（V11.135 / WO-07）。

全开放 CORS 让用户浏览器里的任意网页可以借 127.0.0.1 的 loopback 身份
调用写接口。这里用 Flask test_client 钉住三条：

1. 不再回 `Access-Control-Allow-Origin`；
2. 跨站 Origin 的 POST 必须 403；
3. 无 Origin 的本地客户端（curl / 桌面壳）不被误伤。
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

PASS = 0
FAIL = 0


def ok(cond, label):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  PASS %s' % label)
    else:
        FAIL += 1
        print('  FAIL %s' % label)


def main():
    global PASS, FAIL
    import flask_app

    client = flask_app.app.test_client()

    print('=== §1 CORS 不再全开放 ===')
    resp = client.get('/api/stats')
    ok('Access-Control-Allow-Origin' not in resp.headers,
       '响应不带 Access-Control-Allow-Origin')

    print('\n=== §2 跨站写被拒 ===')
    resp = client.post('/api/app/consent', json={'accepted': True},
                       headers={'Origin': 'https://evil.example'})
    ok(resp.status_code == 403, '跨站 Origin → 403（实际 %d）' % resp.status_code)

    resp = client.post('/api/app/consent', json={'accepted': True},
                       headers={'Sec-Fetch-Site': 'cross-site'})
    ok(resp.status_code == 403, 'Sec-Fetch-Site: cross-site → 403（实际 %d）' % resp.status_code)

    print('\n=== §3 本机无 Origin 客户端不被误伤 ===')
    resp = client.post('/api/app/consent', json={'accepted': True})
    ok(resp.status_code != 403, '无 Origin → 不因同源判据 403（实际 %d）' % resp.status_code)

    print('\n' + '=' * 60)
    print('同源写操作守卫：PASS %d / FAIL %d' % (PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
