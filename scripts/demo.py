"""One disposable signer, two chains and a clean restore. No external RPC."""

from eth_utils import keccak

from wallet.companion import deploy, discover, relay, request, rotation, scan
from wallet.local import local_chain
from wallet.profile import hex0, verify
from wallet.signer import EXAMPLE_WORDS, Signer


def payment(public, registration, recipient, amount):
    return request(public, registration, "execute", target=recipient, value=amount, data="0x")


def setup(chains):
    a, b = chains
    signer = Signer(EXAMPLE_WORDS)
    public = signer.public_account(0, 2)
    print(f"Wallet {signer.identifier()}   account 0   {public.address}")
    a.eth.send_transaction({"to": public.address, "value": 10**18})
    before = discover(a, public)
    assert before.balance == 10**18 and before.nonce is None
    print("1. Found 1 ETH at the predicted address before deployment.")
    account = deploy(a, public)
    deploy(b, public)
    recipient = a.eth.accounts[1]
    initial = a.eth.get_balance(recipient)
    pay = payment(public, discover(a, public), recipient, 10**17)
    relay(a, public, pay, signer.sign(pay))
    assert a.eth.get_balance(recipient) == initial + 10**17
    print("2. Paid 0.1 ETH with key 0.")
    rows = [discover(w, public) for w in chains]
    rotate = rotation(public, rows[0], rows)
    relay(a, public, rotate, signer.sign(rotate))
    print("3. Rotated key 0 to key 1 on chain 31337 only.")

    # Use the correct, fresh nonce. Only the credential is stale.
    stale = payment(public, discover(a, public), recipient, 1)
    stale["key_index"] = 0
    tx = account.functions.execute(recipient, 1, b"", signer.sign(stale)).transact({"gas": 500_000})
    assert not a.eth.wait_for_transaction_receipt(tx).status
    assert a.eth.get_balance(recipient) == initial + 10**17
    print("4. The contract rejected key 0 on chain 31337.")


def restore(chains):
    # No account number, address, nonce, key index or signature is passed in from setup.
    signer = Signer(EXAMPLE_WORDS)
    inventory = (signer.public_account(i, 4) for i in range(10))
    [(public, rows)] = list(scan(chains, inventory))
    assert [row.key_index for row in rows] == [1, 0]
    print("5. Restored both chains from the test words.")
    for w3, row in zip(chains, rows, strict=True):
        print(f"   Chain {row.chain_id}: key {row.key_index}, nonce {row.nonce}.")
        message = keccak(text="ERC-8499 local demonstration")
        req = request(public, row, "message", hash=hex0(message))
        auth = signer.sign(req)
        verify(req, auth, row.key_hash)
        account = deploy(w3, public)  # idempotent, including after a rotation
        assert account.functions.isValidSignature(message, auth).call() == bytes.fromhex("1626ba7e")
    print("6. Both accounts validated ERC-1271 signatures.")
    a = chains[0]
    pay = payment(public, rows[0], a.eth.accounts[1], 10**17)
    relay(a, public, pay, signer.sign(pay))
    assert a.eth.get_balance(public.address) == 8 * 10**17
    print("7. Paid another 0.1 ETH with the restored key. Final balance 0.8 ETH.")


if __name__ == "__main__":
    chains = [local_chain(31337), local_chain(31338)]
    setup(chains)
    print("   Discarding the signer and companion inventory.")
    restore(chains)
