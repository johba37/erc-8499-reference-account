"""Offline ML-DSA-65 signer for the PACE profile and its fixed local gas policy."""

from dataclasses import dataclass

from eth_abi import encode
from eth_utils import keccak

from wallet.profile import SCHEME, raw, uint
from wallet.signer import DerivedKeys

TYPE = "pace-mldsa65-v1"
SIGNING_DOMAIN = "erc-8499/pace-mldsa65-v1"
NONCE_KEY = int.from_bytes(keccak(text="accountactors.shared")[:24], "big")
DOMAIN = keccak(
    text="EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"
)
PACKED = keccak(
    text=(
        "PackedUserOperation(address sender,uint256 nonce,bytes initCode,bytes callData,"
        "bytes32 accountGasLimits,uint256 preVerificationGas,bytes32 gasFees,bytes paymasterAndData)"
    )
)


@dataclass(frozen=True)
class Account:
    """Explicitly selected account. A replacement signer may have no creation key."""

    chain_id: int
    address: str
    entry_point: str
    authenticator: str
    actor_id: bytes

    def message_digest(self, message_hash):
        return keccak(
            encode(
                ["bytes32", "uint256", "address", "bytes32"],
                [
                    keccak(text=SIGNING_DOMAIN + "/message"),
                    uint(self.chain_id),
                    self.address,
                    message_hash,
                ],
            )
        )


@dataclass(frozen=True)
class Call:
    nonce: int
    target: str
    value: int = 0
    data: bytes = b""

    def operation(self, account, signature=b""):
        if uint(self.nonce) >> 64 != NONCE_KEY:
            raise ValueError("wrong PACE nonce key")
        calldata = keccak(text="execute(address,uint256,bytes)")[:4] + encode(
            ["address", "uint256", "bytes"], [self.target, uint(self.value), self.data]
        )
        limits = (1_000_000 << 128 | 2_000_000).to_bytes(32, "big")
        return (
            account.address,
            self.nonce,
            b"",
            calldata,
            limits,
            180_000,
            bytes(32),
            b"",
            signature,
        )

    def digest(self, account):
        domain = keccak(
            encode(
                ["bytes32", "bytes32", "bytes32", "uint256", "address"],
                [
                    DOMAIN,
                    keccak(text="ERC4337"),
                    keccak(text="1"),
                    uint(account.chain_id),
                    account.entry_point,
                ],
            )
        )
        sender, nonce, init, data, limits, gas, fees, paymaster, _ = self.operation(account)
        body = keccak(
            encode(
                [
                    "bytes32",
                    "address",
                    "uint256",
                    "bytes32",
                    "bytes32",
                    "bytes32",
                    "uint256",
                    "bytes32",
                    "bytes32",
                ],
                [
                    PACKED,
                    sender,
                    nonce,
                    keccak(init),
                    keccak(data),
                    limits,
                    gas,
                    fees,
                    keccak(paymaster),
                ],
            )
        )
        return keccak(b"\x19\x01" + domain + body)


def acceptance_hash(previous, incoming):
    return keccak(
        encode(
            ["bytes32", "bytes32", "bytes32"],
            [keccak(text=SIGNING_DOMAIN + "/accept"), previous, incoming],
        )
    )


class PaceSigner(DerivedKeys):
    @staticmethod
    def path(number, index):
        return ["SLIP-0028", "60", str(uint(number)), TYPE, SCHEME, str(uint(index)), "seed"]

    def actor_id(self, number=0, index=0):
        return keccak(self.public_key(number, index))

    def _envelope(self, account, digest, number, index):
        key = self._key(number, index)
        public = key.public_key().public_bytes_raw()
        if keccak(public) != account.actor_id:
            raise ValueError("selected key does not match actor")
        return raw(account.authenticator, 20) + public + key.sign(digest)

    def sign_call(self, account, call, number=0, index=0):
        return self._envelope(account, call.digest(account), number, index)

    def sign_message(self, account, message_hash, number=0, index=0):
        if len(message_hash) != 32:
            raise ValueError("expected bytes32 message hash")
        return self._envelope(account, account.message_digest(message_hash), number, index)
