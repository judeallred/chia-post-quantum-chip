"""A post-quantum vault on a simulated blockchain: the vault that's in use today (a singleton
with a CHIP-0043 inner puzzle, coins that it spends by message, and a recovery key that has to
wait), with hash-based keys as its only members."""

from __future__ import annotations

from chia._tests.util.spend_sim import SimClient, SpendSim
from chia.types.blockchain_format.program import Program
from chia.types.mempool_inclusion_status import MempoolInclusionStatus
from chia.wallet.conditions import CreateCoin
from chia.wallet.puzzles.custody.custody_architecture import DelegatedPuzzleAndSolution, PuzzleWithRestrictions
from chia.wallet.puzzles.singleton_top_layer_v1_1 import SINGLETON_LAUNCHER_HASH, launch_conditions_and_coinsol
from chia_rs import Coin
from chia_rs.sized_bytes import bytes32
from chia_rs.sized_ints import uint64
from conftest import MASTER_SEED, delegated, fund, genesis_challenge, is_spent, push, simulate

from pqchip import puzzles
from pqchip.keys import DOMAIN_MEMBER_PUZZLE, ShrincsKey, spend_message
from pqchip.spend import member_message, p2_message, p2_spend
from pqchip.vault import (
    SEND_MESSAGE,
    PqMember,
    PqMemberPuzzleAssert,
    PqMofNMember,
    Vault,
    one_of_two,
    recovery_restriction,
    send_message,
    solve_one_of_two,
    timelocked,
)

SUCCESS = MempoolInclusionStatus.SUCCESS
FAILED = MempoolInclusionStatus.FAILED
DESTINATION = bytes32(b"\x44" * 32)
RECOVERY_SECONDS = 3600
ASSERT_SECONDS_RELATIVE = 80


def restricted(restrictions: list, member: object) -> PuzzleWithRestrictions:
    return PuzzleWithRestrictions(nonce=0, restrictions=restrictions, puzzle=member)  # type: ignore[arg-type]


def nil_solution(puzzle: Program) -> DelegatedPuzzleAndSolution:
    return DelegatedPuzzleAndSolution(puzzle=puzzle, solution=Program.to(None))


