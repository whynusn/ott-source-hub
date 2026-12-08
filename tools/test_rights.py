"""D6-part1 门禁：源级 rights 字段扩展 + 拒绝清单/合规词表扩充 + TAKEDOWN/NOTICE。

覆盖：build_source 四类源的 rights 发射（显式值与默认值）、非法 rights
在 validate 即被拦、new-source 骨架带 rights、真实 manifest 六源 rights、
新拒绝模式与新合规词的探针拒绝、既有三篇文本仍通过、NOTICE/TAKEDOWN
文件齐全。

运行：``python -m pytest tools/test_rights.py``（借用 typetype 的 .venv，
与本仓其他 tools 测试一致）。
"""

from __future__ import annotations

import json
from pathlib import Path

import hub
import texts_check

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
TEXTS = ROOT / "texts"

GOOD = """---
title: 测试诗
author: 测试作者
source: 《测试集》；公有领域
license: public-domain
language: zh
tags: 测试, 短诗
---
床前明月光，疑是地上霜。
举头望明月，低头思故乡。
"""


def _write_adapter(tmp_path: Path, sid: str, pkg: dict, extra: dict | None = None) -> Path:
    d = tmp_path / sid
    (d / "code").mkdir(parents=True)
    (d / "adapter.json").write_text(
        json.dumps(pkg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    for rel, content in (extra or {}).items():
        path = d / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return d


def _rule_pkg(sid: str, rights: dict | None = None) -> dict:
    pkg = {
        "id": sid, "type": "rule", "label": "测试源",
        "rule": "code/rule.json", "tags": [], "default_enabled": True,
    }
    if rights is not None:
        pkg["rights"] = rights
    return pkg


_RULE_JSON = json.dumps(
    {
        "kind": "json-api",
        "request": {"url": "https://api.example.com/x", "method": "GET"},
        "extract": {"title": "$.t", "content": "$.c"},
    },
    ensure_ascii=False, indent=2,
)


# ---- build_source：rights 发射 ----


def test_rule_explicit_rights_honored(tmp_path):
    pkg = _rule_pkg("a", {"license": "CC-BY", "provenance": "上游 A", "status": "disputed"})
    d = _write_adapter(tmp_path, "a", pkg, {"code/rule.json": _RULE_JSON})
    src = hub.build_source(tmp_path, d, pkg)
    assert src["rights"] == {"license": "CC-BY", "provenance": "上游 A", "status": "disputed"}


def test_rule_defaults_derive_provenance_from_request_url(tmp_path):
    pkg = _rule_pkg("a")
    d = _write_adapter(tmp_path, "a", pkg, {"code/rule.json": _RULE_JSON})
    src = hub.build_source(tmp_path, d, pkg)
    assert src["rights"] == {
        "license": "unknown",
        "provenance": "https://api.example.com/x",
        "status": "active",
    }


def test_bridge_defaults_derive_provenance_from_endpoint(tmp_path):
    pkg = {"id": "b", "type": "bridge", "label": "桥", "bridge_kind": "generic-http",
           "endpoint": "https://bridge.example.com/api", "tags": [], "default_enabled": True}
    d = _write_adapter(tmp_path, "b", pkg)
    src = hub.build_source(tmp_path, d, pkg)
    assert src["rights"]["provenance"] == "https://bridge.example.com/api"
    assert src["rights"]["license"] == "unknown"
    assert src["rights"]["status"] == "active"


def test_script_merges_min_api_level_with_governance_rights(tmp_path):
    pkg = {"id": "s", "type": "script", "label": "脚本",
           "script": "code/script.py",
           "script_url": "https://example.com/s.py",
           "permissions": {"network": []},
           "rights": {"min_api_level": 2, "license": "CC-BY-SA"},
           "tags": [], "default_enabled": True}
    d = _write_adapter(tmp_path, "s", pkg, {"code/script.py": "def fetch_entries():\n    return []\n"})
    src = hub.build_source(tmp_path, d, pkg)
    assert src["rights"] == {
        "min_api_level": 2, "license": "CC-BY-SA",
        "provenance": "https://example.com/s.py", "status": "active",
    }


def test_instance_rights_normalized_not_copied_raw(tmp_path):
    pkg = {"id": "i", "type": "instance", "label": "实例",
           "authority": "texts.example.org",
           "endpoints": [{"url": "https://example.org/texts/", "profile": "static", "priority": 1}],
           "tags": [], "default_enabled": True,
           "rights": {"license": "mixed", "provenance": "每篇见 front-matter", "status": "active", "bogus": 1}}
    d = _write_adapter(tmp_path, "i", pkg)
    try:
        hub.build_source(tmp_path, d, pkg)
    except ValueError as exc:
        assert "未知字段" in str(exc)
    else:
        raise AssertionError("含未知字段的 rights 应在 build 即报错")


def test_instance_defaults_derive_provenance_from_authority(tmp_path):
    pkg = {"id": "i", "type": "instance", "label": "实例",
           "authority": "texts.example.org",
           "endpoints": [{"url": "https://example.org/texts/", "profile": "static", "priority": 1}],
           "tags": [], "default_enabled": True}
    d = _write_adapter(tmp_path, "i", pkg)
    src = hub.build_source(tmp_path, d, pkg)
    assert src["rights"] == {
        "license": "unknown", "provenance": "texts.example.org", "status": "active",
    }


# ---- 非法 rights ----


def test_normalize_rejects_bad_values():
    for bad in (
        {"license": "MIT"},
        {"license": "CC-BY", "status": "removed"},
        {"license": "CC-BY", "provenance": "x" * 201},
        {"license": "CC-BY", "provenance": "  "},
        {"min_api_level": 0},
        {"min_api_level": "2"},
    ):
        try:
            hub.normalize_source_rights({"rights": bad}, "default-prov")
        except ValueError:
            pass
        else:
            raise AssertionError(f"应拒绝：{bad}")
    try:
        hub.normalize_source_rights({"rights": "CC-BY"}, "default-prov")
    except ValueError:
        pass
    else:
        raise AssertionError("非对象 rights 应拒绝")


def test_validate_rejects_bad_rights(tmp_path):
    repo = tmp_path / "repo"
    (repo / "adapters" / "bad").mkdir(parents=True)
    (repo / "hub.config.json").write_text(
        json.dumps({"signing": {"pubkey": "0" * 64}}, ensure_ascii=False), encoding="utf-8"
    )
    pkg = _rule_pkg("bad", {"license": "MIT"})
    (repo / "adapters" / "bad" / "adapter.json").write_text(
        json.dumps(pkg, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (repo / "adapters" / "bad" / "code").mkdir()
    (repo / "adapters" / "bad" / "code" / "rule.json").write_text(_RULE_JSON, encoding="utf-8")
    assert hub.cmd_validate(repo) == 1


def test_new_source_skeletons_carry_rights(tmp_path):
    for ptype in ("rule", "script", "bridge"):
        assert hub.cmd_new_source(tmp_path, f"ns-{ptype}", ptype) == 0
        pkg = json.loads(
            (tmp_path / "adapters" / f"ns-{ptype}" / "adapter.json").read_text(encoding="utf-8")
        )
        assert pkg["rights"]["license"] == "unknown"
        assert pkg["rights"]["status"] == "active"
        assert pkg["rights"]["provenance"]
    script_pkg = json.loads(
        (tmp_path / "adapters" / "ns-script" / "adapter.json").read_text(encoding="utf-8")
    )
    assert script_pkg["rights"]["min_api_level"] == 2


# ---- 真实 manifest ----


def test_real_manifest_all_sources_carry_rights():
    manifest = hub.build_manifest(ROOT)
    assert len(manifest["sources"]) == 6
    for src in manifest["sources"]:
        rights = src["rights"]
        assert rights["license"] in hub.RIGHTS_LICENSES
        assert rights["status"] in hub.RIGHTS_STATUSES
        assert 0 < len(rights["provenance"]) <= 200

    def _find(label: str) -> dict:
        return next(s for s in manifest["sources"] if s["label"] == label)

    assert _find("社区文本库（静态）")["rights"]["license"] == "mixed"
    zenquotes = _find("英文名言（zenquotes）")
    assert zenquotes["rights"]["min_api_level"] == 2
    assert zenquotes["rights"]["license"] == "unknown"
    assert _find("英文笑话")["rights"]["provenance"].startswith("v2.jokeapi.dev")
    # 规则内 rights（min_api_level）不受源级 rights 影响
    hitokoto = _find("一言（中文句子）")
    assert hitokoto["rule"]["rights"] == {"min_api_level": 1}


# ---- 拒绝清单 / 合规词表扩充 ----


def _real_wordlists():
    return (
        texts_check.load_wordlist(TEXTS / "deny-list.txt"),
        texts_check.load_wordlist(TEXTS / "compliance-words.txt"),
    )


def _check(tmp_path: Path, name: str, content: str):
    deny, comp = _real_wordlists()
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return texts_check.check_text_file(path, deny, comp)


def test_deny_list_new_patterns_reject(tmp_path):
    for field, value in (
        ("source", "转载自某网络小说站"),
        ("source", "2024 年模拟题精选"),
        ("title", "网络小说选"),
        ("source", "某歌谱网"),
        ("source", "教辅资料汇编"),
    ):
        content = GOOD.replace("source: 《测试集》；公有领域", f"source: {value}") if field == "source" else GOOD.replace("title: 测试诗", f"title: {value}")
        _, errors = _check(tmp_path, "probe.txt", content)
        assert errors, value
        assert any("拒绝清单" in e for e in errors), errors


def test_compliance_new_words_reject(tmp_path):
    for word in ("冰毒", "六合彩", "人口贩卖", "制造炸弹", "邪教", "强奸", "赌球"):
        content = GOOD + f"\n这句正文里出现了{word}一词。\n"
        _, errors = _check(tmp_path, "probe.txt", content)
        assert errors, word
        assert any("合规" in e for e in errors), errors


def test_existing_texts_still_pass_with_expanded_lists():
    entries, errors = texts_check.check_all(ROOT)
    assert errors == []
    assert {e["id"] for e in entries} == {"jingyesi", "dengguangquelou", "chunxiao"}


# ---- TAKEDOWN / NOTICE ----


def test_notice_and_takedown_present():
    notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
    assert "CC-BY-SA-4.0" in notice
    assert "TAKEDOWN" in notice
    assert "规则不等于内容" in notice
    assert "mixed" in notice
    takedown = (ROOT / "TAKEDOWN.md").read_text(encoding="utf-8")
    assert "[takedown]" in takedown
    assert "taken-down" in takedown
    assert "disputed" in takedown
    assert "申诉" in takedown
