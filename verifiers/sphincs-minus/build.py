"""Compiles the SPHINCS- verifiers with chialisp 0.7.0, and writes their hex and tree hashes.

usage: python verifiers/sphincs-minus/build.py

Another compiler can produce other bytes; the hashes are the standard.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import chialisp
from chia_rs import Program

HERE = Path(__file__).resolve().parent
NAMES = ["verify", "sphincs_minus_verify"]


def main() -> None:
    version = chialisp.get_version()
    if version != "0.7.0":
        raise SystemExit(f"chialisp is {version}, not 0.7.0")
    for name in NAMES:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / f"{name}.hex"
            chialisp.compile_clvm(str(HERE / f"{name}.clsp"), str(output), [str(HERE)])
            program = Program.fromhex(output.read_text().strip())
        (HERE / f"{name}.clsp.hex").write_text(bytes(program).hex() + "\n")
        (HERE / f"{name}.clsp.hash").write_text(program.get_tree_hash().hex() + "\n")
        print(f"{name}: {len(bytes(program)):,} bytes, tree hash {program.get_tree_hash().hex()}")


if __name__ == "__main__":
    main()
