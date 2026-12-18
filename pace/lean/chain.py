"""Local deployment of the pinned Ethlabs implementation and real verifier."""

from eth_abi import encode
from eth_utils import keccak, to_checksum_address

from pace.local import Network, artifact
from pace.signer import Account
from wallet.local import local_evm
from wallet.profile import raw


class LeanChain(Network):
    def __init__(self, chain_id):
        self.w3 = local_evm(chain_id, verifier=False)
        self.eth = self.w3.eth
        self.entry = self.deploy("EntryPoint")
        migrator = self.deploy("ActorMigrator")
        self.all_of = self.deploy("AllOfAuthenticator")
        verifier = self.deploy("LeanSphincs")
        self.auth = self.deploy("LeanSphincsAuthenticator", verifier.address)
        self.implementation = self.deploy("LeanActorsAccount", self.entry.address, migrator.address)
        self.trusted_implementations = (self.implementation.address,)
        self.factory = self.deploy(
            "LeanActorsAccountFactory",
            self.implementation.address,
            self.all_of.address,
            self.auth.address,
        )

    def initial_rows(self, signer):
        pq = signer.public
        factory = self.factory.functions
        rows = factory.hybridActors(signer.owner, pq[:18], pq[18:]).call()
        assert rows == [(signer.group(self.auth.address), (self.all_of.address, 0))]
        individual = factory.leanSphincsActors(pq[:18], pq[18:]).call()
        assert individual == [(signer.individual, (self.auth.address, 0))]
        return rows

    def init_hash(self, group):
        rows = [(group, (self.all_of.address, 0))]
        selector = keccak(text="initialize((bytes32,(address,uint16))[])")[:4]
        init = selector + encode(["(bytes32,(address,uint16))[]"], [rows])
        code = raw(artifact("ERC1967Proxy")["bytecode"]["object"])
        args = encode(["address", "bytes"], [self.implementation.address, init])
        return keccak(code + args)

    def predict(self, group):
        preimage = b"\xff" + raw(self.factory.address, 20) + bytes(32) + self.init_hash(group)
        return to_checksum_address(keccak(preimage)[12:])

    def create(self, signer):
        rows = self.initial_rows(signer)
        address = self.predict(signer.group(self.auth.address))
        assert address == self.factory.functions.getAddress(rows).call()
        self.eth.send_transaction({"to": address, "value": 10**18})
        assert self.eth.get_balance(address) == 10**18 and not self.eth.get_code(address)
        self.transact(self.factory.functions.createAccount(rows))
        return address

    def select(self, address, actor):
        rows = self.rows(address)
        if set(rows) != {actor}:
            raise ValueError("expected one matching actor")
        auth, scope = rows[actor]
        if scope or auth not in (self.all_of.address, self.auth.address):
            raise ValueError("unsupported admin")
        return Account(self.eth.chain_id, address, self.entry.address, auth, actor)
