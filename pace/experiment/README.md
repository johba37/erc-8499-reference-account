# Can one signing label serve several PACE factories?

Run `make experiment` from the repository root. [Measured results](results.md) include key derivations, address predictions, registration hints and successful matches. To reproduce the file after the first build, run `make -s experiment > /tmp/pace-results.md` and compare it with `pace/experiment/results.md`. The [tests](../../tests/test_experiment.py) cover the expected failures too.

**Finding.** A shared label let the wallet find and spend from both deployed single-key accounts using PACE alone. A funded address with no code emitted no events. Reconstructing addresses from the factory specifications recovered that balance under all three models. Assigning a different account number to each address moved the gap from the key scan to the account scan.

For the two consecutive addresses under account number 0, the shared label reduced ML-DSA-65 derivations from 8 to 4. Checking every configured factory for undeployed addresses then took 12 predictions with the shared label and 6 with separate labels. These numbers depend on the catalog and scan policy.

**Implication for ERC-8499.** Keep the creation rules available for counterfactual recovery. Support reverse lookup as a separate discovery method. A common signing label needs a cross-wallet allocation rule. The optional event can suggest a signing label for a single-key account or locate a hybrid account. Reusing the ID links addresses publicly. Verify authority separately.

## What changes between models

All trials use the same local [PACE account](../README.md), ML-DSA-65 verifier, proxy template and EntryPoint. The experiment varies how wallets derive keys and discover addresses. The shared label and registration event are proposals. The [ERC-8499 draft](https://github.com/johba37/ERCs/blob/5660c2a88f119a986053963ed3a6f998f3951324/ERCS/erc-8499.md#account-types) associates its account type with address construction.

| Model | Signing label | First search |
| --- | --- | --- |
| Script | One per factory, `example.org/a`, `example.org/b` or `example.org/c` | Predict each origin using key 0. Inspect registrations at those addresses. |
| Common | `example.org/pace` | Search indexed PACE `ActorSet` logs for each derived actor ID. |
| Common + event | Same common label | Also search for a phrase-derived tag to find candidate addresses and their claimed construction rules. |

The initial comparison changes two variables. Two controls separate their effects. First, the wallet tries **both** address prediction and reverse lookup in every model. Second, it repeats the gap trial with reverse lookup alone and a two-miss stopping rule. That finds both deployed accounts but misses the undeployed balance in every model. Two misses only cover the particular one-position gap in this test.

## Reading the results

The scanner starts with test words, configured labels and public chain data. It has no exported paths, account list or allocated indices. It trusts the two locally deployed implementations and authenticator, checks all current admin rows, and matches a single signing key only when it is the sole admin. Removed registrations count as history. An RPC failure aborts recovery. The test stops explicitly if it exhausts its 16-position safety limit.

- **Keys** keeps account number 0. Each script starts at key 0. Shared labels allocate successive key indices across factories.
- **Numbers** assigns successive account numbers across factories and starts each at key 0.
- **Keys derived** counts distinct ML-DSA-65 paths examined in the first search, including the first unused key and account. This is a workload measure. It excludes symmetric tags, signatures and follow-up searches. No hardware signer was benchmarked.
- **Hints** counts distinct addresses reported by the experimental event. **Active** counts live signing matches. **Funded only** counts predicted addresses with native ETH and no code.
- **Active after following hints** allows one extra consecutive unused key when a hint remains unresolved for that number. This bounded policy also limits work from a copied tag. The other models keep their first results.
- **Total with factories + reverse lookup** includes active and funded-only addresses. **Address predictions** counts calls to the three public factories in that combined scan. A common label can save derivations while requiring more address checks.

## Trials

1. **Consecutive allocations.** Deploy and fund two accounts. Restore from the phrase. The two coordinated allocation policies both work.
2. **Missing deployment.** Fund the middle address without deploying it, then deploy the third. The first search stops after one unused position across all checked chains. The combined scan uses the recovered factory and path to deploy the middle account. Each of the three accounts then pays 42 wei through ERC-4337.
3. **Independent wallets.** Two wallets with the same words each choose account 0, key 0, at different factories. With a shared label the same credential controls both addresses. Separate account numbers prevent that only if the wallets coordinate allocation.
4. **Two chains.** Rotate the signing key on chain 31337, keep key 0 on 31338, then migrate the first proxy and pay from both. Replace the first admin with a key from unrelated words. The old phrase still controls one chain. Searching the new actor ID finds the other chain even with script-specific derivation when the wallet knows the label. The original deployment tag does not follow the new phrase.
5. **Hybrid admin.** The [upstream all-of authenticator](https://github.com/ethlabs-org/portable-account-core-interface/blob/6a9b85e6370002e0d211144f93aed26cdb58fbf0/implementations/lean-account/src/AllOfAuthenticator.sol) registers an ordered group of secp256k1 and ML-DSA-65. Neither member's ID finds the group. The tag reveals a candidate address. With the independent cosigner's public data and the authenticator ordering, the wallet reconstructs the group ID. Both signatures together pay 42 wei. Individual signatures and reversed order fail the signer check.

## Registration and privacy

The [deployment event design draft](deployment-event.md) starts with a single-key restore. A separate [test](../../tests/test_experiment.py) uses the event with a type-specific signing label, then checks the admin and sends a payment.

The experimental tag is Keccak-256 of the 32-byte SLIP-0021 secret at the following application path.

```text
m / "SLIP-0028" / "60" / account / "pace-register" / "discovery"
```

A [test helper](../test/Registration.sol) calls the factory and emits `AccountRegistered(discoveryId, account, recipe)` in the same transaction. The helper supplies the account address explicitly because it emits the log. Anyone can copy a tag and supply a false recipe. The scanner records the claim separately and never grants authority from it.

Reusing an account number exposes a public link across factories and chains. Separate numbers remove that particular link between the two addresses. Repeated actor IDs, funding history and other signals can still link them.

## Scope

These are three deployments of one proxy factory template on disposable EVMs. The trials assume complete local logs, known code, a public factory catalog for prediction and native ETH for counterfactual balances. They do not prove compatibility between independent wallets. The next interoperability check is a second wallet independently implementing the scan against a different factory with the same public fixtures.
