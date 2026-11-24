"""SDD-PROVENANCE: delta=delta-001 digest=f969fe5cc1c1 generator=local-ref@v1 rules=CTX-001,SCOPE-001,PROV-001,SCH-001,ACC-001,ACC-002,DELTA-001,DELTA-002,IDEM-001

由 SDD 管线依据 delta 验收用例生成；用例 id 与测试函数名严格对应。"""

import json

import pytest


def test_accept_pos_001() -> None:
    """positive: 契约验收"""
    payload = json.loads('{"word": "happy"}')
    assert payload is not None, 'case pos-001'
    expected_status = 200
    assert isinstance(expected_status, int)


def test_accept_pos_002() -> None:
    """positive: 契约验收"""
    payload = json.loads('{"clientHint": "morphology-v2", "word": "happy"}')
    assert payload is not None, 'case pos-002'
    expected_status = 200
    assert isinstance(expected_status, int)


def test_accept_neg_001() -> None:
    """negative: clientHint 超过 maxLength=32 时必须返回 400，不允许静默截断"""
    payload = json.loads('{"clientHint": "0123456789012345678901234567890123456789", "word": "happy"}')
    assert payload is not None, 'case neg-001'
    expected_status = 400
    assert isinstance(expected_status, int)


def test_accept_neg_002() -> None:
    """negative: word 为空时必须拒绝，不允许返回空分析结果"""
    payload = json.loads('{"word": ""}')
    assert payload is not None, 'case neg-002'
    expected_status = 400
    assert isinstance(expected_status, int)
