"""Writes signed spend bundles for `poc/costs_hf2.py`, which measures them as the mempool does under
today's rules and under hard fork 2.

Run it with `python poc/hf2_spends.py <out.json>`. The two steps are separate because the release
of chia-blockchain that the tests use (2.7.6, chia_rs 0.48) doesn't have the cost rules of hard
fork 2, which need chia_rs 0.55."""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Callable
from pathlib import Path

from chia.types.blockchain_format.program import Program
from chia.wallet.puzzles.p2_delegated_puzzle_or_hidden_puzzle import (
    puzzle_for_synthetic_public_key,
    solution_for_delegated_puzzle,
)
from chia.types.coin_spend import make_spend
from chia_rs import AugSchemeMPL, Coin, G2Element, PrivateKey, SpendBundle
from chia_rs.sized_bytes import bytes32
from chia_rs.sized_ints import uint64

from pqchip import puzzles
from pqchip.keys import ShrincsKey, derive_seed
from pqchip.puzzles import ROOT
from pqchip.spend import p2_message, p2_solution
from pqchip.sphincs_minus import SphincsMinusKey

GENESIS = bytes32.fromhex("ccd5bb71183532bff220ba46c268991a3ff07eb358e8255a65c30a2dce0e5fbb")
DESTINATION = bytes32(b"\x11" * 32)
AMOUNT = uint64(1_000_000)


def legacy(name: str) -> Program:
    """A puzzle as the CHIP's first draft had it, with the SHRINCS verifier compiled in."""
    program = Program.fromhex((ROOT / "poc" / "legacy" / f"{name}.rue.hex").read_text().strip())
    assert program.get_tree_hash().hex() == (ROOT / "poc" / "legacy" / f"{name}.rue.hash").read_text().strip()
    return program


def legacy_p2_shrincs(public_key: bytes) -> Program:
    return legacy("p2_shrincs").curry(GENESIS, public_key)


def coin(puzzle: Program, n: int) -> Coin:
    return Coin(bytes32(hashlib.sha256(b"parent %d" % n).digest()), puzzle.get_tree_hash(), AMOUNT)


def delegated(c: Coin, others: list[Coin]) -> Program:
    conditions = [[51, DESTINATION, c.amount]] + [[64, other.name()] for other in others]
    return Program.to((1, conditions))


def pq_bundle(signers: list[tuple[Program, Callable[[bytes32], object]]]) -> SpendBundle:
    """One coin for each (puzzle, sign) pair, each signing its own payment and asserting the
    others. Each pair is a different address, so a different key: two signatures of one key with
    one counter would break the key."""
    coins = [coin(puzzle, n) for n, (puzzle, _) in enumerate(signers)]
    spends = []
    for c, (puzzle, sign) in zip(coins, signers):
        delegated_puzzle = delegated(c, [other for other in coins if other != c])
        signature = sign(p2_message(delegated_puzzle, c.name(), GENESIS))
        spends.append(make_spend(c, puzzle, p2_solution(c.name(), signature, delegated_puzzle)))
    return SpendBundle(spends, G2Element())


BLS_SECRET_KEY = PrivateKey.from_bytes(bytes32(b"\x02" * 32))


def plain_and_hybrid(plain: Program, hybrid: Program, sign_plain, sign_hybrid) -> SpendBundle:
    """A coin of the plain puzzle and a coin of the hybrid puzzle of one profile, in one bundle."""
    coins = [coin(plain, 0), coin(hybrid, 1)]
    spends, bls_signatures = [], []
    for c, puzzle, sign in zip(coins, (plain, hybrid), (sign_plain, sign_hybrid)):
        delegated_puzzle = delegated(c, [other for other in coins if other != c])
        signature = sign(p2_message(delegated_puzzle, c.name(), GENESIS))
        spends.append(make_spend(c, puzzle, p2_solution(c.name(), signature, delegated_puzzle)))
        if puzzle is hybrid:
            bls_signatures.append(
                AugSchemeMPL.sign(BLS_SECRET_KEY, delegated_puzzle.get_tree_hash() + c.name() + GENESIS)
            )
    return SpendBundle(spends, AugSchemeMPL.aggregate(bls_signatures))


