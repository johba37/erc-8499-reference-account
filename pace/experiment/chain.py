"""Public deployment fixtures and actions used by every trial."""

from dataclasses import replace

from wallet.signer import EXAMPLE_WORDS

from ..local import Network
from ..signer import acceptance_hash
from .recovery import RECIPES, Model, Signer


class Chain(Network):
    def __init__(self, chain_id=31337):
        super().__init__(chain_id)
        # Three CREATE2 deployers using the same template and known implementations.
        self.factories = dict(
            zip(
                RECIPES,
                [
                    self.factory,
                    self.deploy("PaceFactory", self.successor.address, self.auth.address),
                    self.deploy("PaceFactory", self.implementation.address, self.auth.address),
                ],
                strict=True,
            )
        )
        self.registration = self.deploy("Registration")

    def hints(self, tag):
        logs = self.registration.events.AccountRegistered.get_logs(
            from_block=0, argument_filters={"discoveryId": tag}
        )
        return [(log.args.account, log.args.recipe) for log in logs]

    def fund(self, model, recipe, path, *, deploy=True, words=EXAMPLE_WORDS):
        factory = self.factories[recipe]
        actor = path.actor(words)
        address = factory.functions.getAddress(actor).call()
        self.eth.send_transaction({"to": address, "value": 10**15})
        if deploy:
            if model == Model.EVENT:
                tag = Signer(words, path.label).tag(path.number)
                self.transact(
                    self.registration.functions.deploy(factory.address, actor, tag, recipe)
                )
            else:
                self.transact(factory.functions.createAccount(actor))
            self.select(address, actor)
        assert bool(self.eth.get_code(address)) == deploy
        return (self.eth.chain_id, address)

    def send(self, location, path, operation, words=EXAMPLE_WORDS):
        cid, address = location
        assert cid == self.eth.chain_id
        signer = Signer(words, path.label)
        account = self.select(address, signer.actor_id(path.number, path.index))
        call = operation(account)
        signature = signer.sign_call(account, call, path.number, path.index)
        return self.submit(account, call, signature)

    def pay(self, location, path, words=EXAMPLE_WORDS):
        recipient = self.eth.accounts[3]
        before = self.eth.get_balance(recipient)
        self.send(location, path, lambda account: self.call(account, recipient, 42), words)
        assert self.eth.get_balance(recipient) - before == 42

    def rotate(self, location, old, new, incoming_words=EXAMPLE_WORDS):
        actor = new.actor(incoming_words)
        signer = Signer(incoming_words, new.label)

        def operation(account):
            proof = signer.sign_message(
                replace(account, actor_id=actor),
                acceptance_hash(account.actor_id, actor),
                new.number,
                new.index,
            )
            return self.replacement(account, actor, proof)

        self.send(location, old, operation)
