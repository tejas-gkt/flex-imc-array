# Modelling notes: what is simulated, what is assumed

| Block | Representation |
|---|---|
| Sequencer, decoders, column peripherals | synthesisable RTL |
| 10T array | functional RTL model (NOR / AND of selected rows). It would be a custom macro |
| Read-port timing and leakage | ngspice with SKY130 `nfet_01v8` models |
| Energy | published 28 nm numbers, see below |

## Sensing study (`spice/sense_margin.py`)

Digital sensing works if the slowest correct discharge finishes well before the
leakiest precharged bitline falls. Results over 45 PVT points:

- slowest one-cell discharge to VDD/2: 6.5 ns (mean + 6 sigma; fs, 125 °C, 1.62 V)
- fastest false discharge, with 255 leaking cells: above 6 µs
- window ratio: above 2,500 everywhere, so leakage does not limit this array

Assumptions: 300 fF bitline load (not extracted), W/L = 0.42/0.15 um devices, and
an ideal VDD/2 sense threshold. A real sense amplifier with a smaller swing would
be faster but would need an offset budget. The study supports a clock of around
100 MHz in SKY130 if half the cycle is given to sensing. This is an estimate from
the read port alone, not a timing sign-off.

## Energy

Both numbers come from one source, the 28 nm SPICE results in
[Neural Cache (Eckert et al., ISCA 2018)](https://arxiv.org/abs/1805.03718), per
256 bitlines:

- compute cycle (two reads, logic, write-back): 25.7 pJ
- ordinary access: 13.9 pJ

Every cycle here is charged as a full compute cycle, even when it reads one row
or skips the write. The comparison excludes the baseline's ALU and data movement,
so it understates the case for in-memory computing. The *break-even transfer
energy* column shows how much moving one bit to a processor and back must cost
before the array wins.

Limits: the paper's array uses different bitcells and a different node from the
SPICE study here, and wide `RANGE` operations are assumed to cost the same as
two-row ones.

## Not covered

- Cell write margin, layout, wordline RC and extracted parasitics.
- The transpose step that converts ordinary word-parallel data to bit slices.
- Signed multiplication. Two's-complement addition and subtraction work as they are.
