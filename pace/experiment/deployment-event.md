# An optional deployment event for wallet recovery

*Design draft 0.2 · ERC-8499 and PACE · 18 December 2026*

**When Alice restores her phrase in a new wallet, how does it know which key to derive before searching PACE’s `ActorSet` logs?**

## Start with one signing key

Alice deploys a smart account in Wallet A. One ML-DSA-65 key controls it. Later she restores her phrase in Wallet B. Both wallets support the same account types, but Alice has no record of which one she chose.

In this example, Wallet B can [look up the account through PACE](https://github.com/ethlabs-org/portable-account-core-interface/blob/6a9b85e6370002e0d211144f93aed26cdb58fbf0/ERC.md#how-a-wallet-imports-an-account) once it knows the actor ID, the hash of Alice’s public key. The [ERC-8499 signing path](https://github.com/johba37/ERCs/blob/de8aeac3923d1be05135ef8898e1a8fa7d4dff41/ERCS/erc-8499.md#key-path) includes the account type. Each type Wallet B tries therefore requires a different key.

What if Wallet A could tell Wallet B which type to try first?

1. **Deploy.** With Alice’s consent, Wallet A publishes a discovery ID, the deployed address and the original account type in one event.
2. **Look up.** Wallet B derives the same discovery ID for account number 0 without choosing a signing path. It queries the event and gets an address and the label `example.org/b`.
3. **Check the address.** Wallet B recognizes the label, derives its initial public key at key index 0 and checks that the known factory predicts the advertised address.
4. **Check authority.** Wallet B checks the PACE registration history and current permissions. If Alice’s key is still the sole admin with the expected authenticator, she can approve a payment.

The [single-key test](../../tests/test_experiment.py#L11-L28) follows this sequence and pays 42 wei on a local chain. It keeps a distinct signing label per type. Both wallet roles use the same test implementation.

**A first joint test with Ethlabs.** Could one implementation deploy the account and another recover it with the test phrase, public account specifications and helper address? Compare the discovery ID, label, predicted address and actor ID. Then rotate the key and check that the original address still resolves while the old key can no longer pay.

## What changes with two signers?

Suppose Alice’s account requires her ML-DSA-65 key and a secp256k1 cosigner. PACE records one actor ID for the ordered pair. Neither member ID finds that group in `ActorSet`. The same deployment event can still reveal the address and original type.

**Address discovery and authority discovery are separate problems.** To verify the group, Wallet B still needs the public inputs, authenticators and their order. Both signers must approve the payment. If the cosigner data is missing, show the candidate as unverified.

## Event and derivation

The deployment helper calls the factory and emits the event with the returned address in the same transaction.

```solidity
event AccountRegistered(
    bytes32 indexed discoveryId,
    address account,
    string recipe
);
```

The helper emits the log, so `account` explicitly names the candidate. `recipe` carries the claimed original account type label. The [prototype](../test/Registration.sol) accepts caller-supplied values and can emit again for an existing account. Anyone can copy an ID or supply a false label.

Starting with the BIP-39 seed, the signer derives SLIP-0021 node `N` at the [ERC-8499 application secret path](https://github.com/johba37/ERCs/blob/de8aeac3923d1be05135ef8898e1a8fa7d4dff41/ERCS/erc-8499.md#account-secrets). Encode each label as ASCII and the account number as decimal without leading zeros.

```text
m / "SLIP-0028" / "60" / account / "pace-register" / "discovery"
discoveryId = keccak256(Key(N))
```

`Key(N)` is the final node’s 32 raw secret bytes. The signer exports only the digest for this lookup. The [SLIP-0028 draft](https://github.com/satoshilabs/slips/blob/f38cd4d893c04c65acfaf30e2f60819d73005ff3/slip-0028.md#path-structure) allows an application label here. `pace-register` is provisional.

### Public test vector

Use 23 copies of `abandon` followed by `art`, an empty BIP-39 passphrase and account number `0`. The expected discovery ID is

```text
0x47b0cc195ed6c427a286d28fc7a1a8ab2f109ff3cb22dd935fe3b499b59573fa
```

### Lookup and fallback

For each account number, query the configured helper on each supported chain from its known starting block.

```text
topics[0] = keccak256("AccountRegistered(bytes32,address,string)")
topics[1] = discoveryId
```

Deduplicate by chain and address. Keep conflicting labels visible. Try only locally supported specifications. Verify current code, authenticators, all admin rows and permissions for the requested action independently of the event. Bound log processing and extra key scans. Report failed or truncated checks as incomplete.

A hint can prioritize a type. An empty lookup cannot establish non-use. Continue ordinary recovery, including factory predictions for funded addresses that have never been deployed and PACE actor searches for replacement signers.

## Limits observed in local trials

| Situation | Recovery result |
| --- | --- |
| Funded before deployment | There was no log. Factory prediction found the balance. |
| Rotation or code migration | The hint still named the original address. Permissions differed by chain. |
| Replacement phrase | The new phrase derived a different ID. The replacement signer found the account through `ActorSet`. |
| Gap in allocation | A hint helped bridge one missing key under account 0. It could not reveal account 2 when the scan stopped at account 1. |
| Hybrid admin | The hint revealed the address. Verifying the group required separately supplied inputs. |

The [comparison trials](results.md) paired the event with a common signing label. The single-key test above exercises the event with a type-specific label independently of that comparison.

## Questions for implementers

- **Privacy.** Reusing the same phrase, passphrase and account number publicly links registrations across factories and chains. RPC providers also see queries. Would a chain-specific ID or a private backup be preferable?
- **Emitter.** Should factories emit directly or use a known helper? How does a fresh wallet identify supported emitters and versions?
- **Handover.** Should a replacement signer be able to publish a new hint with consent? The old link remains public.
