"""The reference models of the consensus CHIP: plots that commit to a SHRINCS farmer key, plots
of today that move to one, the one signature of a block, and the delay function's interface."""

from __future__ import annotations

import time

from chia._tests.util.spend_sim import SimClient, SpendSim
from chia.types.blockchain_format.program import Program
from chia.types.blockchain_format.proof_of_space import generate_plot_public_key
from chia.types.coin_spend import make_spend
from chia.types.mempool_inclusion_status import MempoolInclusionStatus
from chia_rs import AugSchemeMPL, PrivateKey
from chia_rs.sized_bytes import bytes32

from conftest import fund, push, simulate

from pqchip import delay, puzzles
from pqchip.consensus import (
    NewPlotAuthorization,
    RegisteredPlotAuthorization,
    Registration,
    Registry,
    block_message,
    farmer_commitment,
    opens_plot_key,
    plot_group_id,
)
from pqchip.keys import ShrincsKey

GENESIS = bytes32(b"\x07" * 32)
CONTRACT = bytes32(b"\x08" * 32)
GROUP_ORDER = 0x73EDA753299D7D483339D80809A1D80553BDA402FFFE5BFEFFFFFFFF00000001


def bls_key(index: int) -> PrivateKey:
    return AugSchemeMPL.key_gen(bytes([index]) * 32)


def message(tag: int = 1) -> bytes32:
    return block_message(bytes32(bytes([tag]) * 32), bytes32(b"\x02" * 32), GENESIS)


def test_new_plot_is_bound_to_its_farmer_key(key: ShrincsKey, other_key: ShrincsKey) -> None:
    group_id = plot_group_id(2, farmer_commitment(key.public_key), CONTRACT)
    signed = NewPlotAuthorization(key.public_key, key.sign_with_counter(message(), 0))
    assert signed.is_valid(group_id, 2, CONTRACT, message())

    # Another block, another pool contract and another strength each need their own plots or signature.
    assert not signed.is_valid(group_id, 2, CONTRACT, message(3))
    assert not signed.is_valid(group_id, 2, bytes32(b"\x09" * 32), message())
    assert not signed.is_valid(group_id, 3, CONTRACT, message())

    # Somebody who has a copy of the proof of space, but not the farmer's key, can't sign the block.
    thief = NewPlotAuthorization(other_key.public_key, other_key.sign_with_counter(message(), 0))
    assert not thief.is_valid(group_id, 2, CONTRACT, message())


def test_block_message_covers_both_foliage_hashes() -> None:
    data, transactions = bytes32(b"\x01" * 32), bytes32(b"\x02" * 32)
    messages = {
        block_message(data, transactions, GENESIS),
        block_message(data, None, GENESIS),
        block_message(transactions, data, GENESIS),
        block_message(data, transactions, bytes32(b"\x00" * 32)),
    }
    assert len(messages) == 4


def test_plot_key_with_taproot_commits_to_the_farmer_key() -> None:
    local, farmer, attacker = bls_key(1), bls_key(2), bls_key(3)
    plot_key = generate_plot_public_key(local.get_g1(), farmer.get_g1(), include_taproot=True)
    assert opens_plot_key(plot_key, local.get_g1(), farmer.get_g1())
    assert not opens_plot_key(plot_key, farmer.get_g1(), local.get_g1())

    # Without the taproot key a plot key is only a sum. Somebody who knows its secret key, as an
    # attacker with a quantum computer would, can open it to a farmer key of their own.
    plain = generate_plot_public_key(local.get_g1(), farmer.get_g1())
    plot_secret = (int.from_bytes(bytes(local), "big") + int.from_bytes(bytes(farmer), "big")) % GROUP_ORDER
    forged_local = (plot_secret - int.from_bytes(bytes(attacker), "big")) % GROUP_ORDER
    forged_local_key = PrivateKey.from_bytes(forged_local.to_bytes(32, "big")).get_g1()
    assert generate_plot_public_key(forged_local_key, attacker.get_g1()) == plain

    # The same opening doesn't work on the plot key with a taproot key, because the taproot key
    # changes with the keys that it's opened to.
    with_taproot_secret = (plot_secret + int.from_bytes(bytes(_taproot(local, farmer)), "big")) % GROUP_ORDER
    forged_local = (with_taproot_secret - int.from_bytes(bytes(attacker), "big")) % GROUP_ORDER
    forged_local_key = PrivateKey.from_bytes(forged_local.to_bytes(32, "big")).get_g1()
    assert forged_local_key + attacker.get_g1() == plot_key
    assert not opens_plot_key(plot_key, forged_local_key, attacker.get_g1())


