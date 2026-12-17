// SPDX-License-Identifier: CC0-1.0
pragma solidity 0.8.33;

import {IAuthenticator} from "pace/IAccountActors.sol";
import {IMLDSAVerifier} from "../../contracts/IMLDSAVerifier.sol";

/// @notice PACE authenticator for the local ML-DSA-65 test precompile.
/// @dev PACE strips the authenticator address before passing public key || signature here.
contract MLDSA65Authenticator is IAuthenticator {
    uint160 private constant VERIFIER = 0x8499;
    uint256 private constant PUBLIC_KEY_BYTES = 1952;
    uint256 private constant SIGNATURE_BYTES = 3309;

    function authenticate(bytes32 hash, bytes calldata data) external view override returns (bytes32) {
        if (data.length != PUBLIC_KEY_BYTES + SIGNATURE_BYTES) return bytes32(0);
        bytes calldata pubkey = data[:PUBLIC_KEY_BYTES];
        bytes memory request = abi.encodeCall(IMLDSAVerifier.verify, (pubkey, hash, data[PUBLIC_KEY_BYTES:]));
        bool valid;
        // Bound the return copy and require exactly one ABI-encoded true word.
        assembly ("memory-safe") {
            let ok := staticcall(gas(), VERIFIER, add(request, 32), mload(request), 0, 32)
            valid := and(ok, and(eq(returndatasize(), 32), eq(mload(0), 1)))
        }
        return valid ? keccak256(pubkey) : bytes32(0);
    }
}
