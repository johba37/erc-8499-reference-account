// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;
import {Test} from "forge-std/Test.sol";
import {Profile} from "./Profile.sol";
import {UniversalAccountFactory as Factory} from "../src/UniversalAccountFactory.sol";
import {IPortableAccountCore as Core} from "../src/interfaces/IPortableAccountCore.sol";

contract RestoreTest is Test {
    function testSameKeysIndexZero() public {
        Profile oldBuild = Profile(deployCode("test/fixtures/Previous.json"));
        (address oldFactory,,) = oldBuild.run();
        emit log_named_address("Earlier factory", oldFactory);
        address[2] memory funded;
        for (uint256 i; i < 2; ++i) {
            funded[i] = Factory(oldFactory).getAddress(oldBuild.original(i == 1), 0);
            assertEq(funded[i].code.length, 0);
            payable(funded[i]).transfer(7);
        }

        Profile newBuild = new Profile();
        (address newFactory,,) = newBuild.run();
        emit log_named_address("Later factory", newFactory);
        assertNotEq(newFactory, oldFactory);
        for (uint256 i; i < 2; ++i) {
            Core.Signer[] memory initial = oldBuild.original(i == 1);
            Core.Signer[] memory updated = newBuild.original(i == 1);
            assertEq(initial.length, i + 1);
            assertEq(updated.length, initial.length);
            for (uint256 j; j < initial.length; ++j) {
                assertEq(initial[j].key, updated[j].key);
                assertNotEq(address(initial[j].verifier), address(updated[j].verifier));
            }
            address fresh = Factory(newFactory).getAddress(updated, 0);
            address recovered = Factory(oldFactory).getAddress(initial, 0);
            emit log_string(i == 0 ? "Single leanSPHINCS" : "ECDSA + leanSPHINCS");
            emit log_named_address("Later prediction, empty", fresh);
            emit log_named_address("Earlier prediction, funded", recovered);
            assertNotEq(fresh, recovered);
            assertEq(fresh.code.length, 0);
            assertEq(fresh.balance, 0);
            assertEq(recovered, funded[i]);
            assertEq(recovered.code.length, 0);
            assertEq(recovered.balance, 7);
            assertEq(Factory(oldFactory).create(initial, 0), recovered);
            assertGt(recovered.code.length, 0);
            assertEq(abi.encode(Core(recovered).signers()), abi.encode(initial));
            assertEq(recovered.balance, 7);
        }
    }
}
