"""A post-quantum vault: a singleton whose inner puzzle is a CHIP-0043 (MIPS) puzzle with hash-based
keys as its members.

Everything here but the members is the vault that's in use today: the singleton, the puzzles of
CHIP-0043 and their drivers in chia-blockchain, and the restrictions of a recovery key. The
members are the puzzles of this CHIP."""

from __future__ import annotations

from dataclasses import dataclass, replace

from chia.types.blockchain_format.program import Program
from chia.types.coin_spend import make_spend
from chia.wallet.lineage_proof import LineageProof
from chia.wallet.puzzles.custody.custody_architecture import (
    DELEGATED_PUZZLE_FEEDER_HASH,
    INDEX_WRAPPER_HASH,
    RESTRICTION_MOD_HASH,
    DelegatedPuzzleAndSolution,
    MofN,
    OneOfN_MOD,
    ProvenSpend,
    PuzzleWithRestrictions,
)
from chia.wallet.puzzles.singleton_top_layer_v1_1 import (
    SINGLETON_LAUNCHER_HASH,
    SINGLETON_MOD_HASH,
    puzzle_for_singleton,
    solution_for_singleton,
)
from chia_puzzles_py import programs as puzzle_mods
from chia_rs import Coin, CoinSpend
from chia_rs.sized_bytes import bytes32
from chia_rs.sized_ints import uint64

from pqchip import puzzles
from pqchip.spend import Signature

ADD_DPUZ_WRAPPER = Program.from_bytes(puzzle_mods.ADD_DPUZ_WRAPPER)
ENFORCE_DPUZ_WRAPPERS = Program.from_bytes(puzzle_mods.ENFORCE_DPUZ_WRAPPERS)
FORCE_1_OF_2_W_RESTRICTED_VARIABLE = Program.from_bytes(puzzle_mods.FORCE_1_OF_2_W_RESTRICTED_VARIABLE)
PREVENT_CONDITION_OPCODE = Program.from_bytes(puzzle_mods.PREVENT_CONDITION_OPCODE)
PREVENT_MULTIPLE_CREATE_COINS = Program.from_bytes(puzzle_mods.PREVENT_MULTIPLE_CREATE_COINS)
SINGLETON_MEMBER = Program.from_bytes(puzzle_mods.SINGLETON_MEMBER)
TIMELOCK = Program.from_bytes(puzzle_mods.TIMELOCK)

SEND_MESSAGE = 66
RECEIVE_MESSAGE = 67
# The sender commits to its puzzle hash and the receiver to its coin id, as `singleton_member` expects.
MESSAGE_MODE = 0x17


# The members of this CHIP. Each takes the verifier of its profile.


@dataclass(kw_only=True, frozen=True)
class PqMember:
    """One hash-based key, which signs for the coin's id."""

    verifier: Program
    genesis_challenge: bytes32
    public_key: bytes

    def memo(self, nonce: int) -> Program:
        return Program.to(0)

    def puzzle(self, nonce: int) -> Program:
        return puzzles.pq_member(self.verifier, self.genesis_challenge, self.public_key)

    def puzzle_hash(self, nonce: int) -> bytes32:
        return self.puzzle(nonce).get_tree_hash()

    def solve(self, coin_id: bytes32, signature: Signature) -> Program:
        return Program.to([coin_id, signature])


@dataclass(kw_only=True, frozen=True)
class PqMemberPuzzleAssert:
    """One hash-based key, which signs for the coin's puzzle hash."""

    verifier: Program
    genesis_challenge: bytes32
    public_key: bytes

    def memo(self, nonce: int) -> Program:
        return Program.to(0)

    def puzzle(self, nonce: int) -> Program:
        return puzzles.pq_member_puzzle_assert(self.verifier, self.genesis_challenge, self.public_key)

    def puzzle_hash(self, nonce: int) -> bytes32:
        return self.puzzle(nonce).get_tree_hash()

    def solve(self, puzzle_hash: bytes32, signature: Signature) -> Program:
        return Program.to([puzzle_hash, signature])


