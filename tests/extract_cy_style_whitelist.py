#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从 cytoscape 的 dist 包里**提取**样式属性的白名单，供 tests/verify_frontend_headless.js
第 20 节（图谱样式表合法性守卫）使用。

为什么要有这个脚本：白名单**不许手抄**。手抄一份就迟早和实际库不一致，
而那条守卫的意义恰恰是「别让我猜」。升级 CDN 版本时用这里重新产出即可：

    # 1. 拿到跟 index.html 里钉的同版本的 bundle
    curl -sL -o /tmp/cy.js https://unpkg.com/cytoscape@3.28.1/dist/cytoscape.min.js
    # 2. 提取（打印成可直接粘进 harness 的 JS 数组）
    python tests/extract_cy_style_whitelist.py /tmp/cy.js

输出四份：
    PROPS      静态注册的样式属性（{name:"x",type:a.y}）
    ARROWS     由 arrowPrefixes × 四个 arrow-* 属性**动态拼出来**的那批
               （`source-` / `mid-source-` / `target-` / `mid-target-` 前缀）
    ALIASES    别名 `content` → `label` 这种
    PSEUDOS    支持的伪类选择器
"""

import re
import sys

ARROW_PREFIXES = ['source', 'mid-source', 'target', 'mid-target']
ARROW_BASES = ['arrow-shape', 'arrow-color', 'arrow-fill', 'arrow-width']


def extract(src):
    props = []
    for p in re.findall(r'name:"([a-z0-9\-]+)",type:a\.', src):
        if p not in props:
            props.append(p)

    arrows = [pre + '-' + base for pre in ARROW_PREFIXES for base in ARROW_BASES]

    aliases = re.findall(r'name:"([a-z0-9\-]+)",pointsTo:"[a-z0-9\-]+"', src)

    pseudos = sorted(set(re.findall(r'selector:":([a-z\-]+)"', src)), key=lambda s: s)
    pseudos = [':' + p for p in pseudos]

    return props, arrows, aliases, pseudos


def js_array(name, items, indent='    '):
    lines = [name + ' = [']
    row = []
    for it in items:
        row.append("'" + it + "'")
        if len(', '.join(row)) > 82:
            lines.append(indent + ', '.join(row[:-1]) + ',')
            row = [row[-1]]
    if row:
        lines.append(indent + ', '.join(row))
    lines.append('];')
    return '\n'.join(lines)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    with open(sys.argv[1], encoding='utf-8') as f:
        src = f.read()
    props, arrows, aliases, pseudos = extract(src)
    print('/* 提取自 %s */' % sys.argv[1])
    print('属性 %d / 箭头属性 %d / 别名 %d / 伪类 %d' % (len(props), len(arrows), len(aliases), len(pseudos)))
    print()
    print(js_array('CY_STYLE_PROPS', props))
    print()
    print(js_array('CY_STYLE_ARROWS', arrows))
    print()
    print(js_array('CY_STYLE_ALIASES', aliases))
    print()
    print(js_array('CY_PSEUDO_CLASSES', pseudos))
    return 0


if __name__ == '__main__':
    sys.exit(main())
