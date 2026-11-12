"""Registry endorsements (D3-part1): sign / aggregate / verify round trips.

Runs with the repo's venv: ``python -m pytest tools/test_registry_endorse.py``.
All keys here are ephemeral test keys; no real maintainer seed enters the
repo (see registry/README.md publish section).
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import hub
import registry_check
import registry_endorse

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
SHIPPED = ROOT / "registry" / "registry.json"

OFFICIAL_PUBKEY = "8b8392d551ddb45173db18ceb076d8cbb0eb46990b91a33a60b51edb45900335"


def _keypair(seed: bytes | None = None) -> tuple[bytes, str]:
    seed = seed if seed is not None else os.urandom(32)
    _sig, pub = hub.ed25519_sign(seed, b"")
    return seed, pub.hex()


def _registry_with_hubs(tmp_path: Path, hubs: list[dict]) -> Path:
    data = {
        "protocol": "ott-registry",
        "version": "1.0",
        "type": "registry",
        "registry_id": "io.example.ott-registry",
        "name": "Example Registry",
        "updated_at": "2026-11-12T19:00:00+08:00",
        "maintainer": {"name": "Example"},
        "hubs": hubs,
        "trust": {"pubkey": OFFICIAL_PUBKEY, "required": False},
    }
    dest = tmp_path / "registry.json"
    dest.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return dest


def _three_hub_registry(tmp_path: Path):
    """Official hub + two community hubs with real ephemeral keys."""
    seeds = {}
    hubs = []
    for repo_id, name in (
        ("io.example.hub-a", "Hub A"),
        ("io.example.hub-b", "Hub B"),
        ("io.example.hub-c", "Hub C"),
    ):
        seed, pub = _keypair()
        seeds[repo_id] = (seed, pub)
        hubs.append(
            {
                "repo_id": repo_id,
                "name": name,
                "manifest_url": f"https://example.org/{repo_id[-1]}/ott-repo.json",
                "pubkey_fingerprint": pub,
                "status": "active",
                "endorsements": [],
            }
        )
    return _registry_with_hubs(tmp_path, hubs), seeds


def _write_seed(tmp_path: Path, seed: bytes) -> Path:
    key_file = tmp_path / "seed.hex"
    key_file.write_text(seed.hex(), encoding="ascii")
    return key_file


def _write_endorsement_file(
    tmp_path: Path, name: str, entry: dict
) -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def test_message_bytes_are_pinned_canonical_json():
    msg = registry_endorse.endorsement_message("io.example.hub-b", "a" * 64)
    assert msg == (
        b'{"target_pubkey_fingerprint":"' + b"a" * 64 + b'","target_repo_id":"io.example.hub-b"}'
    )
    # Key order / spacing must not drift: both sides pin these exact bytes.
    assert json.loads(msg) == {
        "target_pubkey_fingerprint": "a" * 64,
        "target_repo_id": "io.example.hub-b",
    }


def test_sign_then_verify_round_trip(tmp_path):
    registry, seeds = _three_hub_registry(tmp_path)
    seed_a, _pub_a = seeds["io.example.hub-a"]
    _seed_b, pub_b = seeds["io.example.hub-b"]
    out = tmp_path / "endorse.json"
    rc = registry_endorse.main(
        [
            "sign",
            "--key-file",
            str(_write_seed(tmp_path, seed_a)),
            "--endorser",
            "io.example.hub-a",
            "--target",
            "io.example.hub-b",
            "--target-pubkey",
            pub_b,
            "--signed-at",
            "2026-11-12T22:00:00+08:00",
            "--registry",
            str(registry),
            "--out",
            str(out),
        ]
    )
    assert rc == 0
    entry = json.loads(out.read_text(encoding="utf-8"))
    assert entry["endorser_repo_id"] == "io.example.hub-a"
    assert entry["target_repo_id"] == "io.example.hub-b"
    assert entry["target_pubkey_fingerprint"] == pub_b
    assert len(entry["signature"]) == 128
    data = json.loads(registry.read_text(encoding="utf-8"))
    fingerprints = {
        h["repo_id"]: h["pubkey_fingerprint"] for h in data["hubs"]
    }
    assert (
        registry_endorse.verify_endorsement(
            entry,
            target_repo_id="io.example.hub-b",
            target_pubkey_fingerprint=pub_b,
            fingerprints_by_repo_id=fingerprints,
        )
        is None
    )


def test_sign_refuses_self_endorsement_and_fingerprint_mismatch(tmp_path):
    registry, seeds = _three_hub_registry(tmp_path)
    seed_a, pub_a = seeds["io.example.hub-a"]
    key_file = _write_seed(tmp_path, seed_a)
    # Self-endorsement.
    assert (
        registry_endorse.main(
            [
                "sign",
                "--key-file",
                str(key_file),
                "--endorser",
                "io.example.hub-a",
                "--target",
                "io.example.hub-a",
                "--target-pubkey",
                pub_a,
            ]
        )
        == 1
    )
    # Fingerprint does not match the registry record for the target.
    assert (
        registry_endorse.main(
            [
                "sign",
                "--key-file",
                str(key_file),
                "--endorser",
                "io.example.hub-a",
                "--target",
                "io.example.hub-b",
                "--target-pubkey",
                "0" * 64,
                "--registry",
                str(registry),
            ]
        )
        == 1
    )
    # Unknown endorser (not a listed hub).
    assert (
        registry_endorse.main(
            [
                "sign",
                "--key-file",
                str(key_file),
                "--endorser",
                "io.example.ghost",
                "--target",
                "io.example.hub-b",
                "--target-pubkey",
                seeds["io.example.hub-b"][1],
                "--registry",
                str(registry),
            ]
        )
        == 1
    )


def test_sign_refuses_overwrite(tmp_path):
    registry, seeds = _three_hub_registry(tmp_path)
    seed_a, _pub_a = seeds["io.example.hub-a"]
    _seed_b, pub_b = seeds["io.example.hub-b"]
    key_file = _write_seed(tmp_path, seed_a)
    base = [
        "sign",
        "--key-file",
        str(key_file),
        "--endorser",
        "io.example.hub-a",
        "--target",
        "io.example.hub-b",
        "--target-pubkey",
        pub_b,
        "--registry",
        str(registry),
        "--out",
        str(tmp_path / "e.json"),
    ]
    assert registry_endorse.main(base) == 0
    assert registry_endorse.main(base) == 1


def test_aggregate_folds_valid_and_drops_invalid(tmp_path):
    registry, seeds = _three_hub_registry(tmp_path)
    seed_a, pub_a = seeds["io.example.hub-a"]
    _seed_b, pub_b = seeds["io.example.hub-b"]
    seed_c, pub_c = seeds["io.example.hub-c"]
    end_dir = tmp_path / "endorsements"
    end_dir.mkdir()
    # Valid: A endorses B, C endorses B (C after A alphabetically -> sorted).
    for seed, endorser in ((seed_a, "io.example.hub-a"), (seed_c, "io.example.hub-c")):
        entry = registry_endorse.sign_endorsement(
            seed, endorser, "io.example.hub-b", pub_b, "2026-11-12T22:00:00+08:00"
        )
        _write_endorsement_file(
            end_dir, f"{endorser}--io.example.hub-b.json", entry
        )
    # Forged: B "endorses" A with a signature made by C's key.
    forged = registry_endorse.sign_endorsement(
        seed_c, "io.example.hub-b", "io.example.hub-a", pub_a, "2026-11-12T22:00:00+08:00"
    )
    _write_endorsement_file(end_dir, "forged.json", forged)
    # Unknown endorser: signed by a key that is no listed hub.
    ghost_seed, _ghost_pub = _keypair()
    ghost = registry_endorse.sign_endorsement(
        ghost_seed, "io.example.ghost", "io.example.hub-b", pub_b, "2026-11-12T22:00:00+08:00"
    )
    _write_endorsement_file(end_dir, "ghost.json", ghost)
    # Stale fingerprint: A endorses B but for B's old key.
    stale = registry_endorse.sign_endorsement(
        seed_a, "io.example.hub-a", "io.example.hub-b", "0" * 64, "2026-11-12T22:00:00+08:00"
    )
    _write_endorsement_file(end_dir, "stale.json", stale)
    # Duplicate endorser for the same target (second file, same endorser A).
    dup = registry_endorse.sign_endorsement(
        seed_a, "io.example.hub-a", "io.example.hub-b", pub_b, "2026-11-12T23:00:00+08:00"
    )
    _write_endorsement_file(end_dir, "zzz-dup.json", dup)
    # Unknown target.
    unknown = registry_endorse.sign_endorsement(
        seed_a, "io.example.hub-a", "io.example.ghost", pub_b, "2026-11-12T22:00:00+08:00"
    )
    _write_endorsement_file(end_dir, "unknown-target.json", unknown)
    # Unreadable file.
    (end_dir / "broken.json").write_text("{not json", encoding="utf-8")

    rc = registry_endorse.main(
        ["aggregate", "--endorsements-dir", str(end_dir), "--registry", str(registry)]
    )
    assert rc == 0
    data = json.loads(registry.read_text(encoding="utf-8"))
    by_id = {h["repo_id"]: h for h in data["hubs"]}
    # Only the two valid endorsements survive, sorted by endorser.
    assert [e["endorser_repo_id"] for e in by_id["io.example.hub-b"]["endorsements"]] == [
        "io.example.hub-a",
        "io.example.hub-c",
    ]
    assert by_id["io.example.hub-a"]["endorsements"] == []
    assert by_id["io.example.hub-c"]["endorsements"] == []
    # Published form drops the target fields (target is the enclosing hub).
    assert set(by_id["io.example.hub-b"]["endorsements"][0]) == {
        "endorser_repo_id",
        "signature",
        "signed_at",
    }
    assert registry_check.validate_registry(data) == []
    assert registry_check.main(["--registry", str(registry), "--verify-endorsements"]) == 0


def test_aggregate_dry_run_writes_nothing_and_files_are_source_of_truth(tmp_path):
    registry, seeds = _three_hub_registry(tmp_path)
    seed_a, _pub_a = seeds["io.example.hub-a"]
    _seed_b, pub_b = seeds["io.example.hub-b"]
    end_dir = tmp_path / "endorsements"
    end_dir.mkdir()
    entry = registry_endorse.sign_endorsement(
        seed_a, "io.example.hub-a", "io.example.hub-b", pub_b, "2026-11-12T22:00:00+08:00"
    )
    _write_endorsement_file(end_dir, "a--b.json", entry)
    before = registry.read_text(encoding="utf-8")
    assert (
        registry_endorse.main(
            [
                "aggregate",
                "--endorsements-dir",
                str(end_dir),
                "--registry",
                str(registry),
                "--dry-run",
            ]
        )
        == 0
    )
    assert registry.read_text(encoding="utf-8") == before
    assert (
        registry_endorse.main(
            ["aggregate", "--endorsements-dir", str(end_dir), "--registry", str(registry)]
        )
        == 0
    )
    data = json.loads(registry.read_text(encoding="utf-8"))
    assert len(data["hubs"][1]["endorsements"]) == 1
    # Deleting the file revokes the endorsement on the next aggregate.
    (end_dir / "a--b.json").unlink()
    assert (
        registry_endorse.main(
            ["aggregate", "--endorsements-dir", str(end_dir), "--registry", str(registry)]
        )
        == 0
    )
    data = json.loads(registry.read_text(encoding="utf-8"))
    assert data["hubs"][1]["endorsements"] == []


def test_aggregate_skips_suspended_target(tmp_path):
    registry, seeds = _three_hub_registry(tmp_path)
    seed_a, _pub_a = seeds["io.example.hub-a"]
    _seed_b, pub_b = seeds["io.example.hub-b"]
    data = json.loads(registry.read_text(encoding="utf-8"))
    data["hubs"][1]["status"] = "suspended"
    registry.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    end_dir = tmp_path / "endorsements"
    end_dir.mkdir()
    entry = registry_endorse.sign_endorsement(
        seed_a, "io.example.hub-a", "io.example.hub-b", pub_b, "2026-11-12T22:00:00+08:00"
    )
    _write_endorsement_file(end_dir, "a--b.json", entry)
    assert (
        registry_endorse.main(
            ["aggregate", "--endorsements-dir", str(end_dir), "--registry", str(registry)]
        )
        == 0
    )
    data = json.loads(registry.read_text(encoding="utf-8"))
    assert data["hubs"][1]["endorsements"] == []


def test_verify_inline_endorsements_rejects_forged_and_duplicate():
    _seed_a, pub_a = _keypair()
    _seed_b, pub_b = _keypair()
    seed_c, _pub_c = _keypair()
    forged_sig = hub.ed25519_sign(seed_c, b"tampered")[0].hex()
    data = {
        "hubs": [
            {
                "repo_id": "io.example.hub-a",
                "pubkey_fingerprint": pub_a,
                "endorsements": [
                    {"endorser_repo_id": "io.example.hub-b", "signature": forged_sig},
                    {"endorser_repo_id": "io.example.hub-b", "signature": "a" * 128},
                ],
            },
            {"repo_id": "io.example.hub-b", "pubkey_fingerprint": pub_b, "endorsements": []},
        ]
    }
    problems = registry_endorse.verify_inline_endorsements(data)
    assert any("does not verify" in p for p in problems)
    assert any("duplicate endorser" in p for p in problems)
    # Unknown endorser and self-endorsement are also problems.
    data["hubs"][0]["endorsements"] = [
        {"endorser_repo_id": "io.example.ghost", "signature": "a" * 128},
        {"endorser_repo_id": "io.example.hub-a", "signature": "a" * 128},
    ]
    problems = registry_endorse.verify_inline_endorsements(data)
    assert any("not a hub listed" in p for p in problems)
    assert any("self-endorsement" in p for p in problems)


def test_shipped_registry_has_no_endorsements_yet():
    data = json.loads(SHIPPED.read_text(encoding="utf-8"))
    assert registry_check.validate_registry(data) == []
    assert registry_endorse.verify_inline_endorsements(data) == []
    assert registry_check.main(["--registry", str(SHIPPED), "--verify-endorsements"]) == 0
