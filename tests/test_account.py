"""Integration tests use a real EVM and ML-DSA-65, including for invalid requests."""

import json

import pytest
from cryptography.exceptions import InvalidSignature
from eth_utils import keccak

from scripts.demo import payment, restore, setup
from scripts.vectors import VECTORS, examples
from wallet.companion import deploy, discover, next_index, relay, request, rotation, scan
from wallet.local import local_chain
from wallet.profile import digest, hex0, raw, verify
from wallet.signer import EXAMPLE_WORDS, Signer


@pytest.fixture
def env():
    w = local_chain()
    s = Signer(EXAMPLE_WORDS)
    p = s.public_account(0, 3)
    a = deploy(w, p)
    return w, s, p, a


def read(name):
    return json.loads((VECTORS / f"{name}.json").read_text())


def test_compiled_addresses_and_recorded_authorizations(env):
    w, signer, p, a = env
    profile, requests = examples()
    assert read("profile") == profile
    assert deploy(w, signer.public_account(1, 1)).address == profile["accounts"][1]["address"]
    w.eth.send_transaction({"to": p.address, "value": 10**15})
    for req in requests:
        action = req["action"]
        assert req == read(action)
        vector = read("signatures")[action]
        auth = raw(vector["authorization"])
        assert digest(req) == raw(vector["digest"])
        verify(req, auth, discover(w, p).key_hash)
        if action == "execute":
            assert digest(req) == a.functions.executeDigest(req["target"], req["value"], b"").call()
            relay(w, p, req, auth)
            assert w.eth.get_balance(req["target"]) == req["value"]
        elif action == "rotate":
            assert digest(req) == a.functions.rotateDigest(p.keys[1]).call()
            relay(w, p, req, auth)
        else:
            h = raw(req["hash"])
            assert digest(req) == a.functions.messageDigest(h).call()
            assert a.functions.isValidSignature(h, auth).call() == bytes.fromhex("1626ba7e")


def test_two_chain_fresh_restore():
    chains = [local_chain(31337), local_chain(31338)]
    setup(chains)
    restore(chains)


def test_tampering_replay_and_domains(env):
    w, s, p, a = env
    other = local_chain(31338)
    b = deploy(other, p)
    row = discover(w, p)
    target = w.eth.accounts[1]
    req = payment(p, row, target, 0)
    auth = s.sign(req)

    def rejected(chain, call):
        tx = call.transact({"gas": 800_000})
        assert chain.eth.wait_for_transaction_receipt(tx).status == 0

    damaged = auth[:-1] + bytes([auth[-1] ^ 1])
    with pytest.raises(InvalidSignature):
        relay(w, p, req, damaged)
    rejected(w, a.functions.execute(target, 0, b"", damaged))
    rejected(w, a.functions.execute(target, 0, b"\x01", auth))
    rejected(w, a.functions.execute(w.eth.accounts[2], 0, b"", auth))
    rejected(w, a.functions.rotateKey(p.keys[1], auth))
    rejected(other, b.functions.execute(target, 0, b"", auth))
    assert discover(w, p).nonce == 0
    assert a.functions.isValidSignature(digest(req), auth).call() == b"\xff" * 4
    h = keccak(text="message")
    msg = request(p, row, "message", hash=hex0(h))
    signed = s.sign(msg)
    assert a.functions.isValidSignature(h, signed).call() == bytes.fromhex("1626ba7e")
    assert a.functions.isValidSignature(bytes(32), signed).call() == b"\xff" * 4
    relay(w, p, req, auth)
    assert a.functions.isValidSignature(h, signed).call() == b"\xff" * 4
    rejected(w, a.functions.execute(target, 0, b"", auth))
    with pytest.raises(ValueError, match="stale"):
        relay(w, p, req, auth)
    assert a.functions.nonce().call() == 1


def test_no_verifier_fails_closed():
    w = local_chain(verifier=False)
    s = Signer(EXAMPLE_WORDS)
    p = s.public_account(0, 1)
    account = deploy(w, p)
    req = payment(p, discover(w, p), w.eth.accounts[1], 0)
    with pytest.raises(RuntimeError, match="reverted"):
        relay(w, p, req, s.sign(req))
    assert account.functions.nonce().call() == 0


