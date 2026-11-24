#!/usr/bin/env python3
"""ott-source-hub 仓库工具：adapter 包是唯一事实来源，ott-repo.json 是构建产物。

子命令：
  build       由 hub.config.json + adapters/*/adapter.json 聚合生成 ott-repo.json
  validate    校验所有 adapter 包的结构完整性
  verify      校验已提交 ott-repo.json 的 Ed25519 签名自洽 + 脚本 checksum
  fixtures    用 fixtures/responses 回放 ott-script 的 fetch_entries() 并比对 expected
  sign        用维护者私钥（种子文件）对 ott-repo.json 重新签名（本地/CI 受保护环境）
  new-source  生成新源的 adapter 包脚手架
  texts       L1 文本投稿检查：texts/*.txt 的格式 / 许可 / 查重 / 合规扫描
              （build 在生成静态 profile 前也会先跑，坏文本进不了构建产物）

设计约束：仅依赖 Python 标准库（Ed25519 为内置纯 Python 实现，RFC 8032），
保证任何贡献者零安装即可运行。签名口径与 OTT 协议一致：
canonical bytes = manifest 剔除 trust 键后 json.dumps(sort_keys=True,
ensure_ascii=False, separators=(",", ":")) 的 UTF-8 字节。
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
import types
from datetime import date, datetime
from pathlib import Path

try:
    import texts_check
except ImportError:  # 以模块方式运行等场景：显式把 tools/ 加进导入路径
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import texts_check

# ---------------------------------------------------------------- Ed25519 ---
# 纯 Python Ed25519（RFC 8032），扩展坐标。仅用于清单签名/验签，数据量小。

_Q = 2**255 - 19
_L = 2**252 + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _Q - 2, _Q)) % _Q
_I = pow(2, (_Q - 1) // 4, _Q)
_BY = 46316835694926478169428394003475163141307993866256225615783033603165251855960
_IDENTITY = (0, 1, 1, 0)


def _pt_add(P, Q):
    X1, Y1, Z1, T1 = P
    X2, Y2, Z2, T2 = Q
    a = (Y1 - X1) * (Y2 - X2) % _Q
    b = (Y1 + X1) * (Y2 + X2) % _Q
    c = 2 * _D * T1 * T2 % _Q
    d = 2 * Z1 * Z2 % _Q
    e = (b - a) % _Q
    f = (d - c) % _Q
    g = (d + c) % _Q
    h = (b + a) % _Q
    return (e * f % _Q, g * h % _Q, f * g % _Q, e * h % _Q)


def _pt_dbl(P):
    X1, Y1, Z1, _ = P
    a = X1 * X1 % _Q
    b = Y1 * Y1 % _Q
    c = 2 * Z1 * Z1 % _Q
    d = (-a) % _Q
    e = ((X1 + Y1) ** 2 - a - b) % _Q
    g = (d + b) % _Q
    f = (g - c) % _Q
    h = (d - b) % _Q
    return (e * f % _Q, g * h % _Q, f * g % _Q, e * h % _Q)


def _pt_mul(P, e):
    result = _IDENTITY
    while e > 0:
        if e & 1:
            result = _pt_add(result, P)
        P = _pt_dbl(P)
        e >>= 1
    return result


def _pt_encode(P):
    X, Y, Z, _ = P
    zinv = pow(Z, _Q - 2, _Q)
    x = X * zinv % _Q
    y = Y * zinv % _Q
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


def _xrecover(y):
    xx = (y * y - 1) * pow(_D * y * y + 1, _Q - 2, _Q) % _Q
    x = pow(xx, (_Q + 3) // 8, _Q)
    if (x * x - xx) % _Q != 0:
        x = x * _I % _Q
    if x & 1:
        x = _Q - x
    return x


# 基点由 y=4/5 推导 x（避免手抄 Bx 长整数出错）
_BX = _xrecover(_BY)
_B = (_BX, _BY, 1, _BX * _BY % _Q)


def _pt_decode(s: bytes):
    if len(s) != 32:
        raise ValueError("point must be 32 bytes")
    raw = int.from_bytes(s, "little")
    y = raw & ((1 << 255) - 1)
    sign = raw >> 255
    if y >= _Q:
        raise ValueError("y out of range")
    x = _xrecover(y)
    if (x & 1) != sign:
        x = (_Q - x) % _Q
    # 曲线方程校验：-x^2 + y^2 = 1 + d x^2 y^2
    if (-x * x + y * y - 1 - _D * x * x * y * y) % _Q != 0:
        raise ValueError("point not on curve")
    return (x, y, 1, x * y % _Q)


def ed25519_sign(seed: bytes, msg: bytes) -> tuple[bytes, bytes]:
    """返回 (signature, public_key)。seed 为 32 字节私钥种子。"""
    if len(seed) != 32:
        raise ValueError("seed must be 32 bytes")
    h = hashlib.sha512(seed).digest()
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    prefix = h[32:]
    pub = _pt_encode(_pt_mul(_B, a))
    r = int.from_bytes(hashlib.sha512(prefix + msg).digest(), "little") % _L
    r_enc = _pt_encode(_pt_mul(_B, r))
    k = int.from_bytes(hashlib.sha512(r_enc + pub + msg).digest(), "little") % _L
    s = (r + k * a) % _L
    return r_enc + s.to_bytes(32, "little"), pub


def ed25519_verify(pub: bytes, sig: bytes, msg: bytes) -> bool:
    if len(pub) != 32 or len(sig) != 64:
        return False
    r_enc = sig[:32]
    s = int.from_bytes(sig[32:], "little")
    if s >= _L:
        return False
    try:
        a_pt = _pt_decode(pub)
        r_pt = _pt_decode(r_enc)
    except ValueError:
        return False
    k = int.from_bytes(hashlib.sha512(r_enc + pub + msg).digest(), "little") % _L
    return _pt_encode(_pt_mul(_B, s)) == _pt_encode(_pt_add(r_pt, _pt_mul(a_pt, k)))


# ------------------------------------------------------------------ helpers ---

def canonical_bytes(manifest: dict) -> bytes:
    """协议签名口径：剔除 trust 键后的 canonical JSON 字节。"""
    body = {k: v for k, v in manifest.items() if k != "trust"}
    return json.dumps(
        body, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")


def load_json(path: Path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------- source rights ---
# D6：源级 rights（license / provenance / status），见 ADR-008 与协议仓
# repo-manifest-spec.md §Source-level rights。manifest 里每条 source 都带
# rights；包里不声明时取默认值（license unknown、status active、
# provenance 按源类型从上游地址派生）。rights 是只读治理元数据：只做
# 展示与停用门控，不参与信任判定、不影响签名口径。

RIGHTS_LICENSES = (
    "CC0", "public-domain", "CC-BY", "CC-BY-SA", "original", "mixed", "unknown",
)
# ADR-009：unmaintained = 无人认领的源（claims.json 里无认领记录）。
# 语义见协议仓 repo-manifest-spec.md：继续服务、降级展示；旧客户端把未知
# 状态归一为 active，本值发出后旧客户端仍可正常服务，不中断。
RIGHTS_STATUSES = ("active", "disputed", "taken-down", "unmaintained")


def normalize_source_rights(pkg: dict, default_provenance: str) -> dict:
    """包的 rights 声明归一化为 manifest 形态；非法值抛 ValueError。

    允许的键：license / provenance / status，外加 script 沿用的
    min_api_level（保留在首位，与旧 manifest 的键序一致）。
    """
    raw = pkg.get("rights")
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError(f"rights 必须是对象：{raw!r}")
    extra = sorted(set(raw) - {"license", "provenance", "status", "min_api_level"})
    if extra:
        raise ValueError(f"rights 有未知字段 {extra}")
    rights: dict = {}
    if "min_api_level" in raw:
        level = raw["min_api_level"]
        if not isinstance(level, int) or isinstance(level, bool) or level < 1:
            raise ValueError(f"rights.min_api_level 必须是 ≥1 的整数：{level!r}")
        rights["min_api_level"] = level
    license_ = raw.get("license", "unknown")
    if license_ not in RIGHTS_LICENSES:
        raise ValueError(f"rights.license {license_!r} 不在 {list(RIGHTS_LICENSES)}")
    status = raw.get("status", "active")
    if status not in RIGHTS_STATUSES:
        raise ValueError(f"rights.status {status!r} 不在 {list(RIGHTS_STATUSES)}")
    provenance = raw.get("provenance", default_provenance)
    if not isinstance(provenance, str) or not provenance.strip():
        raise ValueError("rights.provenance 必须是非空字符串")
    if len(provenance) > 200:
        raise ValueError(f"rights.provenance 超过 200 字（{len(provenance)}）")
    rights["license"] = license_
    rights["provenance"] = provenance
    rights["status"] = status
    return rights


def dump_json(path: Path, obj) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def iter_adapters(root: Path):
    adapters_dir = root / "adapters"
    for child in sorted(adapters_dir.iterdir()):
        if child.is_dir() and (child / "adapter.json").exists():
            yield child, load_json(child / "adapter.json")


def build_source(root: Path, pkg_dir: Path, pkg: dict) -> dict:
    """把一个 adapter 包组装为 manifest 中的一条 source。"""
    ptype = pkg["type"]
    if ptype == "rule":
        rule = load_json(pkg_dir / pkg.get("rule", "code/rule.json"))
        default_prov = rule.get("request", {}).get("url") or pkg["id"]
        return {
            "type": "ott-rule",
            "rule_id": pkg["id"],
            # ADR-465：hub 内源稳定 id（认领键）；rule_id 同值，source_id
            # 是四类源统一的认领匹配键，客户端据此对注册表 claims。
            "source_id": pkg["id"],
            "label": pkg["label"],
            "rule": rule,
            "tags": pkg.get("tags", []),
            "default_enabled": pkg.get("default_enabled", True),
            "rights": normalize_source_rights(pkg, default_prov),
        }
    if ptype == "bridge":
        return {
            "type": "ott-bridge",
            "bridge_kind": pkg["bridge_kind"],
            "endpoint": pkg["endpoint"],
            # ADR-465：hub 内源稳定 id（认领键；bridge 源无其他 id）。
            "source_id": pkg["id"],
            "label": pkg["label"],
            "requires_credentials": pkg.get("requires_credentials", False),
            "tags": pkg.get("tags", []),
            "default_enabled": pkg.get("default_enabled", True),
            "rights": normalize_source_rights(pkg, pkg["endpoint"]),
        }
    if ptype == "script":
        script_path = pkg_dir / pkg.get("script", "code/script.py")
        digest = hashlib.sha256(script_path.read_bytes()).hexdigest()
        return {
            "type": "ott-script",
            "url": pkg["script_url"],
            # ADR-465：hub 内源稳定 id（认领键；script 源无其他 id）。
            "source_id": pkg["id"],
            "label": pkg["label"],
            "checksum": f"sha256:{digest}",
            "permissions": pkg.get("permissions", {}),
            "rights": normalize_source_rights(pkg, pkg["script_url"]),
            "tags": pkg.get("tags", []),
            "default_enabled": pkg.get("default_enabled", True),
        }
    if ptype == "instance":
        # ott-repo schema 对 ott-instance 用 additionalProperties: false，
        # 只允许 type / authority / label / endpoints / tags / default_enabled /
        # rights / source_id（ADR-465 加 source_id 作认领键）：包里多余的键
        # （包括旧的 instance_id）一律不进 manifest，否则 CI 的 schema 校验
        # 失败。authority 即实例身份，不再另设 instance_id。
        # rights 不直接照抄包声明：先归一化（非法值在 build 即报错），
        # 未声明时 provenance 默认为 authority。
        entry = {"type": "ott-instance"}
        for key, value in pkg.items():
            if key not in ("id", "type", "rights"):
                entry[key] = value
        # ADR-465：hub 内源稳定 id（认领键；instance 的 authority 不是
        # 包 id，认领登记用的就是包 id，如 texts-library）。
        entry["source_id"] = pkg["id"]
        entry["rights"] = normalize_source_rights(
            pkg, pkg.get("authority", pkg["id"])
        )
        return entry
    raise SystemExit(f"未知 adapter 类型: {ptype}（{pkg_dir}）")


def build_manifest(root: Path) -> dict:
    cfg = load_json(root / "hub.config.json")
    order = cfg.get("source_order", [])
    rank = {sid: i for i, sid in enumerate(order)}
    pkgs = sorted(
        iter_adapters(root),
        key=lambda dp: (rank.get(dp[1]["id"], len(rank)), dp[1]["id"]),
    )
    sources = [build_source(root, d, pkg) for d, pkg in pkgs]
    manifest = {}
    for key in (
        "protocol",
        "version",
        "type",
        "repo_id",
        "name",
        "description",
        "maintainer",
        "license",
    ):
        manifest[key] = cfg[key]
    manifest["updated_at"] = None  # 由 cmd_build 决定（保留或刷新）
    manifest["mirrors"] = cfg.get("mirrors", [])
    manifest["sources"] = sources
    return manifest


def _texts_preview(body: str) -> str:
    """条目预览：正文压成一行，截 60 字。"""
    return " ".join(body.split())[:60]


def _texts_summary(entry: dict) -> dict:
    mode = "inline" if entry["char_count"] <= texts_check.SEGMENT_SIZE else "segmented"
    return {
        "entry_id": entry["id"],
        "source_key": "texts",
        "title": entry["title"],
        "preview": _texts_preview(entry["body"]),
        "char_count": entry["char_count"],
        "content_mode": mode,
        "current_revision_id": entry["revision_id"],
        "tags": entry["tags"],
        "author": entry["author"],
        "license": entry["license"],
        "source": entry["source"],
        "language": entry["language"],
    }


def _texts_detail(entry: dict) -> dict:
    detail = _texts_summary(entry)
    detail["revision_id"] = entry["revision_id"]
    detail["content_hash"] = entry["content_hash"]
    if detail["content_mode"] == "inline":
        detail["content"] = entry["body"]
    else:
        size = texts_check.SEGMENT_SIZE
        detail["segment_count"] = (entry["char_count"] + size - 1) // size
        detail["segment_size_hint"] = size
    return detail


def _dump_json_text(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def build_texts_profile(root: Path) -> dict[str, str]:
    """由 texts/*.txt 生成 Static Profile 文件：相对路径 -> 内容。

    形态对齐 OTT Core v1 Static Profile（typetype 客户端直接消费）：
    entries.json / entries/<id>.json / segments/<revision>/<n>.txt /
    sources.json / ott.json。短文（<= SEGMENT_SIZE）走 inline，长文走
    segmented；revision 由正文哈希派生，正文一改旧分段即失效。
    生成内容不含时间戳，保证构建确定性：同一批 .txt 反复 build 得到
    同一批文件，build --check 才稳定。检查不过时抛 ValueError（附全部错误）。
    """
    entries, errors = texts_check.check_all(root)
    if errors:
        raise ValueError("\n".join(errors))
    entries = sorted(entries, key=lambda e: e["id"])
    files: dict[str, str] = {}
    summaries = [_texts_summary(e) for e in entries]
    files["texts/entries.json"] = _dump_json_text(
        {"entries": summaries, "total": len(summaries), "page": 1, "limit": 200, "pages": 1}
    )
    total_chars = 0
    for entry in entries:
        total_chars += entry["char_count"]
        files[f"texts/entries/{entry['id']}.json"] = _dump_json_text(
            _texts_detail(entry)
        )
        if _texts_summary(entry)["content_mode"] == "segmented":
            size = texts_check.SEGMENT_SIZE
            body = entry["body"]
            for i in range((len(body) + size - 1) // size):
                files[f"texts/segments/{entry['revision_id']}/{i + 1}.txt"] = body[
                    i * size : (i + 1) * size
                ]
    files["texts/sources.json"] = _dump_json_text(
        {
            "protocol": "ott",
            "version": "1.0",
            "sources": [
                {
                    "source_key": "texts",
                    "label": "社区文本库",
                    "description": "社区投稿的公有领域 / 开源许可静态文本",
                    "char_count": total_chars,
                    "charCount": total_chars,
                    "entry_count": len(entries),
                    "tags": ["community", "static"],
                    "rights_summary": (
                        "每篇正文见 front-matter license"
                        "（CC0 / 公有领域 / CC-BY / CC-BY-SA / 作者原创声明）"
                    ),
                    "license": "mixed",
                    "origin": "ott-source-hub texts/",
                }
            ],
        }
    )
    files["texts/ott.json"] = _dump_json_text(
        {
            "protocol": "ott",
            "version": "1.0",
            "profiles": ["static"],
            "adapter_version": "1.0.0",
            "authority_id": "texts.ott-source-hub",
            "repo_url": "https://github.com/whynusn/ott-source-hub",
            "features": {
                "entry_summary": True,
                "inline_content": True,
                "segmented_content": True,
                "search": False,
                "static_fallback": False,
            },
        }
    )
    return files


def _stale_texts_profile_files(root: Path, expected: set[str]) -> list[str]:
    """texts/entries/ 与 texts/segments/ 下多余的生成文件（旧 id / 旧 revision 残留）。"""
    stale = []
    for base in (root / "texts" / "entries", root / "texts" / "segments"):
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if path.is_file():
                rel = path.relative_to(root).as_posix()
                if rel not in expected:
                    stale.append(rel)
    return stale


def cmd_texts(root: Path) -> int:
    entries, errors = texts_check.check_all(root)
    if errors:
        for e in errors:
            print(f"错误：{e}", file=sys.stderr)
        return 1
    print(f"texts OK：{len(entries)} 篇（格式 / 许可 / 查重 / 合规扫描全部通过）")
    return 0


def cmd_build(root: Path, check: bool) -> int:
    manifest_path = root / "ott-repo.json"
    existing = load_json(manifest_path) if manifest_path.exists() else None
    try:
        manifest = build_manifest(root)
    except ValueError as exc:
        print(f"build 失败：{exc}", file=sys.stderr)
        return 1
    cfg = load_json(root / "hub.config.json")
    signing = cfg.get("signing", {})

    unchanged = (
        existing is not None
        and existing.get("sources") == manifest["sources"]
        and all(existing.get(k) == manifest[k] for k in manifest if k not in ("sources", "updated_at"))
    )
    if unchanged:
        manifest["updated_at"] = existing["updated_at"]
        manifest["trust"] = existing["trust"]
    else:
        manifest["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        manifest["trust"] = {
            "pubkey": signing.get("pubkey", ""),
            "required": signing.get("required", False),
        }
        print(
            "警告：内容已变化，旧签名已丢弃 — 发布前需运行 sign 重新签名。",
            file=sys.stderr,
        )
    # updated_at 占位顺序修正：保证键序与既有 manifest 一致
    ordered = {}
    for key in (
        "protocol", "version", "type", "repo_id", "name", "description",
        "maintainer", "license", "updated_at", "mirrors", "sources", "trust",
    ):
        ordered[key] = manifest[key]

    # L1 文本投稿：先过门禁，再生成 texts/ 静态 profile（坏文本不进产物）
    try:
        profile_files = build_texts_profile(root)
    except ValueError as exc:
        print(f"texts 检查失败：\n{exc}", file=sys.stderr)
        return 1

    if check:
        if existing is None:
            print("ott-repo.json 不存在，无法比对")
            return 1
        problems: list[str] = []
        if existing != ordered:
            diff = [k for k in ordered if existing.get(k) != ordered[k]]
            problems.append(f"ott-repo.json 不一致的顶层字段 {diff} — 请运行 build 并提交")
        for rel, content in sorted(profile_files.items()):
            path = root / rel
            if not path.exists():
                problems.append(f"texts 缺少生成文件 {rel} — 请运行 build 并提交")
            elif path.read_text(encoding="utf-8") != content:
                problems.append(f"texts 生成文件过期 {rel} — 请运行 build 并提交")
        stale = _stale_texts_profile_files(root, set(profile_files))
        for rel in stale:
            problems.append(f"texts 残留旧生成文件 {rel} — 请运行 build 清理并提交")
        # ADR-011：注册表 claims 须与 claims.json 同步（认领中间态发布通道）。
        problems.extend(check_registry_claims_sync(root, manifest["repo_id"]))
        if problems:
            for p in problems:
                print(f"build --check 失败：{p}")
            return 1
        print("build --check OK：ott-repo.json 与 texts/ 静态 profile 均与源文件一致")
        print("build --check OK：registry/registry.json 的 claims 与 claims.json 同步")
        return 0
    dump_json(manifest_path, ordered)
    print(f"已生成 ott-repo.json：{len(ordered['sources'])} 个源")
    for rel, content in sorted(profile_files.items()):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    for rel in _stale_texts_profile_files(root, set(profile_files)):
        (root / rel).unlink()
        print(f"已清理旧生成文件：{rel}")
    # 清掉变空的旧 revision 分段目录
    segments_dir = root / "texts" / "segments"
    if segments_dir.exists():
        for child in sorted(segments_dir.iterdir()):
            if child.is_dir() and not any(child.iterdir()):
                child.rmdir()
    print(f"已生成 texts/ 静态 profile：{len(profile_files)} 个文件")
    # ADR-011：认领登记同步进注册表（认领中间态发布通道；note 不进注册表）。
    synced = sync_registry_claims(root, manifest["repo_id"])
    if synced < 0:
        print("registry/registry.json 无法写入认领 — 请检查文件", file=sys.stderr)
        return 1
    print(f"已同步 registry/registry.json 的 claims：{synced} 条认领")
    return 0


# ------------------------------------------------------------- source claims ---
# ADR-009：源认领登记（claims.json，机器可读的认领制）。设计见
# docs/claiming-a-source.md 与 registry/GOVERNANCE.md §源认领。
# 每条认领：{source_id, claimed_by (GitHub handle), since (YYYY-MM-DD),
# 可选 note}。认领不是权限：不改合并/签名权，只回答“这个源有人管吗”。
# 规则：source_id 必须存在；一源一人（重复认领拒绝）；claimed_by 须为合法
# GitHub handle；since 须为合法日期且不晚于今天。
# ADR-011（中间态）：认领与 rights.status=unmaintained 可以共存——有人认领
# 但 manifest 状态还没改回 active，正是认领中间态；注册表把这条认领发给
# 客户端，客户端改显示“已认领”而不是“无人维护”。旧规则（unmaintained 的
# 源不得有认领）已废止：它让中间态根本记不下来。

_CLAIM_HANDLE_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_CLAIM_KEYS = {"source_id", "claimed_by", "since", "note"}


def validate_claims(root: Path, adapter_statuses: dict) -> list:
    """校验 claims.json，返回错误列表（空表 = 通过）。"""
    errors = []
    claims_path = root / "claims.json"
    if not claims_path.exists():
        return ["缺少 claims.json（源认领登记，见 docs/claiming-a-source.md）"]
    try:
        data = load_json(claims_path)
    except (ValueError, OSError) as exc:
        return [f"claims.json 解析失败：{exc}"]
    if not isinstance(data, dict):
        return ["claims.json 必须是对象"]
    extra = sorted(set(data) - {"version", "claims"})
    if extra:
        errors.append(f"claims.json 有未知顶层字段 {extra}")
    if data.get("version") != 1:
        errors.append(f"claims.json 的 version 必须是 1：{data.get('version')!r}")
    claims = data.get("claims")
    if not isinstance(claims, list):
        errors.append("claims.json 缺少 claims 列表" if claims is None else "claims.json 的 claims 必须是列表")
        return errors
    today = date.today().isoformat()
    seen = set()
    for i, claim in enumerate(claims):
        prefix = f"claims.json[{i}]"
        if not isinstance(claim, dict):
            errors.append(f"{prefix} 必须是对象")
            continue
        extra = sorted(set(claim) - _CLAIM_KEYS)
        if extra:
            errors.append(f"{prefix} 有未知字段 {extra}")
        sid = claim.get("source_id")
        if not isinstance(sid, str) or not sid:
            errors.append(f"{prefix} 缺少 source_id")
            continue
        if sid in seen:
            errors.append(f"{prefix}：{sid!r} 已被认领（一源只许一条认领）")
        seen.add(sid)
        if sid not in adapter_statuses:
            errors.append(f"{prefix}：{sid!r} 不是现存源 id")
            continue
        handle = claim.get("claimed_by")
        if not isinstance(handle, str) or not _CLAIM_HANDLE_RE.match(handle):
            errors.append(f"{prefix}：claimed_by {handle!r} 不是合法 GitHub handle")
        since = claim.get("since")
        if not isinstance(since, str):
            errors.append(f"{prefix} 缺少 since（YYYY-MM-DD）")
        else:
            try:
                parsed = date.fromisoformat(since)
            except ValueError:
                errors.append(f"{prefix}：since {since!r} 不是合法日期")
            else:
                if since != parsed.isoformat():
                    errors.append(f"{prefix}：since 须写 YYYY-MM-DD：{since!r}")
                elif since > today:
                    errors.append(f"{prefix}：since {since!r} 晚于今天")
        note = claim.get("note")
        if note is not None and (not isinstance(note, str) or len(note) > 200):
            errors.append(f"{prefix}：note 须为 ≤200 字的字符串")
        # ADR-011：认领与 unmaintained 共存是中间态（有人接手、状态待改
        # 回），不再拒绝；客户端据注册表 claims 改显示“已认领”。
    return errors


# ------------------------------------------- registry claims (ADR-011) ---
# 认领中间态的发布通道：claims.json 只在 hub 仓内，客户端读不到；注册表
# 索引（registry/registry.json）是客户端唯一能读到的治理发布物，因此
# claims 在此以 (repo_id, source_id, claimed_by, since) 的形式再发布一
# 份。单一事实源仍是 claims.json：build 从它导出，validate / build
# --check 比对两者，漂移即报错。note 是内部备注，不进注册表。
# 注册表文件保持现有紧凑排序格式（sort_keys + 无空格分隔 + 无尾换行），
# 与 registry_endorse / registry_sign 的写入口径一致，不用 hub.dump_json
#（indent=2 会整文件重排）。

_REGISTRY_CLAIM_KEYS = ("repo_id", "source_id", "claimed_by", "since")


def registry_claims_entries(root: Path, repo_id: str) -> list[dict]:
    """从 claims.json 导出注册表 claims 条目（按 claims.json 顺序）。"""
    try:
        data = load_json(root / "claims.json")
    except (ValueError, OSError):
        return []
    claims = data.get("claims") if isinstance(data, dict) else None
    if not isinstance(claims, list):
        return []
    entries = []
    for claim in claims:
        if not isinstance(claim, dict):
            continue
        sid = claim.get("source_id")
        by = claim.get("claimed_by")
        since = claim.get("since")
        if not all(isinstance(v, str) and v for v in (sid, by, since)):
            continue
        entries.append(
            {
                "repo_id": repo_id,
                "source_id": sid,
                "claimed_by": by,
                "since": since,
            }
        )
    return entries


def _dump_registry_json(path: Path, data: dict) -> None:
    path.write_text(
        json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )


def check_registry_claims_sync(root: Path, repo_id: str) -> list[str]:
    """注册表 claims 是否与 claims.json 同步；返回问题列表（空表 = 同步）。"""
    registry_path = root / "registry" / "registry.json"
    if not registry_path.exists():
        return ["registry/registry.json 缺失，无法发布认领"]
    try:
        registry = load_json(registry_path)
    except (ValueError, OSError) as exc:
        return [f"registry/registry.json 解析失败：{exc}"]
    if not isinstance(registry, dict):
        return ["registry/registry.json 必须是对象"]
    expected = registry_claims_entries(root, repo_id)
    actual = registry.get("claims")
    if actual is None:
        return ["registry/registry.json 缺少 claims（与 claims.json 不同步）— 请运行 build"]
    if not isinstance(actual, list):
        return ["registry/registry.json 的 claims 必须是列表"]
    key = lambda c: (  # noqa: E731
        str(c.get("repo_id", "")),
        str(c.get("source_id", "")),
    )
    if sorted(actual, key=key) != sorted(expected, key=key):
        return [
            "registry/registry.json 的 claims 与 claims.json 不同步"
            f"（注册表 {len(actual)} 条，认领登记 {len(expected)} 条）— 请运行 build"
        ]
    return []


def sync_registry_claims(root: Path, repo_id: str) -> int:
    """把 claims.json 的认领同步进 registry/registry.json 的 claims。

    返回写入的条目数；注册表文件缺失/非法时返回 -1（调用方报错）。
    只改 claims 一个键，其余内容与文件格式原样保留。
    """
    registry_path = root / "registry" / "registry.json"
    try:
        registry = load_json(registry_path)
    except (ValueError, OSError):
        return -1
    if not isinstance(registry, dict):
        return -1
    registry["claims"] = registry_claims_entries(root, repo_id)
    _dump_registry_json(registry_path, registry)
    return len(registry["claims"])



def cmd_validate(root: Path) -> int:
    errors = []
    cfg_path = root / "hub.config.json"
    if not cfg_path.exists():
        print("缺少 hub.config.json")
        return 1
    cfg = load_json(cfg_path)
    pubkey = cfg.get("signing", {}).get("pubkey", "")
    if len(pubkey) != 64 or any(c not in "0123456789abcdef" for c in pubkey.lower()):
        errors.append("hub.config.json: signing.pubkey 必须是 64 位 hex")

    seen = set()
    adapter_statuses = {}
    for pkg_dir, pkg in iter_adapters(root):
        sid = pkg.get("id")
        prefix = f"adapters/{pkg_dir.name}"
        if sid != pkg_dir.name:
            errors.append(f"{prefix}: adapter.json 的 id 必须等于目录名（{sid!r} != {pkg_dir.name!r}）")
        if sid in seen:
            errors.append(f"{prefix}: id 重复")
        seen.add(sid)
        ptype = pkg.get("type")
        if ptype not in ("rule", "bridge", "script", "instance"):
            errors.append(f"{prefix}: 未知 type {ptype!r}")
            continue
        if not pkg.get("label"):
            errors.append(f"{prefix}: 缺少 label")
        # D6：源级 rights 形状校验（非法值在 validate 即拦下，不等 build）
        try:
            rights = normalize_source_rights(pkg, pkg.get("id", ""))
            adapter_statuses[sid] = rights["status"]
        except ValueError as exc:
            errors.append(f"{prefix}: rights 非法：{exc}")
        if ptype == "rule":
            rule_path = pkg_dir / pkg.get("rule", "code/rule.json")
            if not rule_path.exists():
                errors.append(f"{prefix}: 规则文件不存在 {rule_path}")
            else:
                rule = load_json(rule_path)
                if not isinstance(rule, dict) or "request" not in rule:
                    errors.append(f"{prefix}: rule.json 必须是含 request 的对象")
        elif ptype == "script":
            script_path = pkg_dir / pkg.get("script", "code/script.py")
            if not script_path.exists():
                errors.append(f"{prefix}: 脚本文件不存在 {script_path}")
            if "permissions" not in pkg:
                errors.append(f"{prefix}: script 包必须声明 permissions")
        elif ptype == "bridge":
            if not pkg.get("endpoint") or not pkg.get("bridge_kind"):
                errors.append(f"{prefix}: bridge 包必须声明 endpoint 与 bridge_kind")
        elif ptype == "instance":
            # ott-instance 只允许 schema 白名单内的键（见 build_source 注释）
            allowed = {
                "id", "type", "authority", "label", "endpoints", "tags",
                "default_enabled", "rights",
            }
            extra = sorted(set(pkg) - allowed)
            if extra:
                errors.append(f"{prefix}: instance 包有多余字段 {extra}（ott-repo schema 不允许）")
            if not pkg.get("authority"):
                errors.append(f"{prefix}: instance 包必须声明 authority")
            endpoints = pkg.get("endpoints")
            if not isinstance(endpoints, list) or not endpoints:
                errors.append(f"{prefix}: instance 包必须声明非空 endpoints 列表")
            else:
                for ep in endpoints:
                    if not isinstance(ep, dict) or not ep.get("url"):
                        errors.append(f"{prefix}: endpoints 每一项须含 url")
                    elif ep.get("profile") not in (None, "static", "service"):
                        errors.append(f"{prefix}: endpoint profile 只允许 static / service")
                    elif "priority" in ep and (
                        not isinstance(ep["priority"], int) or ep["priority"] < 1
                    ):
                        errors.append(f"{prefix}: endpoint priority 须为 ≥1 的整数")
        print(f"validate OK: {prefix} ({ptype})")
    # ADR-009：源认领登记与 rights.status 交叉校验（ADR-011 起，认领与
    # unmaintained 共存是中间态，不再拒绝；见 validate_claims）。
    claim_errors = validate_claims(root, adapter_statuses)
    errors.extend(claim_errors)
    if not claim_errors:
        claims = load_json(root / "claims.json").get("claims", [])
        print(f"validate OK: claims.json（{len(claims)} 条认领）")
    # ADR-011：注册表 claims 须与 claims.json 同步（认领中间态发布通道）。
    sync_errors = check_registry_claims_sync(root, cfg.get("repo_id", ""))
    errors.extend(sync_errors)
    if not sync_errors:
        print("validate OK: registry/registry.json 的 claims 与 claims.json 同步")
    if errors:
        for e in errors:
            print(f"错误：{e}", file=sys.stderr)
        return 1
    print(f"全部 adapter 包校验通过：{len(seen)} 个源")
    return 0


def cmd_verify(root: Path) -> int:
    manifest = load_json(root / "ott-repo.json")
    trust = manifest.get("trust", {})
    pub_hex = trust.get("pubkey", "")
    sig_hex = trust.get("signature", "")
    ok = True
    if not sig_hex:
        print("verify：manifest 无签名（trust.signature 缺失）")
        ok = False
    else:
        valid = ed25519_verify(
            bytes.fromhex(pub_hex), bytes.fromhex(sig_hex), canonical_bytes(manifest)
        )
        print(f"verify：manifest Ed25519 签名 {'有效' if valid else '无效'}")
        ok = ok and valid
    # 脚本 checksum：URL 指向本仓 adapters/ 时核对本地文件
    for src in manifest.get("sources", []):
        if src.get("type") != "ott-script":
            continue
        url = src.get("url", "")
        marker = "/adapters/"
        if marker in url:
            rel = url.split(marker, 1)[1]
            local = root / "adapters" / rel
            if local.exists():
                digest = hashlib.sha256(local.read_bytes()).hexdigest()
                match = f"sha256:{digest}" == src.get("checksum")
                print(f"verify：{rel} checksum {'一致' if match else '不一致'}")
                ok = ok and match
    return 0 if ok else 1


def _run_script_fixture(pkg_dir: Path, response_data) -> list:
    """注入 httpx 桩，离线回放 script 的 fetch_entries()。"""
    script_path = pkg_dir / "code" / "script.py"

    class _Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return response_data

    class _Client:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get(self, url):
            return _Resp()

    fake = types.ModuleType("httpx")
    fake.Client = _Client
    sys.modules["httpx"] = fake
    spec = importlib.util.spec_from_file_location("ott_fixture_script", script_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.fetch_entries()


def cmd_fixtures(root: Path) -> int:
    ran = 0
    for pkg_dir, pkg in iter_adapters(root):
        expected_path = pkg_dir / "fixtures" / "expected.json"
        if not expected_path.exists():
            continue
        if pkg["type"] != "script":
            print(f"fixtures 跳过（暂只支持 script 回放）: {pkg_dir.name}")
            continue
        responses = sorted((pkg_dir / "fixtures" / "responses").glob("*.json"))
        if len(responses) != 1:
            print(
                f"fixtures 错误：{pkg_dir.name} 需要恰好一个 responses/*.json，现有 {len(responses)} 个"
            )
            return 1
        response_data = load_json(responses[0])
        expected = load_json(expected_path)
        result = _run_script_fixture(pkg_dir, response_data)
        ran += 1
        if result == expected:
            print(f"fixtures OK: {pkg_dir.name}（{responses[0].name} → {len(result)} 条）")
        else:
            print(f"fixtures 失败：{pkg_dir.name}\n期望：{expected}\n实际：{result}")
            return 1
    if ran == 0:
        print("fixtures：没有可回放的 adapter（需要 fixtures/expected.json）")
    return 0


def cmd_sign(root: Path, key_file: Path) -> int:
    raw = key_file.read_bytes().strip()
    try:
        seed = bytes.fromhex(raw.decode("ascii"))
    except (ValueError, UnicodeDecodeError):
        seed = raw
    if len(seed) != 32:
        print("sign：密钥文件必须是 32 字节种子（raw 或 hex）", file=sys.stderr)
        return 1
    manifest_path = root / "ott-repo.json"
    manifest = load_json(manifest_path)
    sig, pub = ed25519_sign(seed, canonical_bytes(manifest))
    cfg = load_json(root / "hub.config.json")
    manifest["trust"] = {
        "pubkey": pub.hex(),
        "signature": sig.hex(),
        "required": cfg.get("signing", {}).get("required", False),
    }
    dump_json(manifest_path, manifest)
    print(f"已签名：pubkey={pub.hex()}")
    if pub.hex() != cfg.get("signing", {}).get("pubkey", ""):
        print("注意：签名公钥与 hub.config.json 中登记的 signing.pubkey 不一致", file=sys.stderr)
    return 0


_RULE_SKELETON = {
    "kind": "json-api",
    "request": {"url": "https://example.com/api", "method": "GET"},
    "extract": {"title": "$.title", "content": "$.content"},
    "transform": ["trim"],
    "permissions": {"network": ["example.com"]},
    "rights": {"min_api_level": 1},
}

_SCRIPT_SKELETON = '''"""TODO: 一句话说明这个源抓什么、来源与许可。

入口：fetch_entries() -> list[dict]，返回标准化 OTT entry 列表。
"""

import httpx

API_URL = "https://example.com/api"
TIMEOUT = 15.0


def fetch_entries() -> list[dict]:
    with httpx.Client(timeout=TIMEOUT, follow_redirects=False) as client:
        resp = client.get(API_URL)
        resp.raise_for_status()
        data = resp.json()
    # TODO: 把 data 归一化为 [{"title": ..., "content": ..., "metadata": {...}}]
    return []
'''


def cmd_new_source(root: Path, source_id: str, ptype: str) -> int:
    pkg_dir = root / "adapters" / source_id
    if pkg_dir.exists():
        print(f"目录已存在：{pkg_dir}", file=sys.stderr)
        return 1
    (pkg_dir / "code").mkdir(parents=True)
    (pkg_dir / "fixtures" / "responses").mkdir(parents=True)
    if ptype == "rule":
        pkg = {
            "id": source_id, "type": "rule", "label": "TODO: 源名称",
            "rule": "code/rule.json", "tags": [], "default_enabled": True,
            "rights": {"license": "unknown", "provenance": "TODO: 内容来源与许可说明", "status": "active"},
        }
        dump_json(pkg_dir / "code" / "rule.json", _RULE_SKELETON)
    elif ptype == "script":
        pkg = {
            "id": source_id, "type": "script", "label": "TODO: 源名称",
            "script": "code/script.py",
            "script_url": f"https://raw.githubusercontent.com/whynusn/ott-source-hub/main/adapters/{source_id}/code/script.py",
            "permissions": {"network": []}, "rights": {"min_api_level": 2, "license": "unknown", "provenance": "TODO: 内容来源与许可说明", "status": "active"},
            "tags": [], "default_enabled": True,
        }
        (pkg_dir / "code" / "script.py").write_text(_SCRIPT_SKELETON, encoding="utf-8")
    elif ptype == "bridge":
        pkg = {
            "id": source_id, "type": "bridge", "label": "TODO: 源名称",
            "bridge_kind": "generic-http", "endpoint": "https://example.com/api",
            "requires_credentials": False, "tags": [], "default_enabled": True,
            "rights": {"license": "unknown", "provenance": "TODO: 内容来源与许可说明", "status": "active"},
        }
    else:
        print(f"new-source 暂不支持类型 {ptype}", file=sys.stderr)
        return 1
    dump_json(pkg_dir / "adapter.json", pkg)
    (pkg_dir / "README.md").write_text(
        f"# {source_id}\n\nTODO：来源、许可、抓取说明。\n", encoding="utf-8"
    )
    print(f"已生成脚手架：adapters/{source_id}（{ptype}）— 填完后运行 validate / build")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="ott-source-hub 仓库工具")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--check", action="store_true")
    sub.add_parser("validate")
    sub.add_parser("verify")
    sub.add_parser("fixtures")
    sub.add_parser("texts")
    s = sub.add_parser("sign")
    s.add_argument("--key-file", type=Path, required=True)
    n = sub.add_parser("new-source")
    n.add_argument("source_id")
    n.add_argument("--type", choices=("rule", "script", "bridge"), required=True)
    args = parser.parse_args()
    root = args.root
    if args.cmd == "build":
        return cmd_build(root, args.check)
    if args.cmd == "validate":
        return cmd_validate(root)
    if args.cmd == "verify":
        return cmd_verify(root)
    if args.cmd == "fixtures":
        return cmd_fixtures(root)
    if args.cmd == "texts":
        return cmd_texts(root)
    if args.cmd == "sign":
        return cmd_sign(root, args.key_file)
    if args.cmd == "new-source":
        return cmd_new_source(root, args.source_id, args.type)
    return 2


if __name__ == "__main__":
    sys.exit(main())
