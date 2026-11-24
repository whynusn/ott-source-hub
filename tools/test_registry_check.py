"""Registry index validation: optional ipfs_cid (ADR-010).

Runs with ``python -m pytest tools/test_registry_check.py`` from the
repo root. CID vectors are the IPFS docs hello-world content in both
encodings (real CIDs, not invented).
"""

from __future__ import annotations

import base64
import copy

import registry_check

CID_V0 = "QmYwAPJzv5CZsnA625s3Xf2nemtYgPpHdWEz79ojWnPbdG"
CID_V1 = "bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi"
PUBKEY = "8b8392d551ddb45173db18ceb076d8cbb0eb46990b91a33a60b51edb45900335"


def _index(**hub_extra) -> dict:
    hub = {
        "repo_id": "io.example.hub-a",
        "name": "Hub A",
        "manifest_url": "https://example.org/a/ott-repo.json",
        "pubkey_fingerprint": PUBKEY,
        "status": "active",
    }
    hub.update(hub_extra)
    return {
        "protocol": "ott-registry",
        "version": "1.0",
        "type": "registry",
        "registry_id": "io.example.ott-registry",
        "name": "Example Registry",
        "updated_at": "2026-11-12T19:00:00+08:00",
        "hubs": [hub],
    }


def test_valid_ipfs_cids_pass():
    assert registry_check.validate_registry(_index(ipfs_cid=CID_V0)) == []
    assert registry_check.validate_registry(_index(ipfs_cid=CID_V1)) == []
    # 未声明同样通过。
    assert registry_check.validate_registry(_index()) == []


def test_malformed_ipfs_cid_is_a_problem():
    for bad in ("bogus", "", "QmYwAPJzv5CZsnA625s3Xf2nemtYgPpHdWEz79ojWnPbd", 123):
        problems = registry_check.validate_registry(_index(ipfs_cid=bad))
        assert len(problems) == 1, problems
        assert "ipfs_cid" in problems[0]


def test_ipfs_cid_validator_unit():
    assert registry_check._is_valid_ipfs_cid(CID_V0) is True
    assert registry_check._is_valid_ipfs_cid(CID_V1) is True
    assert registry_check._is_valid_ipfs_cid("not-a-cid") is False
    assert registry_check._is_valid_ipfs_cid(None) is False
    # CIDv1 版本字节篡改 → 拒绝。
    body = CID_V1[1:]
    raw = bytearray(base64.b32decode(body + "=" * (-len(body) % 8), casefold=True))
    raw[0] = 0x02
    tampered = "b" + base64.b32encode(bytes(raw)).decode().rstrip("=").lower()
    assert registry_check._is_valid_ipfs_cid(tampered) is False


def test_shipped_registry_still_valid():
    import json
    from pathlib import Path

    shipped = json.loads(
        (Path(__file__).resolve().parent.parent / "registry" / "registry.json").read_text()
    )
    assert registry_check.validate_registry(shipped) == []
    #  shipped registry has no ipfs_cid yet (no pin exists); a copy with a
    # real CID validates the same way.
    with_cid = copy.deepcopy(shipped)
    with_cid["hubs"][0]["ipfs_cid"] = CID_V1
    assert registry_check.validate_registry(with_cid) == []
