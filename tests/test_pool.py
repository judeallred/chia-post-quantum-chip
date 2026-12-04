"""A plot NFT with a SHRINCS owner key: the two pooling puzzles of this CHIP under the unchanged
singleton, launcher and `p2_singleton` puzzles, on a simulated blockchain."""

from __future__ import annotations

from chia._tests.util.spend_sim import SimClient, SpendSim
from chia.consensus.block_rewards import calculate_pool_reward
from chia.consensus.coinbase import pool_parent_id
from chia.pools.pool_puzzles import create_full_puzzle, create_p2_singleton_puzzle
from chia.types.blockchain_format.program import Program
from chia.types.coin_spend import make_spend
from chia.types.mempool_inclusion_status import MempoolInclusionStatus
from chia.util.errors import Err
from chia.wallet.conditions import CreateCoin
from chia.wallet.puzzles.singleton_top_layer import (
    SINGLETON_LAUNCHER_HASH,
    SINGLETON_MOD_HASH,
    launch_conditions_and_coinsol,
)
from chia_rs import Coin, CoinSpend
from chia_rs.sized_bytes import bytes32
from chia_rs.sized_ints import uint64
from conftest import delegated, fund, genesis_challenge, is_spent, push, simulate, unspent

from pqchip import puzzles
from pqchip.keys import DOMAIN_POOL_MEMBER, DOMAIN_POOL_WAITING_ROOM, ShrincsKey, spend_message
from pqchip.spend import p2_message, p2_spend

POOL_PUZZLE_HASH = bytes32(b"\x44" * 32)
DELAY_PUZZLE_HASH = bytes32(b"\x55" * 32)
DELAY_TIME = uint64(604800)
RELATIVE_LOCK_HEIGHT = 5
SUCCESS = MempoolInclusionStatus.SUCCESS
FAILED = MempoolInclusionStatus.FAILED


