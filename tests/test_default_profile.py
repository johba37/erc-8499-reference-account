"""Public checks using the pinned example. No network or fork support needed."""

import json

import pytest
from eth_utils import keccak
from mnemonic import Mnemonic

from default_account.__main__ import VECTOR
from default_account.profile import (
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
from wallet.profile import raw
from wallet.signer import EXAMPLE_WORDS, derive

V = json.loads(VECTOR.read_text())
FIRST, SECOND = (raw(row["publicKey"]) for row in V["keys"])


def test_wallet_path_and_prediction():
    assert V["mnemonic"] == EXAMPLE_WORDS and V["passphrase"] == ""
    seed = Mnemonic.to_seed(EXAMPLE_WORDS)
    for i, row in enumerate(V["keys"]):
        assert path(0, i) == row["path"]
        assert derive(seed, row["path"]) == raw(row["seed"])
    assert V["factory"] == FACTORY and raw(V["salt"]) == SALT
    assert raw(V["verifier"]) == VERIFIER and int(V["keySlot"], 16) == KEY_SLOT
    assert raw(V["initcode"]) == initcode(FIRST)
    assert keccak(initcode(FIRST)) == raw(V["initcodeHash"])
    assert predict(FIRST) == V["address"]
    assert predict(SECOND) != V["address"]


def test_recover_original_address_and_check_current_key():
    assert raw(V["expectedCode"]) == INDICATOR
    for field, key in [("initialWords", FIRST), ("rotatedWords", SECOND)]:
        words = tuple(raw(w) for w in V[field])
        assert active_key(INDICATOR, words) == key
    # Delegation can change while the old key remains in storage.
    for code in (b"", b"\xef\x01\x00" + INDICATOR[3:], b"\xef\x01\x01" + bytes(20)):
        with pytest.raises(ValueError, match="unknown authority"):
            active_key(code, key_words(FIRST))


def test_unrecognized_or_incomplete_key_storage():
    first, second = key_words(FIRST)
    with pytest.raises(ValueError, match="incomplete"):
        active_key(INDICATOR, (first,))
    with pytest.raises(ValueError, match="unsupported"):
        active_key(INDICATOR, (bytes(20) + first[20:], second))
    with pytest.raises(ValueError, match="unsupported"):
        active_key(INDICATOR, (first[:20] + bytes([35]) + first[21:], second))
    with pytest.raises(ValueError, match="padding"):
        active_key(INDICATOR, (first, second[:-1] + b"\x01"))


@pytest.mark.parametrize("bad", [bytes(36), bytes(35), bytes(37), FIRST[:18] + bytes(18)])
def test_bad_public_input(bad):
    with pytest.raises(ValueError):
        predict(bad)
