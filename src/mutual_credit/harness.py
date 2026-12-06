"""Shared SpendSim helpers: puzzle compilation and fork-activated constants."""
from pathlib import Path
from tempfile import TemporaryDirectory

from chia.consensus.default_constants import DEFAULT_CONSTANTS
from chia.types.blockchain_format.program import Program
from chia_rs.sized_ints import uint32
from clvm_tools_rs import compile_clvm

ROOT = Path(__file__).resolve().parents[2]
PUZZLES = ROOT / "puzzles"
INCLUDE = PUZZLES / "include"

_FORKS = ("HARD_FORK_HEIGHT", "SOFT_FORK6_HEIGHT", "SOFT_FORK7_HEIGHT",
          "SOFT_FORK8_HEIGHT", "SOFT_FORK9_HEIGHT", "HARD_FORK2_HEIGHT")


def compile_puzzle(relpath: str) -> Program:
    """Compile puzzles/<relpath> (e.g. 'community/account.clsp')."""
    with TemporaryDirectory() as tmp:
        out = Path(tmp) / "out.hex"
        compile_clvm(str(PUZZLES / relpath), str(out), [str(INCLUDE)])
        return Program.from_bytes(bytes.fromhex(out.read_text()))


def sim_constants():
    """DEFAULT_CONSTANTS with all fork-gated conditions active from height 0."""
    return DEFAULT_CONSTANTS.replace(
        **{n: uint32(0) for n in _FORKS if hasattr(DEFAULT_CONSTANTS, n)})
