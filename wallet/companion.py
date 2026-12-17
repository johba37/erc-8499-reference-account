"""Public account discovery, request construction and relaying. No mnemonic or private keys."""

from dataclasses import dataclass

from eth_utils import keccak

from .profile import FACTORY, RUNTIME_HASH, TYPE, artifact, hex0, raw, verify


def contract(w3, name, address):
    if keccak(w3.eth.get_code(address)).hex() != RUNTIME_HASH[name]:
        raise ValueError(f"unexpected {name} runtime at {address}")
    return w3.eth.contract(address=address, abi=artifact(name)["abi"])


def submit(w3, call):
    tx = call.transact({"gas": 3_000_000})
    receipt = w3.eth.wait_for_transaction_receipt(tx)
    if not receipt.status:
        raise RuntimeError("transaction reverted")
    return receipt


def deploy(w3, public):
    factory = contract(w3, "AccountFactory", FACTORY)
    if factory.functions.getAddress(public.keys[0]).call() != public.address:
        raise ValueError("factory and wallet disagree on account address")
    submit(w3, factory.functions.createAccount(public.keys[0]))
    return contract(w3, "Account", public.address)


@dataclass(frozen=True)
class Registration:
    chain_id: int
    address: str
    balance: int
    nonce: int | None
    key_hash: bytes
    key_index: int | None
    history: tuple[bytes, ...]


def discover(w3, public):
    """Match an explicitly requested account against a bounded public key inventory."""
    address = public.address
    chain = w3.eth.chain_id
    balance = w3.eth.get_balance(address)
    if not w3.eth.get_code(address):
        return Registration(chain, address, balance, None, public.keys[0], 0, (public.keys[0],))
    account = contract(w3, "Account", address)
    current = account.functions.keyHash().call()
    history = [public.keys[0]]
    for event in account.events.KeyRotated.get_logs(from_block=0):
        if event.args.previousKeyHash != history[-1]:
            raise ValueError("incomplete key history")
        history.append(event.args.newKeyHash)
    if history[-1] != current:
        raise ValueError("missing rotation events")
    index = public.keys.index(current) if current in public.keys else None
    return Registration(
        chain, address, balance, account.functions.nonce().call(), current, index, tuple(history)
    )


def scan(chains, inventory):
    """Automatic discovery from zero. RPC failures propagate, never count as non-use."""
    if not chains:
        raise ValueError("no chains to scan")
    for number, public in enumerate(inventory):
        if number != public.number:
            raise ValueError("scan must start at account 0 and be consecutive")
        rows = [discover(w, public) for w in chains]
        if all(r.nonce is None and r.balance == 0 for r in rows):
            return
        yield public, rows
    raise ValueError("account scan incomplete: provide more public accounts")


def next_index(public, registrations):
    """Allocate across chains, including retired keys. Never guess past an unmatched key."""
    used = set()
    for record in registrations:
        if record.address != public.address:
            raise ValueError("different accounts")
        used.update(record.history)
    if not used or not used.issubset(public.keys):
        raise ValueError("missing key history or insufficient public keys")
    index = max(public.keys.index(k) for k in used) + 1
    if index >= len(public.keys):
        raise ValueError("derive the next public key first")
    return index


def request(public, registration, action, **args):
    if registration.address != public.address or registration.nonce is None:
        raise ValueError("deploy the expected account before signing")
    index = registration.key_index
    if index is None or public.keys[index] != registration.key_hash:
        raise ValueError("no matching path for current key")
    return dict(
        type=TYPE,
        account=public.number,
        address=public.address,
        key_index=index,
        chain_id=registration.chain_id,
        nonce=registration.nonce,
        action=action,
        **args,
    )


def rotation(public, current, registrations):
    index = next_index(public, registrations)
    return request(
        public, current, "rotate", new_key_index=index, new_key_hash=hex0(public.keys[index])
    )


def relay(w3, public, req, auth):
    current = discover(w3, public)
    if req["action"] == "execute":
        expected = request(
            public, current, "execute", target=req["target"], value=req["value"], data=req["data"]
        )
    elif req["action"] == "rotate":
        i = req["new_key_index"]
        expected = request(
            public, current, "rotate", new_key_index=i, new_key_hash=hex0(public.keys[i])
        )
    else:
        raise ValueError("only executions and rotations are transactions")
    if req != expected:
        raise ValueError("stale or inconsistent request")
    verify(req, auth, current.key_hash)
    account = contract(w3, "Account", public.address)
    if req["action"] == "rotate":
        return submit(w3, account.functions.rotateKey(raw(req["new_key_hash"], 32), auth))
    return submit(
        w3, account.functions.execute(req["target"], req["value"], raw(req["data"]), auth)
    )
