#!/usr/bin/env python3
"""Run one example program on the RTL.   Usage: demo.py [application | file.asm]"""
import sys

import numpy as np

import apps
import cosim
from isa import assemble

name = sys.argv[1] if len(sys.argv) > 1 else "chacha_quarter_round"
if name in apps.APPS:
    mem, prog, check = apps.APPS[name]()
else:                                   # assembly on random data
    mem, check = np.random.default_rng(0).integers(0, 2, (256, 64), dtype=np.uint8), None
    prog = assemble(open(name).read())
r = cosim.run(mem, prog, workdir=cosim.ROOT / "build", plusargs=["+vcd"])
for i in prog:
    print(f"  {i.op:6s} {i.fn if i.op in ('LOGIC', 'RANGE') else '':5s} d={i.d:<4d} a={i.a:<4d} b={i.b:<4d} bits={i.n:<3d} cycles={i.cycles()}")
print(f"{r['cycles']} cycles: {r['logic']} Boolean, {r['arith']} arithmetic")
if check:
    print("result:", "correct" if check(r["mem"], r["tag"]) else "WRONG")
