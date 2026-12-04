"""Builds the spends of the puzzles of this CHIP."""

from __future__ import annotations

from chia.types.blockchain_format.program import Program
from chia.types.coin_spend import make_spend
from chia_rs import Coin, CoinSpend
from chia_rs.sized_bytes import bytes32

from pqchip import puzzles
from pqchip.keys import DOMAIN_MEMBER, DOMAIN_P2, spend_message

# A signature as a puzzle takes it: bytes for SHRINCS, and `(cost . signature)` for SPHINCS-.
Signature = bytes | Program


def p2_message(delegated_puzzle: Program, coin_id: bytes32, genesis_challenge: bytes32) -> bytes32:
    """What a key signs to spend a `p2_pq` or `p2_hybrid` coin with a delegated puzzle."""
    return spend_message(DOMAIN_P2, delegated_puzzle.get_tree_hash(), coin_id, genesis_challenge)


def member_message(delegated_puzzle_hash: bytes32, coin_id: bytes32, genesis_challenge: bytes32) -> bytes32:
    """What a key signs as a member of a vault."""
    return spend_message(DOMAIN_MEMBER, delegated_puzzle_hash, coin_id, genesis_challenge)


def p2_solution(
    coin_id: bytes32,
    signature: Signature,
    delegated_puzzle: Program,
    delegated_solution: Program | None = None,
) -> Program:
    """The solution of `p2_pq` and of `p2_hybrid`, which are the same."""
    return Program.to([coin_id, signature, delegated_puzzle, delegated_solution or Program.to(None)])


def p2_spend(
    coin: Coin,
    verifier: Program,
    genesis_challenge: bytes32,
    public_key: bytes,
    signature: Signature,
    delegated_puzzle: Program,
) -> CoinSpend:
    return make_spend(
        coin,
        puzzles.p2_pq(verifier, genesis_challenge, public_key),
        p2_solution(coin.name(), signature, delegated_puzzle),
    )
