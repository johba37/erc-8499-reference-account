"""Create or relay a fixture payment on a disposable chain using public data only."""

import argparse
import json
from pathlib import Path

from wallet.companion import deploy, discover, relay, request
from wallet.local import local_chain
from wallet.profile import PublicAccount, raw

RECIPIENT = "0x1111111111111111111111111111111111111111"
VALUE = 10**15


def payment(public_file, response_file=None):
    info = json.loads(public_file.read_text())
    public = PublicAccount(info["account"], tuple(raw(k, 32) for k in info["keys"]))
    if public.address != info["address"]:
        raise ValueError("public account address mismatch")
    w = local_chain()
    w.eth.send_transaction({"to": public.address, "value": VALUE})
    deploy(w, public)
    req = request(public, discover(w, public), "execute", target=RECIPIENT, value=VALUE, data="0x")
    if response_file is None:
        return req
    auth = raw(json.loads(response_file.read_text())["authorization"], 5261)
    relay(w, public, req, auth)
    return {
        "recipient": RECIPIENT,
        "received_wei": w.eth.get_balance(RECIPIENT),
        "nonce": discover(w, public).nonce,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("public", type=Path)
    parser.add_argument("response", type=Path, nargs="?")
    args = parser.parse_args()
    print(json.dumps(payment(args.public, args.response), indent=2))
