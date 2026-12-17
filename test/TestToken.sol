// SPDX-License-Identifier: CC0-1.0
pragma solidity 0.8.33;

/// @dev Minimal call target for the transfer(address,uint256) example.
contract TestToken {
    mapping(address => uint256) public balanceOf;

    constructor(address recipient) {
        balanceOf[recipient] = 100;
    }

    function transfer(address recipient, uint256 amount) external returns (bool) {
        balanceOf[msg.sender] -= amount;
        balanceOf[recipient] += amount;
        return true;
    }
}
