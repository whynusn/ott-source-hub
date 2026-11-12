#!/usr/bin/env python3
"""Validate the OTT registry index (registry/registry.json).

Zero-dependency, offline. Checks structure, required fields, formats
(https URLs, 64-hex pubkey fingerprints, 128-hex signatures), the status
enum, and duplicate repo_id values. With ``--verify`` it also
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
    for j, end in enumerate(hub.get("endorsements", []) if isinstance(hub.get("endorsements", []), list) else []):
        if not isinstance(end, dict) or "endorser_repo_id" not in end or "signature" not in end:
            problems.append(f"hubs[{index}] endorsements[{j}]: needs endorser_repo_id and signature")
        elif not (isinstance(end["signature"], str) and HEX128.match(end["signature"])):
            problems.append(f"hubs[{index}] endorsements[{j}]: signature must be 128 lowercase hex chars")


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
    print(f"registry OK: {len(data['hubs'])} hub(s){suffix}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
