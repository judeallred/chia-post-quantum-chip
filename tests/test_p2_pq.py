"""`p2_pq` and `p2_hybrid` on a simulated blockchain, through the mempool and into blocks."""

from __future__ import annotations

from chia._tests.util.spend_sim import SimClient, SpendSim
import pytest
from chia.types.blockchain_format.program import Program
from chia.types.coin_spend import make_spend
from chia.types.mempool_inclusion_status import MempoolInclusionStatus
from chia.wallet.conditions import AssertConcurrentSpend, CreateCoin
from chia_rs import AugSchemeMPL, Coin, G2Element, PrivateKey
from chia_rs.sized_bytes import bytes32
from chia_rs.sized_ints import uint64
from conftest import delegated, fund, genesis_challenge, is_spent, push, simulate, unspent

from pqchip import puzzles
from pqchip.keys import CounterStore, ShrincsKey
from pqchip.sphincs_minus import SphincsMinusKey, guard_cost
from pqchip.spend import p2_message, p2_spend, p2_solution

DESTINATION = bytes32(b"\x11" * 32)
SUCCESS = MempoolInclusionStatus.SUCCESS


def pay(coin: Coin, puzzle_hash: bytes32 = DESTINATION) -> Program:
    return delegated([CreateCoin(puzzle_hash, uint64(coin.amount)).to_program()])


def test_stateful_spend(key: ShrincsKey, store: CounterStore) -> None:
    async def scenario(sim: SpendSim, client: SimClient) -> None:
        genesis = genesis_challenge(sim)
        puzzle_hash = puzzles.p2_pq(key.verifier, genesis, key.public_key).get_tree_hash()
        coin = await fund(sim, client, puzzle_hash)

        signature = key.sign_stateful(p2_message(pay(coin), coin.name(), genesis), store)
        assert len(signature) == 548

        result = await push(sim, client, [p2_spend(coin, key.verifier, genesis, key.public_key, signature, pay(coin))])
        assert result == (SUCCESS, None)
        assert await is_spent(client, coin)
        assert [created.amount for created in await unspent(client, DESTINATION)] == [coin.amount]

    simulate(scenario)


def test_stateless_spend(key: ShrincsKey) -> None:
    async def scenario(sim: SpendSim, client: SimClient) -> None:
        genesis = genesis_challenge(sim)
        puzzle_hash = puzzles.p2_pq(key.verifier, genesis, key.public_key).get_tree_hash()
        coin = await fund(sim, client, puzzle_hash)

        signature = key.sign_stateless(p2_message(pay(coin), coin.name(), genesis))
        assert len(signature) == 5777

        result = await push(sim, client, [p2_spend(coin, key.verifier, genesis, key.public_key, signature, pay(coin))])
        assert result == (SUCCESS, None)
        assert await is_spent(client, coin)

    simulate(scenario)


def test_counters_advance_and_are_never_reused(key: ShrincsKey, store: CounterStore) -> None:
    message = bytes32(b"\x22" * 32)
    sizes = [len(key.sign_stateful(message, store)) for _ in range(3)]
    assert sizes == [548, 564, 580]

    # A new store over the same file, as after a restart, carries on from the next counter.
    assert CounterStore(store.path).reserve(key.public_key) == 3


