"""Replace a creation key, import with unrelated words, pay and change code."""

from dataclasses import replace

from wallet.profile import hex0
from wallet.signer import EXAMPLE_WORDS

from .local import Network
from .signer import PaceSigner, acceptance_hash

REPLACEMENT_WORDS = "legal winner thank year wave sausage worth useful legal winner thank yellow"


def main():
    net = Network()
    first = PaceSigner(EXAMPLE_WORDS)
    initial = first.actor_id()
    address = net.create(initial).address
    print("Created", address, "with actor", hex0(initial))
    net.eth.send_transaction({"to": address, "value": 10**18})
    account = net.select(address, initial)
    incoming = PaceSigner(REPLACEMENT_WORDS)
    replacement = incoming.actor_id()
    proof = incoming.sign_message(
        replace(account, actor_id=replacement), acceptance_hash(initial, replacement)
    )
    update = net.replacement(account, replacement, proof)
    net.submit(account, update, first.sign_call(account, update))
    del first, account, incoming
    assert not list(net.discover(initial))

    # From here the importing wallet needs only its words and the public network.
    signer = PaceSigner(REPLACEMENT_WORDS)
    actor = signer.actor_id()
    [(found, rows)] = net.discover(actor)
    assert found == address and found != net.predict(actor)
    print("Found", found, "with actor", hex0(actor), "and", len(rows), "live row")
    account = net.select(found, actor)
    recipient = net.eth.accounts[2]
    before = net.eth.get_balance(recipient)
    payment = net.call(account, recipient, 10**17)
    net.submit(account, payment, signer.sign_call(account, payment))
    assert net.eth.get_balance(recipient) - before == payment.value
    print("Paid", payment.value, "wei before migrating")

    change = net.migrate(account)
    net.submit(account, change, signer.sign_call(account, change))
    upgraded = net.eth.contract(address=found, abi=net.successor.abi)
    assert upgraded.functions.version().call() == 2
    assert net.select(found, actor) == account
    print(
        "Migrated", found, "to version 2 with the same admin and", net.eth.get_balance(found), "wei"
    )


if __name__ == "__main__":
    main()
