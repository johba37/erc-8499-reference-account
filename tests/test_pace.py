"""Interoperate with the upstream account, migrator and ERC-4337 EntryPoint on PyEVM."""

from dataclasses import replace

import pytest
from eth_keys import keys
from eth_tester.exceptions import TransactionFailed
from eth_utils import keccak

from pace.demo import REPLACEMENT_WORDS
from pace.local import ZERO, Network
from pace.signer import NONCE_KEY, PaceSigner, acceptance_hash
from wallet.profile import raw
from wallet.signer import EXAMPLE_WORDS, Signer


@pytest.fixture
def setup():
    net = Network()
    signer = PaceSigner(EXAMPLE_WORDS)
    proxy = net.create(signer.actor_id())
    account = net.select(proxy.address, signer.actor_id())
    return net, signer, proxy, account


def test_creation_and_signing_vector(setup):
    net, signer, proxy, account = setup
    assert signer.public_key(0, 0) != Signer(EXAMPLE_WORDS).public_key(0, 0)
    assert (
        account.actor_id.hex() == "0c659145b53196dbf0c6a40d2fde5d534ea036cf7fb99c0fb1bb218397b8dc66"
    )
    assert account.address == "0xEFb37F3a8B293868985707b661F3761792d63265"
    assert net.create(account.actor_id).address == proxy.address
    assert len(proxy.events.ActorSet.get_logs(from_block=0)) == 1
    assert NONCE_KEY == 0x4C8AB4910CC5820F0A24F35CC863606F3C11F45D877766E4
    call = net.call(account, net.eth.accounts[3])
    assert (
        call.digest(account).hex()
        == "6382df9010c836aacea489bd405dbfb87942ef6140c773c4b4e483e397cccd3b"
    )
    signature = signer.sign_call(account, call)
    assert len(signature) == 20 + 1952 + 3309
    for altered in (
        replace(call, value=1),
        replace(call, data=b"x"),
        replace(call, target=proxy.address),
    ):
        with pytest.raises(ValueError, match="invalid admin signature"):
            net.submit(account, altered, signature)
    with pytest.raises(ValueError, match="nonce key"):
        signer.sign_call(account, replace(call, nonce=0))
    with pytest.raises(ValueError, match="selected key"):
        signer.sign_call(account, call, index=1)
    net.submit(account, call, signature)
    with pytest.raises(RuntimeError, match="transaction reverted"):
        net.submit(account, call, signature)


def test_replace_recover_pay_migrate_and_sign_again(setup):
    net, signer, proxy, account = setup
    incoming = PaceSigner(REPLACEMENT_WORDS)
    actor = incoming.actor_id()
    net.eth.send_transaction({"to": proxy.address, "value": 500})
    proof = incoming.sign_message(
        replace(account, actor_id=actor), acceptance_hash(account.actor_id, actor)
    )
    with pytest.raises(ValueError, match="replacement proof"):
        net.replacement(account, actor, proof[:-1])
    update = net.replacement(account, actor, proof)
    net.submit(account, update, signer.sign_call(account, update))
    assert net.history(account.actor_id) == [proxy.address]
    assert not list(net.discover(account.actor_id))
    # A fresh nonce isolates rejection of the old key from replay protection.
    call = net.call(account, net.eth.accounts[2], 123)
    retired = call.operation(account, signer.sign_call(account, call))
    with pytest.raises(RuntimeError, match="transaction reverted"):
        net.transact(net.entry.functions.handleOps([retired], net.eth.accounts[1]))

    restored = PaceSigner(REPLACEMENT_WORDS)
    [(found, rows)] = net.discover(restored.actor_id())
    assert found == proxy.address != net.predict(actor)
    assert rows == {actor: (net.auth.address, 0)}
    imported = net.select(found, actor)
    before = net.eth.get_balance(call.target)
    net.submit(imported, call, restored.sign_call(imported, call))
    assert net.eth.get_balance(call.target) == before + 123
    change = net.migrate(imported)
    net.submit(imported, change, restored.sign_call(imported, change))
    assert net.eth.contract(address=found, abi=net.successor.abi).functions.version().call() == 2
    assert list(net.discover(actor)) == [(found, rows)]
    assert net.eth.get_balance(found) == 377
    payment = net.call(imported, call.target, 77)
    net.submit(imported, payment, restored.sign_call(imported, payment))
    assert net.eth.get_balance(found) == 300


