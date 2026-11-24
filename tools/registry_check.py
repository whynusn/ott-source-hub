#!/usr/bin/env python3
"""Validate the OTT registry index (registry/registry.json).

Zero-dependency, offline. Checks structure, required fields, formats
(https URLs, 64-hex pubkey fingerprints, 128-hex signatures), the status
enum, duplicate repo_id values, and the optional top-level ``claims``
(ADR-011: (repo_id, source_id, claimed_by, since) — the claim
intermediate-state channel). With ``--verify`` it also
crypto-verifies ``trust.signature`` against ``trust.pubkey`` over the
canonical bytes (trust object removed) — the publish-time check; without
it, a present signature is only shape-checked.

Usage:
    python tools/registry_check.py [--registry PATH] [--schema PATH] [--verify]
Exit code 0 when valid, 1 with a list of problems otherwise.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent
HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX128 = re.compile(r"^[0-9a-f]{128}$")

_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B32_CHARS = set("abcdefghijklmnopqrstuvwxyz234567")


def _b58_decode(value: str) -> bytes | None:
    """base58btc 解码；非法字符返回 None（前导 '1' 计零字节）。"""
    number = 0
    for ch in value:
        digit = _B58_ALPHABET.find(ch)
        if digit < 0:
            return None
        number = number * 58 + digit
    pad = len(value) - len(value.lstrip("1"))
    raw = number.to_bytes((number.bit_length() + 7) // 8, "big") if number else b""
    return b"\x00" * pad + raw


def _read_varint(data: bytes, offset: int) -> tuple[int, int] | None:
    value = 0
    shift = 0
    while offset < len(data):
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, offset
        shift += 7
        if shift > 63:
            return None
    return None


def _is_valid_ipfs_cid(cid: object) -> bool:
    """校验 IPFS CID（CIDv0 / CIDv1），与 typetype 客户端
    ``ott_sdk.normalize.is_valid_ipfs_cid`` 同口径（ADR-010）：CIDv0 为
    46 字符 base58btc、解码后 34 字节 sha2-256 multihash；CIDv1 为
    multibase base32（``b`` 开头）、首字节 ``0x01``、codec 仅 dag-pb /
    raw、multihash 仅 sha2-256 / sha2-512 且长度一致、全长恰好耗尽。
    """
    import base64

    if not isinstance(cid, str) or not cid:
        return False
    if cid.startswith("Qm") and len(cid) == 46:
        raw = _b58_decode(cid)
        return (
            raw is not None and len(raw) == 34 and raw[0] == 0x12 and raw[1] == 0x20
        )
    if cid.startswith("baf"):
        body = cid[1:]
        if any(ch not in _B32_CHARS for ch in body):
            return False
        try:
            raw = base64.b32decode(body + "=" * (-len(body) % 8), casefold=True)
        except Exception:
            return False
        if not raw or raw[0] != 0x01:
            return False
        parsed = _read_varint(raw, 1)
        if parsed is None:
            return False
        codec, offset = parsed
        if codec not in (0x70, 0x55):
            return False
        parsed = _read_varint(raw, offset)
        if parsed is None:
            return False
        mh_code, offset = parsed
        if mh_code not in (0x12, 0x13):
            return False
        parsed = _read_varint(raw, offset)
        if parsed is None:
            return False
        mh_len, offset = parsed
        digest_ok = (mh_code == 0x12 and mh_len == 32) or (
            mh_code == 0x13 and mh_len == 64
        )
        return digest_ok and offset + mh_len == len(raw)
    return False

REQUIRED_TOP = ("protocol", "version", "type", "registry_id", "name", "updated_at", "hubs")
REQUIRED_HUB = ("repo_id", "name", "manifest_url", "pubkey_fingerprint", "status")
STATUSES = ("active", "suspended", "unmaintained")


def _is_https_url(value: object) -> bool:
    return isinstance(value, str) and value.startswith("https://") and len(value) > len("https://")


def _check_hub(hub: object, index: int, problems: list[str]) -> None:
    if not isinstance(hub, dict):
        problems.append(f"hubs[{index}]: not an object")
        return
    for field in REQUIRED_HUB:
        if field not in hub:
            problems.append(f"hubs[{index}]: missing required field {field!r}")
    if not _is_https_url(hub.get("manifest_url")):
        problems.append(f"hubs[{index}] ({hub.get('repo_id', '?')}): manifest_url must be an https URL")
    fp = hub.get("pubkey_fingerprint")
    if fp is not None and not (isinstance(fp, str) and HEX64.match(fp)):
        problems.append(f"hubs[{index}] ({hub.get('repo_id', '?')}): pubkey_fingerprint must be 64 lowercase hex chars")
    status = hub.get("status")
    if status is not None and status not in STATUSES:
        problems.append(f"hubs[{index}] ({hub.get('repo_id', '?')}): status must be one of {STATUSES}")
    for mirror in hub.get("mirrors", []) if isinstance(hub.get("mirrors", []), list) else []:
        if not _is_https_url(mirror):
            problems.append(f"hubs[{index}] ({hub.get('repo_id', '?')}): mirror must be an https URL: {mirror!r}")
    # ADR-010：ipfs_cid 可选；一旦声明必须是合法 CID（目录 CID，见
    # registry/README.md）；坏值拒绝整份索引，与 mirrors 口径一致。
    if "ipfs_cid" in hub and not _is_valid_ipfs_cid(hub.get("ipfs_cid")):
        problems.append(f"hubs[{index}] ({hub.get('repo_id', '?')}): ipfs_cid is not a valid IPFS CID")
    for j, end in enumerate(hub.get("endorsements", []) if isinstance(hub.get("endorsements", []), list) else []):
        if not isinstance(end, dict) or "endorser_repo_id" not in end or "signature" not in end:
            problems.append(f"hubs[{index}] endorsements[{j}]: needs endorser_repo_id and signature")
        elif not (isinstance(end["signature"], str) and HEX128.match(end["signature"])):
            problems.append(f"hubs[{index}] endorsements[{j}]: signature must be 128 lowercase hex chars")


_CLAIM_HANDLE_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_CLAIM_KEYS = {"repo_id", "source_id", "claimed_by", "since"}


def _check_claims(data: dict, repo_ids: set[str], problems: list[str]) -> None:
    """校验顶层 claims（ADR-011：认领中间态发布通道）。

    claims 缺失 = 该注册表不发布认领（合法，旧索引保持兼容）；一旦出现就
    全量校验：形状（四字段齐全、无多余键）、claimed_by 为合法 GitHub
    handle、since 为合法 YYYY-MM-DD 日期、repo_id 必须是已列 hub、同一
    (repo_id, source_id) 只许一条。口径与 hub 仓 claims.json 的
    validate_claims 一致（不含“认领须先移除”旧规则，ADR-011 已废止）。
    """
    from datetime import date

    claims = data.get("claims")
    if claims is None:
        return
    if not isinstance(claims, list):
        problems.append("claims must be a list")
        return
    seen: set[tuple[str, str]] = set()
    for i, claim in enumerate(claims):
        prefix = f"claims[{i}]"
        if not isinstance(claim, dict):
            problems.append(f"{prefix}: not an object")
            continue
        extra = sorted(set(claim) - _CLAIM_KEYS)
        if extra:
            problems.append(f"{prefix}: unknown fields {extra}")
        missing = sorted(_CLAIM_KEYS - set(claim))
        if missing:
            problems.append(f"{prefix}: missing fields {missing}")
            continue
        repo_id = claim.get("repo_id")
        source_id = claim.get("source_id")
        if not isinstance(repo_id, str) or not repo_id:
            problems.append(f"{prefix}: repo_id must be a non-empty string")
        elif repo_id not in repo_ids:
            problems.append(f"{prefix}: repo_id {repo_id!r} is not a listed hub")
        if not isinstance(source_id, str) or not source_id:
            problems.append(f"{prefix}: source_id must be a non-empty string")
        if isinstance(repo_id, str) and isinstance(source_id, str):
            key = (repo_id, source_id)
            if key in seen:
                problems.append(f"{prefix}: duplicate claim for {key}")
            seen.add(key)
        handle = claim.get("claimed_by")
        if not isinstance(handle, str) or not _CLAIM_HANDLE_RE.match(handle):
            problems.append(f"{prefix}: claimed_by {handle!r} is not a valid GitHub handle")
        since = claim.get("since")
        if not isinstance(since, str):
            problems.append(f"{prefix}: since must be a YYYY-MM-DD string")
        else:
            try:
                parsed = date.fromisoformat(since)
            except ValueError:
                problems.append(f"{prefix}: since {since!r} is not a valid date")
            else:
                if since != parsed.isoformat():
                    problems.append(f"{prefix}: since must be YYYY-MM-DD: {since!r}")


def validate_registry(data: object) -> list[str]:
    """Return a list of problems; empty means valid."""
    problems: list[str] = []
    if not isinstance(data, dict):
        return ["registry root: not an object"]
    for field in REQUIRED_TOP:
        if field not in data:
            problems.append(f"missing required field {field!r}")
    if data.get("protocol") != "ott-registry":
        problems.append("protocol must be 'ott-registry'")
    if data.get("version") != "1.0":
        problems.append("version must be '1.0'")
    if data.get("type") != "registry":
        problems.append("type must be 'registry'")
    hubs = data.get("hubs")
    if not isinstance(hubs, list) or not hubs:
        problems.append("hubs must be a non-empty list")
        return problems
    seen: set[str] = set()
    for i, hub in enumerate(hubs):
        _check_hub(hub, i, problems)
        repo_id = hub.get("repo_id") if isinstance(hub, dict) else None
        if isinstance(repo_id, str):
            if repo_id in seen:
                problems.append(f"hubs[{i}]: duplicate repo_id {repo_id!r}")
            seen.add(repo_id)
    # ADR-011：顶层 claims（认领中间态发布通道）。
    _check_claims(data, seen, problems)
    trust = data.get("trust")
    if isinstance(trust, dict):
        pubkey = trust.get("pubkey")
        if pubkey is not None and not (isinstance(pubkey, str) and HEX64.match(pubkey)):
            problems.append("trust.pubkey must be 64 lowercase hex chars")
        sig = trust.get("signature")
        if sig is not None and not (isinstance(sig, str) and HEX128.match(sig)):
            problems.append("trust.signature must be 128 lowercase hex chars")
        if trust.get("required") and not (pubkey and sig):
            problems.append("trust.required is true but pubkey/signature is missing")
    return problems


def verify_registry_signature(data: dict) -> str | None:
    """Crypto-verify the registry signature; None means valid.

    The signature covers the canonical bytes of the document with the
    ``trust`` object removed (same mouth as the hub manifest). Returns an
    error string when unsigned, malformed, or invalid.
    """
    import hub

    trust = data.get("trust")
    if not isinstance(trust, dict):
        return "trust object missing: registry is unsigned"
    pubkey = trust.get("pubkey")
    sig = trust.get("signature")
    if not pubkey or not sig:
        return "trust.pubkey/trust.signature missing: registry is unsigned"
    try:
        pub_bytes = bytes.fromhex(pubkey)
        sig_bytes = bytes.fromhex(sig)
    except ValueError:
        return "trust.pubkey/trust.signature is not valid hex"
    if not hub.ed25519_verify(pub_bytes, sig_bytes, hub.canonical_bytes(data)):
        return "trust.signature does not verify against trust.pubkey"
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate the OTT registry index.")
    parser.add_argument("--registry", default=str(ROOT / "registry" / "registry.json"))
    parser.add_argument("--schema", default=str(ROOT / "registry" / "registry.schema.json"))
    parser.add_argument(
        "--verify",
        action="store_true",
        help="also crypto-verify trust.signature against trust.pubkey",
    )
    parser.add_argument(
        "--verify-endorsements",
        action="store_true",
        help="also crypto-verify every inline endorsement (endorser must be "
        "a listed hub, no self-endorsement, no duplicates, signature must "
        "verify over the endorsed (repo_id, fingerprint) pair)",
    )
    args = parser.parse_args(argv)
    schema_path = Path(args.schema)
    if schema_path.exists():
        try:
            json.loads(schema_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"schema unreadable: {exc}")
            return 1
    try:
        data = json.loads(Path(args.registry).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"registry unreadable: {exc}")
        return 1
    problems = validate_registry(data)
    if problems:
        print(f"registry INVALID ({len(problems)} problem(s)):")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    notes: list[str] = []
    if args.verify_endorsements:
        import registry_endorse

        endorsement_problems = registry_endorse.verify_inline_endorsements(data)
        if endorsement_problems:
            print(
                f"registry endorsements INVALID "
                f"({len(endorsement_problems)} problem(s)):"
            )
            for problem in endorsement_problems:
                print(f"  - {problem}")
            return 1
        total = sum(len(h.get("endorsements", [])) for h in data["hubs"])
        notes.append(f"{total} endorsement(s) verified")
    if args.verify:
        error = verify_registry_signature(data)
        if error is not None:
            print(f"registry signature INVALID: {error}")
            return 1
        notes.append("signature valid")
    suffix = f", {', '.join(notes)}" if notes else ""
    claims = data.get("claims") if isinstance(data, dict) else None
    claim_suffix = f", {len(claims)} claim(s)" if isinstance(claims, list) else ""
    print(f"registry OK: {len(data['hubs'])} hub(s){claim_suffix}{suffix}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