def _taproot(local: PrivateKey, farmer: PrivateKey) -> PrivateKey:
    from chia.types.blockchain_format.proof_of_space import generate_taproot_sk

    return generate_taproot_sk(local.get_g1(), farmer.get_g1())


def test_registered_plot(key: ShrincsKey, other_key: ShrincsKey) -> None:
    local, farmer, intruder = bls_key(1), bls_key(2), bls_key(10)
    plot_key = generate_plot_public_key(local.get_g1(), farmer.get_g1(), include_taproot=True)

    async def register(sim: SpendSim, client: SimClient) -> Registry:
        registry = Registry()

        async def spend(signer: PrivateKey, named: PrivateKey, shrincs_key: ShrincsKey) -> bool:
            """Spends a registration coin of `named` with the signature of `signer`, and adds
            the registration to the registry if the blockchain takes the spend."""
            commitment = farmer_commitment(shrincs_key.public_key)
            puzzle = puzzles.farmer_registration(bytes(named.get_g1()), commitment)
            coin = await fund(sim, client, puzzle.get_tree_hash())
            coin_spend = make_spend(coin, puzzle, Program.to(None))
            signature = AugSchemeMPL.sign(signer, commitment + coin.name() + sim.defaults.AGG_SIG_ME_ADDITIONAL_DATA)
            status, _ = await push(sim, client, [coin_spend], signature)
            if status != MempoolInclusionStatus.SUCCESS:
                return False
            registration = Registration.from_spend(coin_spend)
            assert registration is not None
            return registry.add(registration)

        assert await spend(farmer, farmer, key)
        assert await spend(intruder, intruder, other_key)
        for index in range(11, 23):
            assert await spend(bls_key(index), bls_key(index), other_key)

        # A registration takes the signature of the farmer key that it names, and the first one counts.
        assert not await spend(intruder, bls_key(3), other_key)
        assert not await spend(farmer, farmer, other_key)
        assert len(registry.registrations) == 14
        return registry

    registry = simulate(register)
    root = registry.root()
    for registered in registry.registrations.values():
        assert registry.proof(registered.farmer_public_key).root(registered.leaf()) == root

    proof = registry.proof(farmer.get_g1())
    signature = key.sign_with_counter(message(), 0)
    block = RegisteredPlotAuthorization(local.get_g1(), farmer.get_g1(), key.public_key, proof, signature)
    assert block.is_valid(plot_key, root, message())
    assert not block.is_valid(plot_key, root, message(3))
    assert not block.is_valid(plot_key, bytes32(b"\x01" * 32), message())

    # A plot of another farmer, who didn't register, can't be farmed with this registration.
    other_plot = generate_plot_public_key(local.get_g1(), bls_key(6).get_g1(), include_taproot=True)
    assert not block.is_valid(other_plot, root, message())

    # A registered farmer can't sign for the plot of another registered farmer.
    intruding = RegisteredPlotAuthorization(
        local.get_g1(),
        intruder.get_g1(),
        other_key.public_key,
        registry.proof(intruder.get_g1()),
        other_key.sign_with_counter(message(), 0),
    )
    assert not intruding.is_valid(plot_key, root, message())

    # The SHRINCS key of the registration is the only one that signs.
    wrong_key = RegisteredPlotAuthorization(
        local.get_g1(), farmer.get_g1(), other_key.public_key, proof, other_key.sign_with_counter(message(), 1)
    )
    assert not wrong_key.is_valid(plot_key, root, message())


def test_delay_function_has_one_output_and_is_quick_to_check() -> None:
    start = (3, 5)
    result = delay.evaluate(start, iterations=1000, interval=128)
    assert len(result.checkpoints) == 8
    assert delay.verify(start, result)
    assert delay.verify(start, result, workers=4)
    assert delay.evaluate(start, 1000, 128) == result

    # Any other output, or any other checkpoint on the way, is rejected.
    x, y = result.output
    wrong_output = delay.DelayOutput(1000, 128, [*result.checkpoints[:-1], (x, (y + 1) % delay.P)])
    assert not delay.verify(start, wrong_output)
    wrong_checkpoint = delay.DelayOutput(1000, 128, [(1, 1), *result.checkpoints[1:]])
    assert not delay.verify(start, wrong_checkpoint)
    assert not delay.verify((3, 6), result)
    assert not delay.verify(start, delay.DelayOutput(1000, 128, result.checkpoints[:-1]))

    # Checking is much less work than evaluating.
    started = time.perf_counter()
    delay.evaluate(start, 1000, 128)
    evaluating = time.perf_counter() - started
    started = time.perf_counter()
    delay.verify(start, result)
    checking = time.perf_counter() - started
    assert checking * 10 < evaluating
