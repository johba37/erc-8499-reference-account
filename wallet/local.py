"""In-memory chains only. The test precompile uses the FIPS 204 implementation in OpenSSL."""

from typing import ClassVar

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PublicKey
from eth.vm.forks.prague import PragueVM
from eth.vm.forks.prague.computation import PragueComputation
from eth.vm.forks.prague.state import PragueState
from eth_abi import decode
from eth_abi.exceptions import DecodingError
from eth_tester import EthereumTester, PyEVMBackend
from eth_utils import keccak
from web3 import EthereumTesterProvider, Web3
from web3.providers.eth_tester.defaults import API_ENDPOINTS

from .profile import FACTORY, artifact

SELECTOR = keccak(text="verify(bytes,bytes32,bytes)")[:4]


def verify_precompile(computation):
    # Synthetic test charge only. Do not infer the cost on any network.
    computation.consume_gas(50_000, reason="test ML-DSA-65")
    data = computation.msg.data_as_bytes
    computation.output = bytes(32)
    if data[:4] != SELECTOR:
        return computation
    try:
        pk, digest, signature = decode(["bytes", "bytes32", "bytes"], data[4:])
        MLDSA65PublicKey.from_public_bytes(pk).verify(signature, digest)
    except (DecodingError, InvalidSignature, ValueError):
        return computation
    computation.output = (1).to_bytes(32, "big")
    return computation


class LocalComputation(PragueComputation):
    _precompiles: ClassVar = {
        **PragueComputation._precompiles,
        (0x8499).to_bytes(20, "big"): verify_precompile,
    }


class LocalState(PragueState):
    computation_class = LocalComputation


class LocalVM(PragueVM):
    _state_class = LocalState


def local_evm(chain_id=31337, *, verifier=True):
    backend = PyEVMBackend(vm_configuration=((0, LocalVM if verifier else PragueVM),))
    # eth-tester creates a new chain class for each backend. Set both CHAINID and RPC.
    type(backend.chain).chain_id = chain_id
    endpoints = {**API_ENDPOINTS, "eth": {**API_ENDPOINTS["eth"], "chainId": lambda *_: chain_id}}
    w3 = Web3(EthereumTesterProvider(EthereumTester(backend), api_endpoints=endpoints))
    w3.eth.default_account = w3.eth.accounts[0]
    return w3


def local_chain(chain_id=31337, *, verifier=True):
    w3 = local_evm(chain_id, verifier=verifier)
    spec = artifact("AccountFactory")
    factory = w3.eth.contract(abi=spec["abi"], bytecode=spec["bytecode"]["object"])
    tx = factory.constructor().transact({"gas": 3_000_000})
    receipt = w3.eth.wait_for_transaction_receipt(tx)
    if not receipt.status or receipt.contractAddress != FACTORY:
        raise RuntimeError("unexpected test factory deployment")
    return w3
