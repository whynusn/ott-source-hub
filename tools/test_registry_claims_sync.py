"""ADR-011：注册表 claims 同步（claims.json → registry/registry.json）。

覆盖：导出条目（顺序保留、note 不进注册表、坏条目跳过、缺文件为空）；
同步检查（同步 / 缺 claims 键 / 漂移 / 注册表缺失）；写回（只改 claims
一键、紧凑排序格式保留、返回条数）；build_source 给四类源盖 source_id。

运行：``PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 <typetype 的 .venv>/bin/python
-m pytest tools/test_registry_claims_sync.py``（与本仓其他 tools 测试一致）。
"""

from __future__ import annotations

import json
from pathlib import Path

import hub

REPO_ID = "io.github.whynusn.ott-source-hub"


def _write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def _claims_doc(claims) -> dict:
    return {"version": 1, "claims": claims}


def _one_claim(**overrides) -> dict:
    claim = {"source_id": "hitokoto", "claimed_by": "whynusn", "since": "2026-11-24"}
    claim.update(overrides)
    return claim


def _registry_doc(claims=None) -> dict:
    doc = {
        "protocol": "ott-registry",
        "version": "1.0",
        "type": "registry",
        "registry_id": "io.github.whynusn.ott-registry",
        "name": "OTT Registry",
        "updated_at": "2026-11-12T19:00:00+08:00",
        "hubs": [
            {
                "repo_id": REPO_ID,
                "name": "OTT Source Hub",
                "manifest_url": "https://example.org/ott-repo.json",
                "pubkey_fingerprint": "8b8392d551ddb45173db18ceb076d8cbb0eb46990b91a33a60b51edb45900335",
                "status": "active",
            }
        ],
    }
    if claims is not None:
        doc["claims"] = claims
    return doc


def test_registry_claims_entries_export(tmp_path):
    _write(
        tmp_path / "claims.json",
        _claims_doc(
            [
                _one_claim(note="内部备注，不进注册表"),
                _one_claim(source_id="jisubei", claimed_by="someone", since="2026-11-20"),
            ]
        ),
    )
    entries = hub.registry_claims_entries(tmp_path, REPO_ID)
    assert entries == [
        {
            "repo_id": REPO_ID,
            "source_id": "hitokoto",
            "claimed_by": "whynusn",
            "since": "2026-11-24",
        },
        {
            "repo_id": REPO_ID,
            "source_id": "jisubei",
            "claimed_by": "someone",
            "since": "2026-11-20",
        },
    ]


def test_registry_claims_entries_skips_bad_and_missing(tmp_path):
    _write(
        tmp_path / "claims.json",
        _claims_doc([_one_claim(), {"source_id": "x"}, "not-a-claim"]),
    )
    assert len(hub.registry_claims_entries(tmp_path, REPO_ID)) == 1
    assert hub.registry_claims_entries(tmp_path / "no-such-dir", REPO_ID) == []


def test_check_sync_passes_when_in_sync(tmp_path):
    claims = [_one_claim()]
    _write(tmp_path / "claims.json", _claims_doc(claims))
    _write(
        tmp_path / "registry" / "registry.json",
        _registry_doc(
            [
                {
                    "repo_id": REPO_ID,
                    "source_id": "hitokoto",
                    "claimed_by": "whynusn",
                    "since": "2026-11-24",
                }
            ]
        ),
    )
    assert hub.check_registry_claims_sync(tmp_path, REPO_ID) == []


def test_check_sync_flags_missing_and_drift(tmp_path):
    _write(tmp_path / "claims.json", _claims_doc([_one_claim()]))
    _write(tmp_path / "registry" / "registry.json", _registry_doc())
    errors = hub.check_registry_claims_sync(tmp_path, REPO_ID)
    assert any("缺少 claims" in e for e in errors)
    _write(
        tmp_path / "registry" / "registry.json",
        _registry_doc(
            [
                {
                    "repo_id": REPO_ID,
                    "source_id": "hitokoto",
                    "claimed_by": "someone-else",
                    "since": "2026-11-24",
                }
            ]
        ),
    )
    errors = hub.check_registry_claims_sync(tmp_path, REPO_ID)
    assert any("不同步" in e for e in errors)
    assert hub.check_registry_claims_sync(tmp_path / "no-such-dir", REPO_ID) != []


def test_sync_writes_only_claims_key_and_keeps_format(tmp_path):
    _write(tmp_path / "claims.json", _claims_doc([_one_claim()]))
    registry_path = tmp_path / "registry" / "registry.json"
    _write(registry_path, _registry_doc())
    assert hub.sync_registry_claims(tmp_path, REPO_ID) == 1
    raw = registry_path.read_text(encoding="utf-8")
    data = json.loads(raw)
    assert len(data["claims"]) == 1
    assert data["hubs"][0]["repo_id"] == REPO_ID
    # 紧凑排序格式保留：单行、无尾换行、键已排序（与 shipped 文件同款）。
    assert "\n" not in raw
    assert raw == json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    assert hub.check_registry_claims_sync(tmp_path, REPO_ID) == []
    assert hub.sync_registry_claims(tmp_path / "no-such-dir", REPO_ID) == -1


def test_build_source_stamps_source_id(tmp_path):
    # rule：读 code/rule.json；bridge / instance 不读文件；script 读脚本
    # 文件算 checksum——四类各建一个最小包。
    rule_dir = tmp_path / "hitokoto"
    (rule_dir / "code").mkdir(parents=True)
    (rule_dir / "code" / "rule.json").write_text(
        json.dumps({"request": {"url": "https://example.org/"}, "extract": {}}),
        encoding="utf-8",
    )
    rule = hub.build_source(
        tmp_path,
        rule_dir,
        {"id": "hitokoto", "type": "rule", "label": "x", "rule": "code/rule.json"},
    )
    assert rule["rule_id"] == "hitokoto" and rule["source_id"] == "hitokoto"

    bridge = hub.build_source(
        tmp_path,
        tmp_path / "jinrishici",
        {
            "id": "jinrishici",
            "type": "bridge",
            "label": "x",
            "bridge_kind": "generic-http",
            "endpoint": "https://example.org/api",
        },
    )
    assert bridge["source_id"] == "jinrishici"

    instance = hub.build_source(
        tmp_path,
        tmp_path / "texts-library",
        {
            "id": "texts-library",
            "type": "instance",
            "label": "x",
            "authority": "texts.example.org",
            "endpoints": [{"url": "https://example.org/texts/"}],
        },
    )
    assert instance["source_id"] == "texts-library"
    assert instance["authority"] == "texts.example.org"

    script_dir = tmp_path / "zenquotes"
    (script_dir / "code").mkdir(parents=True)
    (script_dir / "code" / "script.py").write_text("def fetch_entries():\n    return []\n", encoding="utf-8")
    script = hub.build_source(
        tmp_path,
        script_dir,
        {
            "id": "zenquotes",
            "type": "script",
            "label": "x",
            "script_url": "https://example.org/curate.py",
            "script": "code/script.py",
            "permissions": {"network": ["example.org"]},
        },
    )
    assert script["source_id"] == "zenquotes"
