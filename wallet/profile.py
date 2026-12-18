"""Public parameters, CREATE2 and wire format shared by either side of the air gap."""

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PublicKey
from eth_abi import encode
from eth_utils import keccak, to_checksum_address

ROOT = Path(__file__).resolve().parents[1]
TYPE = "mldsa65-v1"
SIGNING_DOMAIN = "erc-8499/mldsa65-v1"
SCHEME = "ML-DSA-65"
FACTORY = "0xF2E246BB76DF876Cef8b38ae84130F4F55De395b"
CREATION_HASH = "b6b789d0d3e79372d3e4081e452051c53c2d3aee3dff24cd4157818c4e4f5350"
RUNTIME_HASH = {
    "Account": "b1ad90b362e3f26390750e06945a82b05c6b30909fa5d10cf9d439576a2775de",
    "AccountFactory": "b85bc9acda765dc74994ad741c2d89788a35b5d01c3806e23cbb616ff565f289",
}


def hex0(data: bytes) -> str:
    return "0x" + bytes(data).hex()


def raw(value: str, size=None) -> bytes:
    if not isinstance(value, str) or not value.startswith("0x"):
        raise ValueError("expected 0x-prefixed hex")
    data = bytes.fromhex(value[2:])
    if len(value) != 2 + 2 * len(data) or (size is not None and len(data) != size):
        raise ValueError("wrong hex length")
    return data


def uint(value):
    if type(value) is not int or not 0 <= value < 2**256:
        raise ValueError("expected an unsigned 256-bit integer")
    return value


@cache
def artifact(name):
    file = ROOT / "out" / f"{name}.sol" / f"{name}.json"
    if not file.exists():
        raise RuntimeError("Run forge build first")
    return json.loads(file.read_text())


@cache
def creation_code():
    code = raw(artifact("Account")["bytecode"]["object"])
    if keccak(code).hex() != CREATION_HASH:
        raise ValueError("unexpected Account creation code for this profile")
    return code


def address(initial_key_hash: bytes) -> str:
    if len(initial_key_hash) != 32 or not any(initial_key_hash):
        raise ValueError("invalid initial commitment")
    init_hash = keccak(creation_code() + initial_key_hash)
    return to_checksum_address(
        keccak(b"\xff" + raw(FACTORY, 20) + initial_key_hash + init_hash)[12:]
    )


@dataclass(frozen=True)
class PublicAccount:
    number: int
    keys: tuple[bytes, ...]  # ordered public key commitments, starting at index zero

    def __post_init__(self):
        uint(self.number)
        if (
            not self.keys
            or len(set(self.keys)) != len(self.keys)
            or any(len(key) != 32 or not any(key) for key in self.keys)
        ):
            raise ValueError("expected distinct nonzero commitments")

    @property
    def address(self):
        return address(self.keys[0])

    def export(self):
        return {"account": self.number, "address": self.address, "keys": list(map(hex0, self.keys))}


def path(account, index):
    return ["SLIP-0028", "60", str(uint(account)), TYPE, SCHEME, str(uint(index)), "seed"]


def digest(request: dict) -> bytes:
    """Parse a complete request. Do not accept a companion-supplied digest."""
    common = {"type", "chain_id", "address", "account", "key_index", "nonce", "action"}
    extra = {
        "execute": {"target", "value", "data"},
        "rotate": {"new_key_index", "new_key_hash"},
        "message": {"hash"},
    }
    action = request["action"]
    if request["type"] != TYPE or action not in extra or set(request) != common | extra[action]:
        raise ValueError("wrong profile, action or fields")
    uint(request["account"])
    uint(request["key_index"])
    fields = ["bytes32", "uint256", "address", "uint256"]
    values = [
        keccak(text=f"{SIGNING_DOMAIN}/{action}"),
        uint(request["chain_id"]),
        raw(request["address"], 20),
        uint(request["nonce"]),
    ]
    if action == "execute":
        fields += ["address", "uint256", "bytes32"]
        values += [raw(request["target"], 20), uint(request["value"]), keccak(raw(request["data"]))]
    elif action == "rotate":
        if uint(request["new_key_index"]) <= request["key_index"]:
            raise ValueError("replacement index must increase")
        fields.append("bytes32")
        values.append(raw(request["new_key_hash"], 32))
    else:
        fields.append("bytes32")
        values.append(raw(request["hash"], 32))
    return keccak(encode(fields, values))


def verify(request: dict, auth: bytes, expected_key_hash: bytes):
    if len(auth) != 1952 + 3309 or keccak(auth[:1952]) != expected_key_hash:
        raise ValueError("unexpected credential or length")
    MLDSA65PublicKey.from_public_bytes(auth[:1952]).verify(auth[1952:], digest(request))
