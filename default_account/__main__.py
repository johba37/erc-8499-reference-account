"""Reproduce the public test vector. This command never contacts a chain."""

import hashlib
import json
from importlib.util import module_from_spec, spec_from_file_location

from Crypto.Hash import keccak as native
from eth_utils import keccak
from mnemonic import Mnemonic

from wallet.profile import ROOT, hex0
from wallet.signer import EXAMPLE_WORDS, derive

from .profile import (
    FACTORY,
    INDICATOR,
    KEY_SLOT,
    SALT,
    VERIFIER,
    active_key,
    initcode,
    key_words,
    path,
    predict,
)

VECTOR = ROOT / "default_account" / "vector.json"
SOURCE = ROOT / "cache" / "lean-sphincs-e03316d.py"
SOURCE_SHA256 = "c487aa67513c268fbb5a5c410f6e5f789845dc62272c87cb99c839badfc4a310"


def signer_module():
    """Load the pinned upstream key generator, using native hash functions for speed."""
    if not SOURCE.exists() or hashlib.sha256(SOURCE.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError("missing or mismatched leanSPHINCS source, run make default-demo")
    spec = spec_from_file_location("sphincs", SOURCE)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)

    def k256(data):
        return native.new(digest_bits=256, data=data).digest()

    def shake(data, length):
        return hashlib.shake_256(data).digest(length)

    assert k256(b"test") == module.keccak256(b"test")
    assert shake(b"test", 50) == module.shake256(b"test", 50)
    module.keccak256, module.shake256 = k256, shake
    return module


def examples():
    pq = signer_module()
    seed = Mnemonic.to_seed(EXAMPLE_WORDS)
    keys = []
    for index in (0, 1):
        labels = path(0, index)
        key_seed = derive(seed, labels)
        pk, sk = pq.keygen(key_seed, pq.STANDARD)
        # An offline consistency check, not a signed frame transaction.
        challenge = keccak(text="ERC-8499 default account test") + bytes(4)
        signature = pq.sign(sk, challenge)
        assert pq.verify(pk, challenge, signature)
        assert not pq.verify(pk, bytes(36), signature)
        keys.append({"path": labels, "seed": hex0(key_seed), "publicKey": hex0(pk)})
    first, second = [bytes.fromhex(k["publicKey"][2:]) for k in keys]
    creation = initcode(first)
    assert active_key(INDICATOR, key_words(second)) == second
    return {
        "mnemonic": EXAMPLE_WORDS,
        "passphrase": "",
        "keys": keys,
        "factory": FACTORY,
        "salt": hex0(SALT),
        "verifier": hex0(VERIFIER),
        "keySlot": hex(KEY_SLOT),
        "initialWords": list(map(hex0, key_words(first))),
        "initcode": hex0(creation),
        "initcodeHash": hex0(keccak(creation)),
        "address": predict(first),
        "expectedCode": hex0(INDICATOR),
        "rotatedWords": list(map(hex0, key_words(second))),
    }


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions for the fixture checks")
    fixture = examples()
    if fixture != json.loads(VECTOR.read_text()):
        raise ValueError("default account vector mismatch")
    print("Experimental local calculation only. Do not fund the test address.")
    print("Script type:", fixture["keys"][0]["path"][3])
    print("Address from original key:", fixture["address"])
    print("Verified both key pairs and the proposed initial and rotated storage layouts.")


if __name__ == "__main__":
    main()
