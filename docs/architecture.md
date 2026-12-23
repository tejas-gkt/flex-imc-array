# Architecture

```
 instr --> sequencer --micro-op--> row decoders (RWL, RWLB) --> 256 x 64 10T array
            (bit-serial                                          |RBL     |RBLB
             expansion)                                          v        v
                                                       64 x column_peripheral
                                                  [logic | full adder | carry | tag]
                                                                 |
                                          write-back in the same cycle (tag-masked)
```

Data is stored **bit-sliced**: bit i of an operand based at row `a` sits in row
`a+i`, and every column is an independent lane. One instruction acts on all
64 lanes.

## Reconfigurable sensing

Each cell has two decoupled read stacks with separate wordlines.

- `RBL` falls if any selected cell stores 1, so it reads **NOR**.
- `RBLB` falls if any selected cell stores 0, so it reads **AND**.

| Mode | Rows on RBL | Rows on RBLB | Used for |
|---|---|---|---|
| joint | a, b | a, b | AND, OR, XOR, NAND, NOR, XNOR, ADD |
| split | a | b | SUB, compare, AND-NOT, copy, NOT |
| range | a .. a+n-1 | the same | OR / AND of up to 32 rows in one cycle |
| a-only | a | none | carry ripple, tag load |

The adder needs only propagate and generate, and both modes supply them:

| | propagate | generate |
|---|---|---|
| joint (A + B) | `~(RBL \| RBLB)` | `RBLB` |
| split (A + ~B) | `RBL ^ RBLB` | `~(RBL \| RBLB)` |

Subtraction and comparison therefore need no pass that first stores ~B.
In Boolean modes the adder inputs are held at zero (operand isolation).

## Instructions

`n` is the operand width (1..32) and `w` the accumulator width (up to 64).

| Instruction | Effect | Cycles |
|---|---|---|
| `LOGIC fn` | D = fn(A, B), and/or update the tag | n |
| `RANGE fn` | 1-bit OR / AND / NOR / NAND over n rows | 1 |
| `ADD`, `SUB` | D = A ± B, optional carry-out bit | n (+1) |
| `ACC` | D[w] += A[n] | w |
| `MUL` | D[2n] = A × B, unsigned | n² + 2n − 1 (2 when n = 1) |
| `MACC` | D[w] += A × B | n(w + 1) − n(n−1)/2 |
| `LTU`, `EQ` | tag = (A < B), tag = (A == B) | n |

`LOGIC`, `RANGE`, `ADD`, `SUB` and `ACC` can be predicated on the tag, which
gives per-lane if/else. `MUL` and `MACC` overwrite the tag. Shifts and rotates
are free or nearly free, because they are only a change of row addresses.

**Mode switches cost no cycles.** `ready` is asserted during the last micro-op,
so the next instruction starts on the next clock whatever its mode.

**Operand rules.** `MUL`, `MACC` and `ACC` destinations must not overlap their
sources. `LOGIC`, `ADD` and `SUB` may work in place, but not partly overlapped.
The assembler rejects illegal layouts. The hardware does not check.

The bit layout of the instruction word is documented at the top of
`rtl/sequencer.sv`, and the assembly syntax in `model/isa.py`.
