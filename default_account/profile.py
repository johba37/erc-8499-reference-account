"""Public address calculation for one proposed creation recipe. No RPC or signing."""

from eth_utils import keccak, to_checksum_address

from wallet.profile import uint

TYPE = "example.org/pq-v1"
SCHEME = "erc-8499/lean-sphincs-v1"
FACTORY = "0x4e59b44847b379578588920cA78FbF26c0B4956C"
SALT = bytes(32)

# PR 12975, commit 441aaab. These devnet constants are part of the address.
VERIFIER = (0x81A3).to_bytes(20, "big")
DEFAULT_ACCOUNT = (0x8141).to_bytes(20, "big")
KEY_SLOT = 0x4CF110AF0614B7ABFDF5BFD60516D2AF6541BC1D8BEA938B4179B8D8C495C500
INDICATOR = b"\xef\x01\x01" + DEFAULT_ACCOUNT


def path(account: int, index: int = 0) -> list[str]:
    return ["SLIP-0028", "60", str(uint(account)), TYPE, SCHEME, str(uint(index)), "seed"]


def key_words(public_key: bytes) -> tuple[bytes, bytes]:
    """Pack a 36-byte public seed || root in the proposed account's own storage."""
    if not isinstance(public_key, bytes) or len(public_key) != 36 or not any(public_key[18:]):
        raise ValueError("expected 36-byte leanSPHINCS key with a nonzero root")
    data = (VERIFIER + bytes([36]) + public_key).ljust(64, b"\0")
    return data[:32], data[32:]


def initcode(public_key: bytes) -> bytes:
    """Two PUSH32 value / PUSH32 slot / SSTORE sequences, then PUSH2 / SETSELFDELEGATE."""
    writes = b"".join(
        b"\x7f" + value + b"\x7f" + (KEY_SLOT + i).to_bytes(32, "big") + b"\x55"
        for i, value in enumerate(key_words(public_key))
    )
    return writes + b"\x61" + DEFAULT_ACCOUNT[-2:] + b"\xa7"


def predict(public_key: bytes) -> str:
    """Always use the original key at index 0, even after key rotation."""
    preimage = b"\xff" + bytes.fromhex(FACTORY[2:]) + SALT + keccak(initcode(public_key))
    return to_checksum_address(keccak(preimage)[-20:])


def active_key(code: bytes, words: tuple[bytes, bytes]) -> bytes:
    """Decode only this profile's default delegation and verifier on a supported chain."""
    if code != INDICATOR:
        raise ValueError("unknown authority: expected ECDSA-disabled default delegation")
    if len(words) != 2 or any(len(word) != 32 for word in words):
        raise ValueError("incomplete account storage")
    data = b"".join(words)
    if data[:21] != VERIFIER + bytes([36]):
        raise ValueError("unknown authority: unsupported verifier or key length")
    key = data[21:57]
    if key_words(key) != words:
        raise ValueError("unexpected storage padding")
    return key
