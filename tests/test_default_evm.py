"""Exercise the actual CREATE2 and storage writes, stopping at the proposed opcode."""

import json

from eth.exceptions import Halt
from eth.vm.forks.prague import PragueVM
from eth.vm.forks.prague.computation import PragueComputation
from eth.vm.opcode import as_opcode
from eth_tester import EthereumTester, PyEVMBackend
from web3 import EthereumTesterProvider, Web3

from default_account.__main__ import VECTOR
from default_account.profile import initcode, predict

# EIP-7997 runtime at 441aaabadc22f18811908b9c446d4301a32e3927.
FACTORY = "0x4e59b44847b379578588920cA78FbF26c0B4956C"
DEPLOYER = bytes.fromhex(
    "7fffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"
    "e03601600081602082378035828234f58015156039578182fd5b808252505050"
    "6014600cf3"
)
# EIP-8141 default account layout at the same revision.
KEY_SLOT = 0x4CF110AF0614B7ABFDF5BFD60516D2AF6541BC1D8BEA938B4179B8D8C495C500


def test_prefunded_creation(monkeypatch):
    genesis = PyEVMBackend.generate_genesis_state()
    genesis[bytes.fromhex(FACTORY[2:])] = {
        "balance": 0,
        "nonce": 1,
        "code": DEPLOYER,
        "storage": {},
    }
    backend = PyEVMBackend(genesis_state=genesis, vm_configuration=((0, PragueVM),))
    eth = Web3(EthereumTesterProvider(EthereumTester(backend))).eth
    eth.default_account = eth.accounts[0]
    fixture = json.loads(VECTOR.read_text())
    key = bytes.fromhex(fixture["keys"][0]["publicKey"][2:])
    address = predict(key)
    assert address == fixture["address"]
    eth.send_transaction({"to": address, "value": 7})
    deploy = {"to": FACTORY, "data": bytes(32) + initcode(key), "gas": 500_000}

    def slots():
        return eth.get_storage_at(address, KEY_SLOT) + eth.get_storage_at(address, KEY_SLOT + 1)

    # Stock Prague cannot execute SETSELFDELEGATE. Both SSTOREs must roll back.
    assert 0xA7 not in PragueComputation.opcodes
    failed = eth.wait_for_transaction_receipt(eth.send_transaction(deploy))
    assert failed.status == 0
    assert eth.get_balance(address) == 7 and slots() == bytes(64)
    assert eth.get_transaction_count(address) == 0

    # Capture the operand and stop. No delegation, code deposit, fork gas or Frames validation.
    observed = []

    def observe(computation):
        assert computation.msg.is_create
        observed.append((computation.msg.storage_address, computation.stack_pop1_int()))
        raise Halt("stop at SETSELFDELEGATE")

    monkeypatch.setitem(PragueComputation.opcodes, 0xA7, as_opcode(observe, "OBSERVE", 0))
    receipt = eth.wait_for_transaction_receipt(eth.send_transaction(deploy))
    assert receipt.status == 1
    assert observed == [(bytes.fromhex(address[2:]), 0x8141)]
    assert slots() == ((0x81A3).to_bytes(20, "big") + bytes([36]) + key).ljust(64, b"\0")
    assert eth.get_balance(address) == 7 and eth.get_code(address) == b""
