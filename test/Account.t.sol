// SPDX-License-Identifier: CC0-1.0
pragma solidity 0.8.33;

import {Account} from "../contracts/Account.sol";
import {AccountFactory} from "../contracts/AccountFactory.sol";
import {IMLDSAVerifier} from "../contracts/IMLDSAVerifier.sol";

interface Vm {
    function mockCall(address target, bytes calldata request, bytes calldata result) external;
    function mockCallRevert(address target, bytes calldata request, bytes calldata reason) external;
    function expectRevert(bytes4 selector) external;
}

/// @dev Contract boundary tests. Zero-filled placeholders and mocked verifier responses
/// exercise the account logic only. The Python suite checks real ML-DSA-65 signatures.
contract AccountTest {
    Vm private constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));
    address private constant VERIFIER = address(0x8499);
    bytes32 private next;

    AccountFactory private factory;
    Account private account;
    bytes32 private initial;

    function setUp() public {
        factory = new AccountFactory();
        bytes memory pubkey = new bytes(1952);
        initial = keccak256(pubkey);
        pubkey[0] = 0x01;
        next = keccak256(pubkey);
        address predicted = factory.getAddress(initial);
        account = Account(payable(factory.createAccount(initial)));
        assert(address(account) == predicted && account.keyHash() == initial && account.used(initial));
    }

    function mockVerifier(bytes memory result) private {
        vm.mockCall(VERIFIER, abi.encodePacked(IMLDSAVerifier.verify.selector), result);
    }

    function expectInvalid(bytes memory auth) private {
        assert(account.isValidSignature(0, auth) == 0xffffffff);
        vm.expectRevert(Account.InvalidAuthorization.selector);
        account.rotateKey(next, auth);
        assert(account.nonce() == 0 && !account.used(next));
    }

    function testVerifierFailsClosed() public {
        bytes memory auth = new bytes(5261);
        expectInvalid(auth); // No precompile.
        mockVerifier(abi.encode(false));
        expectInvalid(auth);
        mockVerifier(hex"01");
        expectInvalid(auth);
        mockVerifier(abi.encode(uint256(2)));
        expectInvalid(auth);
        mockVerifier(abi.encode(true, true));
        expectInvalid(auth);
        vm.mockCallRevert(VERIFIER, abi.encodePacked(IMLDSAVerifier.verify.selector), abi.encode(true));
        expectInvalid(auth);
    }

    function testLengthAndKeyCheckedEvenIfVerifierAccepts() public {
        mockVerifier(abi.encode(true));
        expectInvalid(new bytes(5260));
        expectInvalid(new bytes(5262));
        bytes memory auth = new bytes(5261);
        assert(account.isValidSignature(0, auth) == 0x1626ba7e);
        auth[0] = 0x01;
        expectInvalid(auth);
    }

    function testFactoryPreservesRotationAndRejectsZero() public {
        vm.expectRevert(Account.InvalidKey.selector);
        factory.createAccount(0);
        mockVerifier(abi.encode(true));
        bytes memory auth = new bytes(5261);
        account.rotateKey(next, auth);
        assert(factory.createAccount(initial) == address(account));
        assert(account.keyHash() == next && account.nonce() == 1 && account.used(next));
        auth[0] = 0x01; // Match the new key while attempting to reuse the first.
        vm.expectRevert(Account.InvalidKey.selector);
        account.rotateKey(initial, auth);
    }

    function testNestedMutationsRevertAndBubbleWithoutConsumingNonce() public {
        mockVerifier(abi.encode(true));
        bytes memory auth = new bytes(5261);
        bytes memory inner = abi.encodeCall(Account.rotateKey, (next, auth));
        vm.expectRevert(Account.ReentrantCall.selector);
        account.execute(address(account), 0, inner, auth);
        inner = abi.encodeCall(Account.execute, (address(this), 0, "", auth));
        vm.expectRevert(Account.ReentrantCall.selector);
        account.execute(address(account), 0, inner, auth);
        assert(account.nonce() == 0 && account.keyHash() == initial);
    }
}
