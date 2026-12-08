"""L1 文本静态 profile 生成（D4-part1）：hub.build_texts_profile / build --check。

Runs with the repo's venv: ``python -m pytest tools/test_texts_profile.py``.
形态口径与 OTT Core v1 Static Profile 一致（entries.json / entries/<id>.json /
segments/<revision>/<n>.txt / sources.json / ott.json），由 typetype 客户端
的 InstanceClient 直接消费（见 typetype tests/test_ott_sdk_texts_library.py）。
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import hub
import texts_check

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent

LONG_BODY = "春眠不觉晓，处处闻啼鸟。" * 200  # 12 字 x 200 = 2400 字，长文走 segmented


def _long_text() -> str:
    return (
        "---\n"
        "title: 长文测试\n"
        "author: 测试作者\n"
        "source: 《测试集》；公有领域\n"
        "license: public-domain\n"
        f"---\n{LONG_BODY}\n"
    )


def _make_texts_dir(tmp_path: Path, extra: dict[str, str] | None = None) -> Path:
    texts_dir = tmp_path / "texts"
    shutil.copytree(ROOT / "texts", texts_dir, ignore=shutil.ignore_patterns("entries", "segments", "entries.json", "sources.json", "ott.json"))
    for name, content in (extra or {}).items():
        (texts_dir / name).write_text(content, encoding="utf-8")
    return texts_dir


def test_shipped_profile_inline_shape():
    files = hub.build_texts_profile(ROOT)
    entries = json.loads(files["texts/entries.json"])["entries"]
    assert [e["entry_id"] for e in entries] == [
        "chunxiao",
        "dengguangquelou",
        "jingyesi",
    ]
    for entry in entries:
        assert entry["content_mode"] == "inline"
        assert entry["source_key"] == "texts"
        detail = json.loads(files[f"texts/entries/{entry['entry_id']}.json"])
        assert detail["content_hash"] == "sha256:" + hashlib.sha256(
            detail["content"].encode("utf-8")
        ).hexdigest()
        assert detail["current_revision_id"] == detail["revision_id"]
        assert detail["char_count"] == len(detail["content"])
        assert detail["license"] == "public-domain"
        assert detail["author"]
        assert detail["source"]
    assert "texts/segments/" not in "".join(files)
    sources = json.loads(files["texts/sources.json"])["sources"]
    assert sources[0]["source_key"] == "texts"
    assert sources[0]["entry_count"] == 3
    profile = json.loads(files["texts/ott.json"])
    assert profile["profiles"] == ["static"]
    assert profile["authority_id"] == "texts.ott-source-hub"
    assert profile["features"]["segmented_content"] is True


def test_long_text_segmented_and_reassembles(tmp_path):
    _make_texts_dir(tmp_path, {"changwen.txt": _long_text()})
    files = hub.build_texts_profile(tmp_path)
    detail = json.loads(files["texts/entries/changwen.json"])
    assert detail["content_mode"] == "segmented"
    assert "content" not in detail
    assert detail["segment_count"] == 3
    assert detail["segment_size_hint"] == 1000
    segments = "".join(
        files[f"texts/segments/{detail['revision_id']}/{i}.txt"]
        for i in range(1, 4)
    )
    assert segments == LONG_BODY
    assert len(files[f"texts/segments/{detail['revision_id']}/1.txt"]) == 1000
    assert len(files[f"texts/segments/{detail['revision_id']}/3.txt"]) == 400


def test_revision_changes_when_body_changes(tmp_path):
    texts_dir = _make_texts_dir(tmp_path)
    rev1 = hub.build_texts_profile(tmp_path)["texts/entries.json"]
    (texts_dir / "jingyesi.txt").write_text(
        (texts_dir / "jingyesi.txt").read_text(encoding="utf-8").replace(
            "低头思故乡。", "低头思故乡！。"
        ),
        encoding="utf-8",
    )
    files2 = hub.build_texts_profile(tmp_path)
    assert files2["texts/entries.json"] != rev1
    detail = json.loads(files2["texts/entries/jingyesi.json"])
    assert detail["current_revision_id"] != json.loads(rev1)["entries"][1][
        "current_revision_id"
    ]


def test_build_check_detects_stale_and_prunes(tmp_path):
    # 用最小根目录跑完整 build：复制 adapters / config / manifest / texts
    # / claims / registry（ADR-011 起 build 同步注册表 claims，缺 registry
    # 或 claims.json 的根不是完整根）。
    for name in ("adapters", "hub.config.json", "ott-repo.json", "claims.json", "registry"):
        src = ROOT / name
        dst = tmp_path / name
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    _make_texts_dir(tmp_path)
    assert hub.cmd_build(tmp_path, check=False) == 0
    assert hub.cmd_build(tmp_path, check=True) == 0
    # 残留旧生成文件 → --check 失败；重跑 build 后清理干净
    (tmp_path / "texts" / "entries" / "ghost.json").write_text("{}", encoding="utf-8")
    assert hub.cmd_build(tmp_path, check=True) == 1
    assert hub.cmd_build(tmp_path, check=False) == 0
    assert not (tmp_path / "texts" / "entries" / "ghost.json").exists()
    assert hub.cmd_build(tmp_path, check=True) == 0


def test_build_refuses_bad_text(tmp_path):
    for name in ("adapters", "hub.config.json", "ott-repo.json"):
        src = ROOT / name
        dst = tmp_path / name
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    texts_dir = _make_texts_dir(tmp_path)
    (texts_dir / "bad.txt").write_text("没有文件头\n正文正文正文正文正文。", encoding="utf-8")
    assert hub.cmd_build(tmp_path, check=False) == 1
    assert not (tmp_path / "texts" / "entries.json").exists()


def test_manifest_instance_entry_has_no_instance_id():
    manifest = json.loads((ROOT / "ott-repo.json").read_text(encoding="utf-8"))
    instances = [s for s in manifest["sources"] if s["type"] == "ott-instance"]
    assert len(instances) == 1
    entry = instances[0]
    assert "instance_id" not in entry
    assert set(entry) == {
        "type", "authority", "label", "endpoints", "tags", "default_enabled",
        "rights",  # D6：源级 rights（license/provenance/status）进 manifest
        "source_id",  # ADR-465：hub 内源稳定 id（认领键；与 authority 不同）
    }
    assert entry["source_id"] == "texts-library"
    assert entry["authority"] == "texts.ott-source-hub"
    assert [e["priority"] for e in entry["endpoints"]] == [1, 2, 3]
    assert all(e["profile"] == "static" for e in entry["endpoints"])
    assert all(e["url"].endswith("/texts/") for e in entry["endpoints"])


def test_texts_check_module_shape():
    assert texts_check.SEGMENT_SIZE == 1000
    assert texts_check.normalize_license("CC-BY-SA-4.0") == "CC-BY-SA"
    assert texts_check.normalize_license("ARR") is None
