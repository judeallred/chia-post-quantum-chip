from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from chia._tests.util.spend_sim import SimClient, SpendSim, sim_and_client
from chia.types.blockchain_format.program import Program
from chia.types.mempool_inclusion_status import MempoolInclusionStatus
from chia.util.errors import Err
from chia_rs import Coin, CoinSpend, G2Element, SpendBundle
from chia_rs.sized_bytes import bytes32

from pqchip.keys import CounterStore, ShrincsKey
from pqchip.sphincs_minus import SphincsMinusKey

MASTER_SEED = hashlib.sha512(b"chia-post-quantum-chip test seed, which is public").digest()

Scenario = Callable[[SpendSim, SimClient], Awaitable[Any]]


def simulate(scenario: Scenario) -> Any:
    """Runs a scenario against a new simulated blockchain."""

    async def run() -> Any:
        async with sim_and_client() as (sim, client):
            return await scenario(sim, client)

    return asyncio.run(run())


def genesis_challenge(sim: SpendSim) -> bytes32:
    """What the puzzles are curried with: the data that `AGG_SIG_ME` adds on this network, which
    is the genesis challenge on mainnet."""
    return bytes32(sim.defaults.AGG_SIG_ME_ADDITIONAL_DATA)


async def fund(sim: SpendSim, client: SimClient, puzzle_hash: bytes32) -> Coin:
    """Farms a block to the puzzle hash, and returns the pool reward of that block."""
    await sim.farm_block(puzzle_hash)
    records = await client.get_coin_records_by_puzzle_hash(puzzle_hash, include_spent_coins=False)
    newest = max(record.confirmed_block_index for record in records)
    return max(
        (record.coin for record in records if record.confirmed_block_index == newest),
        key=lambda coin: coin.amount,
    )


async def push(
    sim: SpendSim,
    client: SimClient,
    spends: list[CoinSpend],
    signature: G2Element = G2Element(),
) -> tuple[MempoolInclusionStatus, Err | None]:
    """Submits the spends to the mempool, and farms a block if they're accepted."""
    result = await client.push_tx(SpendBundle(spends, signature))
    if result[0] == MempoolInclusionStatus.SUCCESS:
        await sim.farm_block()
    return result


async def is_spent(client: SimClient, coin: Coin) -> bool:
    record = await client.get_coin_record_by_name(coin.name())
    assert record is not None
    return bool(record.spent)


async def unspent(client: SimClient, puzzle_hash: bytes32) -> list[Coin]:
    records = await client.get_coin_records_by_puzzle_hash(puzzle_hash, include_spent_coins=False)
    return [record.coin for record in records]


def delegated(conditions: list[Any]) -> Program:
    """A delegated puzzle that returns the conditions, which is run with a nil solution."""
    return Program.to((1, conditions))


@pytest.fixture(scope="session")
def key() -> ShrincsKey:
    return ShrincsKey.derive(MASTER_SEED, 0, 0)


@pytest.fixture(scope="session")
def other_key() -> ShrincsKey:
    return ShrincsKey.derive(MASTER_SEED, 0, 1)


@pytest.fixture(scope="session")
def sphincs_key() -> SphincsMinusKey:
    return SphincsMinusKey.derive(MASTER_SEED, 0, 0)


@pytest.fixture
def store(tmp_path: Path) -> CounterStore:
    return CounterStore(tmp_path / "counters.json")

