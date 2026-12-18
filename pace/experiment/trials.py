"""Reproduce the matrix. Each trial starts with an empty set of accounts."""

from contextlib import contextmanager
from dataclasses import replace

from wallet.signer import EXAMPLE_WORDS

from ..demo import REPLACEMENT_WORDS
from .chain import Chain
from .hybrid import hybrid_trial
from .recovery import RECIPES, Model, Path, Signer, restore


@contextmanager
def isolated(chain):
    tester = chain.w3.provider.ethereum_tester
    before = tester.take_snapshot()
    try:
        yield
    finally:
        tester.revert_to_snapshot(before)


def allocate(model, position, separate):
    # Wallets coordinate either the account number or a shared key sequence.
    label = model.label(RECIPES[position])
    if separate:
        return Path(label, position, 0)
    return Path(label, 0, position if model != Model.SCRIPT else 0)


def allocation(chain, model, separate, gap):
    """Two deployed addresses. Optionally fund a third before deploying the last."""
    live, funded = {}, {}
    for position in range(3 if gap else 2):
        path = allocate(model, position, separate)
        deploy = not (gap and position == 1)
        location = chain.fund(model, RECIPES[position], path, deploy=deploy)
        if deploy:
            live[location] = path
        else:
            funded[location] = RECIPES[position], path

    def scan(**options):
        return restore([chain], model, EXAMPLE_WORDS, **options)

    first = scan()
    assert first.active.items() <= live.items()
    if not gap:
        assert first.active == live
    followed = scan(follow_hints=True) if gap and model == Model.EVENT else first
    # Hold the recovery method fixed across all three derivation choices.
    complete = scan(predict=True, reverse=True)
    assert complete.active == live and complete.funded_only == funded
    if gap:
        # A wider search can bridge this particular gap without the factories.
        wider = scan(predict=False, reverse=True, lookahead=2)
        assert wider.active == live and not wider.funded_only
        # The funded-only address can be deployed from the recovered origin.
        [(location, (recipe, path))] = complete.funded_only.items()
        factory = chain.factories[recipe]
        chain.transact(factory.functions.createAccount(path.actor(EXAMPLE_WORDS)))
        chain.pay(location, path)
    for location, key in complete.active.items():
        chain.pay(location, key)
    return {
        "active": len(first.active),
        "funded": len(first.funded_only),
        "hints": len(first.hints),
        "derived": first.derived,
        "followed": len(followed.active),
        "predictions": complete.predictions,
        "with_factories": len(complete.active) + len(complete.funded_only),
        "tag_links_pair": len(chain.hints(Signer(EXAMPLE_WORDS, "").tag(0))) == 2,
    }


def lifecycle(chain, model):
    """Creation, rotation on one chain, upgrade, replacement by unrelated words."""
    other = Chain(31338)
    both = [chain, other]
    initial = allocate(model, 0, False)
    first, second = [c.fund(model, RECIPES[0], initial) for c in both]
    assert first[1] == second[1]
    if model == Model.EVENT:
        tag = Signer(EXAMPLE_WORDS, initial.label).tag(initial.number)
        assert chain.hints(tag) == other.hints(tag) == [(first[1], RECIPES[0])]
    rotated = replace(initial, index=1)
    chain.rotate(first, initial, rotated)
    fresh = restore(both, model, EXAMPLE_WORDS)
    assert fresh.active == {first: rotated, second: initial}
    other.pay(second, fresh.active[second])
    chain.send(first, fresh.active[first], chain.migrate)
    upgraded = chain.eth.contract(address=first[1], abi=chain.successor.abi)
    assert upgraded.functions.version().call() == 2
    imported = restore(both, model, EXAMPLE_WORDS)
    assert imported.active == fresh.active
    chain.pay(first, imported.active[first])

    # The incoming wallet gets no creation key, exported path or address.
    chain.rotate(first, rotated, initial, REPLACEMENT_WORDS)
    outgoing = restore(both, model, EXAMPLE_WORDS)
    assert outgoing.active == {second: initial}
    incoming = restore(both, model, REPLACEMENT_WORDS)
    assert not incoming.hints  # the deployment hint still belongs to the old phrase
    reverse = restore(both, model, REPLACEMENT_WORDS, reverse=True)
    assert reverse.active == {first: initial}
    chain.pay(first, reverse.active[first], REPLACEMENT_WORDS)
    return {
        "rotation": len(fresh.active),
        "migration": len(imported.active),
        "old_phrase": len(outgoing.active),
        "new_phrase": len(incoming.active),
        "new_with_reverse": len(reverse.active),
    }


def independent(chain, model):
    # Two offline wallets have the same words and independently take (0, 0).
    paths = [Path(model.label(r), 0, 0) for r in RECIPES[:2]]
    addresses = [chain.fund(model, recipe, path) for recipe, path in zip(RECIPES, paths)]
    assert addresses[0] != addresses[1]
    scan = restore([chain], model, EXAMPLE_WORDS)
    assert scan.active == dict(zip(addresses, paths, strict=True))
    for location, path in scan.active.items():
        chain.pay(location, path)
    return len({path.actor(EXAMPLE_WORDS) for path in paths})


def run(model):
    chain = Chain()
    rows = {}
    for layout, separate in (("keys", False), ("numbers", True)):
        for scenario, gap in (("dense", False), ("gap", True)):
            with isolated(chain):
                rows[f"{layout}_{scenario}"] = allocation(chain, model, separate, gap)
    with isolated(chain):
        rows["independent_keys"] = independent(chain, model)
    with isolated(chain):
        rows["lifecycle"] = lifecycle(chain, model)
    with isolated(chain):
        rows["hybrid"] = hybrid_trial(chain, model)
    return rows
