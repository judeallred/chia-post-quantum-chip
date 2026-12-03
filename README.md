# Post-quantum custody for Chia

A draft CHIP, its puzzles and its proofs of concept for holding coins on Chia under
[SHRINCS](https://github.com/SHRINCS/shrincs-bip) keys, which are hash-based and which a quantum
computer can't forge. It needs no fork: the puzzles run under today's consensus rules.

> [!CAUTION]
> This is a draft. SHRINCS is a draft too, and neither it nor the verifier here has had a
> cryptographic review. Don't hold real funds under these puzzles.

It protects custody, and doesn't make Chia's consensus post-quantum: plot, farmer and pool keys
stay BLS, and the VDF is unchanged.

## What's here

| Path | What it is |
| --- | --- |
| [`CHIPs/chip-post-quantum-custody.md`](CHIPs/chip-post-quantum-custody.md) | The draft CHIP |
| [`puzzles`](puzzles) | The puzzles in [Rue](https://rue-lang.com), with their compiled hex and tree hashes |
| [`poc/pqchip`](poc/pqchip) | Python drivers: key derivation, a signer that keeps its counters, spend builders |
| [`poc/costs.py`](poc/costs.py) | Measures the size and cost of each spend, for the table in the CHIP |
| [`tests`](tests) | Tests, most of which spend coins on chia-blockchain's simulator |
| [`vendor`](vendor) | The Chialisp verifier and the reference signer, at pinned revisions |

## The puzzles

| Puzzle | What it's for |
| --- | --- |
| `p2_shrincs` | The standard puzzle with a SHRINCS key: the inner puzzle of coins, CATs, NFTs and DIDs |
| `p2_hybrid` | `p2_shrincs` that needs a BLS signature too, so it's safe if either scheme holds |
| `shrincs_member` | A SHRINCS key as a member of a vault (CHIP-0043) |
| `pq_pool_member_innerpuz`, `pq_pool_waitingroom_innerpuz` | A plot NFT with a SHRINCS owner key |
| `shrincs_verify` | The verifier alone, with the interface of `verify.clsp` in chialisp-shrincs |

`shrincs.rue` is the verifier, a port of
[chialisp-shrincs](https://github.com/bramcohen/chialisp-shrincs), and `pq.rue` is the message that
a key signs. Clawbacks and DAOs didn't need a puzzle: neither looks at a key.

## Build and test

It needs [Rue](https://rue-lang.com/docs/installation) 0.13.1 and [uv](https://docs.astral.sh/uv/).

```bash
rue build --all --hex --hash
```

```bash
uv venv --python 3.12 && uv pip install chia-blockchain==2.7.6 pytest
```

```bash
.venv/bin/python -m pytest
```

```bash
PYTHONPATH=poc .venv/bin/python poc/costs.py
```

The compiled hex and hashes are committed, and the drivers check that they match each other. A
puzzle is identified by its hash, so rebuild with the compiler version in `Rue.toml`, and expect the
hashes in the CHIP to change if a puzzle does.

## Issues

Work is tracked with [beads](https://github.com/steveyegge/beads): `bd ready` lists what's open.

## License

Apache-2.0, as is the verifier that `shrincs.rue` is ported from. The CHIP is CC0.
