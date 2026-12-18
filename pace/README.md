# Recovering an account after its creation key is gone

Run `make pace-demo` from the repository root. The example uses Ethlabs’ [PACE draft at 6a9b85e](https://github.com/ethlabs-org/portable-account-core-interface/blob/6a9b85e6370002e0d211144f93aed26cdb58fbf0/ERC.md), its LeanActorsAccount and ActorMigrator, and EntryPoint v0.9. The [demo](demo.py) runs on a disposable EVM with the same test-only ML-DSA verifier at `0x8499` as the original example.

1. Alice creates a proxy with one ML-DSA-65 admin and funds it with 1 test ETH.
2. A second signer derives a key from unrelated words and proves possession. Alice verifies the proof and signs a single `setActors` call that removes her key and adds the new admin.
3. Starting with the replacement words, the second wallet derives the actor ID and searches `ActorSet` logs. The original creation key and address are absent from the search inputs.
4. The wallet checks current permissions and pays 0.1 test ETH through ERC-4337.
5. The admin calls `migrate` to install a [second implementation](test/Fixtures.sol) with the same storage layout. The address, admin and remaining 0.9 test ETH stay in place.

## Reproduce the account

This fixture uses the [original derivation procedure](../specification.md) with a distinct script type. Use `pace-mldsa65-v1` for derivation. The signing domain remains `erc-8499/pace-mldsa65-v1` for messages and replacement proofs.

```text
SLIP-0028 / 60 / <account> / pace-mldsa65-v1 / ML-DSA-65 / <key index> / seed
```

The actor ID is Keccak-256 of the 1,952-byte public key. [PaceFactory](contracts/PaceFactory.sol) uses the initial actor ID at key index zero as the CREATE2 salt. The init code is ERC1967Proxy creation code followed by ABI-encoded implementation address and initializer bytes. The initializer sets that actor as the only admin with the local ML-DSA authenticator and scope zero. Replacements leave the proxy address unchanged.

| Input or result | Local fixture |
| --- | --- |
| First phrase | 23 copies of `abandon` followed by `art`, empty passphrase |
| Account and key indices | 0 and 0 |
| Initial actor ID | `0x0c659145b53196dbf0c6a40d2fde5d534ea036cf7fb99c0fb1bb218397b8dc66` |
| Proxy on chain 31337 | `0xEFb37F3a8B293868985707b661F3761792d63265` |

## What a wallet checks

[The companion](local.py) separates past associations from current authority. For each derived ID, `history` finds known proxies that logged it. `discover` reads current rows and matches the authenticator. A retired key can still lead to an account. When scanning a range of keys, continue past revoked keys. The example takes explicit key indices and assumes a complete local log history.

Anyone can list someone else's key. The companion checks proxy bytecode and the implementation slot against its own deployments, reads every known actor, and verifies the row and admin counts against PACE storage. It reports scoped keys and co-admins. Its automatic signing flow requires the selected key to be the sole admin. The contract accepts any individual admin. The [tests](../tests/test_pace.py) exercise two independent admins using ML-DSA-65 and secp256k1.

[The offline signer](signer.py) takes an explicitly approved account and call. It reconstructs the ERC-4337 hash using the chain, EntryPoint, sender, shared nonce, call and fixed local gas fields. The companion checks the hash with EntryPoint and the signature with `getSignerConfig` before calling `handleOps`. It checks the operation's success event separately from transaction success.

- The PACE signature contains the 20-byte authenticator address, 1,952-byte public key and 3,309-byte ML-DSA-65 signature, in order.
- ERC-1271 signs `keccak256(abi.encode(keccak256("erc-8499/pace-mldsa65-v1/message"), chainId, proxy, hash))`. The replacement proof uses this message domain and binds both actor IDs. The companion checks it directly with the authenticator before the incoming key has authority.
- The example assumes reviewed calldata and a trusted local chain. A wallet must independently confirm the replacement key, account, network and migration code. Proof of possession alone cannot identify the intended recipient.

This is an experimental ERC-4337 integration. Gas fees are zero and the local relayer pays for transactions. It doesn't test public bundler acceptance, other transports, arbitrary implementations or synchronization across chains.
