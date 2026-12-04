"""An illustration of the kind of delay function that the consensus CHIP asks for in place of
the class group VDF: slow to evaluate, quick to check, and with one output for each input.

This is the MinRoot iteration over the field of 2^255 - 19. It's here to make the interface and
the costs concrete, and it is not a proposal of parameters: the published analysis of MinRoot
found that roots in a field of this size can be computed faster with many processors."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

P = 2**255 - 19
# Raising to the fifth power is a permutation of the field, since 5 doesn't divide P - 1.
FIFTH_ROOT = pow(5, -1, P - 1)

State = tuple[int, int]


def step(state: State, index: int) -> State:
    """The slow direction: a fifth root, which takes about 255 squarings one after another."""
    x, y = state
    return pow((x + y) % P, FIFTH_ROOT, P), (x + index) % P


def step_back(state: State, index: int) -> State:
    """The quick direction: a fifth power, which takes three multiplications."""
    x, y = state
    previous_x = (y - index) % P
    return previous_x, (pow(x, 5, P) - previous_x) % P


@dataclass(frozen=True)
class DelayOutput:
    iterations: int
    interval: int
    # The state after every `interval` iterations, and the last one. The last is the output.
    checkpoints: list[State]

    @property
    def output(self) -> State:
        return self.checkpoints[-1]


def evaluate(start: State, iterations: int, interval: int) -> DelayOutput:
    state, checkpoints = start, []
    for index in range(iterations):
        state = step(state, index)
        if (index + 1) % interval == 0 or index + 1 == iterations:
            checkpoints.append(state)
    return DelayOutput(iterations, interval, checkpoints)


def segment_is_valid(before: State, after: State, first_index: int, last_index: int) -> bool:
    state = after
    for index in range(last_index, first_index - 1, -1):
        state = step_back(state, index)
    return state == before


def verify(start: State, result: DelayOutput, workers: int = 1) -> bool:
    """Checks every segment between checkpoints by running it backwards. The segments are
    independent, so they can be checked at the same time."""
    bounds = list(range(0, result.iterations, result.interval)) + [result.iterations]
    if len(result.checkpoints) != len(bounds) - 1:
        return False
    states = [start, *result.checkpoints]
    segments = [(states[i], states[i + 1], bounds[i], bounds[i + 1] - 1) for i in range(len(bounds) - 1)]
    if workers == 1:
        return all(segment_is_valid(*segment) for segment in segments)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return all(pool.map(lambda segment: segment_is_valid(*segment), segments))
