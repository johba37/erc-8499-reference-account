// SPDX-License-Identifier: CC0-1.0
pragma solidity 0.8.33;

/// @notice Test precompile interface. The ML-DSA-65 message is the raw 32-byte digest.
interface IMLDSAVerifier {
    function verify(bytes calldata pubkey, bytes32 digest, bytes calldata signature) external view returns (bool);
}
