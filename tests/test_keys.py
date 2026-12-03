"""The key derivation of the CHIP, on the vectors that it gives."""

from __future__ import annotations

from chia.util.bech32m import encode_puzzle_hash
from chia.util.keychain import mnemonic_to_seed
from chia_rs.sized_bytes import bytes32

from pqchip import puzzles
from pqchip.keys import ShrincsKey, derive_seed

MNEMONIC = "abandon " * 23 + "art"
MAINNET_GENESIS_CHALLENGE = bytes32.fromhex("ccd5bb71183532bff220ba46c268991a3ff07eb358e8255a65c30a2dce0e5fbb")

VECTORS = [
    (
        0,
        "7ea99cc3dd57fc558cadba402d643974f75b43ea36ed0f59fd0363ff46436b0d3665fe23dc738c5701b8846988cd513f",
        "3665fe23dc738c5701b8846988cd513f43dc259eccf38e1d95372ae9c8222f9c9dd033ce25bc7ea3b5d111190532d54d",
        "xch1nd8qm6g0ces9lwawdc6ffpsu0fmrrkdgldq70muam0ggdgxjyj9qzdxmuh",
    ),
    (
        1,
        "db514156fbdc10ff7c766b746131eb26aff0da5c7e9187b23319aab68e2dc674097d76f39a28a66dc88780c65687a5f5",
        "097d76f39a28a66dc88780c65687a5f5df55fba3916ae653d77c6383e835c25b3daff9d091bb3d356067d4ed1ea2333a",
        "xch1v7f8mvnlnml7jk9la6txc69acjkyamyd6v63djvznkmgeq5r6rjstwf4as",
    ),
]


def test_derivation_vectors() -> None:
    master_seed = mnemonic_to_seed(MNEMONIC)

    for index, seed, public_key, address in VECTORS:
        assert derive_seed(master_seed, 0, index).hex() == seed
        key = ShrincsKey.from_seed(bytes.fromhex(seed))
        assert key.public_key.hex() == public_key
        puzzle_hash = puzzles.p2_shrincs(MAINNET_GENESIS_CHALLENGE, key.public_key).get_tree_hash()
        assert encode_puzzle_hash(puzzle_hash, "xch") == address


def test_accounts_and_indexes_are_independent() -> None:
    master_seed = mnemonic_to_seed(MNEMONIC)
    seeds = {derive_seed(master_seed, account, index) for account in range(3) for index in range(3)}
    assert len(seeds) == 9
