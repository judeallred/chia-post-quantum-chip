"""The compiled puzzles of this CHIP, which `rue build --all --hex --hash` writes next to their
sources."""

from __future__ import annotations

from functools import cache
from pathlib import Path

from chia.types.blockchain_format.program import Program
from chia_rs.sized_bytes import bytes32

ROOT = Path(__file__).resolve().parents[2]
PUZZLES = ROOT / "puzzles"

NAMES = [
    "shrincs_verify",
    "p2_shrincs",
    "p2_hybrid",
    "shrincs_member",
    "shrincs_member_puzzle_assert",
    "shrincs_m_of_n_member",
    "pq_pool_member_innerpuz",
    "pq_pool_waitingroom_innerpuz",
    "farmer_registration",
]


@cache
def load(name: str) -> Program:
    program = Program.fromhex((PUZZLES / f"{name}.rue.hex").read_text().strip())
    committed = bytes32.fromhex((PUZZLES / f"{name}.rue.hash").read_text().strip())
    assert program.get_tree_hash() == committed, f"{name}: the hex and the hash don't match"
    return program


def p2_shrincs(genesis_challenge: bytes32, public_key: bytes) -> Program:
    return load("p2_shrincs").curry(genesis_challenge, public_key)


def p2_hybrid(genesis_challenge: bytes32, bls_public_key: bytes, shrincs_public_key: bytes) -> Program:
    return load("p2_hybrid").curry(genesis_challenge, bls_public_key, shrincs_public_key)


def shrincs_member(genesis_challenge: bytes32, public_key: bytes) -> Program:
    return load("shrincs_member").curry(genesis_challenge, public_key)


def shrincs_member_puzzle_assert(genesis_challenge: bytes32, public_key: bytes) -> Program:
    return load("shrincs_member_puzzle_assert").curry(genesis_challenge, public_key)


def shrincs_m_of_n_member(genesis_challenge: bytes32, m: int, public_keys: list[bytes]) -> Program:
    return load("shrincs_m_of_n_member").curry(genesis_challenge, m, public_keys)


def farmer_registration(farmer_public_key: bytes, commitment: bytes32) -> Program:
    return load("farmer_registration").curry(farmer_public_key, commitment)


def pq_pool_member(
    genesis_challenge: bytes32,
    pool_puzzle_hash: bytes32,
    p2_singleton_puzzle_hash: bytes32,
    owner_public_key: bytes,
    pool_reward_prefix: bytes32,
    waiting_room_puzzle_hash: bytes32,
) -> Program:
    return load("pq_pool_member_innerpuz").curry(
        genesis_challenge,
        pool_puzzle_hash,
        p2_singleton_puzzle_hash,
        owner_public_key,
        pool_reward_prefix,
        waiting_room_puzzle_hash,
    )


def pq_pool_waiting_room(
    genesis_challenge: bytes32,
    pool_puzzle_hash: bytes32,
    p2_singleton_puzzle_hash: bytes32,
    owner_public_key: bytes,
    pool_reward_prefix: bytes32,
    relative_lock_height: int,
) -> Program:
    return load("pq_pool_waitingroom_innerpuz").curry(
        genesis_challenge,
        pool_puzzle_hash,
        p2_singleton_puzzle_hash,
        owner_public_key,
        pool_reward_prefix,
        relative_lock_height,
    )
