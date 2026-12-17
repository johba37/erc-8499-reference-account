// SPDX-License-Identifier: CC0-1.0
pragma solidity 0.8.33;

import {IEntryPoint} from "@account-abstraction/contracts/interfaces/IEntryPoint.sol";
import {IERC1271} from "@openzeppelin/contracts/interfaces/IERC1271.sol";
import {ActorConfig, ActorUpdate} from "pace/IAccountActors.sol";
import {LeanActorsAccount} from "pace-lean/LeanActorsAccount.sol";

/// @notice The upstream PACE account with admin-only ERC-1271 message validation.
contract PaceAccount is LeanActorsAccount, IERC1271 {
    bytes32 private constant MESSAGE = keccak256("erc-8499/pace-mldsa65-v1/message");

    error InvalidRemoval();

    constructor(IEntryPoint entryPoint_, address migrator_) LeanActorsAccount(entryPoint_, migrator_) {}

    /// @dev Removing an actor requires an all-zero config.
    function setActors(ActorUpdate[] calldata updates) external override {
        if (msg.sender != address(this)) revert OnlySelf();
        for (uint256 i; i < updates.length; ++i) {
            ActorConfig calldata config = updates[i].config;
            if (config.authenticator == address(0) && config.scope != 0) revert InvalidRemoval();
        }
        _setActors(updates);
    }

    function messageDigest(bytes32 hash) public view returns (bytes32) {
        return keccak256(abi.encode(MESSAGE, block.chainid, address(this), hash));
    }

    function isValidSignature(bytes32 hash, bytes calldata signature) external view override returns (bytes4) {
        // A short envelope or an unavailable authenticator can revert inside the upstream check.
        try this.getSignerConfig(messageDigest(hash), signature) returns (ActorConfig memory signer) {
            if (signer.authenticator != address(0) && signer.scope == 0) return IERC1271.isValidSignature.selector;
        } catch {}
        return 0xffffffff;
    }
}
