// SPDX-License-Identifier: CC0-1.0
pragma solidity 0.8.33;

// Compile the upstream factory and authenticators unchanged for the recovery test.
import {LeanActorsAccountFactory} from "pace-lean/LeanActorsAccountFactory.sol";
import {AllOfAuthenticator} from "pace-lean/AllOfAuthenticator.sol";
import {LeanSphincsAuthenticator} from "pace-lean/LeanSphincsAuthenticator.sol";
import {LeanSphincs} from "lean-sphincs/LeanSphincs.sol";
