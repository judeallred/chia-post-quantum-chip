"""Keys for the proofs of concept: the derivation that the CHIP proposes, and a SHRINCS signer that
keeps the counter of the stateful path. SPHINCS- keys are in `pqchip.sphincs_minus`.

Signing is done by the reference implementation of the SHRINCS BIP draft, which is demonstration
code. It's loaded from `vendor/shrincs-bip`, after checking its hash."""

from __future__ import annotations

import hashlib
import hmac
import importlib.util
import json
import os
import secrets
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from types import ModuleType

from chia.types.blockchain_format.program import Program
from chia_rs.sized_bytes import bytes32

from pqchip import puzzles
from pqchip.puzzles import ROOT

REFERENCE = ROOT / "vendor" / "shrincs-bip" / "shrincs.py"
REFERENCE_SHA256 = "16510baf94a06c678c3eea242115ae2278151d5af41669c35a08b3150e2acff5"

DOMAIN_P2 = b"CHIP-PQ1:p2"
DOMAIN_MEMBER = b"CHIP-PQ1:member"
DOMAIN_MEMBER_PUZZLE = b"CHIP-PQ1:member-puzzle"
DOMAIN_POOL_MEMBER = b"CHIP-PQ1:pool-member"
DOMAIN_POOL_WAITING_ROOM = b"CHIP-PQ1:pool-waiting-room"

# The label of each profile's key derivation.
DERIVATION_KEY = b"CHIP-PQ1 SHRINCS seed"
SPHINCS_MINUS_DERIVATION_KEY = b"CHIP-PQ1 SPHINCS- seed"

# The stateful tree of every key: unbalanced, with a depth of 255. It has 256 one-time keys, and
# the signature of counter `n` is `548 + 16 * n` bytes.
SF_STRUCTURE = bytes([0, 255])
STATEFUL_SIGNATURES = 256


@cache
def reference() -> ModuleType:
    assert hashlib.sha256(REFERENCE.read_bytes()).hexdigest() == REFERENCE_SHA256
    spec = importlib.util.spec_from_file_location("shrincs_reference", REFERENCE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def derive_profile_seed(label: bytes, master_seed: bytes, account: int, index: int) -> bytes:
    """The 64 bytes that a profile makes the key of an address from. Every derivation is hardened,
    as there's no way to derive a hash-based public key from another public key."""
    data = master_seed + account.to_bytes(4, "big") + index.to_bytes(4, "big")
    return hmac.new(label, data, hashlib.sha512).digest()


def derive_seed(master_seed: bytes, account: int, index: int) -> bytes:
    """The 48 byte SHRINCS seed of an address."""
    return derive_profile_seed(DERIVATION_KEY, master_seed, account, index)[:48]


def spend_message(domain: bytes, payload: bytes32, coin_id: bytes32, genesis_challenge: bytes32) -> bytes32:
    return bytes32(hashlib.sha256(domain + payload + coin_id + genesis_challenge).digest())


class CounterStore:
    """The next unused counter of each key, in a file. A counter is written to disk before the
    signature that uses it is made, so a crash can waste a counter, but can't use one twice."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def reserve(self, public_key: bytes) -> int | None:
        state: dict[str, int] = json.loads(self.path.read_text()) if self.path.exists() else {}
        counter = state.get(public_key.hex(), 0)
        if counter >= STATEFUL_SIGNATURES:
            return None
        state[public_key.hex()] = counter + 1
        temporary = self.path.with_suffix(".tmp")
        with open(temporary, "w") as file:
            file.write(json.dumps(state))
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, self.path)
        return counter


@dataclass
class ShrincsKey:
    secret_key: bytes = field(repr=False)
    public_key: bytes

    @property
    def verifier(self) -> Program:
        return puzzles.shrincs_verifier()

    @classmethod
    def from_seed(cls, seed: bytes) -> ShrincsKey:
        secret_key, public_key = reference().shrincs_keygen(seed, SF_STRUCTURE)
        return cls(secret_key, public_key)

    @classmethod
    def derive(cls, master_seed: bytes, account: int, index: int) -> ShrincsKey:
        return cls.from_seed(derive_seed(master_seed, account, index))

    def sign_stateful(self, message: bytes32, store: CounterStore) -> bytes:
        """Signs with the next counter, or without state once the counters have run out."""
        counter = store.reserve(self.public_key)
        if counter is None:
            return self.sign_stateless(message)
        return self.sign_with_counter(message, counter)

    def sign_with_counter(self, message: bytes32, counter: int) -> bytes:
        """Signs with a counter that the caller is responsible for never using again."""
        signature = reference().shrincs_sign(
            message=message, ctx=b"", shrincs_seckey=self.secret_key, state_ctr=counter, opt_rand=None
        )
        assert signature is not None
        return bytes(signature)

    def sign_stateless(self, message: bytes32) -> bytes:
        """Signs without a counter, which is what a wallet restored from its seed has to do."""
        signature = reference().shrincs_sign(
            message=message,
            ctx=b"",
            shrincs_seckey=self.secret_key,
            state_ctr=None,
            opt_rand=secrets.token_bytes(16),
        )
        assert signature is not None
        return bytes(signature)
