#!/usr/bin/env python3
"""Santa 2026 - The Elf Calculator solver.

Discovery / idea
----------------
A target list is not 20 independent addition-chain problems.  The win is
*shared substructure*: the same intermediate (a power of two, a factor, a
nearby round number, ``target // k``) often serves several targets.  This
solver therefore builds ONE value-DAG for the whole puzzle, choosing for
every new value the cheapest recipe it can find among

  * factorisation          n = a * b          (both factors built recursively)
  * halving / doubling     n = 2 * (n/2)      (binary method)
  * neighbour correction   n = m +/- k        (m a power-of-two multiple,
                                               k small and already cheap)
  * quotient from a start  n = s * q + r      (use a given starting value)

where "cheapest" is estimated against values already in the DAG, so

The DAG is then emitted as a 48-register program.  Registers are managed
LRU-style: starting values and 1 are pinned, anything else may be evicted
and, if needed again, rematerialised from its recipe (counted honestly).
Every emitted program can be checked with :func:`verify`.
"""
from __future__ import annotations
import argparse, csv, json, math, sys
from copy import deepcopy

OPS = {"+": lambda a, b: a + b, "-": lambda a, b: a - b,
       "*": lambda a, b: a * b, "/": lambda a, b: a // b}


class Dag:
    """value -> (op, a, b); starting values map to None."""

    def __init__(self, starts, limit):
        self.limit = limit
        self.recipe = {s: None for s in starts}
        self.order = []          # values in creation order (topological)

    def __contains__(self, v):
        return v in self.recipe

    def add(self, v, op, a, b):
        if v in self.recipe:
            return 0
        assert 1 <= v <= self.limit, v
        assert OPS[op](a, b) == v, (v, op, a, b)
        self.recipe[v] = (op, a, b)
        self.order.append(v)
        return 1

    def clone(self):
        d = Dag.__new__(Dag)
        d.limit = self.limit
        d.recipe = dict(self.recipe)
        d.order = list(self.order)
        return d


from functools import lru_cache
@lru_cache(maxsize=None)
def _factors(n):
    out, d = [], 2
    while d * d <= n and d < 5000:
        if n % d == 0:
            out.append((d, n // d))
        d += 1 if d == 2 else 2
    return out


def _est(dag, n, memo):
    """Cheap cost estimate: binary-method length, discounted if factorable."""
    if n in dag: return 0
    if n in memo: return memo[n]
    if n == 1: return 1
    e = (n.bit_length() - 1) + bin(n).count("1")  # binary-ish
    for a, b in _factors(n)[:6]:
        e = min(e, _est(dag, a, memo) + _est(dag, b, memo) + 1)
    memo[n] = e
    return e


def build(dag: Dag, n: int, depth: int = 0) -> int:
    """Add value n to dag; return number of new instructions.

    All recipes use operands < n (except one-step subtraction from an
    already-built larger value), so recursion is acyclic.  Candidates are
    ranked by _est() and only the winner is built -- trying every recipe
    recursively is exponential, which was the first version's failure.
    """
    if n in dag:
        return 0
    if n == 1:
        x = next(iter(dag.recipe))
        return dag.add(1, "/", x, x)
    for a in list(dag.recipe):
        if a < n and n - a in dag:
            return dag.add(n, "+", a, n - a)
        if a > n and a - n in dag:
            return dag.add(n, "-", a, a - n)
        if a >= 2 and n % a == 0 and n // a in dag:
            return dag.add(n, "*", a, n // a)
    memo = {}
    cand = []  # (estimated cost, kind, payload)
    for a, b in _factors(n)[:8]:
        cand.append((_est(dag, a, memo) + _est(dag, b, memo) + 1, "mul", (a, b)))
    if n % 2 == 0:
        cand.append((_est(dag, n // 2, memo) + 1, "double", n // 2))
    else:
        cand.append((_est(dag, n - 1, memo) + 2, "plus1", n - 1))
    for shift in range(3, 40):  # round base below n + small correction
        base = (n >> shift) << shift
        k = n - base
        if base >= 2 and 0 < k <= 32:
            cand.append((_est(dag, base, memo) + _est(dag, k, memo) + 1,
                         "near", (base, k)))
    for s_ in list(dag.recipe)[:32]:  # quotient from a starting value
        if s_ >= 2 and n > s_:
            q, r = divmod(n, s_)
            if q >= 2 and r <= 32:
                cand.append((_est(dag, q, memo) + _est(dag, r, memo) + 2,
                             "quot", (s_, q, r)))
    cand.sort(key=lambda c: c[0])
    _, kind, payload = cand[0]
    if kind == "mul":
        a, b = payload
        return build(dag, a, depth+1) + build(dag, b, depth+1) + dag.add(n, "*", a, b)
    if kind == "double":
        return build(dag, payload, depth+1) + dag.add(n, "+", payload, payload)
    if kind == "plus1":
        return build(dag, 1, depth+1) + build(dag, payload, depth+1) + dag.add(n, "+", payload, 1)
    if kind == "near":
        base, k = payload
        return build(dag, base, depth+1) + build(dag, k, depth+1) + dag.add(n, "+", base, k)
    s_, q, r = payload
    cost = build(dag, q, depth+1)
    if r == 0:
        return cost + dag.add(n, "*", s_, q)
    return cost + dag.add(s_ * q, "*", s_, q) + build(dag, r, depth+1) + dag.add(n, "+", s_ * q, r)


def emit(dag: Dag, starts, registers=48):
    """Emit DAG as register program with LRU eviction + rematerialisation."""
    pinned = set(starts) | {1}
    reg_of, val_in, program, tick = {}, {}, [], [0]
    last_used = {}

    def touch(v):
        tick[0] += 1
        last_used[v] = tick[0]

    for i, s in enumerate(starts):
        if s not in reg_of:
            reg_of[s] = i
            val_in[i] = s
            touch(s)

    def alloc(exclude):
        free = [r for r in range(registers) if r not in val_in]
        if free:
            return free[0]
        victims = [v for v in reg_of if v not in pinned and v not in exclude]
        victim = min(victims, key=lambda v: last_used.get(v, 0))
        r = reg_of.pop(victim)
        del val_in[r]
        return r

    def ensure(v):
        if v in reg_of:
            touch(v)
            return reg_of[v]
        op, a, b = dag.recipe[v]
        ra, rb = ensure(a), ensure(b)
        r = alloc(exclude={a, b})
        program.append([op, ra, rb, r])
        reg_of[v] = r
        val_in[r] = v
        touch(v)
        return r

    for v in dag.order:
        ensure(v)
    return program


def solve_puzzle(starts, targets, limit, registers=48):
    dag = Dag(starts, limit)
    # similar magnitudes together -> maximal reuse of intermediates
    for t in sorted(set(targets), key=lambda x: (x.bit_length(), x)):
        build(dag, t)
    program = emit(dag, starts, registers)
    ok, msg = verify(starts, targets, limit, program, registers)
    assert ok, msg
    return program


def verify(starts, targets, limit, program, registers=48):
    regs = [None] * registers
    for i, s in enumerate(starts):
        regs[i] = s
    covered = {v for v in regs if v is not None}
    for step, (op, i, j, d) in enumerate(program):
        if op not in OPS or not all(0 <= r < registers for r in (i, j, d)):
            return False, f"step {step}: bad instruction"
        a, b = regs[i], regs[j]
        if a is None or b is None:
            return False, f"step {step}: undefined register"
        if op == "-" and a <= b:
            return False, f"step {step}: non-positive subtraction"
        if op == "/" and (b == 0 or a % b):
            return False, f"step {step}: inexact division"
        v = OPS[op](a, b)
        if not (1 <= v <= limit):
            return False, f"step {step}: value {v} out of range"
        regs[d] = v
        covered.add(v)
    missing = [t for t in targets if t not in covered]
    if missing:
        return False, f"missing targets {missing[:5]}"
    if len(program) > 4096:
        return False, "over 4096 instructions"
    return True, f"ok: {len(program)} instructions, {len(targets)} targets"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("puzzles", nargs="?", help="puzzles.csv from Kaggle")
    ap.add_argument("-o", "--out", default="submission.csv")
    ap.add_argument("--demo", action="store_true", help="run worked example")
    args = ap.parse_args(argv)
    if args.demo or not args.puzzles:
        starts, targets, limit = [3], [1, 2, 5, 8], 10**6
        prog = solve_puzzle(starts, targets, limit)
        print("example starts", starts, "targets", targets)
        print(json.dumps(prog))
        print(verify(starts, targets, limit, prog)[1])
        return 0
    total = 0
    with open(args.puzzles, newline="") as f, open(args.out, "w", newline="") as g:
        w = csv.writer(g)
        w.writerow(["id", "program"])
        for row in csv.DictReader(f):
            starts = json.loads(row["starting_values"])
            targets = json.loads(row["targets"])
            limit = int(row["value_limit"])
            prog = solve_puzzle(starts, targets, limit,
                                int(row.get("registers") or 48))
            total += len(prog)
            w.writerow([row["id"], json.dumps(prog, separators=(",", ":"))])
    print(f"wrote {args.out}: total instructions {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
