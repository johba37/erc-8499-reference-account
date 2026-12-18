"""Test signer for a single public phrase. No user key inputs."""

import hashlib
from functools import cache
from importlib.util import module_from_spec, spec_from_file_location

from Crypto.Hash import keccak as native
from eth_account.hdaccount import key_from_seed
from eth_keys import keys
from eth_utils import keccak
from mnemonic import Mnemonic

from wallet.profile import ROOT, raw
from wallet.signer import EXAMPLE_WORDS, derive

# This factory and initialization differ from the registry's lean-v1-hybrid.
SCRIPT = "example.org/pace-lean-hybrid-v1"
SCHEME = "erc-8499/lean-sphincs-v1"
PATH = ["SLIP-0028", "60", "0", SCRIPT, SCHEME, "0", "seed"]
CLASSICAL = "m/44'/60'/0'/0/0"
K1 = (1).to_bytes(20, "big")


@cache
def sphincs():
    path = ROOT / "lib/pace/lib/lean-sphincs/evm/sphincs.py"
    spec = spec_from_file_location("sphincs", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)

    # Same hash functions as the pinned Python implementation, with native sponges.
    def k256(data):
        return native.new(digest_bits=256, data=data).digest()

    def shake(data, length):
        return hashlib.shake_256(data).digest(length)

    assert k256(b"test") == module.keccak256(b"test")
    assert shake(b"test", 50) == module.shake256(b"test", 50)
    module.keccak256, module.shake256 = k256, shake
    return module


class TestSigner:
    @staticmethod
    def example_input():
        return derive(Mnemonic.to_seed(EXAMPLE_WORDS), PATH)

    def __init__(self):
        seed = Mnemonic.to_seed(EXAMPLE_WORDS)
        self._ec = keys.PrivateKey(key_from_seed(seed, CLASSICAL))
        self.owner = self._ec.public_key.to_checksum_address()
        pq = sphincs()
        self.public, self._secret = pq.keygen(self.example_input(), pq.STANDARD)
        self.individual = keccak(self.public)

    def group(self, lean_auth):
        owner = raw(self.owner, 20).rjust(32, b"\x00")
        return keccak(K1 + owner + raw(lean_auth, 20) + self.individual)

    def sign(self, digest, lean_auth, all_of=None):
        signature = sphincs().sign(self._secret, digest + bytes(4))
        pq = raw(lean_auth, 20) + self.public + signature
        if all_of is None:
            return pq
        v, r, s = self._ec.sign_msg_hash(digest).vrs
        ec = K1 + r.to_bytes(32, "big") + s.to_bytes(32, "big") + bytes([27 + v])
        return raw(all_of, 20) + len(ec).to_bytes(2, "big") + ec + len(pq).to_bytes(2, "big") + pq
