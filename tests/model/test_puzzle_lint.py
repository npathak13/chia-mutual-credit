"""Static lint: no single-character identifiers in Chialisp sources.

Classic Chialisp parses the integer literal 66 as the symbol 'B', so a parameter
named B silently replaces the literal (e.g. opcode SEND_MESSAGE) with its value.
This produced INVALID_CONDITION in the first community trade (see README, "Notes for Chialisp authors").
"""
import re
from pathlib import Path

PUZZLES = Path(__file__).resolve().parents[2] / "puzzles"

def test_no_bare_at_sign_opcode():
    """A bare literal 64 is ASCII '@', which classic Chialisp reads as the whole environment (a list),
    so (list 64 X) emits a list as the opcode. Opcode 64 must be written (q . 64)."""
    bad = []
    for f in [*PUZZLES.rglob("*.clsp"), *PUZZLES.rglob("*.clib")]:
        for n, line in enumerate(f.read_text().splitlines(), 1):
            code = re.sub(r'"[^"]*"', '""', line.split(";;")[0])
            for m in re.finditer(r"(?<![\w.\-])64(?![\w.\-])", code):
                if "(q . 64)" not in code:
                    bad.append(f"{f.relative_to(PUZZLES)}:{n}")
    assert not bad, "bare 64 (use (q . 64)):\n" + "\n".join(bad)


def test_no_single_char_identifiers():
    bad = []
    for f in [*PUZZLES.rglob("*.clsp"), *PUZZLES.rglob("*.clib")]:
        for n, line in enumerate(f.read_text().splitlines(), 1):
            code = line.split(";;")[0]
            code = re.sub(r'"[^"]*"', '""', code)
            for m in re.finditer(r"(?<![\w\-.>])([A-Za-z])(?![\w\-.])", code):
                tok = m.group(1)
                if tok in "lfrcaixq":  # lowercase CLVM operators (x = raise)
                    continue
                bad.append(f"{f.relative_to(PUZZLES)}:{n}: '{tok}'")
    assert not bad, "single-char identifiers:\n" + "\n".join(bad)
