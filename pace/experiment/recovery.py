"""Fresh scans from public test words, configured profiles and public chain data."""

from dataclasses import dataclass, field
from enum import StrEnum

from eth_utils import keccak

from wallet.signer import derive

from ..signer import PaceSigner

SHARED = "example.org/pace"
RECIPES = ("example.org/a", "example.org/b", "example.org/c")


class Model(StrEnum):
    SCRIPT = "Script"
    COMMON = "Common"
    EVENT = "Common + event"

    def label(self, recipe):
        return recipe if self == Model.SCRIPT else SHARED


class Signer(PaceSigner):
    def __init__(self, words, label):
        super().__init__(words)
        self.label = label

    def path(self, number, index):
        path = super().path(number, index)
        path[3] = self.label
        return path

    def tag(self, number):
        labels = ["SLIP-0028", "60", str(number), "pace-register", "discovery"]
        return keccak(derive(self._seed, labels))


@dataclass(frozen=True)
class Path:
    label: str
    number: int
    index: int

    def actor(self, words):
        return Signer(words, self.label).actor_id(self.number, self.index)


@dataclass
class Scan:
    # Each key includes the chain. Retired and untrusted hints never grant authority.
    active: dict[tuple[int, str], Path] = field(default_factory=dict)
    funded_only: dict[tuple[int, str], tuple[str, Path]] = field(default_factory=dict)
    hints: dict = field(default_factory=dict)
    derived: int = 0
    predictions: int = 0


def restore(chains, model, words, *, predict=None, reverse=None, lookahead=1, follow_hints=False):
    """Stop after consecutive unused keys or account numbers across all chains.

    predict and reverse override the default methods for controlled comparisons.
    Fail explicitly if the local search budget runs out or a chain read fails.
    """
    if predict is None:
        predict = model == Model.SCRIPT
    if reverse is None:
        reverse = model != Model.SCRIPT
    labels = RECIPES if model == Model.SCRIPT else (SHARED,)
    signers = [Signer(words, label) for label in labels]
    result = Scan()
    missed_numbers = 0
    for number in range(16):
        used = False
        advertised = set()
        if model == Model.EVENT:
            tag = signers[0].tag(number)
            for chain in chains:
                for address, recipe in chain.hints(tag):
                    location = (chain.eth.chain_id, address)
                    advertised.add(location)
                    result.hints.setdefault(location, set()).add(recipe)
        for signer in signers:
            missed_keys = 0
            # A script-specific creation address stays fixed while its keys rotate.
            origins = {}
            for index in range(16):
                path = Path(signer.label, number, index)
                actor = signer.actor_id(number, index)
                result.derived += 1
                seen = False
                for chain in chains:
                    cid = chain.eth.chain_id
                    if predict and (index == 0 or model != Model.SCRIPT):
                        for recipe, factory in chain.factories.items():
                            if model.label(recipe) != signer.label:
                                continue
                            result.predictions += 1
                            address = factory.functions.getAddress(actor).call()
                            if chain.eth.get_code(address):
                                if not chain.known_proxy(address):
                                    raise ValueError("unrecognized deployed code")
                                origins.setdefault(cid, set()).add(address)
                                seen = True
                            elif chain.eth.get_balance(address):
                                result.funded_only[cid, address] = recipe, path
                                seen = True
                    if reverse:
                        history = chain.history(actor)
                    else:
                        history = [
                            addr
                            for addr in origins.get(cid, ())
                            if chain.contract(addr).events.ActorSet.get_logs(
                                from_block=0, argument_filters={"actorId": actor}
                            )
                        ]
                    if history:
                        seen = True
                    for address in history:
                        rows = chain.rows(address)
                        admins = {key: auth for key, (auth, scope) in rows.items() if scope == 0}
                        if admins == {actor: chain.auth.address}:
                            result.active[cid, address] = path
                used |= seen
                missed_keys = 0 if seen else missed_keys + 1
                # A forged hint can cost at most one extra consecutive miss.
                unresolved = advertised - result.active.keys()
                extra = int(follow_hints and bool(unresolved))
                if missed_keys >= lookahead + extra:
                    break
            else:
                raise RuntimeError("incomplete key scan")
        missed_numbers = 0 if used else missed_numbers + 1
        if missed_numbers == lookahead:
            return result
    raise RuntimeError("incomplete account scan")
