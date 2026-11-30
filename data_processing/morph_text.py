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


# 只有这些模板才可能在两个字母段之间用连字符表达“复合/派生”；
# `inh` / `der` / `bor` / `compound` 等模板里的 `ine-pro`、`reddish-brown` 不是词素。
AFFIX_TEMPLATES = frozenset({
    'prefix', 'suffix', 'affix', 'af', 'circumfix', 'infix', 'interfix',
    'transfix', 'confix',
})


def is_morphophonology_form(form, template_name=''):
    """**WO-25 口径**：什么形态参数才算 morphophonology 词素。

    - 词缀：`im-` / `-ness` / `*pel-`（前/后/星号）→ 收；
    - 普通连字符词：只有模板本身是词缀模板才收（`well-known` 来自 `der` → 不收）；
    - 语言代码 / 释义串 / 空格 / 标记：一律不收。

    这个函数只判“收不收”，不改词形；调用方仍需 `clean_template_arg()`。
    """
    if not isinstance(form, str):
        return False
    text = form.strip()
    if not text or text in _EMPTY_FORMS:
        return False
    if text.startswith('*') or text.startswith('-') or text.endswith('-'):
        return True
    if '-' not in text:
        return False
    if any(ch in text for ch in ' \t,<>'):
        return False
    # 语言代码（ine-pro / la-med / nds-de / cmn-pinyin）即使模板是 af 也不收
    if re.fullmatch(r'[a-z]{2,4}-[a-z]{2,4}', text):
        return False
    return (template_name or '').strip().lower() in AFFIX_TEMPLATES
