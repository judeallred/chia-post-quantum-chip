"""The key derivation of the CHIP, for both profiles, on the vectors that it gives."""

from __future__ import annotations

from chia.util.bech32m import encode_puzzle_hash
from chia.util.keychain import mnemonic_to_seed
from chia_rs.sized_bytes import bytes32

from pqchip import puzzles
from pqchip.keys import ShrincsKey, derive_seed
from pqchip.sphincs_minus import SphincsMinusKey
from pqchip.sphincs_minus import derive_seed as derive_sphincs_minus_seed

MNEMONIC = "abandon " * 23 + "art"
MAINNET_GENESIS_CHALLENGE = bytes32.fromhex("ccd5bb71183532bff220ba46c268991a3ff07eb358e8255a65c30a2dce0e5fbb")

VECTORS = [
    (
        0,
        "7ea99cc3dd57fc558cadba402d643974f75b43ea36ed0f59fd0363ff46436b0d3665fe23dc738c5701b8846988cd513f",
        "3665fe23dc738c5701b8846988cd513f43dc259eccf38e1d95372ae9c8222f9c9dd033ce25bc7ea3b5d111190532d54d",
        "xch1j0fuyhtad63fld3rr7y9p0hejtlt96c0c2m3cq9hn86jt5fdlwxs04tzrh",
    ),
    (
        1,
        "db514156fbdc10ff7c766b746131eb26aff0da5c7e9187b23319aab68e2dc674097d76f39a28a66dc88780c65687a5f5",
        "097d76f39a28a66dc88780c65687a5f5df55fba3916ae653d77c6383e835c25b3daff9d091bb3d356067d4ed1ea2333a",
        "xch18qhjrhuxqce30fp8g77pr9c5ljhk8s2qeu60xx9nrsy0jv7spmlqhyq6aa",
    ),
]

SPHINCS_MINUS_VECTORS = [
    (
        0,
        "ec3b85be72daca38852d4c823b5a7998cf4413785b02461561bc001fc2694125",
        "ff79b464cf1a5fb0366174a4f3e15c61784f2699e49d98991b509f110539ac35",
        "xch1tu684ejaec09eq289j84yt3fjsxfk9kpvyyxjzxjxaluf0htl6xs709g0v",
    ),
    (
        1,
        "6fceeb6c46c79f908b7c54475293ee58c991c20a1f4dd73df3cdcf2820d1bec8",
        "2db9ba82f93c517027988b902c75dc354856c877e0366c1a7839129f57f3109a",
        "xch1r6cvevjxkrgymc7t39j5twxelur2a2trg82y86afhv7tf54km85sagfqfv",
    ),
]


def test_derivation_vectors() -> None:
    master_seed = mnemonic_to_seed(MNEMONIC)

    for index, seed, public_key, address in VECTORS:
        assert derive_seed(master_seed, 0, index).hex() == seed
        key = ShrincsKey.from_seed(bytes.fromhex(seed))
        assert key.public_key.hex() == public_key
        puzzle_hash = puzzles.p2_pq(key.verifier, MAINNET_GENESIS_CHALLENGE, key.public_key).get_tree_hash()
        assert encode_puzzle_hash(puzzle_hash, "xch") == address


def test_sphincs_minus_derivation_vectors() -> None:
    master_seed = mnemonic_to_seed(MNEMONIC)

    for index, seed, public_key, address in SPHINCS_MINUS_VECTORS:
        assert derive_sphincs_minus_seed(master_seed, 0, index).hex() == seed
        key = SphincsMinusKey.from_seed(bytes.fromhex(seed))
        assert key.public_key.hex() == public_key
        puzzle_hash = puzzles.p2_pq(key.verifier, MAINNET_GENESIS_CHALLENGE, key.public_key).get_tree_hash()
        assert encode_puzzle_hash(puzzle_hash, "xch") == address


def test_profiles_have_independent_keys() -> None:
    """Each profile has its own label, so the keys of one index are unrelated across profiles."""
    master_seed = mnemonic_to_seed(MNEMONIC)
    assert derive_seed(master_seed, 0, 0)[:32] != derive_sphincs_minus_seed(master_seed, 0, 0)


def test_accounts_and_indexes_are_independent() -> None:
    master_seed = mnemonic_to_seed(MNEMONIC)
    seeds = {derive_seed(master_seed, account, index) for account in range(3) for index in range(3)}
    assert len(seeds) == 9
