"""L1 文本投稿检查器（D4-part1）：front-matter / 许可 / 查重 / 合规扫描。

Runs with the repo's venv: ``python -m pytest tools/test_texts_check.py``.
"""

from __future__ import annotations

from pathlib import Path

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


def _write(tmp_path: Path, name: str, content: str) -> Path:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def _check(tmp_path: Path, name: str, content: str):
    path = _write(tmp_path, name, content)
    return texts_check.check_text_file(path, ["歌词", "真题"], ["赌博", "诈骗"])


def test_good_file_passes(tmp_path):
    entry, errors = _check(tmp_path, "ceshi.txt", GOOD)
    assert errors == []
    assert entry["id"] == "ceshi"
    assert entry["title"] == "测试诗"
    assert entry["license"] == "public-domain"
    assert entry["char_count"] == len(entry["body"])
    assert entry["content_hash"].startswith("sha256:")
    assert entry["revision_id"].startswith("r")


def test_missing_front_matter_rejected(tmp_path):
    _, errors = _check(tmp_path, "a.txt", "没有文件头\n正文正文正文正文正文。")
    assert any("---" in e for e in errors)


def test_missing_license_rejected(tmp_path):
    content = GOOD.replace("license: public-domain\n", "")
    _, errors = _check(tmp_path, "a.txt", content)
    assert any("license" in e for e in errors)


def test_bad_license_rejected_and_variants_normalized(tmp_path):
    _, errors = _check(tmp_path, "a.txt", GOOD.replace("public-domain", "ARR"))
    assert any("不在白名单" in e for e in errors)
    entry, errors = _check(tmp_path, "b.txt", GOOD.replace("public-domain", "CC-BY-4.0"))
    assert errors == []
    assert entry["license"] == "CC-BY"


def test_unknown_front_matter_field_rejected(tmp_path):
    content = GOOD.replace("language: zh\n", "language: zh\nlicence: public-domain\n")
    _, errors = _check(tmp_path, "a.txt", content)
    assert any("未知字段" in e for e in errors)


def test_bad_id_rejected(tmp_path):
    _, errors = _check(tmp_path, "Jingyesi.txt", GOOD)
    assert any("id" in e for e in errors)


def test_bom_rejected(tmp_path):
    _, errors = _check(tmp_path, "a.txt", "\ufeff" + GOOD)
    assert any("BOM" in e for e in errors)


def test_short_body_rejected(tmp_path):
    head = GOOD.split("---\n", 2)
    content = head[0] + "---\n" + head[1] + "---\n短。\n"
    _, errors = _check(tmp_path, "a.txt", content)
    assert any("不足" in e for e in errors)


def test_deny_list_hits_source(tmp_path):
    content = GOOD.replace("《测试集》；公有领域", "某歌词网转载")
    _, errors = _check(tmp_path, "a.txt", content)
    assert any("拒绝清单" in e for e in errors)


def test_compliance_word_hits_body(tmp_path):
    content = GOOD + "赌博害人。"
    _, errors = _check(tmp_path, "a.txt", content)
    assert any("合规扫描" in e for e in errors)


def test_check_all_catches_duplicates(tmp_path):
    texts_dir = tmp_path / "texts"
    texts_dir.mkdir()
    (texts_dir / "deny-list.txt").write_text("", encoding="utf-8")
    (texts_dir / "compliance-words.txt").write_text("", encoding="utf-8")
    (texts_dir / "a.txt").write_text(GOOD, encoding="utf-8")
    (texts_dir / "b.txt").write_text(GOOD, encoding="utf-8")
    _, errors = texts_check.check_all(tmp_path)
    assert any("重复" in e for e in errors)


def test_check_all_catches_same_title_author(tmp_path):
    texts_dir = tmp_path / "texts"
    texts_dir.mkdir()
    (texts_dir / "deny-list.txt").write_text("", encoding="utf-8")
    (texts_dir / "compliance-words.txt").write_text("", encoding="utf-8")
    (texts_dir / "a.txt").write_text(GOOD, encoding="utf-8")
    other = GOOD.replace("举头望明月，低头思故乡。", "举头望明月，低头想故乡。")
    (texts_dir / "b.txt").write_text(other, encoding="utf-8")
    _, errors = texts_check.check_all(tmp_path)
    assert any("同一标题 + 作者" in e for e in errors)


def test_check_all_rejects_unknown_top_level_file(tmp_path):
    texts_dir = tmp_path / "texts"
    texts_dir.mkdir()
    (texts_dir / "deny-list.txt").write_text("", encoding="utf-8")
    (texts_dir / "compliance-words.txt").write_text("", encoding="utf-8")
    (texts_dir / "a.txt").write_text(GOOD, encoding="utf-8")
    (texts_dir / "notes.md").write_text("x", encoding="utf-8")
    _, errors = texts_check.check_all(tmp_path)
    assert any("未知文件" in e for e in errors)


def test_shipped_pilot_texts_pass(tmp_path):
    entries, errors = texts_check.check_all(ROOT)
    assert errors == []
    assert {e["id"] for e in entries} == {"jingyesi", "dengguangquelou", "chunxiao"}
    assert all(e["license"] == "public-domain" for e in entries)
