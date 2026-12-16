#!/usr/bin/env python3
"""Sign the OTT registry index (registry/registry.json) at publish time.

The registry maintainer runs this with the registry private-key seed file
(32 bytes, raw or hex — same convention as `tools/hub.py sign`). The
signature is Ed25519 over the canonical bytes of the registry document
with the `trust` object removed, i.e. the same signing mouth as the hub
manifest (`tools/hub.py canonical_bytes`). Clients verify it with
`python tools/registry_check.py --verify`.

The seed file must never be committed to the repo; in CI it comes from a
protected secret. This script refuses to sign with a key whose public key
differs from the `trust.pubkey` already recorded in the registry — the
recorded pubkey is the trust anchor, a different key would silently
re-anchor it.

Usage:
    python tools/registry_sign.py --key-file PATH [--registry PATH] [--require]
Exit code 0 when signed, 1 otherwise.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import hub  # noqa: E402  (stdlib-only, no import side effects)
import registry_check  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def _load_seed(key_file: Path) -> bytes:
    raw = key_file.read_bytes().strip()
    try:
        seed = bytes.fromhex(raw.decode("ascii"))
    except (ValueError, UnicodeDecodeError):
        seed = raw
    if len(seed) != 32:
        raise ValueError("key file must be a 32-byte seed (raw or hex)")
    return seed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sign the OTT registry index.")
    parser.add_argument("--key-file", required=True, help="32-byte seed file (raw or hex)")
    parser.add_argument("--registry", default=str(ROOT / "registry" / "registry.json"))
    parser.add_argument(
        "--require",
        action="store_true",
        help="flip trust.required to true: clients must reject an unsigned index",
    )
    args = parser.parse_args(argv)

    registry_path = Path(args.registry)
    try:
        data = hub.load_json(registry_path)
    except (OSError, ValueError) as exc:
        print(f"registry unreadable: {exc}", file=sys.stderr)
        return 1
    problems = registry_check.validate_registry(data)
    if problems:
        print("registry shape invalid, refusing to sign:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    try:
        seed = _load_seed(Path(args.key_file))
    except (OSError, ValueError) as exc:
        print(f"registry_sign: {exc}", file=sys.stderr)
        return 1

    sig, pub = hub.ed25519_sign(seed, hub.canonical_bytes(data))
    trust = data.get("trust") or {}
    recorded = trust.get("pubkey")
    if recorded and recorded != pub.hex():
        print(
            "registry_sign: derived pubkey does not match trust.pubkey recorded "
            "in the registry; refusing to re-anchor the trust root",
            file=sys.stderr,
        )
        return 1
    data["trust"] = {
        "pubkey": pub.hex(),
        "signature": sig.hex(),
        "required": True if args.require else bool(trust.get("required", False)),
    }
    hub.dump_json(registry_path, data)
    print(f"registry signed: pubkey={pub.hex()}")
    print(f"trust.required={data['trust']['required']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
