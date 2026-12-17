// SPDX-License-Identifier: CC0-1.0
pragma solidity 0.8.33;

import {ERC1967Proxy} from "@openzeppelin/contracts/proxy/ERC1967/ERC1967Proxy.sol";
import {ActorConfig, ActorUpdate} from "pace/IAccountActors.sol";
import {LeanActorsAccount} from "pace-lean/LeanActorsAccount.sol";

/// @notice Predict and deploy a proxy with one initial ML-DSA-65 admin.
contract PaceFactory {
    address public immutable implementation;
    address public immutable authenticator;

    error InvalidDependency();
    error InvalidActorId();

    constructor(address implementation_, address authenticator_) {
        if (implementation_.code.length == 0 || authenticator_.code.length == 0) revert InvalidDependency();
        implementation = implementation_;
        authenticator = authenticator_;
    }

    function _initialize(bytes32 initialActorId) private view returns (bytes memory) {
        if (initialActorId == 0) revert InvalidActorId();
        ActorUpdate[] memory actors = new ActorUpdate[](1);
        actors[0] = ActorUpdate(initialActorId, ActorConfig(authenticator, 0));
        return abi.encodeCall(LeanActorsAccount.initialize, (actors));
    }

    function getAddress(bytes32 initialActorId) public view returns (address) {
        bytes memory args = abi.encode(implementation, _initialize(initialActorId));
        bytes32 initHash = keccak256(bytes.concat(type(ERC1967Proxy).creationCode, args));
        bytes32 hash = keccak256(abi.encodePacked(bytes1(0xff), address(this), initialActorId, initHash));
        return address(uint160(uint256(hash)));
    }

    function createAccount(bytes32 initialActorId) external returns (address account) {
        account = getAddress(initialActorId);
        if (account.code.length == 0) {
            account = address(new ERC1967Proxy{salt: initialActorId}(implementation, _initialize(initialActorId)));
        }
    }
}
