"""Offline terminal interface. Read test words privately and emit only public values."""

import argparse
import getpass
import json
import sys
from pathlib import Path

from wallet.profile import digest, hex0, path
from wallet.signer import EXAMPLE_WORDS, Signer


def unique_fields(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate JSON field")
    return dict(pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--example", action="store_true", help="use the public test phrase")
    commands = parser.add_subparsers(dest="command", required=True)
    derive = commands.add_parser("derive", help="export public commitments")
    derive.add_argument("--account", type=int, default=0)
    derive.add_argument("--keys", type=int, default=3)
    sign = commands.add_parser("sign", help="review a request and sign it")
    sign.add_argument("request", type=Path)
    args = parser.parse_args()
    if args.example:
        signer = Signer(EXAMPLE_WORDS)
    else:
        if not sys.stdin.isatty():
            parser.error("use an interactive terminal for test words")
        signer = Signer(getpass.getpass("Disposable test words: "), getpass.getpass("Passphrase: "))
    if args.command == "derive":
        public = signer.public_account(args.account, args.keys)
        result = dict(wallet_id=signer.identifier(), **public.export())
    else:
        req = json.loads(args.request.read_text(), object_pairs_hook=unique_fields)
        statement = digest(req)
        review = {
            "request": req,
            "path": path(req["account"], req["key_index"]),
            "digest": hex0(statement),
        }
        print(json.dumps(review, indent=2), file=sys.stderr)
        print("Check the chain, nonce and raw payload. Type SIGN to approve:", file=sys.stderr)
        if not sys.stdin.isatty() or input() != "SIGN":
            raise SystemExit("declined")
        result = {"authorization": hex0(signer.sign(req))}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise SystemExit(f"Rejected: {exc}") from None
