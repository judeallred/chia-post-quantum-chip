"""The Rue port of the SHRINCS verifier against the Chialisp verifier it was ported from, on the
vectors of bramcohen/chialisp-shrincs (which come from the reference implementation of the BIP)."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

import chialisp
import pytest
from chia.types.blockchain_format.program import Program

from pqchip.puzzles import ROOT, load

VENDOR = ROOT / "vendor" / "chialisp-shrincs"
DATA = json.loads((VENDOR / "vectors.json").read_text())
MAX_COST = 11_000_000_000
NIL = Program.to(None)


@cache
def original(directory: Path) -> Program:
    """Compiles the Chialisp verifier, rather than trusting a hex file."""
    output = directory / "verify.hex"
    chialisp.compile_clvm(str(VENDOR / "verify.clsp"), str(output), [])
    return Program.fromhex(output.read_text().strip())


@pytest.fixture(scope="module")
def verifiers(tmp_path_factory: pytest.TempPathFactory) -> list[Program]:
    return [load("shrincs_verify"), original(tmp_path_factory.mktemp("chialisp"))]


def inputs(vector: dict[str, str]) -> list[bytes]:
    return [bytes.fromhex(vector[name]) for name in ("public_key", "message_hash", "signature")]


def accepts(verifier: Program, arguments: list[object]) -> bool:
    try:
        return verifier.run_with_cost(MAX_COST, arguments)[1] == NIL
    except ValueError:
        return False


@pytest.mark.parametrize("vector", DATA["vectors"], ids=lambda vector: vector["name"])
def test_valid_signatures(verifiers: list[Program], vector: dict[str, str]) -> None:
    for verifier in verifiers:
        assert accepts(verifier, inputs(vector))


@pytest.mark.parametrize("vector", DATA["rejected_vectors"], ids=lambda vector: vector["name"])
def test_signatures_with_a_context_are_rejected(verifiers: list[Program], vector: dict[str, str]) -> None:
    for verifier in verifiers:
        assert not accepts(verifier, inputs(vector))


@pytest.mark.parametrize("vector", DATA["vectors"], ids=lambda vector: vector["name"])
def test_mutations_are_rejected(verifiers: list[Program], vector: dict[str, str]) -> None:
    public_key, message, signature = inputs(vector)

    def flip(data: bytes, position: int) -> bytes:
        return data[:position] + bytes([data[position] ^ 1]) + data[position + 1 :]

    mutations: list[list[object]] = [
        # Each component of the public key, and the message.
        *[[flip(public_key, position), message, signature] for position in (0, 16, 32, 47)],
        *[[public_key, flip(message, position), signature] for position in (0, 31)],
        # The header, the randomness, the middle and the end of the signature.
        *[
            [public_key, message, flip(signature, position)]
            for position in (0, 1, 17, 18, len(signature) // 2, len(signature) - 1)
        ],
        # The wrong lengths, and arguments that aren't atoms.
        [public_key, message, signature[:-1]],
        [public_key, message, signature + b"\x00"],
        [public_key, message, b""],
        [public_key[:-1], message, signature],
        [public_key, message + b"\x00", signature],
        [(public_key, 1), message, signature],
        [public_key, (message, 1), signature],
        [public_key, message, (signature, 1)],
    ]

    for arguments in mutations:
        for verifier in verifiers:
            assert not accepts(verifier, arguments)


def test_the_port_is_smaller_and_cheaper(verifiers: list[Program], capsys: pytest.CaptureFixture[str]) -> None:
    port, chialisp_verifier = verifiers
    assert len(bytes(port)) < len(bytes(chialisp_verifier))

    for vector in DATA["vectors"]:
        port_cost = port.run_with_cost(MAX_COST, inputs(vector))[0]
        original_cost = chialisp_verifier.run_with_cost(MAX_COST, inputs(vector))[0]
        assert port_cost < original_cost
