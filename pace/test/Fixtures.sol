// SPDX-License-Identifier: CC0-1.0
pragma solidity 0.8.33;

import {EntryPoint} from "@account-abstraction/contracts/core/EntryPoint.sol";
import {IEntryPoint} from "@account-abstraction/contracts/interfaces/IEntryPoint.sol";
import {PaceAccount} from "local-pace/PaceAccount.sol";

/// @notice Same actor storage and validation rules, with a marker to observe migration.
contract Successor is PaceAccount {
    constructor(IEntryPoint entryPoint_, address migrator_) PaceAccount(entryPoint_, migrator_) {}

    function version() external pure returns (uint256) {
        return 2;
    }
}
