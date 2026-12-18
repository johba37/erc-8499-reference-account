"""Reproduce the two-chain restore from a single public test phrase."""

import json
from pathlib import Path

from pace.local import ZERO, artifact
from wallet.profile import hex0
from wallet.signer import EXAMPLE_WORDS

from .chain import LeanChain
from .keys import CLASSICAL, PATH, TestSigner

VECTOR = Path(__file__).with_name("vector.json")


def vector(net, signer):
    group = signer.group(net.auth.address)
    return {
        "mnemonic": EXAMPLE_WORDS,
        "passphrase": "",
        "ownerPath": CLASSICAL,
        "pqPath": PATH,
        "owner": signer.owner,
        "publicKey": hex0(signer.public),
        "pqSeedInput": hex0(signer.example_input()),
        "leanAuthenticator": net.auth.address,
        "allOfAuthenticator": net.all_of.address,
        "individualActorId": hex0(signer.individual),
        "hybridActorId": hex0(group),
        "factory": net.factory.address,
        "implementation": net.implementation.address,
        "proxyCreationCode": artifact("ERC1967Proxy")["bytecode"]["object"],
        "initCodeHash": hex0(net.init_hash(group)),
        "account": net.predict(group),
    }


def create_pair():
    signer = TestSigner()
    a, b = LeanChain(31337), LeanChain(31338)
    group = signer.group(a.auth.address)
    assert vector(a, signer) == vector(b, signer) == json.loads(VECTOR.read_text())
    address = a.create(signer)
    other = b.create(signer)
    assert other == address
    print("Both chains funded before deployment at", address)
    account = a.select(address, group)
    change = a.update(account, [(group, (ZERO, 0)), (signer.individual, (a.auth.address, 0))])
    signature = signer.sign(change.digest(account), a.auth.address, a.all_of.address)
    a.submit(account, change, signature)
    print("31337 dropped ECDSA. 31338 kept both keys.")
    return a, b


def recover(net, signer):
    """Use only the original derivation rules, public deployment data and chain state."""
    group = signer.group(net.auth.address)
    predicted = net.predict(group)
    individual_hits = net.history(signer.individual)
    group_hits = net.history(group)
    assert group_hits == [predicted]  # Includes deleted rows.
    rows = net.rows(predicted)
    if rows == {signer.individual: (net.auth.address, 0)}:
        actor = signer.individual
    elif rows == {group: (net.all_of.address, 0)}:
        actor = group
    else:
        raise ValueError("unrecognized authority")
    return net.select(predicted, actor), individual_hits


def pay(net, signer, account):
    recipient = net.eth.accounts[2]
    before = net.eth.get_balance(recipient)
    call = net.call(account, recipient, 10**17)
    digest = call.digest(account)
    pq_only = signer.sign(digest, net.auth.address)
    config = net.contract(account.address).functions.getSignerConfig(digest, pq_only).call()
    if account.authenticator == net.all_of.address:
        assert tuple(config) == (ZERO, 0)  # A valid member signature cannot act for the group.
        signature = signer.sign(digest, net.auth.address, net.all_of.address)
    else:
        assert tuple(config) == (net.auth.address, 0)
        signature = pq_only
    net.submit(account, call, signature)
    assert net.eth.get_balance(recipient) - before == call.value


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions for the fixture checks")
    a, b = create_pair()
    restored = TestSigner()
    left, hits_a = recover(a, restored)
    right, hits_b = recover(b, restored)
    assert left.address == right.address
    assert hits_a == [left.address] and hits_b == []
    print("Individual actor lookup found 31337 only. Original group history found both.")
    assert left.authenticator == a.auth.address and right.authenticator == b.all_of.address
    for chain, account in ((a, left), (b, right)):
        pay(chain, restored, account)
        mode = "leanSPHINCS" if account.actor_id == restored.individual else "ECDSA + leanSPHINCS"
        print(account.chain_id, mode, "paid 0.1 test ETH from", account.address)


if __name__ == "__main__":
    main()