def test_plot_nft_lifecycle(key: ShrincsKey, other_key: ShrincsKey) -> None:
    owner = other_key

    async def scenario(sim: SpendSim, client: SimClient) -> None:
        genesis = genesis_challenge(sim)
        reward_prefix = bytes32(sim.defaults.GENESIS_CHALLENGE[:16] + bytes(16))

        # The wallet's coin, which launches the plot NFT, is a `p2_pq` coin.
        wallet_coin = await fund(sim, client, puzzles.p2_pq(key.verifier, genesis, key.public_key).get_tree_hash())
        launcher_coin = Coin(wallet_coin.name(), SINGLETON_LAUNCHER_HASH, uint64(1))
        launcher_id = launcher_coin.name()

        p2_singleton = create_p2_singleton_puzzle(SINGLETON_MOD_HASH, launcher_id, DELAY_TIME, DELAY_PUZZLE_HASH)
        p2_singleton_hash = p2_singleton.get_tree_hash()

        waiting_room = puzzles.pq_pool_waiting_room(
            owner.verifier,
            genesis,
            POOL_PUZZLE_HASH,
            p2_singleton_hash,
            owner.public_key,
            reward_prefix,
            RELATIVE_LOCK_HEIGHT,
        )
        member = puzzles.pq_pool_member(
            owner.verifier,
            genesis,
            POOL_PUZZLE_HASH,
            p2_singleton_hash,
            owner.public_key,
            reward_prefix,
            waiting_room.get_tree_hash(),
        )

        # Launch the plot NFT as a member of the pool.
        launch_conditions, launcher_spend = launch_conditions_and_coinsol(wallet_coin, member, [], uint64(1))
        assert launcher_spend.coin == launcher_coin
        launch = delegated(
            [
                *launch_conditions,
                CreateCoin(bytes32(b"\x11" * 32), uint64(wallet_coin.amount - 1)).to_program(),
            ]
        )
        signature = key.sign_with_counter(p2_message(launch, wallet_coin.name(), genesis), 0)
        wallet_spend = p2_spend(wallet_coin, key.verifier, genesis, key.public_key, signature, launch)
        assert await push(sim, client, [wallet_spend, launcher_spend]) == (SUCCESS, None)

        singleton = Coin(launcher_id, create_full_puzzle(member, launcher_id).get_tree_hash(), uint64(1))
        lineage = Program.to([launcher_coin.parent_coin_info, launcher_coin.amount])

        def singleton_spend(coin: Coin, inner_puzzle: Program, proof: Program, inner_solution: list) -> CoinSpend:
            return make_spend(
                coin,
                create_full_puzzle(inner_puzzle, launcher_id),
                Program.to([proof, coin.amount, inner_solution]),
            )

        def next_singleton(coin: Coin, inner_puzzle: Program, next_inner: Program) -> tuple[Coin, Program]:
            child = Coin(coin.name(), create_full_puzzle(next_inner, launcher_id).get_tree_hash(), uint64(1))
            return child, Program.to([coin.parent_coin_info, inner_puzzle.get_tree_hash(), coin.amount])

        async def farm_reward() -> tuple[Coin, uint32]:
            await sim.farm_block(p2_singleton_hash)
            height = sim.block_height
            reward = Coin(
                pool_parent_id(height, sim.defaults.GENESIS_CHALLENGE),
                p2_singleton_hash,
                calculate_pool_reward(height),
            )
            assert not await is_spent(client, reward)
            return reward, height

        def reward_spend(reward: Coin, inner_puzzle: Program) -> CoinSpend:
            return make_spend(reward, p2_singleton, Program.to([inner_puzzle.get_tree_hash(), reward.name()]))

        # As a member: anyone can have the plot NFT absorb a pool reward, which goes to the pool.
        reward, height = await farm_reward()
        absorb = singleton_spend(singleton, member, lineage, [reward.amount, height])
        assert await push(sim, client, [absorb, reward_spend(reward, member)]) == (SUCCESS, None)
        assert [coin.amount for coin in await unspent(client, POOL_PUZZLE_HASH)] == [reward.amount]
        singleton, lineage = next_singleton(singleton, member, member)

        # Leaving for the waiting room takes the owner's signature of the extra data.
        extra_data = Program.to([("p", b"the new pool state")])
        leave_message = spend_message(DOMAIN_POOL_MEMBER, extra_data.get_tree_hash(), singleton.name(), genesis)

        for bad_signature in (b"", key.sign_with_counter(leave_message, 1)):
            status, _ = await push(
                sim, client, [singleton_spend(singleton, member, lineage, [extra_data, 0, bad_signature])]
            )
            assert status == FAILED

        leave = singleton_spend(
            singleton, member, lineage, [extra_data, 0, owner.sign_with_counter(leave_message, 0)]
        )
        assert await push(sim, client, [leave]) == (SUCCESS, None)
        singleton, lineage = next_singleton(singleton, member, waiting_room)

        # In the waiting room: rewards still go to the pool.
        reward, height = await farm_reward()
        absorb = singleton_spend(singleton, waiting_room, lineage, [0, reward.amount, height])
        assert await push(sim, client, [absorb, reward_spend(reward, waiting_room)]) == (SUCCESS, None)
        singleton, lineage = next_singleton(singleton, waiting_room, waiting_room)

        # Leaving the waiting room takes the owner's signature of the destination, and the wait.
        destination = puzzles.pq_pool_member(
            owner.verifier,
            genesis,
            bytes32(b"\x99" * 32),
            p2_singleton_hash,
            owner.public_key,
            reward_prefix,
            waiting_room.get_tree_hash(),
        )
        payload = Program.to([destination.get_tree_hash(), extra_data]).get_tree_hash()
        join_message = spend_message(DOMAIN_POOL_WAITING_ROOM, payload, singleton.name(), genesis)
        join_signature = owner.sign_with_counter(join_message, 1)

        def join(target: bytes32, signature: bytes) -> CoinSpend:
            return singleton_spend(singleton, waiting_room, lineage, [1, extra_data, target, signature])

        # To a destination that the owner didn't sign, which fails whatever the height is.
        status, _ = await push(sim, client, [join(bytes32(b"\x66" * 32), join_signature)])
        assert status == FAILED

        # Too early: the mempool holds the spend back until the relative lock height has passed.
        status, error = await push(sim, client, [join(destination.get_tree_hash(), join_signature)])
        assert (status, error) == (MempoolInclusionStatus.PENDING, Err.ASSERT_HEIGHT_RELATIVE_FAILED)
        assert not await is_spent(client, singleton)
        for _ in range(RELATIVE_LOCK_HEIGHT):
            await sim.farm_block()

        assert await push(sim, client, [join(destination.get_tree_hash(), join_signature)]) == (SUCCESS, None)
        assert await is_spent(client, singleton)
        singleton, _ = next_singleton(singleton, waiting_room, destination)
        assert not await is_spent(client, singleton)

    simulate(scenario)


