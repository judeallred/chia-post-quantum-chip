"""Prints the size and the cost of a spend of each puzzle, as the table in the CHIP.

Run it with `python poc/costs.py`. The cost of a spend is the cost of running the puzzle, plus
12,000 for each byte of the puzzle and of the solution, plus the cost of its conditions."""

from __future__ import annotations

import hashlib

from chia.types.blockchain_format.program import Program
from chia.wallet.puzzles.p2_delegated_puzzle_or_hidden_puzzle import puzzle_for_pk
from chia_rs import G1Element, PrivateKey
from chia_rs.sized_bytes import bytes32

from chia.wallet.puzzles.custody.custody_architecture import (
    DelegatedPuzzleAndSolution,
    MofN,
    ProvenSpend,
    PuzzleWithRestrictions,
)
from pqchip import delay, puzzles
from pqchip.consensus import NewPlotAuthorization, RegisteredPlotAuthorization, RegistryProof, block_message
from pqchip.keys import DOMAIN_MEMBER, ShrincsKey, derive_seed, spend_message
from pqchip.sphincs_minus import SphincsMinusKey
from pqchip.spend import p2_message, p2_solution
from pqchip.vault import PqMember, PqMofNMember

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

    vault_costs(master_seed, delegated_puzzle)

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

    consensus_sizes(key)


def vault_costs(master_seed: bytes, delegated_puzzle: Program) -> None:
    """A 2 of 3 vault: three `pq_member` puzzles under the m of n puzzle of CHIP-0043,
    against one `pq_m_of_n_member`."""
    keys = [ShrincsKey.from_seed(derive_seed(master_seed, 1, index)) for index in range(3)]
    message = spend_message(DOMAIN_MEMBER, delegated_puzzle.get_tree_hash(), COIN_ID, GENESIS)
    signatures = [key.sign_with_counter(message, 0) for key in keys]
    delegated = DelegatedPuzzleAndSolution(puzzle=delegated_puzzle, solution=Program.to(None))

    members = [
        PuzzleWithRestrictions(
            nonce=index, restrictions=[], puzzle=PqMember(verifier=key.verifier, genesis_challenge=GENESIS, public_key=key.public_key)
        )
        for index, key in enumerate(keys)
    ]
    m_of_n = MofN(m=2, members=members)
    separate = PuzzleWithRestrictions(nonce=0, restrictions=[], puzzle=m_of_n)
    proven = {
        members[index].puzzle_hash(_top_level=False): ProvenSpend(
            puzzle_reveal=members[index].puzzle_reveal(_top_level=False),
            solution=members[index].solve([], [], members[index].puzzle.solve(COIN_ID, signatures[index])),  # type: ignore[attr-defined]
        )
        for index in (0, 1)
    }
    print(
        row(
            "2 of 3 vault, SHRINCS, three `pq_member`",
            separate.puzzle_reveal(),
            separate.solve([], [], m_of_n.solve(proven), delegated),
            CREATE_COIN_COST,
        )
    )

    member = PqMofNMember(verifier=keys[0].verifier, genesis_challenge=GENESIS, m=2, public_keys=[key.public_key for key in keys])
    combined = PuzzleWithRestrictions(nonce=0, restrictions=[], puzzle=member)
    print(
        row(
            "2 of 3 vault, SHRINCS, one `pq_m_of_n_member`",
            combined.puzzle_reveal(),
            combined.solve([], [], member.solve(COIN_ID, {0: signatures[0], 1: signatures[1]}), delegated),
            CREATE_COIN_COST,
        )
    )


def consensus_sizes(key: ShrincsKey) -> None:
    """What the consensus CHIP adds to a block, and how the delay function's two directions compare."""
    import time

    from chia_rs import AugSchemeMPL

    message = block_message(bytes32(b"\x01" * 32), bytes32(b"\x02" * 32), GENESIS)
    signatures = {
        "stateful, counter 0": key.sign_with_counter(message, 0),
        "stateful, counter 255": key.sign_with_counter(message, 255),
        "stateless": key.sign_stateless(message),
    }
    local, farmer = AugSchemeMPL.key_gen(b"\x01" * 32).get_g1(), AugSchemeMPL.key_gen(b"\x02" * 32).get_g1()
    # A registry of a million farmer keys is 20 levels deep.
    proof = RegistryProof([(bytes32(bytes(32)), False)] * 20)

    print()
    print("| Farmer's signature | Today (BLS) | New plot | Registered plot of today |")
    print("| --- | ---: | ---: | ---: |")
    for name, signature in signatures.items():
        new = NewPlotAuthorization(key.public_key, signature).size()
        registered = RegisteredPlotAuthorization(local, farmer, key.public_key, proof, signature).size()
        # Today: the plot key, and up to four signatures of 96 bytes. A registered plot keeps the plot key.
        print(f"| {name} | {48 + 4 * 96:,} | {new:,} | {48 + registered:,} |")

    iterations = 2000
    started = time.perf_counter()
    result = delay.evaluate((3, 5), iterations, 250)
    evaluating = time.perf_counter() - started
    started = time.perf_counter()
    assert delay.verify((3, 5), result)
    checking = time.perf_counter() - started
    print()
    print(f"Delay function, {iterations:,} iterations in Python: evaluating takes {evaluating / checking:.0f} times as long as checking.")


if __name__ == "__main__":
    main()
