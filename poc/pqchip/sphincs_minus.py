"""SPHINCS- keys for the proofs of concept: the derivation that the CHIP proposes, and signing.

Signing is done by upstream's C13 signer (nconsigny/SPHINCS-), through the small program in
`signers/sphincs-minus`. Build it first:

    cargo build --release --manifest-path signers/sphincs-minus/Cargo.toml

SPHINCS- is stateless, so there's no counter to keep. Its verifier runs inside a softfork guard
that has to declare the exact cost of what it runs, so a signature for the puzzles is the pair
`(cost . signature)`, and the wallet finds the cost by running the verifier."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field

from chia.types.blockchain_format.program import Program
from chia_rs import ENABLE_KECCAK_OPS_OUTSIDE_GUARD, MEMPOOL_MODE, run_chia_program
from chia_rs.sized_bytes import bytes32

from pqchip import puzzles
from pqchip.keys import SPHINCS_MINUS_DERIVATION_KEY, derive_profile_seed
from pqchip.puzzles import ROOT

SIGNER = ROOT / "signers" / "sphincs-minus" / "target" / "release" / "sphincs-minus-signer"
SIGNATURE_SIZE = 3688
# What entering a softfork guard costs, on top of the cost of the program that it runs.
GUARD_COST = 140
MAX_COST = 11_000_000_000


def derive_seed(master_seed: bytes, account: int, index: int) -> bytes:
    """The 32 byte SPHINCS- seed of an address."""
    return derive_profile_seed(SPHINCS_MINUS_DERIVATION_KEY, master_seed, account, index)[:32]


def _signer(seed: bytes, *arguments: str) -> dict[str, object]:
    if not SIGNER.exists():
        raise RuntimeError(
            "the SPHINCS- signer isn't built: cargo build --release --manifest-path signers/sphincs-minus/Cargo.toml"
        )
    done = subprocess.run([SIGNER, *arguments], input=seed.hex(), capture_output=True, text=True, check=True)
    result: dict[str, object] = json.loads(done.stdout)
    return result


def guard_cost(public_key: bytes, message: bytes32, signature: bytes) -> int:
    """The cost that the guard has to declare for a signature: the cost of running the verifier on
    its own, with keccak256 allowed outside the guard (where the operator costs the same), plus the
    cost of entering the guard. Raises if the signature isn't valid."""
    verifier = puzzles.load_sphincs_minus("verify")
    arguments = Program.to([public_key, message, signature])
    cost, _ = run_chia_program(
        bytes(verifier), bytes(arguments), MAX_COST, MEMPOOL_MODE | ENABLE_KECCAK_OPS_OUTSIDE_GUARD
    )
    return cost + GUARD_COST


@dataclass
class SphincsMinusKey:
    seed: bytes = field(repr=False)
    public_key: bytes

    @property
    def verifier(self) -> Program:
        return puzzles.sphincs_minus_verifier()

    @classmethod
    def from_seed(cls, seed: bytes) -> SphincsMinusKey:
        public_key = _signer(seed, "keygen")["public_key"]
        assert isinstance(public_key, str)
        return cls(seed, bytes.fromhex(public_key))

    @classmethod
    def derive(cls, master_seed: bytes, account: int, index: int) -> SphincsMinusKey:
        return cls.from_seed(derive_seed(master_seed, account, index))

    def sign_raw(self, *messages: bytes32) -> list[bytes]:
        """The signatures as the SPHINCS- verifier takes them, 3,688 bytes each."""
        result = _signer(self.seed, "sign", *(message.hex() for message in messages))
        assert bytes.fromhex(str(result["public_key"])) == self.public_key
        signatures = result["signatures"]
        assert isinstance(signatures, list)
        return [bytes.fromhex(signature) for signature in signatures]

    def sign(self, message: bytes32) -> Program:
        """A signature as the puzzles take it: `(cost . signature)`."""
        (signature,) = self.sign_raw(message)
        return Program.to((guard_cost(self.public_key, message, signature), signature))