def test_vault_lifecycle(key: ShrincsKey, other_key: ShrincsKey) -> None:
    custody_keys = [ShrincsKey.derive(MASTER_SEED, 1, index) for index in range(3)]
    recovery_key = ShrincsKey.derive(MASTER_SEED, 2, 0)
    heir_key = ShrincsKey.derive(MASTER_SEED, 2, 1)
    counters: dict[bytes, int] = {}

    def sign(signer: ShrincsKey, message: bytes32) -> bytes:
        counter = counters.get(signer.public_key, 0)
        counters[signer.public_key] = counter + 1
        return signer.sign_with_counter(message, counter)

    async def scenario(sim: SpendSim, client: SimClient) -> None:
        genesis = genesis_challenge(sim)

        # The vault: 2 of 3 keys spend it, or a recovery key takes it over after a wait.
        custody_member = PqMofNMember(
            verifier=key.verifier, genesis_challenge=genesis, m=2, public_keys=[k.public_key for k in custody_keys]
        )
        custody = restricted([], custody_member)
        recovery = restricted(
            [recovery_restriction(custody, RECOVERY_SECONDS)],
            PqMember(verifier=key.verifier, genesis_challenge=genesis, public_key=recovery_key.public_key),
        )
        top = one_of_two(custody, recovery)

        def custody_solution(vault: Vault, puzzle: Program, signers: list[int], by: list[ShrincsKey]) -> Program:
            message = member_message(puzzle.get_tree_hash(), vault.coin.name(), genesis)
            signatures = {index: sign(signer, message) for index, signer in zip(signers, by, strict=True)}
            return solve_one_of_two(
                vault.custody, custody, custody_member.solve(vault.coin.name(), signatures), nil_solution(puzzle)
            )

        # Launch it from a `p2_pq` coin.
        wallet_coin = await fund(sim, client, puzzles.p2_pq(key.verifier, genesis, key.public_key).get_tree_hash())
        launcher_coin = Coin(wallet_coin.name(), SINGLETON_LAUNCHER_HASH, uint64(1))
        launch_conditions, launcher_spend = launch_conditions_and_coinsol(
            wallet_coin, top.puzzle_reveal(), [], uint64(1)
        )
        launch = delegated(
            [*launch_conditions, CreateCoin(bytes32(b"\x11" * 32), uint64(wallet_coin.amount - 1)).to_program()]
        )
        wallet_spend = p2_spend(
            wallet_coin, key.verifier, genesis, key.public_key, sign(key, p2_message(launch, wallet_coin.name(), genesis)), launch
        )
        assert await push(sim, client, [wallet_spend, launcher_spend]) == (SUCCESS, None)
        vault = Vault.launched(launcher_coin, top)
        assert not await is_spent(client, vault.coin)

        # A coin of the vault is spent when the vault sends it a message.
        held = await fund(sim, client, vault.p2().puzzle_hash())
        pay = delegated([CreateCoin(DESTINATION, uint64(held.amount)).to_program()])
        assert (await push(sim, client, [vault.p2_spend(held, pay)]))[0] == FAILED

        recreate = CreateCoin(vault.inner_puzzle_hash, uint64(1)).to_program()
        authorize = delegated([recreate, send_message(held, pay)])

        # One key of the three isn't enough, and neither is one key and a key that isn't a member.
        one = custody_solution(vault, authorize, [0], [custody_keys[0]])
        assert (await push(sim, client, [vault.spend(one), vault.p2_spend(held, pay)]))[0] == FAILED
        forged = custody_solution(vault, authorize, [0, 1], [custody_keys[0], other_key])
        assert (await push(sim, client, [vault.spend(forged), vault.p2_spend(held, pay)]))[0] == FAILED

        two = custody_solution(vault, authorize, [0, 2], [custody_keys[0], custody_keys[2]])
        assert await push(sim, client, [vault.spend(two), vault.p2_spend(held, pay)]) == (SUCCESS, None)
        assert await is_spent(client, held)
        vault = vault.child()

        # The recovery key can only move the vault to the same custody or an heir that waits.
        heir = restricted(
            [timelocked(RECOVERY_SECONDS)], PqMember(verifier=key.verifier, genesis_challenge=genesis, public_key=heir_key.public_key)
        )
        heir_member_hash = heir.puzzle.puzzle_hash(0)
        recovering = one_of_two(custody, heir)
        restriction = recovery.restrictions[0]

        def recovery_solution(inner: Program) -> Program:
            wrapped = restriction.wrap(  # type: ignore[attr-defined]
                inner, [Program.to([heir_member_hash]), Program.to(None), Program.to(None)]
            )
            signature = sign(recovery_key, member_message(wrapped.puzzle.get_tree_hash(), vault.coin.name(), genesis))
            return solve_one_of_two(
                vault.custody,
                recovery,
                recovery.puzzle.solve(vault.coin.name(), signature),  # type: ignore[attr-defined]
                wrapped,
                [restriction.solve(inner)],  # type: ignore[attr-defined]
            )

        second_held = await fund(sim, client, vault.p2().puzzle_hash())
        steal = delegated([CreateCoin(DESTINATION, uint64(1)).to_program()])
        assert (await push(sim, client, [vault.spend(recovery_solution(steal))]))[0] == FAILED
        drain = delegated(
            [CreateCoin(recovering.puzzle_hash(), uint64(1)).to_program(), send_message(second_held, pay)]
        )
        assert (await push(sim, client, [vault.spend(recovery_solution(drain))]))[0] == FAILED

        start = delegated([CreateCoin(recovering.puzzle_hash(), uint64(1)).to_program()])
        assert await push(sim, client, [vault.spend(recovery_solution(start))]) == (SUCCESS, None)
        vault = vault.child(recovering)
        assert not await is_spent(client, vault.coin)

        # The heir's key takes the vault when the wait is over, and not before.
        heir_restriction = heir.restrictions[0]
        final = restricted([], PqMember(verifier=key.verifier, genesis_challenge=genesis, public_key=heir_key.public_key))

        def heir_solution() -> Program:
            inner = delegated(
                [
                    [ASSERT_SECONDS_RELATIVE, RECOVERY_SECONDS],
                    CreateCoin(final.puzzle_hash(), uint64(1)).to_program(),
                ]
            )
            wrapped = heir_restriction.wrap(inner, [Program.to(None)])  # type: ignore[attr-defined]
            signature = sign(heir_key, member_message(wrapped.puzzle.get_tree_hash(), vault.coin.name(), genesis))
            return solve_one_of_two(
                vault.custody,
                heir,
                heir.puzzle.solve(vault.coin.name(), signature),  # type: ignore[attr-defined]
                wrapped,
                [heir_restriction.solve(inner)],  # type: ignore[attr-defined]
            )

        assert (await push(sim, client, [vault.spend(heir_solution())]))[0] != SUCCESS
        assert not await is_spent(client, vault.coin)

        # The custody keys can cancel the recovery during the wait.
        cancel = delegated([CreateCoin(top.puzzle_hash(), uint64(1)).to_program()])
        cancelled = custody_solution(vault, cancel, [1, 2], [custody_keys[1], custody_keys[2]])
        assert await push(sim, client, [vault.spend(cancelled)]) == (SUCCESS, None)
        vault = vault.child(top)

        # The recovery starts again, and this time nobody cancels it.
        assert await push(sim, client, [vault.spend(recovery_solution(start))]) == (SUCCESS, None)
        vault = vault.child(recovering)
        sim.pass_time(uint64(RECOVERY_SECONDS + 1))
        await sim.farm_block()
        assert await push(sim, client, [vault.spend(heir_solution())]) == (SUCCESS, None)
        vault = vault.child(final)
        assert not await is_spent(client, vault.coin)

        # The vault's coins are now the heir's to spend.
        pay_again = delegated([CreateCoin(DESTINATION, uint64(second_held.amount)).to_program()])
        authorize = delegated([CreateCoin(final.puzzle_hash(), uint64(1)).to_program(), send_message(second_held, pay_again)])
        signature = sign(heir_key, member_message(authorize.get_tree_hash(), vault.coin.name(), genesis))
        solution = final.solve(
            [], [], final.puzzle.solve(vault.coin.name(), signature), nil_solution(authorize)  # type: ignore[attr-defined]
        )
        spends = [vault.spend(solution), vault.p2_spend(second_held, pay_again)]
        assert await push(sim, client, spends) == (SUCCESS, None)
        assert await is_spent(client, second_held)

    simulate(scenario)


