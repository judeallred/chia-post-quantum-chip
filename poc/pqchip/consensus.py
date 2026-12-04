"""Models of what the consensus CHIP changes about farming: how a plot commits to a SHRINCS
farmer key, how a plot of today moves to one without being plotted again, and what a farmer
signs. These are reference models of the rules and their messages. They aren't a full node."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from chia.types.blockchain_format.proof_of_space import generate_plot_public_key
from chia.types.blockchain_format.program import Program
from chia_rs import CoinSpend, G1Element
from chia_rs.sized_bytes import bytes32

from pqchip import puzzles
from pqchip.keys import reference

DOMAIN_FARMER = b"CHIP-PQ2:farmer"
DOMAIN_BLOCK = b"CHIP-PQ2:block"
DOMAIN_REGISTRY_LEAF = b"CHIP-PQ2:registry-leaf"
DOMAIN_REGISTRY_NODE = b"CHIP-PQ2:registry-node"


def sha256(*parts: bytes) -> bytes32:
    return bytes32(hashlib.sha256(b"".join(parts)).digest())


def farmer_commitment(shrincs_public_key: bytes) -> bytes32:
    """What a plot and a registration commit to in place of the 48 bytes of the key."""
    return sha256(DOMAIN_FARMER, shrincs_public_key)


# New plots


def plot_group_id(strength: int, commitment: bytes32, pool_contract_puzzle_hash: bytes32) -> bytes32:
    """The group id of a plot of the new format (CHIP-48) that commits to a SHRINCS farmer key.
    It's the formula of CHIP-49 with the commitment where the BLS plot key is. The two can't be
    confused, because the commitment is 32 bytes and the key is 48."""
    return sha256(strength.to_bytes(1, "big"), commitment, pool_contract_puzzle_hash)


def plot_id(group_id: bytes32, plot_index: int, meta_group: int) -> bytes32:
    return sha256(group_id, plot_index.to_bytes(2, "big"), meta_group.to_bytes(1, "big"))


# Plots of today


def opens_plot_key(plot_public_key: G1Element, local_public_key: G1Element, farmer_public_key: G1Element) -> bool:
    """Whether the two keys are the ones that a plot key with a taproot key was made from.

    The plot key of a plot with a pool contract is `local + farmer + taproot`, and the taproot
    key is derived from a hash of the other two. That makes the plot key a commitment to them:
    to open it to another farmer key, an attacker has to find a local key whose hash-derived
    taproot key makes up the difference, which is a search that being able to take discrete
    logarithms doesn't help with."""
    return generate_plot_public_key(local_public_key, farmer_public_key, include_taproot=True) == plot_public_key


@dataclass(frozen=True)
class Registration:
    """A BLS farmer key names the SHRINCS key that takes its place. It's made by spending a coin
    with the `farmer_registration` puzzle, which takes the farmer key's signature, and it's only
    worth something if it was made while BLS signatures could still be trusted."""

    farmer_public_key: G1Element
    commitment: bytes32

    @classmethod
    def from_spend(cls, spend: CoinSpend) -> Registration | None:
        """The registration that a spend makes, if its puzzle is `farmer_registration`."""
        mod, arguments = Program.from_serialized(spend.puzzle_reveal).uncurry()
        if mod != puzzles.load("farmer_registration"):
            return None
        farmer_public_key, commitment = (argument.as_atom() for argument in arguments.as_iter())
        return cls(G1Element.from_bytes(farmer_public_key), bytes32(commitment))

    def leaf(self) -> bytes32:
        return sha256(DOMAIN_REGISTRY_LEAF, bytes(self.farmer_public_key), self.commitment)


@dataclass(frozen=True)
class RegistryProof:
    """That a registration is under the root: the sibling hashes from its leaf up, and for each
    one whether it's on the right."""

    siblings: list[tuple[bytes32, bool]]

    def root(self, leaf: bytes32) -> bytes32:
        node = leaf
        for sibling, sibling_is_right in self.siblings:
            node = sha256(DOMAIN_REGISTRY_NODE, node, sibling) if sibling_is_right else sha256(DOMAIN_REGISTRY_NODE, sibling, node)
        return node

    def size(self) -> int:
        return len(self.siblings) * 32 + (len(self.siblings) + 7) // 8


