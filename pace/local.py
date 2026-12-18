"""Deploy the pinned PACE contracts to a disposable chain."""

import json
from functools import cache

from eth_abi import encode
from eth_utils import keccak, to_checksum_address
from web3.logs import DISCARD

from wallet.local import local_evm
from wallet.profile import ROOT, hex0, raw

from .signer import NONCE_KEY, Account, Call, acceptance_hash

ZERO = "0x" + "00" * 20
IMPLEMENTATION_SLOT = int.from_bytes(keccak(text="eip1967.proxy.implementation"), "big") - 1
ACTOR_SET = hex0(keccak(text="ActorSet(bytes32,address,uint16)"))


@cache
def artifact(name):
    source = "Fixtures" if name == "Successor" else name
    return json.loads((ROOT / "out" / "pace" / f"{source}.sol" / f"{name}.json").read_text())


class Network:
    def __init__(self, chain_id=31337, *, verifier=True):
        self.w3 = local_evm(chain_id, verifier=verifier)
        self.eth = self.w3.eth
        self.entry = self.deploy("EntryPoint")
        migrator = self.deploy("ActorMigrator")
        self.auth = self.deploy("MLDSA65Authenticator")
        args = (self.entry.address, migrator.address)
        self.implementation = self.deploy("PaceAccount", *args)
        self.factory = self.deploy("PaceFactory", self.implementation.address, self.auth.address)
        self.successor = self.deploy("Successor", *args)
        self.trusted_implementations = (self.implementation.address, self.successor.address)

    def transact(self, fn):
        receipt = self.eth.wait_for_transaction_receipt(fn.transact({"gas": 12_000_000}))
        if not receipt.status:
            raise RuntimeError("transaction reverted")
        return receipt

    def deploy(self, name, *args):
        spec = artifact(name)
        contract = self.eth.contract(abi=spec["abi"], bytecode=spec["bytecode"]["object"])
        receipt = self.transact(contract.constructor(*args))
        return self.eth.contract(address=receipt.contractAddress, abi=spec["abi"])

    def predict(self, actor_id):
        init = self.implementation.encode_abi(
            "initialize", args=[[(actor_id, (self.auth.address, 0))]]
        )
        code = raw(artifact("ERC1967Proxy")["bytecode"]["object"])
        args = encode(["address", "bytes"], [self.implementation.address, raw(init)])
        return to_checksum_address(
            keccak(b"\xff" + raw(self.factory.address, 20) + actor_id + keccak(code + args))[12:]
        )

    def create(self, actor_id):
        address = self.predict(actor_id)
        if self.factory.functions.getAddress(actor_id).call() != address:
            raise ValueError("CREATE2 address mismatch")
        self.transact(self.factory.functions.createAccount(actor_id))
        return self.contract(address)

    def contract(self, address):
        return self.eth.contract(address=address, abi=self.implementation.abi)

    def known_proxy(self, address):
        if self.eth.get_code(address) != raw(
            artifact("ERC1967Proxy")["deployedBytecode"]["object"]
        ):
            return False
        code = to_checksum_address(self.eth.get_storage_at(address, IMPLEMENTATION_SLOT)[12:])
        return code in self.trusted_implementations

    def rows(self, address):
        if not self.known_proxy(address):
            raise ValueError("unrecognized proxy or implementation")
        contract = self.contract(address)
        ids = {e.args.actorId for e in contract.events.ActorSet.get_logs(from_block=0)}
        rows = {}
        for actor in ids:
            auth, scope = contract.functions.getActorConfig(actor).call()
            if auth != ZERO:
                rows[actor] = (auth, scope)
        slot = int.from_bytes(contract.functions.actorStorage().call(), "big")
        counts = int.from_bytes(self.eth.get_storage_at(address, slot + 1), "big")
        admins = sum(scope == 0 for _, scope in rows.values())
        if counts != (len(rows) << 128 | admins):
            raise ValueError("incomplete actor history")
        return rows

    def history(self, actor):
        """Past associations remain useful for scanning after revocation."""
        logs = self.eth.get_logs(
            {"fromBlock": 0, "toBlock": "latest", "topics": [ACTOR_SET, hex0(actor)]}
        )
        return sorted({log.address for log in logs if self.known_proxy(log.address)})

    def discover(self, actor):
        for address in self.history(actor):
            rows = self.rows(address)
            if actor in rows and rows[actor][0] == self.auth.address:
                yield address, rows

    def select(self, address, actor):
        rows = self.rows(address)
        admins = {key: auth for key, (auth, scope) in rows.items() if scope == 0}
        if admins != {actor: self.auth.address}:
            raise ValueError("expected the selected actor as sole admin")
        return Account(self.eth.chain_id, address, self.entry.address, self.auth.address, actor)

    def call(self, account, target, value=0, data=b""):
        nonce = self.entry.functions.getNonce(account.address, NONCE_KEY).call()
        return Call(nonce, target, value, data)

    def update(self, account, updates):
        data = self.contract(account.address).encode_abi("setActors", args=[updates])
        return self.call(account, account.address, data=raw(data))

    def replacement(self, account, actor, proof):
        """Verify possession before proposing the removal of the only admin."""
        if not any(actor) or actor == account.actor_id:
            raise ValueError("expected a new actor")
        digest = account.message_digest(acceptance_hash(account.actor_id, actor))
        verified = self.auth.functions.authenticate(digest, proof[20:]).call()
        if proof[:20] != raw(self.auth.address, 20) or verified != actor:
            raise ValueError("invalid replacement proof")
        return self.update(
            account, [(account.actor_id, (ZERO, 0)), (actor, (self.auth.address, 0))]
        )

    def migrate(self, account):
        data = self.contract(account.address).encode_abi(
            "migrate", args=[self.successor.address, [], b""]
        )
        return self.call(account, account.address, data=raw(data))

    def submit(self, account, call, signature):
        if self.select(account.address, account.actor_id) != account:
            raise ValueError("wrong network or account")
        op = call.operation(account, signature)
        digest = call.digest(account)
        if self.entry.functions.getUserOpHash(op).call() != digest:
            raise ValueError("user operation hash mismatch")
        config = self.contract(account.address).functions.getSignerConfig(digest, signature).call()
        if tuple(config) != (account.authenticator, 0):
            raise ValueError("invalid admin signature")
        receipt = self.transact(self.entry.functions.handleOps([op], self.eth.accounts[1]))
        events = self.entry.events.UserOperationEvent().process_receipt(receipt, errors=DISCARD)
        if len(events) != 1 or events[0].args.userOpHash != digest or not events[0].args.success:
            raise RuntimeError("operation failed")
        return receipt
