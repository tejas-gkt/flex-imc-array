"""RTL against the golden model: full memory, tags and cycle counts."""
import random
import shutil

import numpy as np
import pytest

import cosim
import isa
from isa import Instr

pytestmark = pytest.mark.skipif(not shutil.which("iverilog"), reason="needs Icarus Verilog")


def check(mem, prog):
    g = isa.Golden(mem.copy()).run(prog)
    r = cosim.run(mem, prog)
    bad = np.argwhere(r["mem"] != g.mem)
    assert len(bad) == 0, f"first mismatch at row, column {bad[0]}"
    assert np.array_equal(r["tag"], g.tag)
    assert r["cycles"] == g.cycles == r["logic"] + r["arith"]
    return g


def random_instr(r):
    while True:
        op = r.choice(["LOGIC", "LOGIC", "ADD", "SUB", "ACC", "MUL", "MACC", "LTU", "EQ", "RANGE", "NOP"])
        n = r.choice([1, 2, 3, 4, 7, 8, 12, 16, 32])
        i = Instr(op, r.randrange(256), r.randrange(256), r.randrange(256), n)
        if op == "LOGIC":
            i.fn = r.choice(isa.LOGIC_FNS)
            i.tag = r.choice(["hold", "hold", "load", "tand", "tor"])
            i.write = r.random() < .8
        elif op == "RANGE":
            i.fn, i.tag, i.write = r.choice(isa.RANGE_FNS), r.choice(list(isa.TAGS)), r.random() < .5
        elif op == "ACC":
            i.w = r.randint(n, 64)
        elif op == "MACC":
            i.w = r.randint(min(2 * n, 64), 64)
        elif op in ("ADD", "SUB"):
            i.cout = r.random() < .5
        if op in ("ADD", "SUB", "ACC", "RANGE") or (op == "LOGIC" and i.tag == "hold"):
            i.pred = r.choice(["", "", "t", "nt"])
        if r.random() < .3 and op in ("ADD", "SUB", "LOGIC"):
            i.d = i.a
        try:
            return i.check()
        except ValueError:
            continue


@pytest.mark.parametrize("seed", range(40))
def test_random_programs(seed):
    r = random.Random(seed)
    mem = np.random.default_rng(seed).integers(0, 2, (256, 64), dtype=np.uint8)
    check(mem, [random_instr(r) for _ in range(40)])


@pytest.mark.parametrize("block", range(4))
def test_exhaustive_4bit(block):
    """All 256 operand pairs of every arithmetic and compare instruction."""
    mem = np.zeros((256, 64), np.uint8)
    g = isa.Golden(mem)
    pairs = [divmod(64 * block + c, 16) for c in range(64)]
    g.put(0, 4, [p[0] for p in pairs]); g.put(4, 4, [p[1] for p in pairs])
    g.put(48, 12, [4095 - c for c in range(64)])
    prog = [isa.add(8, 0, 4, 4, cout=True), isa.sub(13, 0, 4, 4, cout=True), isa.mul(20, 0, 4, 4),
            isa.ltu(0, 4, 4), isa.logic("TAG", 30), isa.eq(0, 4, 4), isa.logic("TAG", 31),
            isa.macc(48, 12, 0, 4, 4)]
    g = check(mem, prog)
    a, b = np.array(pairs).T
    assert g.get(8, 5) == list(a + b)
    assert g.get(20, 8) == list(a * b)
    assert g.get(13, 4) == list((a - b) % 16)
    assert g.get(30, 1) == list(a < b) and g.get(31, 1) == list(a == b)
    assert g.get(48, 12) == [(4095 - c + x * y) % 4096 for c, (x, y) in enumerate(pairs)]
