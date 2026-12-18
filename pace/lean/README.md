# Can a second wallet recover a hybrid PACE account?

The wallet has the original phrase and knows how the account was created. It has no saved account address or list of current signers. Can it recover one address and authorize a payment on two chains after only one chain drops ECDSA?

**Try the [public vector](vector.json) in another implementation.** Start by reproducing the leanSPHINCS public key and both actor IDs. Those three checks need no EVM. The vector also contains the local deployment constants and proxy creation bytes for checking the address.

## What happened

We funded the same predicted address on two local chains before deploying Ethlabs’ [LeanActorsAccount](https://github.com/ethlabs-org/portable-account-core-interface/tree/6a9b85e6370002e0d211144f93aed26cdb58fbf0/implementations/lean-account). Each started with one admin requiring both ECDSA and leanSPHINCS. On 31337 the two signers authorized a change to leanSPHINCS alone.

| Check after restore | 31337 | 31338 |
| --- | --- | --- |
| Address from the original hybrid inputs | `0xAE06…3dFB` | `0xAE06…3dFB` |
| Search `ActorSet` for the individual leanSPHINCS ID | Found | No match |
| Search `ActorSet` for the original group ID | Found, now removed | Found, still active |
| Does the leanSPHINCS signature alone identify a live admin? | Yes | No |
| Signatures on the successful ERC-4337 payment of 0.1 test ETH | leanSPHINCS | ECDSA and leanSPHINCS |

A scan for one member misses the active group. A scan for the group also finds its former registration. The wallet reads current rows with `getActorConfig` on each chain before choosing the signatures. The original path stays the same on both.

This exercise uses one wallet codebase, two fresh signer instances and two local EVMs. A second implementation reproducing the vector is the next test. The original phrase derives **both** member keys here. Someone with only one member key would need more information to reconstruct the group.

## Run it

With Git, Foundry, uv and Python 3.12 or 3.13, run from the repository root.

```sh
make pace-lean-demo
```

The [test](__main__.py) deploys Ethlabs’ factory, authenticators and account, the upstream leanSPHINCS verifier and EntryPoint v0.9. It checks the vector, recreates the signer from the public words, then sends a payment through `handleOps` on each chain. It uses no external RPC, test precompile or custom discovery event. The local deployment addresses and zero gas fees are fixtures.

## Reproduce the vector

1. Use the public BIP-39 words and empty passphrase in [vector.json](vector.json). Derive the ECDSA owner at `ownerPath`. Starting with the BIP-39 seed as the SLIP-0021 master secret, apply each string in `pqPath` as one label. The final node’s 32-byte key is `pqSeedInput`.
2. Run [leanSPHINCS keygen](https://github.com/ethereum/lean-sphincs/blob/79f5ff35279a9925965e460dd00649b293465926/evm/sphincs.py#L204-L217) with the STANDARD profile. The public key is the 18-byte public seed followed by the 18-byte root. The [test signer](keys.py) uses native Keccak and SHAKE for speed.
3. Compute the IDs below. Concatenate raw bytes. Each authenticator is a 20-byte address. The owner is left-padded to 32 bytes. The hybrid ID depends on the **leanSPHINCS authenticator address**. Use the one in the vector even if your local deployment differs.

```text
individualActorId = keccak256(publicKey)
hybridActorId     = keccak256(address(1) || leftpad32(owner) || leanAuthenticator || individualActorId)
```

4. For the [factory calculation](chain.py), initialize a single admin row `(hybridActorId, (allOfAuthenticator, 0))`. The initializer is the four-byte selector of `initialize((bytes32,(address,uint16))[])` followed by the ABI-encoded array. The factory uses a zero salt.

```text
initCodeHash = keccak256(proxyCreationCode || abi.encode(implementation, initializer))
account      = last20(keccak256(0xff || factory || bytes32(0) || initCodeHash))
```

Both local networks use identical deployment constants and bytecode. The [PACE factory](https://github.com/ethlabs-org/portable-account-core-interface/blob/6a9b85e6370002e0d211144f93aed26cdb58fbf0/implementations/lean-account/src/LeanActorsAccountFactory.sol) uses a different address calculation from the registry’s [Lean bootloader](https://github.com/johba37/ethereum-account-types/blob/d863362b06c9dbb4404799e43adcc101e856b18b/docs/lean-account.md). The [ERC-8499](https://github.com/ethereum/ERCs/blob/899c3000c277870836e9985f36102da250c09cb4/ERCS/erc-8499.md) example label `example.org/pace-lean-hybrid-v1` is a placeholder for this test. Ethlabs has not assigned it.

The vector includes creation bytes built from [OpenZeppelin Contracts](https://github.com/OpenZeppelin/openzeppelin-contracts/tree/69c8def5f222ff96f2b5beff05dfba996368aa79) under the [MIT license](OpenZeppelin-LICENSE.txt).
