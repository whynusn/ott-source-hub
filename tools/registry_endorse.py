#!/usr/bin/env python3
"""OTT registry endorsements (D3-part1): sign, aggregate, verify.

A hub maintainer endorses another hub by signing, with their own Ed25519
key, the target hub's ``(repo_id, pubkey_fingerprint)`` pair. The signed
message is the canonical JSON of exactly those two fields — the same
canonical mouth (sort_keys, compact separators, UTF-8) as the manifest
and registry signatures, so the typetype client (`ott_sdk.endorsements`)
computes byte-identical messages.

Submission unit — one file per endorsement, sent as a PR::

    registry/endorsements/<endorser_repo_id>--<target_repo_id>.json

    {
      "endorser_repo_id": "io.example.hub-a",
      "target_repo_id": "io.example.hub-b",
      "target_pubkey_fingerprint": "<64 hex>",
      "signature": "<128 hex>",
      "signed_at": "2026-11-12T22:00:00+08:00"
    }

Published form — the verified files are folded into ``registry.json`` by
``aggregate``; each hub's ``endorsements`` array holds only
``{endorser_repo_id, signature, signed_at}`` (the target is implicit in
the enclosing hub entry). The files are the single source of truth:
``aggregate`` replaces every hub's array from the files, so deleting a
file revokes that endorsement.

Verification rules (identical on both sides of the wire):

- the endorser must itself be a hub listed in the registry (its public
  key is taken from the registry's own ``pubkey_fingerprint`` — no
  out-of-band key fetch, no self-issued trust);
- no self-endorsement (endorser == target);
- one endorsement per endorser per target (a second one is invalid);
- the target's recorded fingerprint must equal the endorsed fingerprint
  (a key rotation invalidates old endorsements instead of carrying them);
- the signature must verify over the endorsement message;
- endorsements for unknown or suspended targets are not aggregated.

An endorsement is *not* admission: any hub can be listed and subscribed
to without one. It is only a sorting/display signal, and a forged one
is rejected by verification and never inflates the displayed count.

Usage:
    python tools/registry_endorse.py sign --key-file PATH --endorser E \\
        --target T --target-pubkey FP [--signed-at ISO] [--registry PATH]
        [--out PATH]
    python tools/registry_endorse.py aggregate [--endorsements-dir DIR]
        [--registry PATH] [--dry-run]
Exit code 0 on success, 1 otherwise. `aggregate` prints a warning per
dropped file but still exits 0 once the registry was written; it never
re-signs the registry — after aggregation the maintainer must run
`registry_sign.py` again (content changed, old signature is void).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import hub  # noqa: E402  (stdlib-only, no import side effects)
import registry_check  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX128 = re.compile(r"^[0-9a-f]{128}$")

ENDORSEMENTS_DIRNAME = "endorsements"


def endorsement_message(
    target_repo_id: str, target_pubkey_fingerprint: str
) -> bytes:
    """Signed message: canonical JSON of (target repo_id, fingerprint).

    Byte-identical to ``ott_sdk.endorsements.endorsement_message_bytes``
    in typetype; both sides pin this exact shape in tests.
    """
    payload = {
        "target_pubkey_fingerprint": target_pubkey_fingerprint,
        "target_repo_id": target_repo_id,
    }
    return json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")


def _load_seed(key_file: Path) -> bytes:
    raw = key_file.read_bytes().strip()
    try:
        seed = bytes.fromhex(raw.decode("ascii"))
    except (ValueError, UnicodeDecodeError):
        seed = raw
    if len(seed) != 32:
        raise ValueError("key file must be a 32-byte seed (raw or hex)")
    return seed


def sign_endorsement(
    seed: bytes,
    endorser_repo_id: str,
    target_repo_id: str,
    target_pubkey_fingerprint: str,
    signed_at: str,
) -> dict:
    """Sign an endorsement; returns the endorsement file dict."""
    sig, _pub = hub.ed25519_sign(
        seed, endorsement_message(target_repo_id, target_pubkey_fingerprint)
    )
    return {
        "endorser_repo_id": endorser_repo_id,
        "target_repo_id": target_repo_id,
        "target_pubkey_fingerprint": target_pubkey_fingerprint,
        "signature": sig.hex(),
        "signed_at": signed_at,
    }


def verify_endorsement(
    entry: object,
    *,
    target_repo_id: str,
    target_pubkey_fingerprint: str,
    fingerprints_by_repo_id: dict[str, str],
) -> str | None:
    """Verify one endorsement entry; None means valid, else a reason.

    ``entry`` is either an endorsement file dict (carries its own
    ``target_repo_id`` / ``target_pubkey_fingerprint``) or an inline
    registry entry (target taken from the enclosing hub, passed in).
    """
    if not isinstance(entry, dict):
        return "not an object"
    endorser = entry.get("endorser_repo_id")
    if not isinstance(endorser, str) or not endorser:
        return "endorser_repo_id missing"
    signature = entry.get("signature")
    if not isinstance(signature, str) or not HEX128.match(signature):
        return f"endorser {endorser!r}: signature must be 128 lowercase hex chars"
    if endorser == target_repo_id:
        return f"endorser {endorser!r}: self-endorsement is not allowed"
    endorser_pubkey = fingerprints_by_repo_id.get(endorser)
    if endorser_pubkey is None:
        return f"endorser {endorser!r}: not a hub listed in the registry"
    # File form carries its own target; it must agree with the registry.
    file_target = entry.get("target_repo_id")
    if file_target is not None and file_target != target_repo_id:
        return (
            f"endorser {endorser!r}: target_repo_id {file_target!r} "
            f"does not match hub {target_repo_id!r}"
        )
    file_fingerprint = entry.get("target_pubkey_fingerprint")
    if file_fingerprint is not None and file_fingerprint != target_pubkey_fingerprint:
        return (
            f"endorser {endorser!r}: target_pubkey_fingerprint does not "
            "match the fingerprint recorded in the registry"
        )
    try:
        pub_bytes = bytes.fromhex(endorser_pubkey)
        sig_bytes = bytes.fromhex(signature)
    except ValueError:
        return f"endorser {endorser!r}: pubkey/signature is not valid hex"
    if not hub.ed25519_verify(
        pub_bytes,
        sig_bytes,
        endorsement_message(target_repo_id, target_pubkey_fingerprint),
    ):
        return f"endorser {endorser!r}: signature does not verify"
    return None


def verify_inline_endorsements(data: dict) -> list[str]:
    """Crypto-verify every inline endorsement in a registry document.

    Returns a list of problems; empty means all endorsements are valid.
    Shape problems are out of scope here (see registry_check).
    """
    problems: list[str] = []
    hubs = data.get("hubs")
    if not isinstance(hubs, list):
        return ["hubs must be a list"]
    fingerprints: dict[str, str] = {}
    for entry in hubs:
        if isinstance(entry, dict) and isinstance(entry.get("repo_id"), str):
            fp = entry.get("pubkey_fingerprint")
            if isinstance(fp, str):
                fingerprints[entry["repo_id"]] = fp
    for entry in hubs:
        if not isinstance(entry, dict):
            continue
        repo_id = entry.get("repo_id", "?")
        target_fp = fingerprints.get(repo_id, "")
        seen: set[str] = set()
        for j, end in enumerate(entry.get("endorsements", []) or []):
            where = f"hubs[{repo_id!r}] endorsements[{j}]"
            if not isinstance(end, dict):
                problems.append(f"{where}: not an object")
                continue
            endorser = end.get("endorser_repo_id")
            if isinstance(endorser, str) and endorser in seen:
                problems.append(f"{where}: duplicate endorser {endorser!r}")
                continue
            if isinstance(endorser, str):
                seen.add(endorser)
            error = verify_endorsement(
                end,
                target_repo_id=str(repo_id),
                target_pubkey_fingerprint=target_fp,
                fingerprints_by_repo_id=fingerprints,
            )
            if error is not None:
                problems.append(f"{where}: {error}")
    return problems


def _registry_maps(data: dict) -> tuple[dict[str, str], dict[str, str]]:
    fingerprints: dict[str, str] = {}
    statuses: dict[str, str] = {}
    for entry in data.get("hubs", []) if isinstance(data.get("hubs"), list) else []:
        if not isinstance(entry, dict):
            continue
        repo_id = entry.get("repo_id")
        if isinstance(repo_id, str):
            if isinstance(entry.get("pubkey_fingerprint"), str):
                fingerprints[repo_id] = entry["pubkey_fingerprint"]
            if isinstance(entry.get("status"), str):
                statuses[repo_id] = entry["status"]
    return fingerprints, statuses


def cmd_sign(args: argparse.Namespace) -> int:
    if args.endorser == args.target:
        print("registry_endorse: self-endorsement is not allowed", file=sys.stderr)
        return 1
    if not HEX64.match(args.target_pubkey):
        print(
            "registry_endorse: --target-pubkey must be 64 lowercase hex chars",
            file=sys.stderr,
        )
        return 1
    registry_path = Path(args.registry) if args.registry else None
    if registry_path is not None:
        try:
            data = hub.load_json(registry_path)
        except (OSError, ValueError) as exc:
            print(f"registry unreadable: {exc}", file=sys.stderr)
            return 1
        fingerprints, _statuses = _registry_maps(data)
        if args.endorser not in fingerprints:
            print(
                f"registry_endorse: endorser {args.endorser!r} is not a hub "
                "listed in the registry",
                file=sys.stderr,
            )
            return 1
        recorded = fingerprints.get(args.target)
        if recorded is None:
            print(
                f"registry_endorse: target {args.target!r} is not a hub "
                "listed in the registry",
                file=sys.stderr,
            )
            return 1
        if recorded != args.target_pubkey:
            print(
                "registry_endorse: --target-pubkey does not match the "
                "fingerprint recorded in the registry for the target",
                file=sys.stderr,
            )
            return 1
    try:
        seed = _load_seed(Path(args.key_file))
    except (OSError, ValueError) as exc:
        print(f"registry_endorse: {exc}", file=sys.stderr)
        return 1
    signed_at = args.signed_at or datetime.now().astimezone().isoformat(
        timespec="seconds"
    )
    entry = sign_endorsement(
        seed, args.endorser, args.target, args.target_pubkey, signed_at
    )
    out = Path(args.out) if args.out else (
        ROOT / "registry" / ENDORSEMENTS_DIRNAME
        / f"{args.endorser}--{args.target}.json"
    )
    if out.exists():
        print(
            f"registry_endorse: {out} already exists — refusing to overwrite "
            "(delete it first to re-endorse)",
            file=sys.stderr,
        )
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    hub.dump_json(out, entry)
    print(f"endorsement written: {out}")
    return 0


def cmd_aggregate(args: argparse.Namespace) -> int:
    endorsements_dir = Path(args.endorsements_dir)
    registry_path = Path(args.registry)
    if not endorsements_dir.is_dir():
        print(
            f"registry_endorse: endorsements dir not found: {endorsements_dir}",
            file=sys.stderr,
        )
        return 1
    try:
        data = hub.load_json(registry_path)
    except (OSError, ValueError) as exc:
        print(f"registry unreadable: {exc}", file=sys.stderr)
        return 1
    problems = registry_check.validate_registry(data)
    if problems:
        print("registry shape invalid, refusing to aggregate:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    fingerprints, statuses = _registry_maps(data)
    folded: dict[str, list[dict]] = {repo_id: [] for repo_id in fingerprints}
    seen: dict[str, set[str]] = {repo_id: set() for repo_id in fingerprints}
    kept = dropped = 0
    for path in sorted(endorsements_dir.glob("*.json")):
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"  warning: dropping {path.name}: unreadable ({exc})")
            dropped += 1
            continue
        target = entry.get("target_repo_id") if isinstance(entry, dict) else None
        if not isinstance(target, str) or target not in fingerprints:
            print(f"  warning: dropping {path.name}: unknown target {target!r}")
            dropped += 1
            continue
        if statuses.get(target) == "suspended":
            print(
                f"  warning: dropping {path.name}: target {target!r} is suspended"
            )
            dropped += 1
            continue
        endorser = entry.get("endorser_repo_id") if isinstance(entry, dict) else None
        if isinstance(endorser, str) and endorser in seen[target]:
            print(
                f"  warning: dropping {path.name}: duplicate endorser "
                f"{endorser!r} for {target!r}"
            )
            dropped += 1
            continue
        error = verify_endorsement(
            entry,
            target_repo_id=target,
            target_pubkey_fingerprint=fingerprints[target],
            fingerprints_by_repo_id=fingerprints,
        )
        if error is not None:
            print(f"  warning: dropping {path.name}: {error}")
            dropped += 1
            continue
        assert isinstance(endorser, str)
        seen[target].add(endorser)
        folded[target].append(
            {
                "endorser_repo_id": endorser,
                "signature": entry["signature"],
                "signed_at": entry.get("signed_at", ""),
            }
        )
        kept += 1
    for hub_entry in data["hubs"]:
        repo_id = hub_entry.get("repo_id")
        if repo_id in folded:
            hub_entry["endorsements"] = sorted(
                folded[repo_id], key=lambda e: e["endorser_repo_id"]
            )
    if args.dry_run:
        print(
            f"aggregate dry-run: would keep {kept} endorsement(s), "
            f"drop {dropped}; registry not written"
        )
        return 0
    hub.dump_json(registry_path, data)
    print(
        f"aggregate OK: kept {kept} endorsement(s), dropped {dropped}; "
        f"registry written to {registry_path}"
    )
    print(
        "注意：registry 内容已变，旧的 trust 签名已失效 — 发布前请用 "
        "tools/registry_sign.py 重新签名。",
        file=sys.stderr,
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sign, aggregate and verify OTT registry endorsements.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("sign", help="sign an endorsement file with the endorser key")
    s.add_argument("--key-file", required=True, help="32-byte seed file (raw or hex)")
    s.add_argument("--endorser", required=True, help="endorser hub repo_id")
    s.add_argument("--target", required=True, help="target hub repo_id")
    s.add_argument("--target-pubkey", required=True, help="target hub pubkey fingerprint (64 hex)")
    s.add_argument("--signed-at", default=None, help="ISO timestamp (default: now)")
    s.add_argument("--registry", default=None, help="registry.json to cross-check against")
    s.add_argument("--out", default=None, help="output path (default: registry/endorsements/<endorser>--<target>.json)")

    a = sub.add_parser("aggregate", help="fold verified endorsement files into registry.json")
    a.add_argument("--endorsements-dir", default=str(ROOT / "registry" / ENDORSEMENTS_DIRNAME))
    a.add_argument("--registry", default=str(ROOT / "registry" / "registry.json"))
    a.add_argument("--dry-run", action="store_true", help="report only, do not write")

    args = parser.parse_args(argv)
    if args.cmd == "sign":
        return cmd_sign(args)
    return cmd_aggregate(args)


if __name__ == "__main__":
    sys.exit(main())
