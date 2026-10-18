# -*- coding: utf-8 -*-
"""临时：守卫报的 8 个「词性标注串」到底是 label 泄漏还是**首字母缩写**。

看它们在源语料里的**原始大小写**就够了：真泄漏会全小写（`nn` 这种标签本身没有大写形式），
而缩写会以 `DOD` / `NR` / `NP` 的样子出现，且被 Hepple 标成 NNP（专名）。
用法：
    python tests/_probe_acronym.py
"""
import collections
import sys
import zipfile

sys.path.insert(0, 'web_service')
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

import brown_corpus as bc  # noqa: E402

Z = 'data/sources/OANC-1.0.1-UTF8.zip'
WANT = {'dod', 'nr', 'np', 'dts', 'nn', 'pps', 'nrs', 'nps'}
surf = collections.defaultdict(collections.Counter)
tag = collections.defaultdict(collections.Counter)

z = zipfile.ZipFile(Z)
n = 0
for d in bc.oanc_documents(Z):
    n += 1
    stem = d[:-4]
    text = z.read(d).decode('utf-8', 'replace')
    hep = z.read(stem + '-hepple.xml').decode('utf-8', 'replace')
    for a, b, body in bc._OANC_TOK_RE.findall(hep):
        s = text[int(a):int(b)]
        low = s.lower()
        if low in WANT:
            surf[low][s] += 1
            m = bc._OANC_MSD_RE.search(body)
            tag[low][m.group(1) if m else '(无)'] += 1

print('扫过 %d 篇' % n)
for k in sorted(surf):
    tot = sum(surf[k].values())
    up = sum(v for form, v in surf[k].items() if form.isupper())
    print('\n%-5s 共 %d 次' % (k, tot))
    print('   原形：%s' % ', '.join('%s=%d' % kv for kv in surf[k].most_common(6)))
    print('   词性：%s' % ', '.join('%s=%d' % kv for kv in tag[k].most_common(5)))
    print('   全大写占比 %.1f%%' % (100.0 * up / tot))
