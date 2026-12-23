"""Example workloads. Each returns (memory, program, check) where check(mem, tag)
compares the final array state with a plain NumPy computation."""
import numpy as np

from isa import COLS, Golden, add, logic, ltu, macc, mul, rng


def _mem(*fields):
    g = Golden()
    for base, n, vals in fields:
        g.put(base, n, vals)
    return g.mem


def _get(mem, base, n):
    return np.array(Golden(mem).get(base, n), dtype=object)


def hamming_search(seed=0):
    """Near-duplicate search: which of 64 stored 32-bit descriptors are within
    Hamming distance 8 of the query? Boolean XOR, then a bit-serial adder tree,
    then a compare."""
    r = np.random.default_rng(seed)
    query = int(r.integers(1 << 32))
    db = [query ^ int(np.bitwise_or.reduce(1 << r.integers(0, 32, r.integers(0, 14)), initial=0)) for _ in range(COLS)]
    Q, D, X, S, TH = 0, 32, 64, 96, 240
    mem = _mem((Q, 32, [query] * COLS), (D, 32, db), (TH, 6, [9] * COLS))
    p = [logic("XOR", X, D, Q, 32)]
    # adder tree: 32x1 -> 16x2 -> 8x3 -> 4x4 -> 2x5 -> 1x6 bits
    src, width, count, dst = X, 1, 32, S
    while count > 1:
        for k in range(count // 2):
            p.append(add(dst + k * (width + 1), src + 2 * k * width, src + (2 * k + 1) * width, width, cout=True))
        src, dst = dst, dst + (count // 2) * (width + 1)
        width, count = width + 1, count // 2
    p.append(ltu(src, TH, 6))
    expect = np.array([(query ^ d).bit_count() <= 8 for d in db])
    return mem, p, lambda m, t: np.array_equal(t == 1, expect)


def filtered_sum(seed=0):
    """Analytics scan over 64 rows: revenue = price * qty where
    price < limit AND (region_a OR region_b) AND NOT returned, else 0."""
    r = np.random.default_rng(seed)
    price, qty = r.integers(0, 256, COLS), r.integers(0, 256, COLS)
    ra, rb, ret = (r.integers(0, 2, COLS) for _ in range(3))
    P, QT, LIM, A, B, R, T, OUT = 0, 8, 16, 24, 25, 26, 27, 32
    mem = _mem((P, 8, price), (QT, 8, qty), (LIM, 8, [180] * COLS), (A, 1, ra), (B, 1, rb), (R, 1, ret))
    p = [ltu(P, LIM, 8), rng("OR", A, 2, tag="tand"), logic("NOTA", 0, R, write=False, tag="tand"),
         logic("TAG", T), mul(OUT, P, QT, 8)]
    # MUL uses the tag latch, so restore the filter bit from row T.
    p += [logic("A", 0, T, write=False, tag="load"), logic("ZERO", OUT, n=16, pred="nt")]
    expect = np.where((price < 180) & ((ra | rb) == 1) & (ret == 0), price * qty, 0)
    return mem, p, lambda m, t: np.array_equal(_get(m, OUT, 16), expect)


def alpha_blend(seed=0):
    """out = (fg * alpha + bg * (255 - alpha)) >> 8 on 64 pixels. The shift is
    free: the result is read from higher rows."""
    r = np.random.default_rng(seed)
    fg, bg, al = (r.integers(0, 256, COLS) for _ in range(3))
    F, B, A, NA, OUT = 0, 8, 16, 24, 32
    mem = _mem((F, 8, fg), (B, 8, bg), (A, 8, al))
    p = [logic("NOTA", NA, A, n=8), mul(OUT, F, A, 8), macc(OUT, 16, B, NA, 8)]
    return mem, p, lambda m, t: np.array_equal(_get(m, OUT + 8, 8), (fg * al + bg * (255 - al)) >> 8)


def chacha_quarter_round(seed=0):
    """64 ChaCha20 quarter rounds in parallel: add, XOR and rotate alternate, so
    the array changes mode at almost every instruction. Column 0 holds the test
    vector of RFC 8439 section 2.1.1."""
    r = np.random.default_rng(seed)
    M = 0xFFFFFFFF
    v = [list(map(int, r.integers(0, 1 << 32, COLS))) for _ in range(4)]
    for w, x in zip(v, (0x11111111, 0x01020304, 0x9B8D6F43, 0x01234567)):
        w[0] = x
    base = {"a": 0, "b": 32, "c": 64, "d": 96}
    mem, free, p = _mem(*((base[k], 32, w) for k, w in zip("abcd", v))), 128, []

    def xor_rot(x, y, k):
        nonlocal free
        old, new = base[x], free
        # bit i of x ^ y lands in bit (i + k) mod 32: two LOGIC runs, no shifter
        p.append(logic("XOR", new + k, old, base[y], 32 - k))
        p.append(logic("XOR", new, old + 32 - k, base[y] + 32 - k, k))
        base[x], free = new, old

    for x, y, z, k in (("a", "b", "d", 16), ("c", "d", "b", 12), ("a", "b", "d", 8), ("c", "d", "b", 7)):
        p.append(add(base[x], base[x], base[y], 32))
        xor_rot(z, x, k)

    def ref(a, b, c, d):
        rot = lambda x, k: (x << k | x >> 32 - k) & M
        a = a + b & M; d = rot(d ^ a, 16); c = c + d & M; b = rot(b ^ c, 12)
        a = a + b & M; d = rot(d ^ a, 8); c = c + d & M; b = rot(b ^ c, 7)
        return a, b, c, d

    expect = list(zip(*(ref(*x) for x in zip(*v))))
    assert [e[0] for e in expect] == [0xEA2A92F4, 0xCB1CF8CE, 0x4581472E, 0x5881C4BB]
    return mem, p, lambda m, t: all(np.array_equal(_get(m, base[k], 32), e) for k, e in zip("abcd", expect))


def saturating_relu(seed=0):
    """Neural-network activation: clamp signed 12-bit sums to 0..255. Wide OR
    replaces two compares."""
    r = np.random.default_rng(seed)
    x = r.integers(-2048, 2048, COLS)
    X, OUT = 0, 16
    mem = _mem((X, 12, x & 0xFFF))
    p = [logic("A", OUT, X, n=8), rng("OR", X + 8, 3, tag="load"), logic("ONE", OUT, n=8, pred="t"),
         logic("A", 0, X + 11, write=False, tag="load"), logic("ZERO", OUT, n=8, pred="t")]
    return mem, p, lambda m, t: np.array_equal(_get(m, OUT, 8), np.clip(x, 0, 255))


APPS = {"hamming_search": hamming_search, "filtered_sum": filtered_sum, "alpha_blend": alpha_blend,
        "chacha_quarter_round": chacha_quarter_round, "saturating_relu": saturating_relu}
# Bits per column a conventional core must at least load and store: inputs + outputs.
IO_BITS = {"hamming_search": 32 + 1, "filtered_sum": 8 + 8 + 3 + 16, "alpha_blend": 24 + 8,
           "chacha_quarter_round": 256, "saturating_relu": 12 + 8}
