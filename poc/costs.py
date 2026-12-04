"""Prints the size and the cost of a spend of each puzzle, as the table in the CHIP.

Run it with `python poc/costs.py`. The cost of a spend is the cost of running the puzzle, plus
12,000 for each byte of the puzzle and of the solution, plus the cost of its conditions."""

from __future__ import annotations

import hashlib

from chia.types.blockchain_format.program import Program
from chia.wallet.puzzles.p2_delegated_puzzle_or_hidden_puzzle import puzzle_for_pk
from chia_rs import G1Element, PrivateKey
from chia_rs.sized_bytes import bytes32

from pqchip import puzzles
from pqchip.keys import DOMAIN_MEMBER, ShrincsKey, derive_seed, spend_message
from pqchip.sphincs_minus import SphincsMinusKey
from pqchip.spend import p2_message, p2_solution

BLOCK_COST = 11_000_000_000
BYTE_COST = 12_000
CREATE_COIN_COST = 1_800_000
AGG_SIG_COST = 1_200_000
MAX_COST = BLOCK_COST

GENESIS = bytes32.fromhex("ccd5bb71183532bff220ba46c268991a3ff07eb358e8255a65c30a2dce0e5fbb")
COIN_ID = bytes32(b"\x01" * 32)


def row(name: str, puzzle: Program, solution: Program, conditions_cost: int) -> str:
    execution, _ = puzzle.run_with_cost(MAX_COST, solution)
    size = len(bytes(puzzle)) + len(bytes(solution))
    total = execution + size * BYTE_COST + conditions_cost
    return (
        f"| {name} | {len(bytes(puzzle)):,} | {len(bytes(solution)):,} | {execution:,} | {total:,} "
        f"| {total / BLOCK_COST:.2%} | {BLOCK_COST // total:,} |"
    )


def main() -> None:
    master_seed = hashlib.sha512(b"chia-post-quantum-chip cost measurements").digest()
    key = ShrincsKey.from_seed(derive_seed(master_seed, 0, 0))
    sphincs_key = SphincsMinusKey.derive(master_seed, 0, 0)
    bls_public_key = bytes(PrivateKey.from_bytes(bytes32(b"\x01" * 32)).get_g1())

    delegated_puzzle = Program.to((1, [[51, bytes32(b"\x11" * 32), 1_000_000]]))
    message = p2_message(delegated_puzzle, COIN_ID, GENESIS)
    signatures = {
        "stateful, counter 0": key.sign_with_counter(message, 0),
        "stateful, counter 255": key.sign_with_counter(message, 255),
        "stateless": key.sign_stateless(message),
    }
    sphincs_signature = sphincs_key.sign(message)

    print("| Spend | Puzzle bytes | Solution bytes | Execution cost | Total cost | Share of a block | Spends in a block |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")

    standard = puzzle_for_pk(G1Element.from_bytes(bls_public_key))
    print(row("Standard puzzle today (BLS)", standard, Program.to([[], delegated_puzzle, []]), CREATE_COIN_COST + AGG_SIG_COST))

    for name, signature in signatures.items():
        print(
            row(
                f"`p2_pq`, SHRINCS, {name}",
                puzzles.p2_pq(key.verifier, GENESIS, key.public_key),
                p2_solution(COIN_ID, signature, delegated_puzzle),
                CREATE_COIN_COST,
            )
        )
    print(
        row(
            "`p2_pq`, SPHINCS-",
            puzzles.p2_pq(sphincs_key.verifier, GENESIS, sphincs_key.public_key),
            p2_solution(COIN_ID, sphincs_signature, delegated_puzzle),
            CREATE_COIN_COST,
        )
    )
    for name, signature in signatures.items():
        print(
            row(
                f"`p2_hybrid`, SHRINCS, {name}",
                puzzles.p2_hybrid(key.verifier, GENESIS, bls_public_key, key.public_key),
                p2_solution(COIN_ID, signature, delegated_puzzle),
                CREATE_COIN_COST + AGG_SIG_COST,
            )
        )

    member_message = spend_message(DOMAIN_MEMBER, delegated_puzzle.get_tree_hash(), COIN_ID, GENESIS)
    print(
        row(
            "`pq_member` alone, SHRINCS, stateful, counter 0",
            puzzles.pq_member(key.verifier, GENESIS, key.public_key),
            Program.to([delegated_puzzle.get_tree_hash(), COIN_ID, key.sign_with_counter(member_message, 0)]),
            0,
        )
    )
    print(
        row(
            "`pq_member` alone, SPHINCS-",
            puzzles.pq_member(sphincs_key.verifier, GENESIS, sphincs_key.public_key),
            Program.to([delegated_puzzle.get_tree_hash(), COIN_ID, sphincs_key.sign(member_message)]),
            0,
        )
    )

    print()
    print("| Puzzle | Bytes | Tree hash |")
    print("| --- | ---: | --- |")
    for name in puzzles.NAMES:
        program = puzzles.load(name)
        print(f"| `{name}` | {len(bytes(program)):,} | `{program.get_tree_hash().hex()}` |")

    print()
    print("| Profile verifier | Bytes | Tree hash |")
    print("| --- | ---: | --- |")
    for name, program in (("SHRINCS", key.verifier), ("SPHINCS-", sphincs_key.verifier)):
        print(f"| {name} | {len(bytes(program)):,} | `{program.get_tree_hash().hex()}` |")


if __name__ == "__main__":
    main()
