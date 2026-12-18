# ERC-8499 reference account

**[Two-chain PACE recovery test and public vector](pace/lean/README.md)** · Run `make pace-lean-demo` to restore one hybrid account after one chain drops ECDSA.

Can a wallet recover a smart account from its original words after the signing key changes on just one chain? This repository runs that experiment on two local EVMs using ML-DSA-65.

The [ERC-8499 draft](https://github.com/johba37/ERCs/blob/f8b01aec25aa9ede2f0f1e8554e553e3babc64d8/ERCS/erc-8499.md) uses the [SLIP-0028](https://github.com/satoshilabs/slips/pull/2136) script type to select the original key paths and address calculation. Both experimental labels are listed in the [Ethereum account type registry](https://github.com/johba37/ethereum-account-types#registry).

| Script type | Initial account | Recovery example |
| --- | --- | --- |
| [`mldsa65-v1`](specification.md) | Direct account with one ML-DSA-65 key | [Restore after rotation](#run-the-original-experiment) |
| [`pace-mldsa65-v1`](pace/README.md) | PACE proxy with one ML-DSA-65 admin | [Discover from a replacement phrase](#import-an-account-with-a-replacement-phrase) |

The shorter labels derive different keys and addresses. For fixtures that used the `erc-8499/` prefix, use [the earlier revision](https://github.com/johba37/erc-8499-reference-account/tree/750220c94961f9daba3b31f87ee744325af1a72a).

**Local testing only.** Use disposable words and local balances. The example runs real ML-DSA-65 verification in a custom Python-backed EVM precompile at `0x8499`. That address and the factory address are local fixtures. Never deploy or fund this account on a public network.

## Import an account with a replacement phrase

Run `make pace-demo` with Git, Foundry and uv. The [PACE example](pace/README.md) creates an account, replaces its admin with a key from unrelated words, then finds it from those words alone. The new signer pays from the original address before migrating its code. The first run fetches pinned Git submodules.

## Run the original experiment

Install [Foundry](https://getfoundry.sh/) and [uv](https://docs.astral.sh/uv/). The first build downloads Solidity 0.8.33 and the locked Python dependencies. Use Python 3.12 or 3.13.

```sh
git clone https://github.com/johba37/erc-8499-reference-account.git
cd erc-8499-reference-account
make demo
```

The [demo](scripts/demo.py) predicts the address, funds it before deployment, pays 0.1 ETH and rotates the key on chain 31337. It tries the retired key again with a fresh nonce and checks that the contract rejects it.

It then discards the signer and public inventory. Starting with the same test words, a fresh signer reproduces wallet identifier `e43d47b6` and address `0x97dDF08F5387548004F429642a2E8FF540f42fa0` on both chains.

| Chain | Key used for address | Active key after restore | Nonce |
| --- | ---: | ---: | ---: |
| 31337 | 0 | 1 | 2 |
| 31338 | 0 | 0 | 0 |

Both accounts validate an ERC-1271 message. The restored signer pays another 0.1 ETH on chain 31337, leaving 0.8 ETH. The local relayer pays gas. No RPC endpoint, browser extension or funded wallet is required.

## Try the offline boundary

After `make demo`, run the following in a terminal. The signer exports public commitments. The companion builds a payment request without the recovery phrase. At the signer prompt, review the chain, account, recipient, value in wei and calldata, then type `SIGN` to approve the example.

```sh
mkdir -p local
uv run --offline --frozen python -m scripts.offline --example derive > local/public.json
uv run --offline --frozen python -m scripts.companion local/public.json > local/request.json
uv run --offline --frozen python -m scripts.offline --example sign local/request.json > local/response.json
uv run --offline --frozen python -m scripts.companion local/public.json local/response.json
```

Each companion invocation recreates the same disposable chain. The last command reconstructs the request, checks the response and relays it. Expect `received_wei` of `1000000000000000` and nonce `1`. Only the three JSON files need to cross between installed copies. The signer has no network client. Its CLI shows raw data and requires an interactive terminal.

## Test your implementation

| Command | What it checks |
| --- | --- |
| `make test` | Solidity boundary tests with verifier doubles, then integration tests for both profiles, including PACE discovery, mixed admins and migration |
| `make check` | All tests including the two-chain PACE test, plus formatting, lint and a second derivation and signature check using Node.js 24.14+ |
| `uv run --locked python -m scripts.vectors` | Regenerates the public fixtures, including new randomized signatures |

Start with [profile.json](vectors/profile.json) for the public mnemonic, paths, input seeds, public key hashes and addresses. The three requests [execute](vectors/execute.json), [rotate](vectors/rotate.json) and [message](vectors/message.json) form one sequence on chain 31337. Verify [the saved authorizations](vectors/signatures.json) against the digests. A fresh signature can differ byte for byte.

## Code map

- [Account](contracts/Account.sol) and [factory](contracts/AccountFactory.sol) implement single-key authorization, replay protection, rotation and CREATE2 deployment.
- [Signer](wallet/signer.py) handles words and key generation. [Profile](wallet/profile.py) defines the public address and signing rules.
- [Companion](wallet/companion.py) finds used accounts, matches commitments, builds requests and verifies responses.
- [Local EVM](wallet/local.py) implements the [verifier interface](contracts/IMLDSAVerifier.sol) with Python cryptography and OpenSSL. Its synthetic gas charge has no predictive value for a deployment.

This is an unaudited interoperability fixture. It uses direct relayed calls, one active key per chain and no privileged recovery key. Recovery assumes the active key still belongs to the phrase. See [limits and trust assumptions](specification.md#limits-and-trust-assumptions).