@dataclass(kw_only=True, frozen=True)
class PqMofNMember:
    """M of N keys of one profile in one member, with one copy of the verifier."""

    verifier: Program
    genesis_challenge: bytes32
    m: int
    public_keys: list[bytes]

    def memo(self, nonce: int) -> Program:
        return Program.to(0)

    def puzzle(self, nonce: int) -> Program:
        return puzzles.pq_m_of_n_member(self.verifier, self.genesis_challenge, self.m, self.public_keys)

    def puzzle_hash(self, nonce: int) -> bytes32:
        return self.puzzle(nonce).get_tree_hash()

    def solve(self, coin_id: bytes32, signatures: dict[int, Signature]) -> Program:
        """`signatures` maps the index of a key to its signature."""
        return Program.to([coin_id, [signatures.get(index, b"") for index in range(len(self.public_keys))]])


# The parts of the vault that are in use today, which chia-blockchain 2.7 has no drivers for


@dataclass(kw_only=True, frozen=True)
class SingletonMember:
    """A coin of the vault: it's spent by a message from the vault's singleton."""

    launcher_id: bytes32

    def memo(self, nonce: int) -> Program:
        return Program.to(0)

    def puzzle(self, nonce: int) -> Program:
        return SINGLETON_MEMBER.curry((SINGLETON_MOD_HASH, (self.launcher_id, SINGLETON_LAUNCHER_HASH)))

    def puzzle_hash(self, nonce: int) -> bytes32:
        return self.puzzle(nonce).get_tree_hash()

    def solve(self, singleton_inner_puzzle_hash: bytes32, singleton_amount: int) -> Program:
        return Program.to([singleton_inner_puzzle_hash, singleton_amount])


@dataclass(kw_only=True, frozen=True)
class DelegatedPuzzleWrappers:
    """A restriction: the delegated puzzle has to be wrapped in these puzzles, each of which checks
    the conditions that it returns."""

    wrappers: list[Program]

    @property
    def member_not_dpuz(self) -> bool:
        return False

    def memo(self, nonce: int) -> Program:
        return Program.to(0)

    def puzzle(self, nonce: int) -> Program:
        return ENFORCE_DPUZ_WRAPPERS.curry(
            Program.to((1, ADD_DPUZ_WRAPPER)).get_tree_hash(),
            [Program.to((1, wrapper)).get_tree_hash() for wrapper in self.wrappers],
        )

    def puzzle_hash(self, nonce: int) -> bytes32:
        return self.puzzle(nonce).get_tree_hash()

    def wrap(self, delegated_puzzle: Program, wrapper_solutions: list[Program]) -> DelegatedPuzzleAndSolution:
        """The delegated puzzle in its wrappers, to be run with a nil solution in the middle."""
        puzzle, solution = delegated_puzzle, Program.to(None)
        for wrapper, wrapper_solution in reversed(list(zip(self.wrappers, wrapper_solutions, strict=True))):
            puzzle, solution = ADD_DPUZ_WRAPPER.curry(wrapper, puzzle), Program.to([wrapper_solution, solution])
        return DelegatedPuzzleAndSolution(puzzle=puzzle, solution=solution)

    def solve(self, delegated_puzzle: Program) -> Program:
        return Program.to([delegated_puzzle.get_tree_hash()])


def timelocked(seconds: int) -> DelegatedPuzzleWrappers:
    """The restriction on a key that takes over a vault: it has to wait."""
    return DelegatedPuzzleWrappers(wrappers=[TIMELOCK.curry(seconds)])


def recovery_restriction(custody: PuzzleWithRestrictions, seconds: int) -> DelegatedPuzzleWrappers:
    """The restriction on a recovery key. All it can do is move the vault to a 1 of 2 of the same
    custody and a key of its choice that has to wait `seconds`. It can't send a message, which is
    how the vault spends its coins."""
    return DelegatedPuzzleWrappers(
        wrappers=[
            FORCE_1_OF_2_W_RESTRICTED_VARIABLE.curry(
                DELEGATED_PUZZLE_FEEDER_HASH,
                OneOfN_MOD.get_tree_hash(),
                Program.to(custody.puzzle_hash(_top_level=False)).get_tree_hash(),
                INDEX_WRAPPER_HASH,
                custody.nonce,
                RESTRICTION_MOD_HASH,
                Program.to([]).get_tree_hash(),
                Program.to([timelocked(seconds).puzzle(custody.nonce)]).get_tree_hash(),
            ),
            PREVENT_CONDITION_OPCODE.curry(SEND_MESSAGE),
            PREVENT_MULTIPLE_CREATE_COINS,
        ]
    )


