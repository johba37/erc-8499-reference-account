// SPDX-License-Identifier: CC0-1.0
pragma solidity 0.8.33;

import {IMLDSAVerifier} from "./IMLDSAVerifier.sol";

/// @notice Reference account with one active ML-DSA-65 key.
/// @dev Authorizations contain the raw public key followed by the raw signature.
contract Account {
    uint160 private constant VERIFIER = 0x8499;
    uint256 private constant PUBLIC_KEY_BYTES = 1952;
    uint256 private constant SIGNATURE_BYTES = 3309;

    bytes32 private constant EXECUTE = keccak256("erc-8499/mldsa65-v1/execute");
    bytes32 private constant ROTATE = keccak256("erc-8499/mldsa65-v1/rotate");
    bytes32 private constant MESSAGE = keccak256("erc-8499/mldsa65-v1/message");

    bytes32 public keyHash;
    uint256 public nonce;
    mapping(bytes32 => bool) public used;
    bool private entered;

    event KeyRotated(bytes32 indexed previousKeyHash, bytes32 indexed newKeyHash);

    error InvalidKey();
    error InvalidAuthorization();
    error ReentrantCall();

    constructor(bytes32 initialKeyHash) {
        if (initialKeyHash == 0) revert InvalidKey();
        keyHash = initialKeyHash;
        used[initialKeyHash] = true;
    }

    receive() external payable {}

    modifier nonReentrant() {
        if (entered) revert ReentrantCall();
        entered = true;
        _;
        entered = false;
    }

    function executeDigest(address target, uint256 value, bytes calldata data) public view returns (bytes32) {
        return keccak256(abi.encode(EXECUTE, block.chainid, address(this), nonce, target, value, keccak256(data)));
    }

    function rotateDigest(bytes32 newKeyHash) public view returns (bytes32) {
        return keccak256(abi.encode(ROTATE, block.chainid, address(this), nonce, newKeyHash));
    }

    function messageDigest(bytes32 hash) public view returns (bytes32) {
        return keccak256(abi.encode(MESSAGE, block.chainid, address(this), nonce, hash));
    }

    function execute(address target, uint256 value, bytes calldata data, bytes calldata authorization)
        external
        nonReentrant
    {
        if (!_valid(executeDigest(target, value, data), authorization)) revert InvalidAuthorization();
        ++nonce;
        (bool success, bytes memory result) = target.call{value: value}(data);
        if (!success) {
            assembly ("memory-safe") {
                revert(add(result, 32), mload(result))
            }
        }
    }

    function rotateKey(bytes32 newKeyHash, bytes calldata authorization) external nonReentrant {
        if (newKeyHash == 0 || used[newKeyHash]) revert InvalidKey();
        if (!_valid(rotateDigest(newKeyHash), authorization)) revert InvalidAuthorization();
        ++nonce;
        used[newKeyHash] = true;
        emit KeyRotated(keyHash, newKeyHash);
        keyHash = newKeyHash;
    }

    /// @dev Any successful execution or rotation invalidates earlier message signatures.
    function isValidSignature(bytes32 hash, bytes calldata authorization) external view returns (bytes4) {
        if (_valid(messageDigest(hash), authorization)) return this.isValidSignature.selector;
        return 0xffffffff;
    }

    function _valid(bytes32 digest, bytes calldata authorization) private view returns (bool valid) {
        if (authorization.length != PUBLIC_KEY_BYTES + SIGNATURE_BYTES) return false;
        bytes calldata pubkey = authorization[:PUBLIC_KEY_BYTES];
        if (keccak256(pubkey) != keyHash) return false;

        bytes memory request = abi.encodeCall(IMLDSAVerifier.verify, (pubkey, digest, authorization[PUBLIC_KEY_BYTES:]));
        // Copy at most one word and accept only a successful return of exactly ABI true.
        assembly ("memory-safe") {
            let ok := staticcall(gas(), VERIFIER, add(request, 32), mload(request), 0, 32)
            valid := and(ok, and(eq(returndatasize(), 32), eq(mload(0), 1)))
        }
    }
}
