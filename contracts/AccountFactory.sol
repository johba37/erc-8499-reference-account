// SPDX-License-Identifier: CC0-1.0
pragma solidity 0.8.33;

import {Account} from "./Account.sol";

/// @notice The initial key commitment determines the address even after rotation.
contract AccountFactory {
    function getAddress(bytes32 initialKeyHash) public view returns (address) {
        if (initialKeyHash == 0) revert Account.InvalidKey();
        bytes32 initHash = keccak256(bytes.concat(type(Account).creationCode, abi.encode(initialKeyHash)));
        bytes32 hash = keccak256(abi.encodePacked(bytes1(0xff), address(this), initialKeyHash, initHash));
        return address(uint160(uint256(hash)));
    }

    function createAccount(bytes32 initialKeyHash) external returns (address account) {
        account = getAddress(initialKeyHash);
        if (account.code.length == 0) {
            account = address(new Account{salt: initialKeyHash}(initialKeyHash));
        }
    }
}
