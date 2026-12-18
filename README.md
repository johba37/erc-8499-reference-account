# ERC-8499 reference account

Can a wallet recover a smart account from its original words after the signing key changes on just one chain? This repository runs that experiment on two local EVMs using ML-DSA-65.

The example follows [ERC-8499 PR #2391](https://github.com/ethereum/ERCs/pull/2391) and the [SLIP-0028 draft](https://github.com/satoshilabs/slips/pull/2136). The account type `erc-8499/mldsa65-v1` is a proposal for this example. Other wallets can compare their results with the [account specification](specification.md) and [test vectors](vectors/).

**Local testing only.** Use disposable words and local balances. The example runs real ML-DSA-65 verification in a custom Python-backed EVM precompile at `0x8499`. That address and the factory address are local fixtures. Never deploy or fund this account on a public network.

## Compare recovery strategies

Run `make experiment` to compare script-specific derivation, a shared PACE label and a shared label with an [optional deployment event](pace/experiment/deployment-event.md). The [experiment](pace/experiment/README.md) tests independent wallets, funded addresses without code, rotation, migration and a hybrid admin. See the [measured results](pace/experiment/results.md).

## Import an account with a replacement phrase

Run `make pace-demo` with Git, Foundry and uv. The [PACE example](pace/README.md) creates an account, replaces its admin with a key from unrelated words, then finds it from those words alone. The new signer pays from the original address before migrating its code. The first run fetches pinned Git submodules.

This example uses a separate account type, `erc-8499/pace-mldsa65-v1`. The original profile, vectors and offline CLI below keep their existing addresses and signing rules.

## Run the original experiment

Install [Foundry](https://getfoundry.sh/) and [uv](https://docs.astral.sh/uv/). The first build downloads Solidity 0.8.33 and the locked Python dependencies. Use Python 3.12 or 3.13.

```sh
git clone https://github.com/johba37/erc-8499-reference-account.git
cd erc-8499-reference-account
make demo
```

The [demo](scripts/demo.py) predicts the address, funds it before deployment, pays 0.1 ETH and rotates the key on chain 31337. It tries the retired key again with a fresh nonce and checks that the contract rejects it.

It then discards the signer and public inventory. Starting with the same test words, a fresh signer reproduces wallet identifier `e43d47b6` and address `0x16D61a1b56250406221578689596623b6F452eec` on both chains.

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
| `make check` | All tests plus formatting, lint and a second derivation and signature check using Node.js 24.14+ |
| `uv run --locked python -m scripts.vectors` | Regenerates the public fixtures, including new randomized signatures |

Start with [profile.json](vectors/profile.json) for the public mnemonic, paths, input seeds, public key hashes and addresses. The three requests [execute](vectors/execute.json), [rotate](vectors/rotate.json) and [message](vectors/message.json) form one sequence on chain 31337. Verify [the saved authorizations](vectors/signatures.json) against the digests. A fresh signature can differ byte for byte.

## Code map

- [Account](contracts/Account.sol) and [factory](contracts/AccountFactory.sol) implement single-key authorization, replay protection, rotation and CREATE2 deployment.
- [Signer](wallet/signer.py) handles words and key generation. [Profile](wallet/profile.py) defines the public address and signing rules.
- [Companion](wallet/companion.py) finds used accounts, matches commitments, builds requests and verifies responses.
- [Local EVM](wallet/local.py) implements the [verifier interface](contracts/IMLDSAVerifier.sol) with Python cryptography and OpenSSL. Its synthetic gas charge has no predictive value for a deployment.

This is an unaudited interoperability fixture. It uses direct relayed calls, one active key per chain and no privileged recovery key. Recovery assumes the active key still belongs to the phrase. See [limits and trust assumptions](specification.md#limits-and-trust-assumptions).
