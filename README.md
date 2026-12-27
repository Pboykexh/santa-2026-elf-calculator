# Santa 2026 — The Elf Calculator: a shared-substructure solver

Precious's code project / discovery for Kaggle **Santa 2026**
(https://www.kaggle.com/competitions/santa-2026).

## The competition (researched 2026-12-27)
- $50,000 prize pool; entry/team-merger by **21 Jan 2027**, final
  submission **28 Jan 2027 23:59 UTC**.
- 1,000 scored puzzles (`scored_0001`–`scored_1000`) in `puzzles.csv`,
  plus 200 practice puzzles labelled by generator family
  (`independent`, `shared`, `multiplicative`, `mixed`, `tiny`).
- Each puzzle: starting values in registers 0…, **48 registers** total,
  targets that must each appear in some register at least once.
- Instruction: `["op", i, j, d]`, op ∈ `+ - * /`; results must be
  positive integers ≤ `value_limit`; subtraction needs a > b, division
  must be exact. Max 4,096 instructions / 128 KiB per program.
- Score = **total instruction count over all 1,000 puzzles** (lower is
  better; no private split). Public frontier found in search:
  a verified 124,849-instruction submission (~125/puzzle).

## The discovery
A target list is not N independent addition-chain problems. The win is
**shared substructure**: powers of two, factors, round neighbours and
quotients of starting values built for one target serve the next ones
for free. So this solver builds **one value-DAG per puzzle**, choosing
each new value's recipe by estimated cost *against what is already
built*:

- factorisation `n = a·b`, halving/doubling, `n = (n−1)+1`,
- round-base + small correction, quotient from a starting value,
- one-step completion from existing values (including subtracting
  down from a larger built value — this recovers the official worked
  example's 4-instruction optimum).

Two failures shaped the design, both documented in code:
1. Recipes with operands ≥ n (e.g. `(n+1)−1`) create recursion cycles.
2. Trying every recipe recursively is exponential; candidates must be
   ranked by a cheap estimator and only the winner built. Trial
   division is capped/cached for the same reason.

The DAG is emitted into 48 registers with LRU eviction; evicted values
are rematerialised from their recipe and counted honestly. An
independent `verify()` replays every program under the exact rules.

## Run
```bash
python3 solver.py --demo          # official worked example -> 4 instructions
python3 test_solver.py            # 3/3 tests
python3 benchmark.py              # synthetic family benchmark -> results.json
python3 solver.py puzzles.csv -o submission.csv   # real data (needs Kaggle download)
```

## Results (synthetic — read honestly)
No Kaggle credentials/data in this workspace, so `benchmark.py` uses
synthetic stand-ins for the five named generator families (20 targets
each, seed 2026, 10 puzzles/family). Every program verified valid.

| family | ours (mean instr.) | naive binary/target | saving |
|---|---|---|---|
| tiny | 38.7 | 236.3 | 83.6% |
| independent | 421.5 | 1355.8 | 68.9% |
| shared | 415.7 | 1324.2 | 68.6% |
| multiplicative | 362.9 | 1198.5 | 69.7% |
| mixed | 409.0 | 1344.5 | 69.6% |

This measures the value of sharing/factoring, **not** a leaderboard
score: synthetic targets are larger/more numerous than the real ones
(frontier ≈125/puzzle), and frontier solutions use exact
meet-in-the-middle chain search + large-neighbourhood search. Runtime
is ~seconds per synthetic puzzle — too slow as-is for 1,000 real
puzzles without optimisation.

## Next steps to be competitive
1. Download `puzzles.csv`/`practice_puzzles.csv` (accept rules first),
   measure per-family on real practice data.
2. Pollard-rho factorisation instead of capped trial division.
3. Meet-in-the-middle shortest chains for single hard targets;
   large-neighbourhood search (destroy/rebuild a few targets) on top
   of this DAG as the starting solution.
4. Register-pressure-aware scheduling instead of LRU rematerialisation.
