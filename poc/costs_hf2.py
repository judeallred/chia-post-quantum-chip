"""Measures the spend bundles that `poc/hf2_spends.py` writes, as the mempool validates them, under
today's rules and under hard fork 2.

usage: python poc/costs_hf2.py <spends.json> <chia-blockchain checkout>

It needs chia_rs 0.55 or later, in a venv of its own, and a checkout of chia-blockchain whose
`chia/consensus/default_constants.py` matches it; hard fork 2 isn't scheduled on mainnet, so its
height is set to 0, as chia-blockchain's tests do."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import types
from pathlib import Path

from chia_rs import MEMPOOL_MODE, SpendBundle, get_flags_for_height_and_constants, validate_clvm_and_signature
from chia_rs.sized_bytes import bytes32
from chia_rs.sized_ints import uint32

TODAY_HEIGHT = 9_000_000


def default_constants(checkout: Path):
    # default_constants.py imports chia.util.hash for one function.
    hash_module = types.ModuleType("chia.util.hash")
    hash_module.std_hash = lambda data: bytes32(hashlib.sha256(bytes(data)).digest())
    for name in ("chia", "chia.util"):
        sys.modules.setdefault(name, types.ModuleType(name))
    sys.modules["chia.util.hash"] = hash_module
    spec = importlib.util.spec_from_file_location("default_constants", checkout / "chia/consensus/default_constants.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.DEFAULT_CONSTANTS


def cost(bundle: SpendBundle, constants, height: int) -> int:
    flags = get_flags_for_height_and_constants(height, constants) | MEMPOOL_MODE
    conditions, _, _ = validate_clvm_and_signature(bundle, constants.MAX_BLOCK_COST_CLVM // 2, constants, flags)
    return conditions.cost


def main() -> None:
    bundles = {
        name: SpendBundle.from_bytes(bytes.fromhex(blob))
        for name, blob in json.loads(Path(sys.argv[1]).read_text()).items()
    }
    today = default_constants(Path(sys.argv[2]))
    hard_fork_2 = today.replace(HARD_FORK2_HEIGHT=uint32(0))
    print("| Spend bundle | Today | Hard fork 2 |")
    print("| --- | ---: | ---: |")
    for name, bundle in bundles.items():
        print(f"| {name} | {cost(bundle, today, TODAY_HEIGHT):,} | {cost(bundle, hard_fork_2, 1):,} |")


if __name__ == "__main__":
    main()
