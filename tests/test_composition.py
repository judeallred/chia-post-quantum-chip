"""`p2_pq` under the puzzles that wrap a wallet's inner puzzle, none of which are changed:
a CAT, and a clawback."""

from __future__ import annotations

from chia._tests.util.spend_sim import SimClient, SpendSim
from chia.types.blockchain_format.program import Program
from chia.types.coin_spend import make_spend
from chia.types.mempool_inclusion_status import MempoolInclusionStatus
from chia.util.errors import Err
from chia.wallet.cat_wallet.cat_utils import (
    CAT_MOD,
    SpendableCAT,
    construct_cat_puzzle,
    unsigned_spend_bundle_for_spendable_cats,
)
from chia.wallet.conditions import CreateCoin
from chia.wallet.lineage_proof import LineageProof
from chia.wallet.puzzles.clawback.drivers import create_merkle_puzzle, create_merkle_solution
from chia.wallet.puzzles.tails import GENESIS_BY_ID_MOD
from chia_rs import Coin
from chia_rs.sized_bytes import bytes32
from chia_rs.sized_ints import uint64
from conftest import delegated, fund, genesis_challenge, is_spent, push, simulate, unspent

from pqchip import puzzles
from pqchip.keys import ShrincsKey
from pqchip.spend import p2_message, p2_spend, p2_solution

SUCCESS = MempoolInclusionStatus.SUCCESS
CAT_AMOUNT = uint64(1000)
TIMELOCK = uint64(3600)


def test_cat_with_shrincs_inner_puzzles(key: ShrincsKey, other_key: ShrincsKey) -> None:
    async def scenario(sim: SpendSim, client: SimClient) -> None:
        genesis = genesis_challenge(sim)
        minter = puzzles.p2_pq(key.verifier, genesis, key.public_key)
        receiver = puzzles.p2_pq(other_key.verifier, genesis, other_key.public_key)

        def signed(signer: ShrincsKey, counter: int, coin: Coin, conditions: list) -> Program:
            delegated_puzzle = delegated(conditions)
            signature = signer.sign_with_counter(p2_message(delegated_puzzle, coin.name(), genesis), counter)
            return p2_solution(coin.name(), signature, delegated_puzzle)

        # A CAT with a single issuance, which the minter's XCH coin issues to the minter.
        xch_coin = await fund(sim, client, minter.get_tree_hash())
        tail = GENESIS_BY_ID_MOD.curry(xch_coin.name())
        tail_hash = tail.get_tree_hash()
        minter_cat_hash = construct_cat_puzzle(CAT_MOD, tail_hash, minter).get_tree_hash()
        receiver_cat_hash = construct_cat_puzzle(CAT_MOD, tail_hash, receiver).get_tree_hash()

        issue = [
            CreateCoin(minter_cat_hash, CAT_AMOUNT).to_program(),
            CreateCoin(bytes32(b"\x11" * 32), uint64(xch_coin.amount - CAT_AMOUNT)).to_program(),
        ]
        xch_spend = make_spend(xch_coin, minter, signed(key, 0, xch_coin, issue))

        eve = Coin(xch_coin.name(), minter_cat_hash, CAT_AMOUNT)
        run_tail = [
            CreateCoin(minter.get_tree_hash(), CAT_AMOUNT).to_program(),
            Program.to([51, 0, -113, tail, []]),
        ]
        eve_bundle = unsigned_spend_bundle_for_spendable_cats(
            CAT_MOD,
            [
                SpendableCAT(
                    eve,
                    tail_hash,
                    minter,
                    signed(key, 1, eve, run_tail),
                    limitations_program_reveal=tail,
                )
            ],
        )
        assert await push(sim, client, [xch_spend, *eve_bundle.coin_spends]) == (SUCCESS, None)

        # The minter sends the CAT to the receiver, with change.
        cat = Coin(eve.name(), minter_cat_hash, CAT_AMOUNT)
        send = [
            CreateCoin(receiver.get_tree_hash(), uint64(600)).to_program(),
            CreateCoin(minter.get_tree_hash(), uint64(400)).to_program(),
        ]
        send_bundle = unsigned_spend_bundle_for_spendable_cats(
            CAT_MOD,
            [
                SpendableCAT(
                    cat,
                    tail_hash,
                    minter,
                    signed(key, 2, cat, send),
                    lineage_proof=LineageProof(eve.parent_coin_info, minter.get_tree_hash(), CAT_AMOUNT),
                )
            ],
        )
        assert await push(sim, client, send_bundle.coin_spends) == (SUCCESS, None)
        assert [coin.amount for coin in await unspent(client, receiver_cat_hash)] == [600]

        # The receiver spends it with their own key.
        received = (await unspent(client, receiver_cat_hash))[0]
        forward_bundle = unsigned_spend_bundle_for_spendable_cats(
            CAT_MOD,
            [
                SpendableCAT(
                    received,
                    tail_hash,
                    receiver,
                    signed(other_key, 0, received, [CreateCoin(minter.get_tree_hash(), uint64(600)).to_program()]),
                    lineage_proof=LineageProof(cat.parent_coin_info, minter.get_tree_hash(), CAT_AMOUNT),
                )
            ],
        )
        assert await push(sim, client, forward_bundle.coin_spends) == (SUCCESS, None)
        assert await is_spent(client, received)

    simulate(scenario)


