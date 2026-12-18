"""One PACE row requiring both secp256k1 and ML-DSA-65 signatures."""

from eth_keys import keys
from eth_utils import keccak
from web3.logs import DISCARD

from wallet.profile import raw
from wallet.signer import EXAMPLE_WORDS

from ..signer import Account
from .recovery import Model, Signer


def hybrid_trial(chain, model):
    # Independent public test key. A wallet needs the other member's public data,
    # authenticator addresses and ordering to reconstruct the group ID.
    classical = keys.PrivateKey(keccak(text="local experiment cosigner"))
    k1 = (1).to_bytes(20, "big")
    member = classical.public_key.to_canonical_address().rjust(32, b"\0")
    label = model.label("example.org/hybrid")
    signer = Signer(EXAMPLE_WORDS, label)
    actor = signer.actor_id()
    group = keccak(k1 + member + raw(chain.auth.address) + actor)
    both = chain.deploy("AllOfAuthenticator")
    factory = chain.deploy("PaceFactory", chain.implementation.address, both.address)
    address = factory.functions.getAddress(group).call()
    tag = signer.tag(0)
    if model == Model.EVENT:
        chain.transact(
            chain.registration.functions.deploy(factory.address, group, tag, "example.org/hybrid")
        )
    else:
        chain.transact(factory.functions.createAccount(group))
    chain.eth.send_transaction({"to": address, "value": 500})

    assert not chain.history(actor) and not chain.history(member)
    assert chain.history(group) == [address]
    assert chain.rows(address) == {group: (both.address, 0)}
    hinted = (address, "example.org/hybrid") in chain.hints(tag)
    assert hinted == (model == Model.EVENT)

    recipient = chain.eth.accounts[3]
    before = chain.eth.get_balance(recipient)
    account = Account(chain.eth.chain_id, address, chain.entry.address, chain.auth.address, actor)
    call = chain.call(account, recipient, 42)
    digest = call.digest(account)
    pq = signer.sign_call(account, call)
    sig = classical.sign_msg_hash(digest)
    ec = k1 + sig.to_bytes()[:64] + bytes([sig.v + 27])

    def envelope(*parts):
        return raw(both.address) + b"".join(len(p).to_bytes(2, "big") + p for p in parts)

    check = chain.contract(address).functions.getSignerConfig
    for partial in (pq, ec, envelope(pq), envelope(ec), envelope(pq, ec)):
        assert int(check(digest, partial).call()[0], 16) == 0
    full = envelope(ec, pq)
    assert tuple(check(digest, full).call()) == (both.address, 0)
    op = call.operation(account, full)
    receipt = chain.transact(chain.entry.functions.handleOps([op], chain.eth.accounts[1]))
    [event] = chain.entry.events.UserOperationEvent().process_receipt(receipt, errors=DISCARD)
    assert event.args.success and event.args.userOpHash == digest
    assert chain.eth.get_balance(recipient) - before == 42
    return {
        "member_hits": len(chain.history(actor)),
        "hint": hinted,
        "group_hits": len(chain.history(group)),
    }