def test_restore_short_inventory_and_cross_chain_index(env):
    w, s, p, _ = env
    other = local_chain(31338)
    deploy(other, p)
    rows = [discover(w, p), discover(other, p)]
    change = rotation(p, rows[0], rows)
    relay(w, p, change, s.sign(change))
    short = s.public_account(0, 1)
    current = discover(w, short)
    assert current.key_index is None and current.key_hash == p.keys[1]
    with pytest.raises(ValueError, match="insufficient"):
        next_index(short, [current])
    with pytest.raises(ValueError, match="matching path"):
        payment(short, current, w.eth.accounts[1], 0)
    rows = [discover(w, p), discover(other, p)]
    assert rows[0].history == p.keys[:2]
    assert next_index(p, rows) == 2
    # Chain B skips 1, which was allocated on A. The initial address stays the same.
    change = rotation(p, rows[1], rows)
    relay(other, p, change, s.sign(change))
    assert discover(other, p).key_index == 2
    assert discover(w, p).key_index == 1


def test_scan_bounds_and_explicit_lookup():
    w = local_chain()
    s = Signer(EXAMPLE_WORDS)
    zero, one = [s.public_account(i, 1) for i in range(2)]
    w.eth.send_transaction({"to": one.address, "value": 7})
    assert list(scan([w], [zero, one])) == []
    assert discover(w, one).balance == 7
    deploy(w, zero)
    with pytest.raises(ValueError, match="incomplete"):
        list(scan([w], [zero, one]))
    with pytest.raises(ValueError, match="no chains"):
        list(scan([], [zero]))


def test_offline_request_validation(env):
    w, s, p, _ = env
    row = discover(w, p)
    req = rotation(p, row, [row])
    for change in [
        {"new_key_hash": hex0(p.keys[2])},
        {"new_key_index": 0},
        {"account": 1},
        {"action": "transfer"},
        {"type": "other"},
        {"type": "erc-8499/mldsa65-v1"},
        {"chain_id": -1},
        {"digest": hex0(bytes(32))},
        {"nonce": True},
        {"address": w.eth.accounts[2]},
    ]:
        with pytest.raises(ValueError):
            s.sign(req | change)
    with pytest.raises(ValueError):
        Signer("abandon " * 24)
    assert Signer("aban " * 23 + "art").identifier() == s.identifier()
    assert Signer(EXAMPLE_WORDS, "other").identifier() != s.identifier()


def test_contract_call_and_reverted_transfer(env):
    from wallet.profile import artifact

    w, s, p, account = env
    spec = artifact("TestToken")
    factory = w.eth.contract(abi=spec["abi"], bytecode=spec["bytecode"]["object"])
    tx = factory.constructor(p.address).transact({"gas": 800_000})
    target = w.eth.wait_for_transaction_receipt(tx).contractAddress
    token = w.eth.contract(address=target, abi=spec["abi"])
    recipient = w.eth.accounts[2]
    for amount in (101, 42):
        payload = token.encode_abi("transfer", args=[recipient, amount])
        req = request(p, discover(w, p), "execute", target=target, value=0, data=payload)
        if amount > 100:
            with pytest.raises(RuntimeError, match="reverted"):
                relay(w, p, req, s.sign(req))
            assert account.functions.nonce().call() == 0
        else:
            relay(w, p, req, s.sign(req))
    assert token.functions.balanceOf(p.address).call() == 58
    assert token.functions.balanceOf(recipient).call() == 42
    assert account.functions.nonce().call() == 1


def test_public_file_roundtrip(tmp_path):
    from scripts.companion import payment as prepare_or_relay

    signer = Signer(EXAMPLE_WORDS)
    public = tmp_path / "public.json"
    public.write_text(json.dumps(signer.public_account(0, 3).export()))
    req = prepare_or_relay(public)
    assert req == read("execute")
    response = tmp_path / "response.json"
    response.write_text(json.dumps({"authorization": hex0(signer.sign(req))}))
    result = prepare_or_relay(public, response)
    assert result["received_wei"] == req["value"] and result["nonce"] == 1
