// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;
import {Deploy} from "../script/Deploy.s.sol";
import {DefaultVerifiers} from "../src/libraries/DefaultVerifiers.sol";
import {IPortableAccountCore as Core} from "../src/interfaces/IPortableAccountCore.sol";

contract Profile is Deploy {
    function original(bool hybrid) external view returns (Core.Signer[] memory) {
        // Public vector 0 from test/fixtures/kat.json, identical in both checkouts.
        bytes18 seed = hex"ff20f90e22848c9e1d9bb518888c23d9538b";
        bytes18 root = hex"dc45b309361dad900a5ae27077ca3f1da0a0";
        if (!hybrid) return DefaultVerifiers.leanSphincsSigners(seed, root);
        return DefaultVerifiers.hybridSigners(0x2B5AD5c4795c026514f8317c7a215E218DcCD6cF, seed, root);
    }
}
