#!/usr/bin/env python3
"""Synthetic benchmark mimicking Santa 2026 generator families.

Families named in practice_puzzles.csv: independent, shared,
multiplicative, mixed, tiny.  We cannot download the real puzzles here
(no Kaggle credentials in this workspace), so these are honest synthetic
stand-ins -- the point is measuring *relative* gain from sharing/factoring,
not claiming a leaderboard score.
"""
import json, random, statistics
from solver import Dag, build, emit, solve_puzzle, verify

LIMIT = 10**18


def naive(starts, targets):
    """Binary method per target, no sharing between targets."""
    total = 0
    for t in targets:
        dag = Dag(starts, LIMIT)
        # force pure binary by building with a fresh dag each time is not
        # enough (build() factors), so count bits directly:
        total += (t.bit_length() - 1) + bin(t).count("1") - 1 + 1  # +1 for the 1
    return total


def gen(rng, family, n=20):
    if family == "tiny":
        return [rng.randint(2, 9)], [rng.randint(2, 500) for _ in range(n)]
    if family == "independent":
        return [rng.randint(2, 99)], [rng.randint(10**8, 10**14) for _ in range(n)]
    if family == "shared":
        base = rng.randint(10**5, 10**7)
        return [rng.randint(2, 99)], [base * rng.randint(100, 10**7) + rng.randint(0, 50)
                                      for _ in range(n)]
    if family == "multiplicative":
        return [rng.randint(2, 99)], [rng.randint(10**3, 10**6) * rng.randint(10**3, 10**7)
                                      for _ in range(n)]
    if family == "mixed":
        s, a = gen(rng, "shared", n // 2)
        _, b = gen(rng, "independent", n - n // 2)
        return s, a + b
    raise ValueError(family)


def main():
    rng = random.Random(2026)
    rows = []
    for family in ["tiny", "independent", "shared", "multiplicative", "mixed"]:
        ours, base = [], []
        for _ in range(10):
            starts, targets = gen(rng, family)
            prog = solve_puzzle(starts, targets, LIMIT)
            ok, msg = verify(starts, targets, LIMIT, prog)
            assert ok, msg
            ours.append(len(prog)); base.append(naive(starts, targets))
        rows.append({"family": family, "puzzles": len(ours),
                     "ours_mean": round(statistics.mean(ours), 1),
                     "naive_binary_mean": round(statistics.mean(base), 1),
                     "saving_pct": round(100 * (1 - statistics.mean(ours) / statistics.mean(base)), 1)})
        print(rows[-1])
    with open("results.json", "w") as f:
        json.dump({"synthetic": True, "seed": 2026, "rows": rows}, f, indent=2)
    print("wrote results.json")


if __name__ == "__main__":
    main()