def test_member_puzzle_assert(key: ShrincsKey, other_key: ShrincsKey) -> None:
    async def scenario(sim: SpendSim, client: SimClient) -> None:
        genesis = genesis_challenge(sim)
        member = PqMemberPuzzleAssert(verifier=key.verifier, genesis_challenge=genesis, public_key=key.public_key)
        puzzle = restricted([], member)
        coin = await fund(sim, client, puzzle.puzzle_hash())
        pay = delegated([CreateCoin(DESTINATION, uint64(coin.amount)).to_program()])
        message = spend_message(DOMAIN_MEMBER_PUZZLE, pay.get_tree_hash(), puzzle.puzzle_hash(), genesis)

        def spend(signature: bytes, puzzle_hash: bytes32 = puzzle.puzzle_hash()) -> list:
            from chia.types.coin_spend import make_spend

            solution = puzzle.solve([], [], member.solve(puzzle_hash, signature), nil_solution(pay))
            return [make_spend(coin, puzzle.puzzle_reveal(), solution)]

        assert (await push(sim, client, spend(other_key.sign_with_counter(message, 0))))[0] == FAILED
        # A signature for the coin's id, which `pq_member` takes, isn't one for its puzzle hash.
        for_coin = key.sign_with_counter(member_message(pay.get_tree_hash(), coin.name(), genesis), 0)
        assert (await push(sim, client, spend(for_coin, coin.name())))[0] == FAILED
        assert await push(sim, client, spend(key.sign_with_counter(message, 1))) == (SUCCESS, None)
        assert await is_spent(client, coin)

    simulate(scenario)
