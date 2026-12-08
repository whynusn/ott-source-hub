"""Registry publish signing flow (D1-part2): sign + --verify round trip.

Runs with the repo's venv: ``python -m pytest tools/test_registry_sign.py``.
All keys here are ephemeral test keys; the real maintainer seed never
enters the repo (see registry/README.md publish section).
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import hub
import registry_check
import registry_sign

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
SHIPPED = ROOT / "registry" / "registry.json"


def _copy_registry(tmp_path: Path, *, strip_trust_pubkey: bool = False) -> Path:
    dest = tmp_path / "registry.json"
    shutil.copy(SHIPPED, dest)
    if strip_trust_pubkey:
        data = json.loads(dest.read_text(encoding="utf-8"))
        data["trust"] = {"required": False}
        dest.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
    return dest


def _write_seed(tmp_path: Path, seed: bytes | None = None) -> Path:
    seed = seed if seed is not None else os.urandom(32)
    key_file = tmp_path / "seed.hex"
    key_file.write_text(seed.hex(), encoding="ascii")
    return key_file


def _pubkey_of(seed: bytes) -> str:
    return hub.ed25519_sign(seed, b"")[1].hex()


def test_sign_verify_round_trip(tmp_path):
    seed = os.urandom(32)
    registry = _copy_registry(tmp_path, strip_trust_pubkey=True)
    key_file = _write_seed(tmp_path, seed)
    assert registry_sign.main(["--key-file", str(key_file), "--registry", str(registry)]) == 0
    data = json.loads(registry.read_text(encoding="utf-8"))
    assert data["trust"]["pubkey"] == _pubkey_of(seed)
    assert data["trust"]["required"] is False  # --require not passed
    assert registry_check.verify_registry_signature(data) is None
    assert registry_check.main(["--registry", str(registry), "--verify"]) == 0


def test_sign_require_flips_required(tmp_path):
    registry = _copy_registry(tmp_path, strip_trust_pubkey=True)
    key_file = _write_seed(tmp_path)
    assert (
        registry_sign.main(
            ["--key-file", str(key_file), "--registry", str(registry), "--require"]
        )
        == 0
    )
    data = json.loads(registry.read_text(encoding="utf-8"))
    assert data["trust"]["required"] is True
    assert registry_check.main(["--registry", str(registry), "--verify"]) == 0


def test_verify_rejects_tampered_registry(tmp_path):
    registry = _copy_registry(tmp_path, strip_trust_pubkey=True)
    key_file = _write_seed(tmp_path)
    assert registry_sign.main(["--key-file", str(key_file), "--registry", str(registry)]) == 0
    data = json.loads(registry.read_text(encoding="utf-8"))
    data["hubs"][0]["name"] = "Tampered Hub"
    registry.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
    assert registry_check.verify_registry_signature(data) is not None
    assert registry_check.main(["--registry", str(registry), "--verify"]) == 1


def test_verify_rejects_wrong_pubkey(tmp_path):
    registry = _copy_registry(tmp_path, strip_trust_pubkey=True)
    key_file = _write_seed(tmp_path)
    assert registry_sign.main(["--key-file", str(key_file), "--registry", str(registry)]) == 0
    data = json.loads(registry.read_text(encoding="utf-8"))
    data["trust"]["pubkey"] = _pubkey_of(os.urandom(32))
    assert registry_check.verify_registry_signature(data) is not None


def test_sign_refuses_key_mismatch_with_recorded_pubkey(tmp_path):
    # The shipped registry records the maintainer pubkey; an ephemeral key
    # must not silently re-anchor the trust root.
    registry = _copy_registry(tmp_path)
    key_file = _write_seed(tmp_path)
    before = registry.read_bytes()
    assert registry_sign.main(["--key-file", str(key_file), "--registry", str(registry)]) == 1
    assert registry.read_bytes() == before


def test_verify_rejects_unsigned_registry(tmp_path):
    registry = _copy_registry(tmp_path)
    assert registry_check.main(["--registry", str(registry), "--verify"]) == 1
    # Shape-only check still passes: unsigned is a publish state, not a
    # malformed file.
    assert registry_check.main(["--registry", str(registry)]) == 0


def test_sign_refuses_malformed_registry(tmp_path):
    registry = _copy_registry(tmp_path)
    data = json.loads(registry.read_text(encoding="utf-8"))
    data["hubs"][0]["pubkey_fingerprint"] = "not-hex"
    registry.write_text(json.dumps(data), encoding="utf-8")
    key_file = _write_seed(tmp_path)
    assert registry_sign.main(["--key-file", str(key_file), "--registry", str(registry)]) == 1


def test_sign_rejects_short_seed(tmp_path):
    registry = _copy_registry(tmp_path, strip_trust_pubkey=True)
    key_file = tmp_path / "short.hex"
    key_file.write_text("abcd", encoding="ascii")
    assert registry_sign.main(["--key-file", str(key_file), "--registry", str(registry)]) == 1
