"""Instruction set, assembler and golden model of the reconfigurable array.

The golden model computes on whole integers per column, so it shares no
bit-serial logic with the RTL and is an independent reference.
"""
import re
from dataclasses import dataclass, field

import numpy as np

ROWS, COLS = 256, 64
OPS = dict(NOP=0, LOGIC=1, ADD=2, SUB=3, ACC=4, MUL=5, MACC=6, LTU=7, EQ=8, RANGE=9)
FNS = dict(AND=0, OR=1, XOR=2, NAND=3, NOR=4, XNOR=5, A=6, NOTA=7, ANDN=8, ZERO=9, ONE=10,
           TAG=11, SUM=12, CARRY=13, CTAG=14, NCOUT=15)
TAGS = dict(hold=0, load=1, tand=2, tor=3)
LOGIC_FNS = ["AND", "OR", "XOR", "NAND", "NOR", "XNOR", "A", "NOTA", "ANDN", "ZERO", "ONE", "TAG"]
RANGE_FNS = ["AND", "OR", "NAND", "NOR"]


@dataclass
class Instr:
    op: str
    d: int = 0
    a: int = 0
    b: int = 0
    n: int = 1
    w: int = 1
    fn: str = "AND"
    pred: str = ""          # "" always, "t" where tag = 1, "nt" where tag = 0
    cout: bool = False
    write: bool = True
    tag: str = "hold"

    def encode(self):
        return (OPS[self.op] | FNS[self.fn] << 4 | self.d << 8 | self.a << 16 | self.b << 24
                | (self.n - 1) << 32 | (self.w - 1) << 37 | (self.pred != "") << 43
                | (self.pred == "nt") << 44 | self.cout << 45 | self.write << 46
                | TAGS[self.tag] << 47)

    def cycles(self):
        n, w = self.n, self.w
        return {"NOP": 1, "LOGIC": n, "RANGE": 1, "ADD": n + self.cout, "SUB": n + self.cout,
                "ACC": w, "LTU": n, "EQ": n, "MUL": n * n + 2 * n - 1 if n > 1 else 2,
                "MACC": sum(1 + w - j for j in range(n))}[self.op]

    def check(self):
        """Reject operand layouts the bit-serial order cannot handle."""
        n, w = self.n, self.w
        rows = lambda base, k: range(base, base + k)
        dl = {"MUL": n + max(n, 1), "MACC": w, "ACC": w, "ADD": n + self.cout, "SUB": n + self.cout}.get(self.op, n)
        ok = 1 <= n <= 32 and 1 <= w <= 64 and self.d + dl <= ROWS and self.a + n <= ROWS and self.b + n <= ROWS
        if self.op in ("MUL", "MACC", "ACC"):
            srcs = [self.a] if self.op == "ACC" else [self.a, self.b]
            ok &= all(not set(rows(self.d, dl)) & set(rows(s, n)) for s in srcs)
        if self.op == "ACC":
            ok &= w >= n
        if self.op == "MACC":
            ok &= w >= 2 * n
        if self.op in ("LOGIC", "ADD", "SUB"):          # in place, or fully apart
            uses_b = not (self.op == "LOGIC" and self.fn in ("A", "NOTA", "ZERO", "ONE", "TAG"))
            uses_a = not (self.op == "LOGIC" and self.fn in ("ZERO", "ONE", "TAG"))
            for s in [self.a] * uses_a + [self.b] * uses_b:
                ok &= s == self.d or not set(rows(self.d, dl)) & set(rows(s, n))
        if not ok:
            raise ValueError(f"illegal operands: {self}")
        return self


# ---- convenience constructors, used by programs ---------------------------
def logic(fn, d, a=0, b=0, n=1, **k): return Instr("LOGIC", d, a, b, n, fn=fn, **k).check()
def add(d, a, b, n, **k): return Instr("ADD", d, a, b, n, **k).check()
def sub(d, a, b, n, **k): return Instr("SUB", d, a, b, n, **k).check()
def acc(d, w, a, n, **k): return Instr("ACC", d, a, 0, n, w, **k).check()
def mul(d, a, b, n): return Instr("MUL", d, a, b, n).check()
def macc(d, w, a, b, n): return Instr("MACC", d, a, b, n, w).check()
def ltu(a, b, n): return Instr("LTU", 0, a, b, n, write=False).check()
def eq(a, b, n): return Instr("EQ", 0, a, b, n, write=False).check()
def rng(fn, a, n, d=None, tag="hold"):
    return Instr("RANGE", d or 0, a, 0, n, fn=fn, write=d is not None, tag=tag).check()