def test_clawback_between_shrincs_wallets(key: ShrincsKey, other_key: ShrincsKey) -> None:
    """The clawback puzzle takes the puzzle hashes of the sender and of the recipient, and doesn't
    look at how they authorize a spend."""

    async def scenario(sim: SpendSim, client: SimClient) -> None:
        genesis = genesis_challenge(sim)
        sender = puzzles.p2_pq(key.verifier, genesis, key.public_key)
        recipient = puzzles.p2_pq(other_key.verifier, genesis, other_key.public_key)
        clawback = create_merkle_puzzle(TIMELOCK, sender.get_tree_hash(), recipient.get_tree_hash())

        def spend(coin: Coin, signer: ShrincsKey, counter: int, inner_puzzle: Program, to: bytes32) -> list:
            delegated_puzzle = delegated([CreateCoin(to, uint64(coin.amount)).to_program()])
            signature = signer.sign_with_counter(p2_message(delegated_puzzle, coin.name(), genesis), counter)
            solution = create_merkle_solution(
                TIMELOCK,
                sender.get_tree_hash(),
                recipient.get_tree_hash(),
                inner_puzzle,
                p2_solution(coin.name(), signature, delegated_puzzle),
            )
            return [make_spend(coin, clawback, solution)]

        # The sender claws one payment back before the recipient can claim it.
        first = await fund(sim, client, clawback.get_tree_hash())
        status, error = await push(sim, client, spend(first, other_key, 0, recipient, recipient.get_tree_hash()))
        assert (status, error) == (MempoolInclusionStatus.FAILED, Err.ASSERT_SECONDS_RELATIVE_FAILED)
        assert await push(sim, client, spend(first, key, 0, sender, sender.get_tree_hash())) == (SUCCESS, None)
        assert await is_spent(client, first)

        # The recipient claims another once the time has passed, and the recipient can't be the
        # sender's key.
        second = await fund(sim, client, clawback.get_tree_hash())
        sim.pass_time(uint64(TIMELOCK + 1))
        await sim.farm_block()
        with_wrong_key = spend(second, key, 1, recipient, sender.get_tree_hash())
        assert (await push(sim, client, with_wrong_key))[0] == MempoolInclusionStatus.FAILED
        claim = spend(second, other_key, 1, recipient, recipient.get_tree_hash())
        assert await push(sim, client, claim) == (SUCCESS, None)
        assert await is_spent(client, second)

    simulate(scenario)
