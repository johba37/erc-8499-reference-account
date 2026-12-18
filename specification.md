# Account type `mldsa65-v1`

This local example pins [ERC-8499 at f8b01aec](https://github.com/johba37/ERCs/blob/f8b01aec25aa9ede2f0f1e8554e553e3babc64d8/ERCS/erc-8499.md) and [SLIP-0028 at 85f326a](https://github.com/satoshilabs/slips/blob/85f326aef00e06963f42fee38587fd14dbac2db5/slip-0028.md). It uses the account-based path with one stateless scheme, ML-DSA-65. The [experimental registry](https://github.com/johba37/ethereum-account-types#registry) lists this script type as `mldsa65-v1`.

## Derivation

Use the [BIP-39](https://github.com/bitcoin/bips/blob/master/bip-0039.mediawiki) seed, including the optional passphrase, directly as the [SLIP-0021](https://github.com/satoshilabs/slips/blob/master/slip-0021.md) master secret. The example accepts English words. Derive the [SLIP-0027](https://github.com/satoshilabs/slips/blob/master/slip-0027.md) input at these seven labels.

```json
["SLIP-0028", "60", "0", "mldsa65-v1", "ML-DSA-65", "0", "seed"]
```

The third and sixth labels are the account number and key index. Encode each as decimal ASCII without leading zeroes. Use the final node's 32-byte key as the seed to [FIPS 204](https://doi.org/10.6028/NIST.FIPS.204) ML-DSA-65 key generation. The commitment is Ethereum Keccak-256 of the entire 1,952-byte raw public key. SHA-256 in the vectors is an additional check only.

## Address

Use the first key (index 0) to find the account throughout its lifetime. Both local networks deploy the factory from the first eth-tester account at sender nonce 0. Profile constants and bytecode checks are in [profile.py](wallet/profile.py). Reproduce the build with [foundry.toml](foundry.toml), Solidity 0.8.33, Prague, optimization at 200 runs and no CBOR metadata.

```text
factory  = 0xF2E246BB76DF876Cef8b38ae84130F4F55De395b
K0       = keccak256(publicKey[0])
initHash = keccak256(Account.creationCode || K0)
address  = last20(keccak256(0xff || factory || K0 || initHash))
```

The [CREATE2](https://eips.ethereum.org/EIPS/eip-1014) salt is K0. The constructor argument is a single ABI bytes32. There are no additional deployment inputs to back up. Anyone may deploy the predicted account. Repeated creation returns the existing account without resetting its state. A different factory or address calculation that changes the result requires a different account type label.

## Discovery and recovery

1. Start at account 0. Derive index 0 and compute the same address for every configured chain. In this example, deployed code or a positive native balance counts as use. An undeployed account needs deployment before signing. Stop at the first account unused across every checked chain. A failed check interrupts discovery. Use `discover` directly for an explicit lookup beyond a gap.
2. Check the deployed runtime. Read `keyHash()`, `nonce()` and every `KeyRotated` event from genesis. Replay the commitments from K0 to the current hash. A broken event sequence is an error. A retired key still counts as used.
3. Match each active commitment against an ordered inventory of derived keys starting at 0. If unmatched, return the commitment without a path. Expand the public inventory and retry. The demo supplies four keys per account and up to ten accounts. Reaching the account bound without an unused account raises an error.
4. Allocate the next new index after the highest used index across all checked chains. The companion refuses allocation if history is unmatched or the next public key is missing. Replacement preserves the account number. Each chain authorizes its own rotation separately. The contract stores commitments, never derivation indices.

## Signing and verification

Use `mldsa65-v1` for the derivation path and request type. The contract uses the fixed signing domain `erc-8499/mldsa65-v1` for its action tags.

The JSON request carries `type`, `chain_id`, `address`, `account`, `key_index`, `nonce`, `action` and the fields for one action below. Integers are unsigned and require lossless JSON parsing. Bytes use `0x` hex. Addresses are 20 bytes, with the account supplied in checksum form. Derive the address and the requested key locally. For rotation also derive the replacement and check its commitment before signing.

| Action | Additional fields | Final arguments to ABI encoding |
| --- | --- | --- |
| `execute` | `target`, `value` in wei, `data` | address target, uint256 value, bytes32 keccak256(data) |
| `rotate` | `new_key_index`, `new_key_hash` | bytes32 new_key_hash |
| `message` | `hash` | bytes32 hash |

```text
tag    = keccak256(ASCII("erc-8499/mldsa65-v1/" || action))
digest = keccak256(abi.encode(bytes32 tag, uint256 chain_id, address accountAddress,
                             uint256 nonce, ...finalArguments))
auth   = rawPublicKey[1952] || rawSignature[3309]
```

Use standard ABI encoding. Account numbers and indices select keys off chain. The account address, active key check and signed replacement commitment bind the corresponding public values. Sign the raw 32-byte digest with pure ML-DSA-65, empty context and no Ethereum message prefix. Return `{"authorization":"0x..."}`. The companion checks the current chain, account, nonce and credential and verifies the signature against the original request before submission.

Anyone can relay `execute` or `rotateKey`. A successful call consumes one nonce. Failed calls revert the nonce change. A successful rotation immediately replaces the signer. Each account rejects a zero or previously used commitment. The EVM checks the existing key's approval. The offline signer checks the proposed key belongs to the phrase. The contract cannot enforce that derivation rule.

[ERC-1271](https://eips.ethereum.org/EIPS/eip-1271) verification returns `0x1626ba7e` on success and `0xffffffff` on failure. Message verification consumes no nonce. Every successful execution or rotation invalidates earlier message signatures. Applications must still define the message hash and their own replay rules.

## Limits and trust assumptions

- The local EVM handles a static call to `0x8499` with `verify(bytes,bytes32,bytes)`. Only a successful 32-byte ABI true is accepted. Missing verifier code fails closed. An untrusted implementation there could approve arbitrary signatures. This address is specific to the test harness.
- The mock networks have complete history and distinct chain IDs. The companion assumes trusted chain state and a coordinated inventory. It cannot infer pending allocations, omitted networks, or token-only balances at undeployed addresses. Direct contract callers can choose arbitrary commitments, including ones no wallet can recover.
- All accounts, words and signatures in the fixtures are public. The CLI does not decode arbitrary contract calls or establish the meaning of dapp hashes. It provides no hardware isolation, secure erasure or recovery from a stolen phrase.
