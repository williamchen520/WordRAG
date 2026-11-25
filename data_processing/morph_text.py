#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模板参数 → 可入库词素形态的**唯一清洗口径**。

为什么单独一个文件
------------------
`build_etymology_db_from_kaikki.py` 与 `build_unified_index_v2.py` 都要从
`etymology_templates.args` 里抽词素。旧判据只写了一次「含 `-` 就当词素」，
于是模板占位符（`-`）、内部标记（`non-<id:not>`）、带语言前缀的整串
（`la-new:encyclopaedīa<id:encyclopedia>`）全进了库 —— 主库里 `target='-'`
有 16,504 行、含 `<id:` 有 19,373 行，成了真实的图节点与 AI 上下文。

两处各写一份清洗必然会漂移，所以只留这一份。判据刻意保守：
  · **只剥包装，不改词形**：`<id:…>` 是 Word 模板标记，`la-new:` 是语言前缀；
  · 剥完只剩 `-` / `*` / 空串 → 不是词素，丢弃；
  · `-er` / `pre-` / `*pel-` / `non-` 这类真词缀/词根**一个字都不动**。
"""
import re

# `<id:occupation>` / `<id:word/name>` 这类模板内部标记（非贪婪，允许斜杠）；
# 末尾 `>?` 是因为实测有 `-i-<id:latinate` 这种**没闭合**的脏串。
_MARKUP_RE = re.compile(r'<id:[^>]*>?')
# kaikki 模板里偶见 `la-new:` / `en:` 这种语言前缀；只剥 2~8 位小写字母 + 连字符
_LANG_PREFIX_RE = re.compile(r'^[a-z]{2,8}(?:-[a-z]{2,8})?:')
# 剥完只剩这些的，不是词素
_EMPTY_FORMS = frozenset({'', '-', '--', '*', '—', '–'})


def clean_template_arg(value):
    """把模板参数清洗成入库形态；不是词素时返回空串。

    >>> clean_template_arg('-')
    ''
    >>> clean_template_arg('non-<id:not>')
    'non-'
    >>> clean_template_arg('la-new:encyclopaedīa<id:encyclopedia>')
    'encyclopaedīa'
    >>> clean_template_arg('-er<id:occupation>')
    '-er'
    """
    if not isinstance(value, str):
        return ''
    text = value.strip()
    text = _LANG_PREFIX_RE.sub('', text)
    text = _MARKUP_RE.sub('', text)
    text = text.strip()
    if text in _EMPTY_FORMS:
        return ''
    return text


def is_placeholder_form(value):
    """`-` / `—` / `–` / `*` 这类**占位符**（不是词形）—— 屈折表里也会出现。"""
    return isinstance(value, str) and value.strip() in _EMPTY_FORMS