def one_of_two(left: PuzzleWithRestrictions, right: PuzzleWithRestrictions) -> PuzzleWithRestrictions:
    return PuzzleWithRestrictions(nonce=left.nonce, restrictions=[], puzzle=MofN(m=1, members=[left, right]))


def solve_one_of_two(
    top: PuzzleWithRestrictions,
    side: PuzzleWithRestrictions,
    member_solution: Program,
    delegated: DelegatedPuzzleAndSolution,
    delegated_puzzle_validator_solutions: list[Program] | None = None,
) -> Program:
    """The solution of a 1 of 2 where `side` signs."""
    proven = ProvenSpend(
        puzzle_reveal=side.puzzle_reveal(_top_level=False),
        solution=side.solve([], delegated_puzzle_validator_solutions or [], member_solution),
    )
    m_of_n: MofN = top.puzzle  # type: ignore[assignment]
    return top.solve([], [], m_of_n.solve({side.puzzle_hash(_top_level=False): proven}), delegated)


@dataclass(kw_only=True, frozen=True)
class Vault:
    """The singleton of a vault, and what's needed to spend it."""

    launcher_id: bytes32
    coin: Coin
    lineage_proof: LineageProof
    custody: PuzzleWithRestrictions

    @classmethod
    def launched(cls, launcher_coin: Coin, custody: PuzzleWithRestrictions) -> Vault:
        launcher_id = launcher_coin.name()
        puzzle_hash = puzzle_for_singleton(launcher_id, custody.puzzle_reveal()).get_tree_hash()
        return cls(
            launcher_id=launcher_id,
            coin=Coin(launcher_id, puzzle_hash, uint64(1)),
            lineage_proof=LineageProof(launcher_coin.parent_coin_info, None, uint64(launcher_coin.amount)),
            custody=custody,
        )

    @property
    def inner_puzzle_hash(self) -> bytes32:
        return self.custody.puzzle_hash()

    def spend(self, inner_solution: Program) -> CoinSpend:
        return make_spend(
            self.coin,
            puzzle_for_singleton(self.launcher_id, self.custody.puzzle_reveal()),
            solution_for_singleton(self.lineage_proof, uint64(self.coin.amount), inner_solution),
        )

    def child(self, custody: PuzzleWithRestrictions | None = None) -> Vault:
        """The vault after a spend that recreates it, with the same custody or a new one."""
        custody = custody or self.custody
        puzzle_hash = puzzle_for_singleton(self.launcher_id, custody.puzzle_reveal()).get_tree_hash()
        return replace(
            self,
            coin=Coin(self.coin.name(), puzzle_hash, uint64(1)),
            lineage_proof=LineageProof(self.coin.parent_coin_info, self.inner_puzzle_hash, uint64(self.coin.amount)),
            custody=custody,
        )

    def p2(self, nonce: int = 0) -> PuzzleWithRestrictions:
        """The puzzle of the coins that the vault holds."""
        return PuzzleWithRestrictions(nonce=nonce, restrictions=[], puzzle=SingletonMember(launcher_id=self.launcher_id))

    def p2_spend(self, coin: Coin, delegated_puzzle: Program, nonce: int = 0) -> CoinSpend:
        """Spends a coin of the vault. The vault has to send `send_message(coin, delegated_puzzle)`
        in the same block."""
        p2 = self.p2(nonce)
        solution = p2.solve(
            [],
            [],
            p2.puzzle.solve(self.inner_puzzle_hash, self.coin.amount),  # type: ignore[attr-defined]
            DelegatedPuzzleAndSolution(puzzle=delegated_puzzle, solution=Program.to(None)),
        )
        return make_spend(coin, p2.puzzle_reveal(), solution)


def send_message(coin: Coin, delegated_puzzle: Program) -> Program:
    """The condition by which a vault authorizes a delegated puzzle for one of its coins."""
    return Program.to([SEND_MESSAGE, MESSAGE_MODE, delegated_puzzle.get_tree_hash(), coin.name()])
