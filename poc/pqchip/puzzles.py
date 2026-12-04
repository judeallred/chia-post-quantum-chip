"""The compiled puzzles and verifiers of this CHIP. `rue build --all --hex --hash` writes the Rue
programs next to their sources, and `verifiers/sphincs-minus/build.py` the SPHINCS- verifiers."""

from __future__ import annotations

from functools import cache
from pathlib import Path

from chia.types.blockchain_format.program import Program
from chia_rs.sized_bytes import bytes32

ROOT = Path(__file__).resolve().parents[2]
PUZZLES = ROOT / "puzzles"
SPHINCS_MINUS = ROOT / "verifiers" / "sphincs-minus"

# The puzzles of the CHIP. Each takes the verifier of a profile as its first curried argument.
NAMES = [
    "p2_pq",
    "p2_hybrid",
    "pq_member",
    "pq_member_puzzle_assert",
    "pq_m_of_n_member",
    "pq_pool_member_innerpuz",
    "pq_pool_waitingroom_innerpuz",
    "farmer_registration",
]


def _checked(hex_file: Path, hash_file: Path) -> Program:
    program = Program.fromhex(hex_file.read_text().strip())
    committed = bytes32.fromhex(hash_file.read_text().strip())
    assert program.get_tree_hash() == committed, f"{hex_file.name}: the hex and the hash don't match"
    return program


@cache
def load(name: str) -> Program:
    """A program compiled from Rue."""
    return _checked(PUZZLES / f"{name}.rue.hex", PUZZLES / f"{name}.rue.hash")


@cache
def load_sphincs_minus(name: str) -> Program:
    """A program compiled from Chialisp, in `verifiers/sphincs-minus`."""
    return _checked(SPHINCS_MINUS / f"{name}.clsp.hex", SPHINCS_MINUS / f"{name}.clsp.hash")


# The verifiers of the profiles, which are curried into the puzzles byte for byte.
def shrincs_verifier() -> Program:
    return load("shrincs_verify")


def sphincs_minus_verifier() -> Program:
    return load_sphincs_minus("sphincs_minus_verify")


def p2_pq(verifier: Program, genesis_challenge: bytes32, public_key: bytes) -> Program:
    return load("p2_pq").curry(verifier, genesis_challenge, public_key)


def p2_hybrid(verifier: Program, genesis_challenge: bytes32, bls_public_key: bytes, public_key: bytes) -> Program:
    return load("p2_hybrid").curry(verifier, genesis_challenge, bls_public_key, public_key)


def pq_member(verifier: Program, genesis_challenge: bytes32, public_key: bytes) -> Program:
    return load("pq_member").curry(verifier, genesis_challenge, public_key)


def pq_member_puzzle_assert(verifier: Program, genesis_challenge: bytes32, public_key: bytes) -> Program:
    return load("pq_member_puzzle_assert").curry(verifier, genesis_challenge, public_key)


def pq_m_of_n_member(verifier: Program, genesis_challenge: bytes32, m: int, public_keys: list[bytes]) -> Program:
    return load("pq_m_of_n_member").curry(verifier, genesis_challenge, m, public_keys)


def farmer_registration(farmer_public_key: bytes, commitment: bytes32) -> Program:
    """The one puzzle here that takes no verifier: a BLS key signs it (the consensus CHIP)."""
    return load("farmer_registration").curry(farmer_public_key, commitment)


def pq_pool_member(
    verifier: Program,
    genesis_challenge: bytes32,
    pool_puzzle_hash: bytes32,
    p2_singleton_puzzle_hash: bytes32,
    owner_public_key: bytes,
    pool_reward_prefix: bytes32,
    waiting_room_puzzle_hash: bytes32,
) -> Program:
    return load("pq_pool_member_innerpuz").curry(
        verifier,
        genesis_challenge,
        pool_puzzle_hash,
        p2_singleton_puzzle_hash,
        owner_public_key,
        pool_reward_prefix,
        waiting_room_puzzle_hash,
    )


def pq_pool_waiting_room(
    verifier: Program,
    genesis_challenge: bytes32,
    pool_puzzle_hash: bytes32,
    p2_singleton_puzzle_hash: bytes32,
    owner_public_key: bytes,
    pool_reward_prefix: bytes32,
    relative_lock_height: int,
) -> Program:
    return load("pq_pool_waitingroom_innerpuz").curry(
        verifier,
        genesis_challenge,
        pool_puzzle_hash,
        p2_singleton_puzzle_hash,
        owner_public_key,
        pool_reward_prefix,
        relative_lock_height,
    )
