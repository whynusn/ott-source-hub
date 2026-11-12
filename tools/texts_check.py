#!/usr/bin/env python3
"""L1 文本投稿检查器（D4-part1）：texts/*.txt 的入库门禁。

检查项（见 texts/README.md）：
  front-matter 格式（--- 包裹、key: value 单行、未知/重复键拒绝）
  必填字段 title / author / source / license，长度上限
  许可白名单（CC0 / public-domain / CC-BY / CC-BY-SA / original，归一化）
  id 规则（文件名 stem，[a-z0-9][a-z0-9_]*，与 Static Profile entry_id 口径一致）
  正文长度 10–20000 字；UTF-8、无 BOM
  拒绝清单（deny-list.txt，匹配 source / title）
  合规扫描（compliance-words.txt，匹配正文；命中即失败，进人工复核）
  查重（归一化正文 sha256 全仓唯一；同一 title + author 只收一份）
  目录整洁（texts/ 顶层只允许约定的文件 + *.txt）

仅依赖 Python 标准库。hub.py build 在生成静态 profile 前先跑本检查，
坏文本进不了构建产物；CI 另有独立步骤 `python tools/hub.py texts`。
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

MIN_BODY_CHARS = 10
MAX_BODY_CHARS = 20000
MAX_TITLE_CHARS = 100
MAX_AUTHOR_CHARS = 50
MAX_SOURCE_CHARS = 200
MAX_TAGS = 10
MAX_TAG_CHARS = 20
SEGMENT_SIZE = 1000  # 与 typetype 客户端 DEFAULT_STATIC_SEGMENT_SIZE 一致

ENTRY_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_]*$")
LICENSES = {
    "cc0": "CC0",
    "cc0-1.0": "CC0",
    "public-domain": "public-domain",
    "public domain": "public-domain",
    "cc-by": "CC-BY",
    "cc-by-4.0": "CC-BY",
    "cc-by-sa": "CC-BY-SA",
    "cc-by-sa-4.0": "CC-BY-SA",
    "original": "original",
}
REQUIRED_FIELDS = ("title", "author", "source", "license")
OPTIONAL_FIELDS = ("language", "tags")
KNOWN_FIELDS = REQUIRED_FIELDS + OPTIONAL_FIELDS

# texts/ 顶层允许的非 .txt 文件（README / 词表 / 构建产物）
ALLOWED_TOP_LEVEL = {
    "README.md",
    "deny-list.txt",
    "compliance-words.txt",
    "entries.json",
    "sources.json",
    "ott.json",
}


def normalize_license(raw: str) -> str | None:
    """许可值归一化；不在白名单返回 None。"""
    return LICENSES.get(raw.strip().lower())


def normalize_body(body: str) -> str:
    """正文归一化：统一换行、每行去尾空白、去首尾空行。查重与哈希都用它。"""
    lines = body.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    lines = [line.rstrip() for line in lines]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def revision_id_for(body: str) -> str:
    """内容派生 revision：正文一改即变（Static Profile 分段路径用它）。"""
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    return "r" + digest[:12]


def content_hash_for(body: str) -> str:
    return "sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest()


def parse_front_matter(text: str) -> tuple[dict, str, list[str]]:
    """解析 `---` 文件头。返回 (meta, body, errors)。"""
    errors: list[str] = []
    if text.startswith("\ufeff"):
        return {}, "", ["文件含 UTF-8 BOM，请保存为无 BOM 的 UTF-8"]
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return {}, "", ["文件必须以 `---` 开头的文件头块起始"]
    try:
        close = lines.index("---", 1)
    except ValueError:
        return {}, "", ["文件头缺少结束的 `---` 行"]
    meta: dict[str, str] = {}
    for raw in lines[1:close]:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            errors.append(f"文件头行不是 `key: value` 形式：{raw!r}")
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip()
        if key not in KNOWN_FIELDS:
            errors.append(f"文件头未知字段 {key!r}（允许：{', '.join(KNOWN_FIELDS)}）")
            continue
        if key in meta:
            errors.append(f"文件头字段重复：{key}")
            continue
        meta[key] = value
    body = "\n".join(lines[close + 1:])
    return meta, body, errors


def load_wordlist(path: Path) -> list[str]:
    """词表文件：一行一个模式，`#` 注释、空行忽略；不存在返回空表。"""
    if not path.exists():
        return []
    words = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            words.append(line)
    return words


def parse_tags(raw: str) -> list[str]:
    parts = re.split(r"[,，]", raw)
    return [p.strip() for p in parts if p.strip()]


def check_text_file(
    path: Path, deny_list: list[str], compliance_words: list[str]
) -> tuple[dict | None, list[str]]:
    """检查单个 .txt。返回 (entry, errors)；有错误时 entry 为 None。"""
    errors: list[str] = []
    stem = path.stem
    prefix = f"texts/{path.name}"
    if not ENTRY_ID_RE.match(stem):
        errors.append(
            f"{prefix}：id {stem!r} 须匹配 [a-z0-9][a-z0-9_]*（小写英文 / 数字 / 下划线）"
        )
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None, [f"{prefix}：不是合法 UTF-8 编码"]
    meta, body, fm_errors = parse_front_matter(text)
    errors.extend(f"{prefix}：{e}" for e in fm_errors)
    if fm_errors:
        return None, errors

    for field in REQUIRED_FIELDS:
        if not meta.get(field):
            errors.append(f"{prefix}：文件头缺必填字段 {field}")
    if errors:
        return None, errors

    title = meta["title"]
    author = meta["author"]
    source = meta["source"]
    license_raw = meta["license"]
    license_value = normalize_license(license_raw)
    if license_value is None:
        errors.append(
            f"{prefix}：license {license_raw!r} 不在白名单 "
            f"（CC0 / public-domain / CC-BY / CC-BY-SA / original）"
        )
    if len(title) > MAX_TITLE_CHARS:
        errors.append(f"{prefix}：title 超过 {MAX_TITLE_CHARS} 字")
    if len(author) > MAX_AUTHOR_CHARS:
        errors.append(f"{prefix}：author 超过 {MAX_AUTHOR_CHARS} 字")
    if len(source) > MAX_SOURCE_CHARS:
        errors.append(f"{prefix}：source 超过 {MAX_SOURCE_CHARS} 字")
    language = meta.get("language", "zh") or "zh"
    tags = parse_tags(meta.get("tags", "")) if meta.get("tags") else []
    if len(tags) > MAX_TAGS:
        errors.append(f"{prefix}：tags 超过 {MAX_TAGS} 个")
    for tag in tags:
        if len(tag) > MAX_TAG_CHARS:
            errors.append(f"{prefix}：tag {tag!r} 超过 {MAX_TAG_CHARS} 字")

    body_norm = normalize_body(body)
    if len(body_norm) < MIN_BODY_CHARS:
        errors.append(f"{prefix}：正文不足 {MIN_BODY_CHARS} 字")
    if len(body_norm) > MAX_BODY_CHARS:
        errors.append(f"{prefix}：正文超过 {MAX_BODY_CHARS} 字")

    haystack_deny = f"{source}\n{title}".lower()
    for pattern in deny_list:
        if pattern.lower() in haystack_deny:
            errors.append(
                f"{prefix}：命中拒绝清单 {pattern!r}（见 texts/deny-list.txt）"
            )
    body_lower = body_norm.lower()
    for word in compliance_words:
        if word.lower() in body_lower:
            errors.append(
                f"{prefix}：命中合规扫描词 {word!r}，进人工复核"
                "（误拦请在 PR 中说明，由维护者调整词表）"
            )
    if errors:
        return None, errors

    return {
        "id": stem,
        "title": title,
        "author": author,
        "source": source,
        "license": license_value,
        "language": language,
        "tags": tags,
        "body": body_norm,
        "char_count": len(body_norm),
        "body_sha256": hashlib.sha256(body_norm.encode("utf-8")).hexdigest(),
        "revision_id": revision_id_for(body_norm),
        "content_hash": content_hash_for(body_norm),
    }, []


def check_all(root: Path) -> tuple[list[dict], list[str]]:
    """检查 texts/ 全目录。返回 (entries, errors)。"""
    texts_dir = root / "texts"
    errors: list[str] = []
    entries: list[dict] = []
    if not texts_dir.is_dir():
        return [], ["缺少 texts/ 目录"]
    deny_list = load_wordlist(texts_dir / "deny-list.txt")
    compliance_words = load_wordlist(texts_dir / "compliance-words.txt")

    for child in sorted(texts_dir.iterdir()):
        if child.is_dir():
            if child.name not in ("entries", "segments"):
                errors.append(f"texts/{child.name}：未知子目录（构建产物只允许 entries/ 与 segments/）")
            continue
        if child.suffix == ".txt" and child.name not in (
            "deny-list.txt",
            "compliance-words.txt",
        ):
            entry, file_errors = check_text_file(child, deny_list, compliance_words)
            errors.extend(file_errors)
            if entry is not None:
                entries.append(entry)
        elif child.name not in ALLOWED_TOP_LEVEL:
            errors.append(
                f"texts/{child.name}：未知文件（请放到子目录或更新 texts_check.py 的允许列表）"
            )

    seen_body: dict[str, str] = {}
    seen_title_author: dict[tuple[str, str], str] = {}
    for entry in entries:
        prev = seen_body.get(entry["body_sha256"])
        if prev is not None:
            errors.append(
                f"texts/{entry['id']}.txt：正文与 texts/{prev}.txt 重复（查重）"
            )
        else:
            seen_body[entry["body_sha256"]] = entry["id"]
        key = (entry["title"], entry["author"])
        prev_id = seen_title_author.get(key)
        if prev_id is not None:
            errors.append(
                f"texts/{entry['id']}.txt：同一标题 + 作者已存在于 texts/{prev_id}.txt，"
                "请在标题后加（其一）/（其二）区分"
            )
        else:
            seen_title_author[key] = entry["id"]
    return entries, errors


def main() -> int:
    parser = argparse.ArgumentParser(description="L1 文本投稿检查：texts/*.txt 入库门禁")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args()
    entries, errors = check_all(args.root)
    if errors:
        for e in errors:
            print(f"错误：{e}", file=sys.stderr)
        return 1
    print(f"texts OK：{len(entries)} 篇（格式 / 许可 / 查重 / 合规扫描全部通过）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