def hybrid_alone(hybrid: Program, sign) -> SpendBundle:
    c = coin(hybrid, 1)
    delegated_puzzle = delegated(c, [])
    signature = sign(p2_message(delegated_puzzle, c.name(), GENESIS))
    bls_signature = AugSchemeMPL.sign(BLS_SECRET_KEY, delegated_puzzle.get_tree_hash() + c.name() + GENESIS)
    return SpendBundle([make_spend(c, hybrid, p2_solution(c.name(), signature, delegated_puzzle))], bls_signature)


def bls_bundle(count: int) -> SpendBundle:
    secret_key = PrivateKey.from_bytes(bytes32(b"\x01" * 32))
    puzzle = puzzle_for_synthetic_public_key(secret_key.get_g1())
    coins = [coin(puzzle, n) for n in range(count)]
    spends, signatures = [], []
    for c in coins:
        delegated_puzzle = delegated(c, [other for other in coins if other != c])
        spends.append(make_spend(c, puzzle, solution_for_delegated_puzzle(delegated_puzzle, Program.to(0))))
        signatures.append(AugSchemeMPL.sign(secret_key, delegated_puzzle.get_tree_hash() + c.name() + GENESIS))
    return SpendBundle(spends, AugSchemeMPL.aggregate(signatures))


def main() -> None:
    master_seed = hashlib.sha512(b"chia-post-quantum-chip cost measurements").digest()
    keys = [ShrincsKey.from_seed(derive_seed(master_seed, 0, index)) for index in (0, 1)]
    sphincs_keys = [SphincsMinusKey.derive(master_seed, 0, index) for index in (0, 1)]

    def shrincs(sign: Callable[[ShrincsKey], Callable[[bytes32], object]], count: int) -> SpendBundle:
        return pq_bundle([(puzzles.p2_pq(k.verifier, GENESIS, k.public_key), sign(k)) for k in keys[:count]])

    bundles = {}
    for count in (1, 2):
        bundles[f"Standard puzzle (BLS), {count} coin"] = bls_bundle(count)
        bundles[f"`p2_pq`, SHRINCS, counter 0, {count} coin"] = shrincs(
            lambda k: lambda m: k.sign_with_counter(m, 0), count
        )
        bundles[f"`p2_pq`, SHRINCS, counter 255, {count} coin"] = shrincs(
            lambda k: lambda m: k.sign_with_counter(m, 255), count
        )
        bundles[f"`p2_pq`, SHRINCS, stateless, {count} coin"] = shrincs(lambda k: k.sign_stateless, count)
        bundles[f"`p2_pq`, SPHINCS-, {count} coin"] = pq_bundle(
            [(puzzles.p2_pq(k.verifier, GENESIS, k.public_key), k.sign) for k in sphincs_keys[:count]]
        )
        bundles[f"first draft's `p2_shrincs`, counter 0, {count} coin"] = pq_bundle(
            [(legacy_p2_shrincs(k.public_key), lambda m, k=k: k.sign_with_counter(m, 0)) for k in keys[:count]]
        )
    # Different puzzles of one profile: does a bundle pay for the verifier once?
    bls_public_key = bytes(BLS_SECRET_KEY.get_g1())
    first, second = keys
    sign_first = lambda m: first.sign_with_counter(m, 0)  # noqa: E731
    sign_second = lambda m: second.sign_with_counter(m, 0)  # noqa: E731
    generic_plain = puzzles.p2_pq(first.verifier, GENESIS, first.public_key)
    generic_hybrid = puzzles.p2_hybrid(second.verifier, GENESIS, bls_public_key, second.public_key)
    draft_plain = legacy_p2_shrincs(first.public_key)
    draft_hybrid = legacy("p2_hybrid").curry(GENESIS, bls_public_key, second.public_key)
    for name, plain, hybrid in (
        ("`p2_pq`", generic_plain, generic_hybrid),
        ("first draft's `p2_shrincs`", draft_plain, draft_hybrid),
    ):
        bundles[f"{name} hybrid, SHRINCS, counter 0, alone"] = hybrid_alone(hybrid, sign_second)
        bundles[f"{name} and its hybrid, SHRINCS, counter 0, together"] = plain_and_hybrid(
            plain, hybrid, sign_first, sign_second
        )

    Path(sys.argv[1]).write_text(json.dumps({name: bytes(bundle).hex() for name, bundle in bundles.items()}, indent=1))


if __name__ == "__main__":
    main()
