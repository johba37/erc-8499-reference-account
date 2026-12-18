# Same keys, two factories

A wallet can recover every signing key and still predict an empty address. How does it know which factory originally calculated the address that received the payment?

This [Foundry test](Restore.t.sol) uses two consecutive development commits of Lean Account as examples of two deployment configurations a wallet might encounter. It keeps the public keys, their order, the chain and the deployment index (0) fixed. Both factories run on the same local EVM.

| Signers | [Earlier build](https://github.com/kassandraoftroy/lean-account/tree/40a2dd375e560d3bfba69e4d65e7db8e5f69d04a) · 7 wei | [Later build](https://github.com/kassandraoftroy/lean-account/tree/b7ddb5545e9c24c8c3e27eae71484b0a63774df5) · 0 wei |
| --- | --- | --- |
| leanSPHINCS | `0x44B9EB8E7F396c494B7b8ea184eFb5ACd0220cD9` | `0x2bAeC7E7FEf7BB8fC846108ac7a9A1ca609CD532` |
| ECDSA + leanSPHINCS | `0xe10D372A440121bc06e22bFe8374503c4D4a07d6` | `0xB2363daBa19965F4A3D89a8813c3599a0162C0a9` |

The test funds each earlier prediction before deploying either account. All four addresses have empty code when checked. Using the earlier factory again reproduces the funded addresses. The test deploys both accounts there and verifies their signer lists and balances.

[Lean Account documents the change](https://github.com/kassandraoftroy/lean-account/blob/b7ddb5545e9c24c8c3e27eae71484b0a63774df5/README.md#L205-L221). The factory address, verifier addresses and proxy initialization hash all changed. The test compares complete configurations. It starts with known public keys and covers address discovery and initialization. It does not test phrase derivation, signing or spending.

## Reproduce locally

With Git and [Foundry](https://getfoundry.sh/) installed, run the following in a disposable environment.

```sh
git clone --branch experiment/lean-restore https://github.com/johba37/erc-8499-reference-account.git
cd erc-8499-reference-account
bash experiments/lean-restore/run.sh
```

[run.sh](run.sh) fetches both pinned revisions and their dependencies in a temporary directory. It compiles [Profile.sol](Profile.sol) against each revision’s deployment script and default verifiers, then runs the test with both builds. No RPC endpoint or personal keys are required. The script prints the temporary checkout path for inspection. See [the recorded output](output.txt) from Forge 1.9.0 and Solidity 0.8.33.
