"""Offline signer. No RPC, filesystem wallet, or secret in a request or response."""

import hmac

from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
from eth_utils import keccak
from mnemonic import Mnemonic

from .profile import PublicAccount, digest, path, raw

# Public BIP-39 fixture. Never use these words with funds.
EXAMPLE_WORDS = "abandon " * 23 + "art"


def derive(seed, labels):
    node = hmac.digest(b"Symmetric key seed", seed, "sha512")
    for label in labels:
        node = hmac.digest(node[:32], b"\x00" + label.encode("ascii"), "sha512")
    return node[32:]


class DerivedKeys:
    def __init__(self, words, passphrase=""):
        english = Mnemonic("english")
        words = english.expand(" ".join(words.split()))
        if not english.check(words):
            raise ValueError("invalid English BIP-39 phrase or checksum")
        self._seed = english.to_seed(words, passphrase)

    def _key(self, number, index):
        return MLDSA65PrivateKey.from_seed_bytes(derive(self._seed, self.path(number, index)))

    def public_key(self, number, index):
        return self._key(number, index).public_key().public_bytes_raw()

    def identifier(self):
        return derive(self._seed, ["SLIP-0021", "Wallet identifier"])[:4].hex()


class Signer(DerivedKeys):
    path = staticmethod(path)

    def public_account(self, number, count):
        if count < 1:
            raise ValueError("include the initial key")
        return PublicAccount(
            number, tuple(keccak(self.public_key(number, i)) for i in range(count))
        )

    def sign(self, request):
        statement = digest(request)
        number = request["account"]
        if self.public_account(number, 1).address != request["address"]:
            raise ValueError("address does not match the initial key")
        if request["action"] == "rotate":
            new_key = self.public_key(number, request["new_key_index"])
            if keccak(new_key) != raw(request["new_key_hash"], 32):
                raise ValueError("replacement is not the requested derived key")
        key = self._key(number, request["key_index"])
        return key.public_key().public_bytes_raw() + key.sign(statement)