def test_messages_and_malformed_envelopes(setup):
    net, signer, proxy, account = setup
    message = keccak(text="local example")
    valid = signer.sign_message(account, message)
    check = proxy.functions.isValidSignature
    assert check(message, valid).call() == bytes.fromhex("1626ba7e")
    assert proxy.functions.messageDigest(message).call() == account.message_digest(message)
    for invalid in (
        b"",
        bytes(20),
        valid[:-1],
        valid + b"x",
        valid[:-1] + bytes([valid[-1] ^ 1]),
        signer.sign_message(replace(account, chain_id=31338), message),
        signer.sign_message(replace(account, address=net.eth.accounts[2]), message),
    ):
        assert check(message, invalid).call() == bytes.fromhex("ffffffff")


def test_no_verifier():
    net = Network(verifier=False)
    signer = PaceSigner(EXAMPLE_WORDS)
    proxy = net.create(signer.actor_id())
    account = net.select(proxy.address, signer.actor_id())
    call = net.call(account, net.eth.accounts[2])
    sig = signer.sign_call(account, call)
    assert net.auth.functions.authenticate(call.digest(account), sig[20:]).call() == bytes(32)
    with pytest.raises(ValueError, match="invalid admin signature"):
        net.submit(account, call, sig)


def test_protected_updates_and_rollback(setup):
    net, signer, proxy, account = setup
    remove = [(account.actor_id, (ZERO, 0))]
    with pytest.raises(TransactionFailed):
        proxy.functions.setActors([(signer.actor_id(index=1), (net.auth.address, 0))]).call()
    with pytest.raises(TransactionFailed):
        proxy.functions.migrate(net.successor.address, [], b"").call()
    for changes in (remove, [(signer.actor_id(index=1), (ZERO, 7))]):
        call = net.update(account, changes)
        with pytest.raises(RuntimeError, match="operation failed"):
            net.submit(account, call, signer.sign_call(account, call))
        assert net.rows(proxy.address) == {account.actor_id: (net.auth.address, 0)}


def test_discovery_checks_scope_and_all_admins(setup):
    net, signer, proxy, account = setup
    other = signer.actor_id(index=1)
    for scope in (9, 0):
        change = net.update(account, [(other, (net.auth.address, scope))])
        net.submit(account, change, signer.sign_call(account, change))
        [(found, rows)] = net.discover(other)
        assert found == proxy.address
        assert rows == {other: (net.auth.address, scope), account.actor_id: (net.auth.address, 0)}
        with pytest.raises(ValueError, match="sole admin"):
            net.select(found, other)
        if scope:
            scoped = replace(account, actor_id=other)
            call = net.call(scoped, net.eth.accounts[2])
            op = call.operation(scoped, signer.sign_call(scoped, call, index=1))
            with pytest.raises(RuntimeError, match="transaction reverted"):
                net.transact(net.entry.functions.handleOps([op], net.eth.accounts[1]))
    with pytest.raises(ValueError, match="sole admin"):
        net.select(found, account.actor_id)


def test_second_scheme_can_act_as_independent_admin(setup):
    net, signer, proxy, account = setup
    key = keys.PrivateKey(keccak(text="public local secp256k1 fixture"))
    actor = key.public_key.to_canonical_address().rjust(32, b"\0")
    k1 = "0x" + "00" * 19 + "01"
    change = net.update(account, [(actor, (k1, 0))])
    net.submit(account, change, signer.sign_call(account, change))
    assert net.rows(proxy.address)[actor] == (k1, 0)
    # A second wallet uses PACE's built-in secp256k1 envelope to remove itself.
    leave = net.update(account, [(actor, (ZERO, 0))])
    sig = key.sign_msg_hash(leave.digest(account))
    envelope = raw(k1) + sig.to_bytes()[:64] + bytes([sig.v + 27])
    op = leave.operation(account, envelope)
    net.transact(net.entry.functions.handleOps([op], net.eth.accounts[1]))
    assert net.select(proxy.address, account.actor_id) == account