def test_existing_plot_nft_moves_to_a_hash_based_owner(key: ShrincsKey, other_key: ShrincsKey) -> None:
    """A plot NFT of today, with a BLS owner key, becomes one with a hash-based owner key. Its
    launcher id and its `p2_singleton` puzzle hash stay, and those are what plots commit to, so
    the plots keep farming to it."""
    from chia.pools.pool_puzzles import create_waiting_room_inner_puzzle
    from chia_rs import AugSchemeMPL, PrivateKey
    from chia_rs.sized_ints import uint32

    bls_owner = PrivateKey.from_bytes(bytes32(b"\x02" * 32))
    owner = other_key

    async def scenario(sim: SpendSim, client: SimClient) -> None:
        genesis = genesis_challenge(sim)
        reward_prefix = bytes32(sim.defaults.GENESIS_CHALLENGE[:16] + bytes(16))

        wallet_coin = await fund(sim, client, puzzles.p2_pq(key.verifier, genesis, key.public_key).get_tree_hash())
        launcher_coin = Coin(wallet_coin.name(), SINGLETON_LAUNCHER_HASH, uint64(1))
        launcher_id = launcher_coin.name()
        p2_singleton = create_p2_singleton_puzzle(SINGLETON_MOD_HASH, launcher_id, DELAY_TIME, DELAY_PUZZLE_HASH)
        p2_singleton_hash = p2_singleton.get_tree_hash()

        # Today's plot NFT, farming for itself: the standard waiting room puzzle with a BLS owner.
        self_pooling = create_waiting_room_inner_puzzle(
            DELAY_PUZZLE_HASH,
            uint32(0),
            bls_owner.get_g1(),
            launcher_id,
            sim.defaults.GENESIS_CHALLENGE,
            DELAY_TIME,
            DELAY_PUZZLE_HASH,
        )
        launch_conditions, launcher_spend = launch_conditions_and_coinsol(wallet_coin, self_pooling, [], uint64(1))
        launch = delegated(
            [*launch_conditions, CreateCoin(bytes32(b"\x11" * 32), uint64(wallet_coin.amount - 1)).to_program()]
        )
        signature = key.sign_with_counter(p2_message(launch, wallet_coin.name(), genesis), 0)
        wallet_spend = p2_spend(wallet_coin, key.verifier, genesis, key.public_key, signature, launch)
        assert await push(sim, client, [wallet_spend, launcher_spend]) == (SUCCESS, None)
        singleton = Coin(launcher_id, create_full_puzzle(self_pooling, launcher_id).get_tree_hash(), uint64(1))
        lineage = Program.to([launcher_coin.parent_coin_info, launcher_coin.amount])

        # The BLS owner key signs once more, to hand the plot NFT to the new owner key.
        waiting_room = puzzles.pq_pool_waiting_room(
            owner.verifier, genesis, POOL_PUZZLE_HASH, p2_singleton_hash, owner.public_key, reward_prefix, RELATIVE_LOCK_HEIGHT
        )
        member = puzzles.pq_pool_member(
            owner.verifier, genesis, POOL_PUZZLE_HASH, p2_singleton_hash, owner.public_key, reward_prefix, waiting_room.get_tree_hash()
        )
        extra_data = [("p", b"the new pool state")]
        travel = make_spend(
            singleton,
            create_full_puzzle(self_pooling, launcher_id),
            Program.to([lineage, 1, [1, extra_data, member.get_tree_hash()]]),
        )
        handover = AugSchemeMPL.sign(
            bls_owner,
            Program.to([member.get_tree_hash(), extra_data]).get_tree_hash()
            + singleton.name()
            + sim.defaults.AGG_SIG_ME_ADDITIONAL_DATA,
        )
        assert await push(sim, client, [travel], handover) == (SUCCESS, None)
        lineage = Program.to([singleton.parent_coin_info, self_pooling.get_tree_hash(), 1])
        singleton = Coin(singleton.name(), create_full_puzzle(member, launcher_id).get_tree_hash(), uint64(1))
        assert not await is_spent(client, singleton)

        # A reward that's farmed to the same puzzle hash as before is absorbed under the new puzzle.
        await sim.farm_block(p2_singleton_hash)
        height = sim.block_height
        reward = Coin(
            pool_parent_id(height, sim.defaults.GENESIS_CHALLENGE), p2_singleton_hash, calculate_pool_reward(height)
        )
        absorb = make_spend(
            singleton,
            create_full_puzzle(member, launcher_id),
            Program.to([lineage, 1, [reward.amount, height]]),
        )
        claim = make_spend(reward, p2_singleton, Program.to([member.get_tree_hash(), reward.name()]))
        assert await push(sim, client, [absorb, claim]) == (SUCCESS, None)
        assert [coin.amount for coin in await unspent(client, POOL_PUZZLE_HASH)] == [reward.amount]

    simulate(scenario)
