# Post-quantum Chia

Two draft CHIPs, their puzzles and their proofs of concept for making Chia safe from a quantum
computer, with [SHRINCS](https://github.com/SHRINCS/shrincs-bip) keys, which are hash-based.

* **Custody** needs no fork: coins, vaults and plot NFTs move to puzzles that run under today's
  consensus rules.
* **Consensus** needs a hard fork: farmers sign blocks with SHRINCS keys, and plots with a pool
  contract carry over without being plotted again. The CHIP also says what has to replace the
  class group VDF, which nothing is ready to do yet.

> [!CAUTION]
> This is a draft. SHRINCS is a draft too, and neither it nor the verifier here has had a
> cryptographic review. Don't hold real funds under these puzzles.

## What's here

| Path | What it is |
| --- | --- |
| [`CHIPs/chip-post-quantum-custody.md`](CHIPs/chip-post-quantum-custody.md) | The custody CHIP: wallets, vaults, plot NFTs |
| [`CHIPs/chip-post-quantum-consensus.md`](CHIPs/chip-post-quantum-consensus.md) | The consensus CHIP: farming keys, pools, the delay function |
| [`puzzles`](puzzles) | The puzzles in [Rue](https://rue-lang.com), with their compiled hex and tree hashes |
| [`poc/pqchip`](poc/pqchip) | Python drivers: key derivation, a signer that keeps its counters, spend builders, a vault, and reference models of the consensus rules |
| [`poc/costs.py`](poc/costs.py) | Measures the size and cost of each spend and of a block's signature, for the tables in the CHIPs |
| [`tests`](tests) | Tests, most of which spend coins on chia-blockchain's simulator |
| [`vendor`](vendor) | The Chialisp verifier and the reference signer, at pinned revisions |

## The puzzles

| Puzzle | What it's for |
| --- | --- |
| `p2_shrincs` | The standard puzzle with a SHRINCS key: the inner puzzle of coins, CATs, NFTs and DIDs |
| `p2_hybrid` | `p2_shrincs` that needs a BLS signature too, so it's safe if either scheme holds |
| `shrincs_member` | A SHRINCS key as a member of a vault (CHIP-0043) |
| `shrincs_m_of_n_member` | M of N SHRINCS keys as one member, which costs a quarter of what separate members do for a 2 of 3 |
| `shrincs_member_puzzle_assert` | `shrincs_member` that signs for a puzzle hash, for signatures made ahead of time |
| `pq_pool_member_innerpuz`, `pq_pool_waitingroom_innerpuz` | A plot NFT with a SHRINCS owner key |
| `farmer_registration` | A BLS farmer key names the SHRINCS key that takes its place (the consensus CHIP) |
| `shrincs_verify` | The verifier alone, with the interface of `verify.clsp` in chialisp-shrincs |

`shrincs.rue` is the verifier, a port of
[chialisp-shrincs](https://github.com/bramcohen/chialisp-shrincs), and `pq.rue` is the message that
a key signs. Clawbacks and DAOs didn't need a puzzle: neither looks at a key. Nor did the rest of
a vault: its singleton, its restrictions and the coins it holds are the ones in use today.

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
