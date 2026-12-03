"""`shrincs_member` in a vault (CHIP-0043): a 2 of 3 of SHRINCS keys, with the unchanged puzzles
and drivers of the vault architecture."""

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
from conftest import MASTER_SEED, delegated, fund, genesis_challenge, is_spent, push, simulate

from pqchip.keys import ShrincsKey
from pqchip.spend import member_message
from pqchip.vault import ShrincsMember

DESTINATION = bytes32(b"\x33" * 32)


def test_two_of_three_vault(key: ShrincsKey, other_key: ShrincsKey) -> None:
    third_key = ShrincsKey.derive(MASTER_SEED, 0, 2)
    keys = [key, other_key, third_key]

    async def scenario(sim: SpendSim, client: SimClient) -> None:
        genesis = genesis_challenge(sim)
        members = [
            PuzzleWithRestrictions(
                nonce=index,
                restrictions=[],
                puzzle=ShrincsMember(genesis_challenge=genesis, public_key=member_key.public_key),
            )
            for index, member_key in enumerate(keys)
        ]
        m_of_n = MofN(m=2, members=members)
        vault = PuzzleWithRestrictions(nonce=0, restrictions=[], puzzle=m_of_n)
        coin = await fund(sim, client, vault.puzzle_hash())

        delegated_puzzle = delegated([CreateCoin(DESTINATION, uint64(coin.amount)).to_program()])
        message = member_message(delegated_puzzle.get_tree_hash(), coin.name(), genesis)

        def spend(signatures: dict[int, bytes]) -> Program:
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

        first = keys[0].sign_with_counter(message, 0)
        third = keys[2].sign_with_counter(message, 0)

        # One good signature and one by a key that isn't the member's.
        forged = {0: first, 2: keys[1].sign_with_counter(message, 0)}
        status, _ = await push(sim, client, [make_spend(coin, vault.puzzle_reveal(), spend(forged))])
        assert status == MempoolInclusionStatus.FAILED
        assert not await is_spent(client, coin)

        result = await push(sim, client, [make_spend(coin, vault.puzzle_reveal(), spend({0: first, 2: third}))])
        assert result == (MempoolInclusionStatus.SUCCESS, None)
        assert await is_spent(client, coin)

    simulate(scenario)
