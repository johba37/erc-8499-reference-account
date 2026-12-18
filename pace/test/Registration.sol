// SPDX-License-Identifier: CC0-1.0
pragma solidity 0.8.33;

import {PaceFactory} from "local-pace/PaceFactory.sol";
import {AllOfAuthenticator} from "pace-lean/AllOfAuthenticator.sol";

/// @dev Experimental deployment hint. Anyone can copy a discovery ID or lie about the recipe.
contract Registration {
    event AccountRegistered(bytes32 indexed discoveryId, address account, string recipe);

    function deploy(PaceFactory factory, bytes32 actor, bytes32 discoveryId, string calldata recipe) external {
        address account = factory.createAccount(actor);
        emit AccountRegistered(discoveryId, account, recipe);
    }
}
