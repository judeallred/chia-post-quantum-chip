"""`pq_member` in a vault (CHIP-0043): a 2 of 3 of two SHRINCS keys and a SPHINCS- key, with the
unchanged puzzles and drivers of the vault architecture. Members of different profiles mix."""

from __future__ import annotations

from chia._tests.util.spend_sim import SimClient, SpendSim
from chia.types.blockchain_format.program import Program
from chia.types.coin_spend import make_spend
from chia.types.mempool_inclusion_status import MempoolInclusionStatus
from chia.wallet.conditions import CreateCoin
from chia.wallet.puzzles.custody.custody_architecture import (
    DelegatedPuzzleAndSolution,
    MofN,
    ProvenSpend,
    PuzzleWithRestrictions,
)
from chia_rs.sized_bytes import bytes32
from chia_rs.sized_ints import uint64
from conftest import delegated, fund, genesis_challenge, is_spent, push, simulate

from pqchip.keys import ShrincsKey
from pqchip.spend import Signature, member_message
from pqchip.sphincs_minus import SphincsMinusKey
from pqchip.vault import PqMember

DESTINATION = bytes32(b"\x33" * 32)


def test_two_of_three_vault(key: ShrincsKey, other_key: ShrincsKey, sphincs_key: SphincsMinusKey) -> None:
    keys: list[ShrincsKey | SphincsMinusKey] = [key, other_key, sphincs_key]

    async def scenario(sim: SpendSim, client: SimClient) -> None:
        genesis = genesis_challenge(sim)
        members = [
            PuzzleWithRestrictions(
                nonce=index,
                restrictions=[],
                puzzle=PqMember(
                    verifier=member_key.verifier, genesis_challenge=genesis, public_key=member_key.public_key
                ),
            )
            for index, member_key in enumerate(keys)
        ]
        m_of_n = MofN(m=2, members=members)
        vault = PuzzleWithRestrictions(nonce=0, restrictions=[], puzzle=m_of_n)
        coin = await fund(sim, client, vault.puzzle_hash())

        delegated_puzzle = delegated([CreateCoin(DESTINATION, uint64(coin.amount)).to_program()])
        message = member_message(delegated_puzzle.get_tree_hash(), coin.name(), genesis)

        def spend(signatures: dict[int, Signature]) -> Program:
            proven = {
                members[index].puzzle_hash(_top_level=False): ProvenSpend(
                    puzzle_reveal=members[index].puzzle_reveal(_top_level=False),
                    solution=members[index].solve(
                        [], [], members[index].puzzle.solve(coin.name(), signature)  # type: ignore[attr-defined]
                    ),
                )
                for index, signature in signatures.items()
            }
            return vault.solve(
                [],
                [],
                m_of_n.solve(proven),
                DelegatedPuzzleAndSolution(puzzle=delegated_puzzle, solution=Program.to(None)),
            )

        first = key.sign_with_counter(message, 0)
        third = sphincs_key.sign(message)

        # One good signature, and one by a key that isn't the member's, of another profile.
        forged = {0: first, 2: other_key.sign_with_counter(message, 0)}
        status, _ = await push(sim, client, [make_spend(coin, vault.puzzle_reveal(), spend(forged))])
        assert status == MempoolInclusionStatus.FAILED
        assert not await is_spent(client, coin)

        result = await push(sim, client, [make_spend(coin, vault.puzzle_reveal(), spend({0: first, 2: third}))])
        assert result == (MempoolInclusionStatus.SUCCESS, None)
        assert await is_spent(client, coin)

    simulate(scenario)
