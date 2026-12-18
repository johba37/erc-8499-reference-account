# A proposed address for a PQ default account

Can two wallets restore the same Ethereum address from a phrase before any code has been deployed? This experiment fixes one set of inputs so another wallet can reproduce the answer.

**Test only.** Ethereum has not standardized this address calculation. The label `example.org/pq-v1` is an unregistered example. All keys are public. Do not send funds to this address.

[Public vector](vector.json) · [Address calculation](profile.py) · [Derivation demo](__main__.py) · [Local EVM test](../tests/test_default_evm.py)

## Reproduce it

Run from the repository root with uv, Python 3.12 or 3.13, make and curl.

```sh
make default-demo
uv run --locked pytest -q tests/test_default_profile.py tests/test_default_evm.py
```

The demo downloads and checks the SHA-256 digest of the pinned leanSPHINCS Python implementation. It regenerates two keys, signs and verifies a local challenge with each, and compares the creation and rotation data with the vector. No RPC is used.

For the public test phrase, account 0 gives `0xCC2DAA61831Dd890E7A6892D11492C60f294BE9D`.

## What goes in the script type field?

```text
["SLIP-0028", "60", "0", "example.org/pq-v1", "erc-8499/lean-sphincs-v1", "0", "seed"]
```

The fourth string selects the account creation rules. The fifth selects the signing scheme. Each string is one label, including any slash.

1. Use the BIP-39 seed as the SLIP-0021 master secret. Derive the path above following [ERC-8499](https://github.com/ethereum/ERCs/blob/899c3000c277870836e9985f36102da250c09cb4/ERCS/erc-8499.md#key-path). Account numbers and key indices are decimal strings.
2. Give the final node's 32-byte key to [leanSPHINCS keygen](https://github.com/ethereum/lean-sphincs/blob/e03316dff00781c6e11a9ddaba15d3f6b63a87d5/evm/sphincs.py#L204-L217) with the STANDARD profile. The public key is the 18-byte public seed followed by the 18-byte root.
3. Build the address from key index 0. Account 1 uses the same script type with the third string changed to `"1"`. Key rotation changes the sixth string and leaves the address unchanged.

## Where the proposal ends and the example begins

[PR #12975](https://github.com/ethereum/EIPs/pull/12975) proposes a default account authenticated by a verifier and key held in the account's storage. [EIP-7851](https://github.com/ethereum/EIPs/blob/441aaabadc22f18811908b9c446d4301a32e3927/EIPS/eip-7851.md) allows the creation code to install a delegation. The [pinned proposal](https://github.com/ethereum/EIPs/blob/441aaabadc22f18811908b9c446d4301a32e3927/EIPS/eip-8141.md#account-key) supplies the storage layout and provisional addresses.

This example chooses the [EIP-7997 deployer](https://github.com/ethereum/EIPs/blob/441aaabadc22f18811908b9c446d4301a32e3927/EIPS/eip-7997.md), a zero salt and exactly 138 bytes of initialization code. The key is embedded in those bytes, so it is committed to by CREATE2. No ECDSA owner or separate deployment index is needed.

```text
words = rightpad64(address(0x81a3) || uint8(36) || publicKey)
initcode:
    PUSH32 words[0:32]   PUSH32 KEY_SLOT       SSTORE
    PUSH32 words[32:64]  PUSH32 (KEY_SLOT + 1) SSTORE
    PUSH2  0x8141        SETSELFDELEGATE

address = last20(keccak256(0xff || deployer || bytes32(0) || keccak256(initcode)))
```

Here `address(0x81a3)` occupies 20 bytes. The exact slot, bytes and hashes are in the vector. Two wallets must agree on every byte, even the PUSH widths. Changing the script label also changes the derived key.

## Restore and check authority

Always recover the address using the original key at index 0. Check each chain separately.

| Observation | Wallet action |
| --- | --- |
| Balance but no code | Report the funds. Deployment requires a chain supporting this exact recipe. |
| Expected default delegation | Check the chain's protocol support and read the verifier and public key at `KEY_SLOT`. Match the current key against derived keys. |
| Default delegation with the second key | Keep the address derived from index 0. Use key index 1 for the modeled authorization. |
| Delegation to other wallet code | Inspect that implementation's current rules. Ignore stale default key storage. If unsupported, report unknown authority. |

This recipe covers accounts created with a PQ key. An older EOA that later installs the same key has a different origin and keeps its original address.

## Limits of the test

The local test prefunds the predicted address with 7 test wei. The real deployer bytecode reverts on stock Prague because opcode `0xa7` is unavailable. A second run uses a test hook to observe the two storage writes and the delegation target, stopping at that opcode. The hook installs no code.

The expected delegation indicator and rotated storage are fixtures. Full deployment, a signed Frames transaction, rotation and delegation to wallet code still need a client implementing the pinned proposals. This recipe provides no pre-fork execution fallback.
