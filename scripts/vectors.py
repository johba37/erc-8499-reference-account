"""Generate public test fixtures. Signatures are randomized, so regeneration is explicit."""

import hashlib
import json

from eth_utils import keccak

from wallet.profile import FACTORY, ROOT, TYPE, creation_code, digest, hex0, path
from wallet.signer import EXAMPLE_WORDS, Signer, derive

VECTORS = ROOT / "vectors"


def examples():
    signer = Signer(EXAMPLE_WORDS)
    accounts = []
    for number, count in [(0, 2), (1, 1)]:
        public = signer.public_account(number, count)
        keys = []
        for i, key_hash in enumerate(public.keys):
            labels = path(number, i)
            pk = signer.public_key(number, i)
            keys.append(
                {
                    "path": labels,
                    "seed": hex0(derive(signer._seed, labels)),
                    "public_key_sha256": hashlib.sha256(pk).hexdigest(),
                    "key_hash": hex0(key_hash),
                }
            )
        accounts.append(
            {
                "account": number,
                "address": public.address,
                "init_code_hash": hex0(keccak(creation_code() + public.keys[0])),
                "keys": keys,
            }
        )
    base = {"type": TYPE, "chain_id": 31337, "account": 0, "address": accounts[0]["address"]}
    requests = [
        dict(
            base,
            nonce=0,
            key_index=0,
            action="execute",
            target="0x1111111111111111111111111111111111111111",
            value=10**15,
            data="0x",
        ),
        dict(
            base,
            nonce=1,
            key_index=0,
            action="rotate",
            new_key_index=1,
            new_key_hash=accounts[0]["keys"][1]["key_hash"],
        ),
        dict(
            base,
            nonce=2,
            key_index=1,
            action="message",
            hash=hex0(keccak(text="ERC-8499 local demonstration")),
        ),
    ]
    return {
        "mnemonic": EXAMPLE_WORDS,
        "passphrase": "",
        "wallet_id": signer.identifier(),
        "factory": FACTORY,
        "accounts": accounts,
    }, requests


def write(name, obj):
    (VECTORS / f"{name}.json").write_text(json.dumps(obj, indent=2) + "\n")


if __name__ == "__main__":
    profile, requests = examples()
    write("profile", profile)
    signer = Signer(EXAMPLE_WORDS)
    signatures = {}
    for request in requests:
        action = request["action"]
        write(action, request)
        signatures[action] = {
            "digest": hex0(digest(request)),
            "authorization": hex0(signer.sign(request)),
        }
    write("signatures", signatures)
