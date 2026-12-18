# An optional deployment event for wallet recovery

*Design draft 0.1 · ERC-8499 and PACE · 18 December 2026*

**Should a wallet publish a discovery ID when it deploys a hybrid account?** The ID lets a second wallet find a candidate address from one recovery phrase. Reusing the ID publicly links every address that advertises it.

## The missing lookup

Alice’s account requires both an ML-DSA-65 key and a secp256k1 cosigner. PACE records one actor ID for the ordered pair. Alice restores her phrase on a new device. She can derive her own public key, but searching `ActorSet` for that key returns nothing. To compute the group ID she also needs the cosigner’s public data, the authenticators and their order.

**Address discovery and authority discovery are two distinct problems.** The proposed event helps Alice find the address and identify the original account type. She still needs to verify the current policy and obtain any required cosignatures.

## Derive the discovery ID

Starting with the BIP-39 seed, the signer derives SLIP-0021 node `N` at the [ERC-8499 application secret path](https://github.com/johba37/ERCs/blob/de8aeac3923d1be05135ef8898e1a8fa7d4dff41/ERCS/erc-8499.md#account-secrets). Encode each label as ASCII and the account number as decimal without leading zeros.

```text
m / "SLIP-0028" / "60" / account / "pace-register" / "discovery"
discoveryId = keccak256(Key(N))
```

`Key(N)` is the final node’s 32 raw secret bytes. The signer exports only the 32-byte digest to the companion. The [SLIP-0028 draft](https://github.com/satoshilabs/slips/blob/f38cd4d893c04c65acfaf30e2f60819d73005ff3/slip-0028.md#path-structure) allows an application label here. `pace-register` is provisional. Signing paths stay unchanged.

## Publish the hint

If the user opts in, the companion passes the ID and the original account type label to the deployment helper. The helper calls the factory and emits the event with the returned address in the same transaction.

```solidity
event AccountRegistered(
    bytes32 indexed discoveryId,
    address account,
    string recipe
);
```

The log emitter is the helper. The `account` field identifies the candidate. The `recipe` field claims how the address was originally constructed. It says nothing about the current implementation or signing path. The [prototype](../test/Registration.sol) accepts caller-supplied values and can emit again for an existing account.

## Public test vector

Use 23 copies of `abandon` followed by `art`, an empty BIP-39 passphrase and account number `0`. The expected discovery ID is

```text
0x47b0cc195ed6c427a286d28fc7a1a8ab2f109ff3cb22dd935fe3b499b59573fa
```

---

## Restore from the phrase

1. **Find candidates.** For each account number being scanned, request its discovery ID from the signer. On each supported chain, query logs from the configured helper with the two topics below. The helper address and starting block must be available to a fresh wallet.
2. **Check the claims.** Deduplicate by chain and account address. Keep conflicting labels visible. Use only locally supported account specifications. Where possible, reproduce the address from the creation inputs. Anyone can copy an ID. A match alone never establishes ownership.
3. **Verify authority.** Check the current implementation, authenticators, all admin rows and the permissions for the requested action. Reconstruct any group ID with its ordered inputs. If cosigner data is missing, show the candidate as unverified and explain what is needed.
4. **Continue normal recovery.** Check predicted addresses for funds and use [PACE actor discovery](https://github.com/ethlabs-org/portable-account-core-interface/blob/6a9b85e6370002e0d211144f93aed26cdb58fbf0/ERC.md#how-a-wallet-imports-an-account) where supported. An empty result cannot establish non-use. Bound log processing and extra key scans. Report failed or truncated searches as incomplete.

```text
topics[0] = keccak256("AccountRegistered(bytes32,address,string)")
topics[1] = discoveryId
```

## What the experiment established

| Situation | Recovery result |
| --- | --- |
| Hybrid admin | Neither member ID found the group. The tag revealed the address. Both signatures were required to pay. |
| Rotation or code migration | The original hint still names the address. Read the current rules separately on each chain. |
| Replacement phrase | The new phrase derives a different ID. In the single-key trial, the replacement signer found the account through `ActorSet`. |
| Funded before deployment | There was no log. Factory prediction found the balance. |
| Gap in allocation | A hint prompted a search past one missing key under account 0. It could not reveal account 2 when the scan stopped at account 1. |

The [local trials](results.md) used known implementations. The wallet received the hybrid group inputs separately. It did not infer them from `recipe`.

## Decisions before proposing a standard

- **Privacy.** The same phrase, passphrase and account number yield one ID across factories and chains. RPC providers also see lookup queries. Should we test a chain-specific ID or keep group information in a private backup instead?
- **Emitter.** Should wallets rely on a known helper per chain, or should factories emit directly? How will another wallet identify supported emitters and versions?
- **Recovery after handover.** Should an incoming signer be able to publish a new hint with consent? The old link remains public. For a hybrid account, what must the incoming signer still back up?

**Recommendation.** Make publication opt-in. Before reserving a label, compare a public hint with a private backup of the group inputs. Have a second wallet attempt recovery with one member’s phrase and record which addresses it finds, which it can verify and what it exposes.