class Registry:
    """The registrations in the blocks before registration closed, in the order of the blocks.
    The first one of a farmer key counts. When it closes its root becomes part of the chain, and
    a block of a registered plot proves its registration against that root, so no node has to
    keep the registry."""

    def __init__(self) -> None:
        self.registrations: dict[bytes, Registration] = {}

    def add(self, registration: Registration) -> bool:
        key = bytes(registration.farmer_public_key)
        if key in self.registrations:
            return False
        self.registrations[key] = registration
        return True

    def _levels(self) -> list[list[bytes32]]:
        level = [self.registrations[key].leaf() for key in sorted(self.registrations)]
        levels = [level]
        while len(level) > 1:
            # A node without a sibling moves up as it is.
            level = [
                sha256(DOMAIN_REGISTRY_NODE, level[index], level[index + 1]) if index + 1 < len(level) else level[index]
                for index in range(0, len(level), 2)
            ]
            levels.append(level)
        return levels

    def root(self) -> bytes32:
        if not self.registrations:
            return bytes32(bytes(32))
        return self._levels()[-1][0]

    def proof(self, farmer_public_key: G1Element) -> RegistryProof:
        index = sorted(self.registrations).index(bytes(farmer_public_key))
        siblings = []
        for level in self._levels()[:-1]:
            sibling = index ^ 1
            if sibling < len(level):
                siblings.append((level[sibling], sibling > index))
            index //= 2
        return RegistryProof(siblings)


# What a farmer signs


def block_message(
    foliage_block_data_hash: bytes32, foliage_transaction_block_hash: bytes32 | None, genesis_challenge: bytes32
) -> bytes32:
    """The one message that a farmer signs for a block. The foliage block data commits to the
    unfinished reward chain block, and so to the proof of space and both signage points."""
    return sha256(
        DOMAIN_BLOCK, foliage_block_data_hash, foliage_transaction_block_hash or bytes(32), genesis_challenge
    )


def verify_shrincs(public_key: bytes, message: bytes32, signature: bytes) -> bool:
    return bool(reference().shrincs_verify(message=message, ctx=b"", shrincs_pubkey=public_key, signature=signature))


@dataclass(frozen=True)
class NewPlotAuthorization:
    """What a block of a plot that commits to a SHRINCS key carries in place of the plot key and
    its four signatures."""

    farmer_shrincs_key: bytes
    signature: bytes

    def is_valid(self, group_id: bytes32, strength: int, pool_contract_puzzle_hash: bytes32, message: bytes32) -> bool:
        commitment = farmer_commitment(self.farmer_shrincs_key)
        return plot_group_id(strength, commitment, pool_contract_puzzle_hash) == group_id and verify_shrincs(
            self.farmer_shrincs_key, message, self.signature
        )

    def size(self) -> int:
        return len(self.farmer_shrincs_key) + len(self.signature)


@dataclass(frozen=True)
class RegisteredPlotAuthorization:
    """What a block of a registered plot of today carries. The plot key is still in the proof of
    space, because the plot id is a hash of it."""

    local_public_key: G1Element
    farmer_public_key: G1Element
    farmer_shrincs_key: bytes
    registry_proof: RegistryProof
    signature: bytes

    def is_valid(self, plot_public_key: G1Element, registry_root: bytes32, message: bytes32) -> bool:
        if not opens_plot_key(plot_public_key, self.local_public_key, self.farmer_public_key):
            return False
        leaf = sha256(DOMAIN_REGISTRY_LEAF, bytes(self.farmer_public_key), farmer_commitment(self.farmer_shrincs_key))
        if self.registry_proof.root(leaf) != registry_root:
            return False
        return verify_shrincs(self.farmer_shrincs_key, message, self.signature)

    def size(self) -> int:
        return 48 + 48 + len(self.farmer_shrincs_key) + self.registry_proof.size() + len(self.signature)