def test_forgeries_are_rejected(key: ShrincsKey, other_key: ShrincsKey) -> None:
    async def scenario(sim: SpendSim, client: SimClient) -> None:
        genesis = genesis_challenge(sim)
        puzzle = puzzles.p2_pq(key.verifier, genesis, key.public_key)
        coin = await fund(sim, client, puzzle.get_tree_hash())
        second_coin = await fund(sim, client, puzzle.get_tree_hash())
        assert coin != second_coin

        signature = key.sign_with_counter(p2_message(pay(coin), coin.name(), genesis), 0)
        theft = pay(coin, bytes32(b"\x66" * 32))

        async def rejected(target: Coin, solution: Program) -> bool:
            status, _ = await push(sim, client, [make_spend(target, puzzle, solution)])
            return status == MempoolInclusionStatus.FAILED and not await is_spent(client, target)

        # A different delegated puzzle than the one that was signed.
        assert await rejected(coin, p2_solution(coin.name(), signature, theft))

        # The signature replayed for another coin of the same key, whether the solution names the
        # coin that was signed (which isn't the one being spent) or the one being spent.
        assert await rejected(second_coin, p2_solution(coin.name(), signature, pay(coin)))
        assert await rejected(second_coin, p2_solution(second_coin.name(), signature, pay(coin)))

        # A signature for another network.
        other_network = bytes32(b"\x77" * 32)
        foreign = key.sign_with_counter(p2_message(pay(coin), coin.name(), other_network), 1)
        assert await rejected(coin, p2_solution(coin.name(), foreign, pay(coin)))

        # A signature by another key, and no signature.
        stranger = other_key.sign_with_counter(p2_message(theft, coin.name(), genesis), 0)
        assert await rejected(coin, p2_solution(coin.name(), stranger, theft))
        assert await rejected(coin, p2_solution(coin.name(), b"", theft))

        # After all of that, the signature still spends the coin it was made for.
        result = await push(sim, client, [p2_spend(coin, key.verifier, genesis, key.public_key, signature, pay(coin))])
        assert result == (SUCCESS, None)

    simulate(scenario)


def test_signed_conditions_can_tie_spends_together(key: ShrincsKey, other_key: ShrincsKey) -> None:
    """A SHRINCS signature isn't aggregated with the others of its spend bundle, so anyone can take
    a spend out of the bundle. Spends that must happen together have to say so in what's signed."""

    async def scenario(sim: SpendSim, client: SimClient) -> None:
        genesis = genesis_challenge(sim)
        first = await fund(sim, client, puzzles.p2_pq(key.verifier, genesis, key.public_key).get_tree_hash())
        second_puzzle = puzzles.p2_pq(other_key.verifier, genesis, other_key.public_key)
        second = await fund(sim, client, second_puzzle.get_tree_hash())

        tied = delegated(
            [
                CreateCoin(DESTINATION, uint64(first.amount)).to_program(),
                AssertConcurrentSpend(second.name()).to_program(),
            ]
        )
        first_spend = p2_spend(
            first,
            key.verifier,
            genesis,
            key.public_key,
            key.sign_with_counter(p2_message(tied, first.name(), genesis), 0),
            tied,
        )
        second_spend = p2_spend(
            second,
            other_key.verifier,
            genesis,
            other_key.public_key,
            other_key.sign_with_counter(p2_message(pay(second), second.name(), genesis), 0),
            pay(second),
        )

        status, _ = await push(sim, client, [first_spend])
        assert status == MempoolInclusionStatus.FAILED

        assert await push(sim, client, [first_spend, second_spend]) == (SUCCESS, None)
        assert await is_spent(client, first) and await is_spent(client, second)

    simulate(scenario)


def test_hybrid_needs_both_signatures(key: ShrincsKey) -> None:
    async def scenario(sim: SpendSim, client: SimClient) -> None:
        genesis = genesis_challenge(sim)
        bls_secret_key = PrivateKey.from_bytes(bytes32(b"\x01" * 32))
        bls_public_key = bls_secret_key.get_g1()
        puzzle = puzzles.p2_hybrid(key.verifier, genesis, bytes(bls_public_key), key.public_key)
        coin = await fund(sim, client, puzzle.get_tree_hash())

        shrincs_signature = key.sign_with_counter(p2_message(pay(coin), coin.name(), genesis), 0)
        bls_signature = AugSchemeMPL.sign(
            bls_secret_key, pay(coin).get_tree_hash() + coin.name() + sim.defaults.AGG_SIG_ME_ADDITIONAL_DATA
        )
        spend = make_spend(coin, puzzle, p2_solution(coin.name(), shrincs_signature, pay(coin)))
        without_shrincs = make_spend(coin, puzzle, p2_solution(coin.name(), b"", pay(coin)))

        async def rejected(spends: list, signature: G2Element) -> bool:
            status, _ = await push(sim, client, spends, signature)
            return status == MempoolInclusionStatus.FAILED and not await is_spent(client, coin)

        # Only the SHRINCS signature, and only the BLS signature.
        assert await rejected([spend], G2Element())
        assert await rejected([without_shrincs], bls_signature)

        assert await push(sim, client, [spend], bls_signature) == (SUCCESS, None)
        assert await is_spent(client, coin)

    simulate(scenario)


