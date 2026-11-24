"""ADR-009 门禁：源认领登记 claims.json + rights.status unmaintained。

覆盖：种子 claims.json 通过；非法认领（未知源、重复、坏 handle、坏日期、
未来日期、缺文件、错 version、未知字段）全被 validate_claims 拦下；
normalize_source_rights 接受 unmaintained。
ADR-011：认领与 unmaintained 共存是中间态（有人接手、状态待改回），不再
拒绝——test_unmaintained_source_claim_is_intermediate_state 锁死。

运行：``PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 <typetype 的 .venv>/bin/python
-m pytest tools/test_claims.py``（与本仓其他 tools 测试一致）。
"""

from __future__ import annotations

import json
from pathlib import Path

import hub

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent

ALL_ACTIVE = {
    "hitokoto": "active",
    "jisubei": "active",
    "jinrishici": "active",
    "zenquotes": "active",
    "texts-library": "active",
    "jokeapi": "active",
}


def _write_claims(tmp_path: Path, data: dict) -> Path:
    p = tmp_path / "claims.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return p


def _one_claim(**overrides) -> dict:
    claim = {"source_id": "hitokoto", "claimed_by": "whynusn", "since": "2026-11-24"}
    claim.update(overrides)
    return claim


def _claims_doc(claims) -> dict:
    return {"version": 1, "claims": claims}


def test_seed_claims_pass():
    assert hub.validate_claims(ROOT, ALL_ACTIVE) == []


def test_rights_status_accepts_unmaintained():
    assert "unmaintained" in hub.RIGHTS_STATUSES
    rights = hub.normalize_source_rights(
        {"rights": {"license": "unknown", "provenance": "x", "status": "unmaintained"}},
        "x",
    )
    assert rights["status"] == "unmaintained"


def test_missing_claims_file(tmp_path):
    assert any("缺少 claims.json" in e for e in hub.validate_claims(tmp_path, ALL_ACTIVE))


def test_empty_claims_list_passes(tmp_path):
    _write_claims(tmp_path, _claims_doc([]))
    assert hub.validate_claims(tmp_path, ALL_ACTIVE) == []


def test_unknown_source_rejected(tmp_path):
    _write_claims(tmp_path, _claims_doc([_one_claim(source_id="no-such-source")]))
    errors = hub.validate_claims(tmp_path, ALL_ACTIVE)
    assert any("no-such-source" in e and "不是现存源" in e for e in errors)


def test_duplicate_claim_rejected(tmp_path):
    _write_claims(
        tmp_path,
        _claims_doc([_one_claim(), _one_claim(claimed_by="someone-else")]),
    )
    errors = hub.validate_claims(tmp_path, ALL_ACTIVE)
    assert any("已被认领" in e for e in errors)


def test_bad_handle_rejected(tmp_path):
    for bad in ("-leading-dash", "trailing-dash-", "has space", "a" * 40, ""):
        _write_claims(tmp_path, _claims_doc([_one_claim(claimed_by=bad)]))
        errors = hub.validate_claims(tmp_path, ALL_ACTIVE)
        assert any("不是合法 GitHub handle" in e for e in errors), bad


def test_bad_since_rejected(tmp_path):
    for bad in ("2026-13-01", "2026-02-30", "24/11/2026", "2026-11-24T00:00:00"):
        _write_claims(tmp_path, _claims_doc([_one_claim(since=bad)]))
        errors = hub.validate_claims(tmp_path, ALL_ACTIVE)
        assert any("since" in e for e in errors), bad


def test_future_since_rejected(tmp_path):
    _write_claims(tmp_path, _claims_doc([_one_claim(since="2999-01-01")]))
    errors = hub.validate_claims(tmp_path, ALL_ACTIVE)
    assert any("晚于今天" in e for e in errors)


def test_unmaintained_source_claim_is_intermediate_state(tmp_path):
    """ADR-011：认领与 unmaintained 共存是中间态，不再拒绝。

    有人认领但 manifest 状态还没改回 active——认领即“有人接手”的信号，
    注册表把它发给客户端，客户端改显示“已认领”。旧规则（须先删认领）
    让中间态根本记不下来，已废止。
    """
    statuses = dict(ALL_ACTIVE, hitokoto="unmaintained")
    _write_claims(tmp_path, _claims_doc([_one_claim()]))
    assert hub.validate_claims(tmp_path, statuses) == []


def test_wrong_version_rejected(tmp_path):
    doc = _claims_doc([_one_claim()])
    doc["version"] = 2
    _write_claims(tmp_path, doc)
    errors = hub.validate_claims(tmp_path, ALL_ACTIVE)
    assert any("version 必须是 1" in e for e in errors)


def test_unknown_keys_rejected(tmp_path):
    doc = _claims_doc([_one_claim(bogus="x")])
    doc["extra_top"] = 1
    _write_claims(tmp_path, doc)
    errors = hub.validate_claims(tmp_path, ALL_ACTIVE)
    assert any("未知顶层字段" in e for e in errors)
    assert any("未知字段" in e for e in errors)


def test_note_too_long_rejected(tmp_path):
    _write_claims(tmp_path, _claims_doc([_one_claim(note="x" * 201)]))
    errors = hub.validate_claims(tmp_path, ALL_ACTIVE)
    assert any("note" in e for e in errors)
