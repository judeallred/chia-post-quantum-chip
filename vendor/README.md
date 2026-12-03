# Vendored references

These files are copies from other projects, at pinned revisions, and aren't changed here.

| Path | From | Revision | License |
| --- | --- | --- | --- |
| `chialisp-shrincs/verify.clsp`, `vectors.json`, `generate_vectors.py`, `LICENSE` | [bramcohen/chialisp-shrincs](https://github.com/bramcohen/chialisp-shrincs) | `285fd6f` | Apache-2.0 |
| `shrincs-bip/shrincs.py` | [SHRINCS/shrincs-bip](https://github.com/SHRINCS/shrincs-bip), `impl/shrincs.py` | `a5891ec5b360a732c097e1d6af1ae59515a2560a` | CC0-1.0 or MIT |

`verify.clsp` is the Chialisp verifier that `puzzles/shrincs.rue` is ported from, and the tests
compile it and run it next to the port. `shrincs.py` is the reference implementation of the SHRINCS
BIP draft, which the proofs of concept sign with. Its SHA-256 is
`16510baf94a06c678c3eea242115ae2278151d5af41669c35a08b3150e2acff5`, which `poc/pqchip/keys.py`
checks before loading it.