def test_sphincs_minus_spend(sphincs_key: SphincsMinusKey, key: ShrincsKey) -> None:
    """The same puzzle with the verifier of the SPHINCS- profile. Under today's rules that verifier
    runs inside a softfork guard, so its signature is `(cost . signature)`, where the cost has to be
    exact."""

    async def scenario(sim: SpendSim, client: SimClient) -> None:
        genesis = genesis_challenge(sim)
        puzzle = puzzles.p2_pq(sphincs_key.verifier, genesis, sphincs_key.public_key)
        coin = await fund(sim, client, puzzle.get_tree_hash())

        message = p2_message(pay(coin), coin.name(), genesis)
        theft = pay(coin, bytes32(b"\x66" * 32))
        signature, theft_signature = sphincs_key.sign_raw(message, p2_message(theft, coin.name(), genesis))
        assert len(signature) == 3688
        cost = guard_cost(sphincs_key.public_key, message, signature)

        async def rejected(signature: Program, delegated_puzzle: Program) -> bool:
            solution = p2_solution(coin.name(), signature, delegated_puzzle)
            status, _ = await push(sim, client, [make_spend(coin, puzzle, solution)])
            return status == MempoolInclusionStatus.FAILED and not await is_spent(client, coin)

        # A declared cost that's off by one either way.
        assert await rejected(Program.to((cost + 1, signature)), pay(coin))
        assert await rejected(Program.to((cost - 1, signature)), pay(coin))

        # A signature of a different delegated puzzle, and a SHRINCS signature by another key.
        assert await rejected(Program.to((cost, signature)), theft)
        shrincs_signature = key.sign_with_counter(message, 0)
        assert await rejected(Program.to((cost, shrincs_signature)), pay(coin))

        # The other signature is valid for the theft, but only with the theft's own cost; a SPHINCS-
        # signature is no more reusable than a SHRINCS one.
        theft_cost = guard_cost(sphincs_key.public_key, p2_message(theft, coin.name(), genesis), theft_signature)
        assert await rejected(Program.to((theft_cost, theft_signature)), pay(coin))

        signed = Program.to((cost, signature))
        spend = p2_spend(coin, sphincs_key.verifier, genesis, sphincs_key.public_key, signed, pay(coin))
        result = await push(sim, client, [spend])
        assert result == (SUCCESS, None)
        assert await is_spent(client, coin)

    simulate(scenario)


def test_the_verifier_must_return_nil(key: ShrincsKey) -> None:
    """`p2_pq` refuses anything but nil from its verifier. It also shows why wallets only accept the
    verifiers of profiles they know: a verifier that returns nil for anything makes a coin that
    anyone can spend."""
    genesis = bytes32(b"\x01" * 32)
    coin_id = bytes32(b"\x02" * 32)
    solution = p2_solution(coin_id, b"", delegated([CreateCoin(DESTINATION, uint64(1)).to_program()]))

    returns_one = Program.to((1, 1))
    with pytest.raises(ValueError):
        puzzles.p2_pq(returns_one, genesis, key.public_key).run(solution)

    accepts_anything = Program.to((1, None))
    conditions = puzzles.p2_pq(accepts_anything, genesis, key.public_key).run(solution)
    assert conditions.first() == Program.to([70, coin_id])