@dataclass
class Golden:
    mem: np.ndarray = field(default_factory=lambda: np.zeros((ROWS, COLS), np.uint8))
    tag: np.ndarray = field(default_factory=lambda: np.zeros(COLS, np.uint8))
    cycles: int = 0

    def get(self, base, n):
        return [sum(int(self.mem[base + i, c]) << i for i in range(n)) for c in range(COLS)]

    def put(self, base, n, vals, mask=None):
        for c, v in enumerate(vals):
            if mask is None or mask[c]:
                for i in range(n):
                    self.mem[base + i, c] = int(v) >> i & 1

    def run(self, prog):
        for ins in prog:
            self.step(ins)
        return self

    def step(self, s):
        self.cycles += s.cycles()
        n, w, M = s.n, s.w, (1 << s.n) - 1
        mask = None if not s.pred else self.tag == (s.pred == "t")
        A, B = self.get(s.a, n), self.get(s.b, n)
        if s.op == "LOGIC":
            old = [int(t) for t in self.tag]
            if s.tag == "hold":
                T = [M * t for t in old]
            f = {"AND": lambda a, b, t: a & b, "OR": lambda a, b, t: a | b, "XOR": lambda a, b, t: a ^ b,
                 "NAND": lambda a, b, t: ~(a & b), "NOR": lambda a, b, t: ~(a | b),
                 "XNOR": lambda a, b, t: ~(a ^ b), "A": lambda a, b, t: a, "NOTA": lambda a, b, t: ~a,
                 "ANDN": lambda a, b, t: a & ~b, "ZERO": lambda a, b, t: 0, "ONE": lambda a, b, t: M,
                 "TAG": lambda a, b, t: t}[s.fn]
            if s.tag != "hold" and s.fn == "TAG":
                T = [M * t for t in old]        # tag op tag leaves it unchanged
            elif s.tag != "hold":
                T = [0] * COLS
            r = [f(a, b, t) & M for a, b, t in zip(A, B, T)]
            if s.write:
                if mask is not None and s.tag != "hold" and n > 1:
                    raise ValueError("predicated multi-bit write cannot also update the tag")
                self.put(s.d, n, r, mask)
            self._tag(s.tag, r, n)
        elif s.op == "RANGE":
            allv, anyv = [a == M for a in A], [a != 0 for a in A]
            r = {"AND": allv, "OR": anyv, "NAND": [not v for v in allv], "NOR": [not v for v in anyv]}[s.fn]
            r = [int(v) for v in r]
            if s.write:
                self.put(s.d, 1, r, mask)
            self._tag(s.tag, r, 1)
        elif s.op in ("ADD", "SUB"):
            r = [a + b if s.op == "ADD" else a + (~b & M) + 1 for a, b in zip(A, B)]
            self.put(s.d, n + s.cout, r, mask)
        elif s.op == "ACC":
            self.put(s.d, w, [d + a for d, a in zip(self.get(s.d, w), A)], mask)
        elif s.op in ("MUL", "MACC"):
            wide = 2 * n if s.op == "MUL" else w
            base = [0] * COLS if s.op == "MUL" else self.get(s.d, w)
            self.put(s.d, wide, [d + a * b for d, a, b in zip(base, A, B)])
            if s.op == "MACC" or n > 1:
                self.tag = np.array([b >> (n - 1) & 1 for b in B], np.uint8)   # last multiplier bit
        elif s.op == "LTU":
            self.tag = np.array([a < b for a, b in zip(A, B)], np.uint8)
        elif s.op == "EQ":
            self.tag = np.array([a == b for a, b in zip(A, B)], np.uint8)

    def _tag(self, ctl, r, n):
        M = (1 << n) - 1
        t = self.tag.astype(int)
        if ctl == "load":                       # last bit wins
            t = np.array([v >> (n - 1) & 1 for v in r])
        elif ctl == "tand":
            t = t & np.array([v == M for v in r])
        elif ctl == "tor":
            t = t | np.array([v != 0 for v in r])
        self.tag = t.astype(np.uint8)


# ---- text assembler --------------------------------------------------------
def assemble(text):
    """One instruction per line, '#' comments. Operands are bit-slice ranges
    [base:bits]. Examples:
        xor  [40:32] [0:32] [80:32]        add.t [16:9] [0:8] [8:8]
        ltu  [0:8] [8:8]                   acc   [100:6] [40:1]
        or.range tag=load [0:8]            mul   [16:16] [0:8] [8:8]
    """
    prog = []
    for num, line in enumerate(text.splitlines(), 1):
        line = line.split("#")[0].strip()
        if not line:
            continue
        try:
            head, *rest = line.split()
            name, *mods = head.lower().split(".")
            regs = [tuple(map(int, m)) for m in re.findall(r"\[(\d+):(\d+)\]", line)]
            tag = next((r[4:] for r in rest if r.startswith("tag=")), "hold")
            pred = next((m for m in mods if m in ("t", "nt")), "")
            fn = {"not": "NOTA", "copy": "A", "clear": "ZERO", "set": "ONE", "tagst": "TAG"}.get(name, name.upper())
            if "range" in mods:
                d = regs[0][0] if len(regs) == 2 else None
                prog.append(rng(fn, regs[-1][0], regs[-1][1], d, tag))
            elif fn in LOGIC_FNS:
                bases = [r[0] for r in regs] + [0, 0]
                prog.append(logic(fn, *bases[:3], regs[0][1], pred=pred, tag=tag))
            elif name in ("add", "sub"):
                prog.append({"add": add, "sub": sub}[name](*(r[0] for r in regs), regs[1][1], pred=pred,
                                                            cout=regs[0][1] == regs[1][1] + 1))
            elif name == "acc":
                prog.append(acc(*regs[0], *regs[1], pred=pred))
            elif name == "mul":
                prog.append(mul(regs[0][0], regs[1][0], regs[2][0], regs[1][1]))
            elif name == "macc":
                prog.append(macc(*regs[0], regs[1][0], regs[2][0], regs[1][1]))
            elif name in ("ltu", "eq"):
                prog.append({"ltu": ltu, "eq": eq}[name](regs[0][0], regs[1][0], regs[0][1]))
            elif name == "nop":
                prog.append(Instr("NOP", write=False))
            else:
                raise ValueError(f"unknown mnemonic {name!r}")
        except (ValueError, IndexError, TypeError, KeyError) as e:
            raise ValueError(f"line {num}: {line!r}: {e}") from e
    return prog
