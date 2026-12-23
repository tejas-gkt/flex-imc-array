# flex-imc-array

An SRAM array that computes in place and switches between bit-serial arithmetic
and Boolean logic from one cycle to the next. It has 256 rows and 64 columns.
Every column is a small processor with its own carry and tag bit.

- **Synthesisable SystemVerilog:** sequencer, row decoders, reconfigurable column peripheral
- **Instruction set, assembler and golden model** in Python
- **Five example programs,** from ChaCha20 quarter rounds to near-duplicate search
- **SPICE check** of the read port with the open SKY130 device models

> The bitcell array is a functional model. [docs/modeling.md](docs/modeling.md)
> says what a custom macro would still need, and where the energy data comes from.

## Idea

Selecting two rows at once makes the bitlines compute NOR and AND. Many designs
stop there. Here the two read ports have separate wordlines, so the same bitlines
can also deliver A and B individually. One small peripheral then covers every
two-input Boolean function, addition, and single-pass subtraction and compare.
Selecting a range of rows gives a wide OR or AND in one cycle.

[docs/architecture.md](docs/architecture.md) has the details and the instruction set.

## Switching modes inside an algorithm

![Mode timeline](results/mode_timeline.png)

| Program (64 lanes in parallel) | Cycles | Boolean | Arithmetic | Mode switches |
|---|---|---|---|---|
| Hamming search: XOR, adder tree, compare | 126 | 63 | 63 | 63 |
| Filtered sum: compare, filter logic, multiply, mask | 107 | 43 | 64 | 15 |
| Alpha blend | 195 | 39 | 156 | 29 |
| ChaCha20 quarter round | 256 | 128 | 128 | 7 |
| Saturating ReLU | 26 | 26 | 0 | 0 |

Cycle counts are measured on the RTL. A switch costs no cycle.

## Where it wins and where it does not

Array access energy against loading operands, computing elsewhere and storing the
result (published 28 nm figures, ALU and data movement excluded):

![Energy by instruction](results/instruction_energy.png)

- **Boolean operations, add and accumulate win** by 1.3x to 1.6x on access energy
  alone. A wide OR over 8 rows wins by 4.9x.
- **Bit-serial multiplication loses** by 4.5x. It pays off only if moving the data
  costs more than about 0.2 pJ per bit.
- **Whole programs** lose to an ideal processor that loads inputs once and keeps
  everything else in registers. The break-even transfer cost ranges from
  0.05 pJ/bit (ChaCha20) to 0.56 pJ/bit (alpha blend). See
  [results/applications.csv](results/applications.csv).

This makes the array a good fit for logic-heavy work with short additions, and a
poor one for multiply-heavy work on data that is already near a processor.

## Quick start

```sh
sudo apt install iverilog verilator yosys      # ngspice only for `make data`
pip install -r requirements.txt

make test                         # 66 tests
make wave APP=hamming_search      # run one program, write build/wave.vcd
cd model && python3 demo.py ../docs/example.asm    # run your own assembly
make experiments                  # regenerate results/
make synth                        # Yosys cell counts
```

A program in assembly, where `[row:bits]` names a bit-sliced operand:

```
ltu    [0:8] [8:8]            # tag = A < B
copy   [16:8] [0:8]           # result = A
copy.t [16:8] [8:8]           # where tag: result = B
```

## Verification

- **Random programs:** 40 programs of 40 instructions each. The full memory, all
  tags and the cycle count must match the golden model.
- **Exhaustive:** all 256 pairs of 4-bit operands for add, subtract, multiply,
  multiply-accumulate and both compares.
- **Independent reference:** the golden model computes on integers, not bit by
  bit, so it cannot share a bit-serial bug with the RTL.
- **Applications** are checked against NumPy, and ChaCha20 also against the RFC 8439 vector.
- **Sensing:** the slowest cell discharges in 6.5 ns (6 sigma) and the leakiest
  bitline holds for over 6 µs, across 45 corner / temperature / supply points.

The digital part synthesises to 15,441 generic cells, of which a column
peripheral takes 88. The array itself is not counted.

## Layout

| Path | Contents |
|---|---|
| `rtl/` | array model, column peripheral, sequencer, top level |
| `tb/` | testbench |
| `model/` | ISA and golden model, programs, co-simulation, experiments |
| `spice/`, `data/` | read-port study and its results |
| `tests/` | pytest suite |
| `docs/` | architecture, modelling notes, assembly example |

## Background

- [Neural Cache](https://arxiv.org/abs/1805.03718) (ISCA 2018), the bit-serial in-SRAM arithmetic this design builds on. Its 8-bit multiply takes n² + 5n − 2 = 102 cycles; the schedule here takes 79
- [RFC 8439](https://www.rfc-editor.org/rfc/rfc8439), ChaCha20
- [SkyWater SKY130 PDK](https://github.com/google/skywater-pdk), Apache-2.0

## Licence

MIT, see [LICENSE](LICENSE).
