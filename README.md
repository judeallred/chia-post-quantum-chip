# Post-quantum Chia

Two draft CHIPs, their puzzles and their proofs of concept for making Chia safe from a quantum
computer, with hash-based keys. The puzzles take a signature verifier as an argument, and two
profiles are defined: [SHRINCS](https://github.com/SHRINCS/shrincs-bip) and
[SPHINCS-](https://github.com/nconsigny/SPHINCS-).

* **Custody** needs no fork: coins, vaults and plot NFTs move to puzzles that run under today's
  consensus rules.
* **Consensus** needs a hard fork: farmers sign blocks with SHRINCS keys, and plots with a pool
  contract carry over without being plotted again. The CHIP also says what has to replace the
  class group VDF, which nothing is ready to do yet.

> [!CAUTION]
> This is a draft. SHRINCS is a draft too, SPHINCS- is a research prototype, and neither they
> nor the verifiers here have had a cryptographic review. Don't hold real funds under these
> puzzles.

## What's here

| Path | What it is |
| --- | --- |
| [`CHIPs/chip-post-quantum-custody.md`](CHIPs/chip-post-quantum-custody.md) | The custody CHIP: wallets, vaults, plot NFTs |
| [`CHIPs/chip-post-quantum-consensus.md`](CHIPs/chip-post-quantum-consensus.md) | The consensus CHIP: farming keys, pools, the delay function |
| [`puzzles`](puzzles) | The puzzles and the SHRINCS verifier in [Rue](https://rue-lang.com), with their compiled hex and tree hashes |
| [`verifiers/sphincs-minus`](verifiers/sphincs-minus) | The SPHINCS- verifier in Chialisp, inside a `softfork` guard, with its hex, hashes and vectors |
| [`signers/sphincs-minus`](signers/sphincs-minus) | A small Rust program that signs with upstream's SPHINCS- signer |
| [`poc/pqchip`](poc/pqchip) | Python drivers: key derivation, signers, spend builders, a vault, and reference models of the consensus rules |
| [`poc/costs.py`](poc/costs.py) | Measures the size and cost of each spend and of a block's signature, for the tables in the CHIPs |
| [`poc/hf2_spends.py`](poc/hf2_spends.py), [`poc/costs_hf2.py`](poc/costs_hf2.py) | Measure spend bundles under today's rules and hard fork 2, for the second table |
| [`poc/legacy`](poc/legacy) | The first draft's `p2_shrincs` and `p2_hybrid`, with the verifier compiled in, for comparison |
| [`tests`](tests) | Tests, most of which spend coins on chia-blockchain's simulator |
| [`vendor`](vendor) | The Chialisp verifier and the reference signer, at pinned revisions |

## The puzzles

| Puzzle | What it's for |
| --- | --- |
| `p2_pq` | The standard puzzle with a hash-based key: the inner puzzle of coins, CATs, NFTs and DIDs |
| `p2_hybrid` | `p2_pq` that needs a BLS signature too, so it's safe if either scheme holds |
| `pq_member` | A hash-based key as a member of a vault (CHIP-0043) |
| `pq_m_of_n_member` | M of N keys of one profile as one member, which costs a quarter of what separate members do for a 2 of 3 |
| `pq_member_puzzle_assert` | `pq_member` that signs for a puzzle hash, for signatures made ahead of time |
| `pq_pool_member_innerpuz`, `pq_pool_waitingroom_innerpuz` | A plot NFT with a hash-based owner key |
| `farmer_registration` | A BLS farmer key names the SHRINCS key that takes its place (the consensus CHIP). It takes no verifier |

Each of the others takes the verifier of a profile as its first curried argument:

| Verifier | Profile |
| --- | --- |
| `shrincs_verify` | SHRINCS: `shrincs.rue`, a port of [chialisp-shrincs](https://github.com/bramcohen/chialisp-shrincs) |
| `sphincs_minus_verify` | SPHINCS-: [chialisp-sphincs-minus](https://github.com/emlowe/chialisp-sphincs-minus)'s `verify.clsp`, unchanged, inside a `softfork` guard |

`pq.rue` is the verifier interface and the message that a key signs. Clawbacks and DAOs didn't need
a puzzle: neither looks at a key. Nor did the rest of a vault: its singleton, its restrictions and
the coins it holds are the ones in use today.

## Build and test

It needs [Rue](https://rue-lang.com/docs/installation) 0.13.1, [uv](https://docs.astral.sh/uv/)
and Rust.

```bash
rue build --all --hex --hash
```

```bash
cargo build --release --manifest-path signers/sphincs-minus/Cargo.toml
```

```bash
uv venv --python 3.12 && uv pip install chia-blockchain==2.7.6 pytest
```

```bash
.venv/bin/python -m pytest
```

```bash
.venv/bin/python verifiers/sphincs-minus/build.py
```

```bash
PYTHONPATH=poc .venv/bin/python poc/costs.py
```

The costs under hard fork 2 need chia_rs 0.55, which the release of chia-blockchain above doesn't
have, so they're measured in two steps: the spends are made here, and measured in a venv with
chia_rs 0.55, against a checkout of chia-blockchain's main branch for its constants.

```bash
PYTHONPATH=poc .venv/bin/python poc/hf2_spends.py poc/out/hf2_spends.json
```

```bash
<venv with chia_rs 0.55>/bin/python poc/costs_hf2.py poc/out/hf2_spends.json <chia-blockchain checkout>
```

The compiled hex and hashes are committed, and the drivers check that they match each other. A
puzzle is identified by its hash, so rebuild with the compiler version in `Rue.toml`, and expect the
hashes in the CHIP to change if a puzzle does.

## Issues

Work is tracked with [beads](https://github.com/steveyegge/beads): `bd ready` lists what's open.

## License

Apache-2.0, as is the verifier that `shrincs.rue` is ported from. The CHIP is CC0.
