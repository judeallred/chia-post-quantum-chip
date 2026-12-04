"""A hash-based key as a member of a vault (CHIP-0043), for the drivers of chia-blockchain."""

from __future__ import annotations

from dataclasses import dataclass

from chia.types.blockchain_format.program import Program
from chia_rs.sized_bytes import bytes32

from pqchip import puzzles
from pqchip.spend import Signature


@dataclass(kw_only=True, frozen=True)
class PqMember:
    verifier: Program
    genesis_challenge: bytes32
    public_key: bytes

    def memo(self, nonce: int) -> Program:
        return Program.to(0)

    def puzzle(self, nonce: int) -> Program:
        return puzzles.pq_member(self.verifier, self.genesis_challenge, self.public_key)

    def puzzle_hash(self, nonce: int) -> bytes32:
        return self.puzzle(nonce).get_tree_hash()

    def solve(self, coin_id: bytes32, signature: Signature) -> Program:
        return Program.to([coin_id, signature])
