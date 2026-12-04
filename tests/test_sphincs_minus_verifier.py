"""The verifier of the SPHINCS- profile: the Chialisp verifier of emlowe/chialisp-sphincs-minus,
inside a softfork guard, on that repository's vectors (which come from upstream's signer)."""

from __future__ import annotations

import json
from pathlib import Path

import chialisp
import pytest
from chia.types.blockchain_format.program import Program
from chia_rs import ENABLE_KECCAK_OPS_OUTSIDE_GUARD, MEMPOOL_MODE, run_chia_program

from pqchip.puzzles import SPHINCS_MINUS, load_sphincs_minus
from pqchip.sphincs_minus import guard_cost

DATA = json.loads((SPHINCS_MINUS / "vectors.json").read_text())
MAX_COST = 11_000_000_000


def inputs(vector: dict[str, str]) -> tuple[bytes, bytes, bytes]:
    public_key, message, signature = (
        bytes.fromhex(vector[name]) for name in ("public_key", "message_hash", "signature")
    )
    return public_key, message, signature


def runs(program: Program, arguments: list[object], flags: int) -> bool:
    try:
        run_chia_program(bytes(program), bytes(Program.to(arguments)), MAX_COST, flags)
        return True
    except ValueError:
        return False


def test_the_hex_is_compiled_from_the_source(tmp_path: Path) -> None:
    for name in ("verify", "sphincs_minus_verify"):
        output = tmp_path / f"{name}.hex"
        chialisp.compile_clvm(str(SPHINCS_MINUS / f"{name}.clsp"), str(output), [str(SPHINCS_MINUS)])
        assert Program.fromhex(output.read_text().strip()) == load_sphincs_minus(name)


@pytest.mark.parametrize("vector", DATA["vectors"], ids=lambda vector: vector["name"])
def test_valid_signatures_with_the_exact_cost(vector: dict[str, str]) -> None:
    public_key, message, signature = inputs(vector)
    verifier = load_sphincs_minus("sphincs_minus_verify")
    cost = guard_cost(public_key, message, signature)

    # Today's rules: keccak256 only inside the guard.
    assert runs(verifier, [public_key, message, (cost, signature)], MEMPOOL_MODE)
    for wrong in (cost - 1, cost + 1, 0):
        assert not runs(verifier, [public_key, message, (wrong, signature)], MEMPOOL_MODE)

    # Without the guard, the same verifier needs keccak256 outside it, which is hard fork 2.
    plain = load_sphincs_minus("verify")
    assert not runs(plain, [public_key, message, signature], MEMPOOL_MODE)
    assert runs(plain, [public_key, message, signature], MEMPOOL_MODE | ENABLE_KECCAK_OPS_OUTSIDE_GUARD)


@pytest.mark.parametrize("vector", DATA["vectors"], ids=lambda vector: vector["name"])
def test_mutations_are_rejected(vector: dict[str, str]) -> None:
    public_key, message, signature = inputs(vector)
    verifier = load_sphincs_minus("sphincs_minus_verify")
    cost = guard_cost(public_key, message, signature)

    def flipped(data: bytes, index: int) -> bytes:
        return data[:index] + bytes([data[index] ^ 1]) + data[index + 1 :]

    # The same cost, with one bit of the key, the message or the signature changed.
    for index in (0, 15, 31):
        assert not runs(verifier, [flipped(public_key, index), message, (cost, signature)], MEMPOOL_MODE)
        assert not runs(verifier, [public_key, flipped(message, index), (cost, signature)], MEMPOOL_MODE)
    for index in range(0, len(signature), 211):
        assert not runs(verifier, [public_key, message, (cost, flipped(signature, index))], MEMPOOL_MODE)
