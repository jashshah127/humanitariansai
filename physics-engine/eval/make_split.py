"""
FREEZE THE DEV / TEST SPLIT for the UGPhysics problems we measure on.

Why: building cards against the same problems we score on inflates the result. So the
pool is split ONCE, with a fixed seed, into
  - dev  : problems we may look at, debug, and build cards from;
  - test : problems we never open while building. They are run only at checkpoints,
           and their result is the honest number for the report.

Every problem already looked at, or already used to build a card, is forced into dev.
The rest are split per topic (so each topic is represented in both sets), 60/40.

The split is written once. Re-running refuses to overwrite it unless --force is given,
because changing the split after looking at results defeats its purpose.

Usage (from physics-engine/):
    python eval/make_split.py
Then run on one side:
    python eval/run_benchmark.py --ids eval/split_dev.txt --out benchmark_dev.json
Only at checkpoints:
    python eval/run_benchmark.py --ids eval/split_test.txt --out benchmark_test.json

Input: eval/difficulty_rows.csv (from eval/difficulty_audit.py). The output files hold
problem IDs only, no problem text, so they are safe to commit -- and should be, so the
split is on record.
"""
import argparse
import datetime
import os
import random
import sys
from collections import defaultdict

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DEV_PATH = os.path.join(HERE, "split_dev.txt")
TEST_PATH = os.path.join(HERE, "split_test.txt")

SEED = 20261130
DEV_FRACTION = 0.6

# Problems that must be in dev, with the reason. Add to this list (and re-split only with
# --force, before any test result has been looked at) if anything else was seen.
FORCED_DEV = {
    # Looked at while building and testing the cache / scoring / planning fixes.
    "ClassicalMechanics-1533": "looked at (first 10)",
    "ClassicalMechanics-1536": "looked at; MECH-CIRC-FRICTION built from it",
    "ClassicalMechanics-1539": "looked at (first 10)",
    "ClassicalMechanics-1544": "looked at; wave card built from it",
    "ClassicalMechanics-1545": "looked at (first 10)",
    "ClassicalElectromagnetism-6": "looked at (first 10)",
    "ClassicalElectromagnetism-11": "looked at; EM-ELEC-IMAGE-PLANE built from it",
    "ClassicalElectromagnetism-17": "looked at (first 10)",
    "ClassicalElectromagnetism-21": "looked at (first 10)",
    "ClassicalElectromagnetism-23": "looked at (first 10)",
    # The wave cards were checked against these published answers (COVERAGE.md):
    # the y = 0.2 sin[pi(0.5x - 30t)] wave, 0.4 sin + 0.3 cos amplitude, Moon escape velocity.
    "ClassicalMechanics-1583": "same wave equation the wave card was built from",
    "ClassicalMechanics-1596": "same wave equation the wave card was built from",
    "ClassicalMechanics-1643": "same wave equation the wave card was built from",
    "ClassicalMechanics-2364": "same wave equation the wave card was built from",
    "ClassicalMechanics-1561": "amplitude-combination card checked against it",
    "ClassicalMechanics-1566": "escape-velocity card checked against it",
    "ClassicalMechanics-1717": "escape-velocity card checked against it",
}


def load_pool(rows_csv):
    if not os.path.exists(rows_csv):
        sys.exit(f"missing {rows_csv}\nRun first: python eval/difficulty_audit.py "
                 f"--rows eval/difficulty_rows.csv")
    df = pd.read_csv(rows_csv)
    pool = df[df["reach"].astype(bool) & (df["answer_kind"] == "numeric")]
    return pool[["problem_id", "topic"]].sort_values("problem_id").reset_index(drop=True)


def make_split(pool, seed=SEED, dev_fraction=DEV_FRACTION, forced=FORCED_DEV):
    """Per topic: forced problems go to dev, then fill dev up to dev_fraction of the topic
    from a seeded shuffle; everything else goes to test. Deterministic for a given seed."""
    rng = random.Random(seed)
    by_topic = defaultdict(list)
    for pid, topic in zip(pool["problem_id"], pool["topic"]):
        by_topic[topic].append(pid)

    dev, test, report = [], [], []
    for topic in sorted(by_topic):
        ids = sorted(by_topic[topic])
        forced_here = [p for p in ids if p in forced]
        rest = [p for p in ids if p not in forced]
        rng.shuffle(rest)
        target = round(dev_fraction * len(ids))
        n_more = max(0, target - len(forced_here))
        topic_dev = forced_here + rest[:n_more]
        topic_test = rest[n_more:]
        dev += topic_dev
        test += topic_test
        report.append((topic, len(ids), len(topic_dev), len(forced_here), len(topic_test)))
    return sorted(dev), sorted(test), report


def write_ids(path, ids, header):
    with open(path, "w", encoding="utf-8") as f:
        for line in header:
            f.write(f"# {line}\n")
        for pid in ids:
            f.write(pid + "\n")


def main():
    ap = argparse.ArgumentParser(description="Freeze the UGPhysics dev/test split.")
    ap.add_argument("--rows", default=os.path.join(HERE, "difficulty_rows.csv"))
    ap.add_argument("--force", action="store_true",
                    help="overwrite an existing split (only before any test result was seen)")
    args = ap.parse_args()

    if (os.path.exists(DEV_PATH) or os.path.exists(TEST_PATH)) and not args.force:
        sys.exit("A split already exists (eval/split_dev.txt / eval/split_test.txt). It is "
                 "frozen on purpose.\nUse --force only if no test-set result has been looked at.")

    pool = load_pool(args.rows)
    missing = sorted(set(FORCED_DEV) - set(pool["problem_id"]))
    dev, test, report = make_split(pool)

    stamp = datetime.date.today().isoformat()
    common = [f"frozen {stamp}, seed {SEED}, dev fraction {DEV_FRACTION}",
              f"pool: {len(pool)} problems (in reach, numeric answer) from eval/difficulty_rows.csv",
              "made by eval/make_split.py -- do not edit by hand"]
    write_ids(DEV_PATH, dev, ["DEV set: may be looked at and built from"] + common)
    write_ids(TEST_PATH, test, ["TEST set: never open these rows while building; "
                                "run only at checkpoints"] + common)

    print(f"{'topic':24} {'pool':>5} {'dev':>5} {'forced':>7} {'test':>5}")
    for topic, n, d, f, t in report:
        print(f"{topic:24} {n:>5} {d:>5} {f:>7} {t:>5}")
    print(f"{'TOTAL':24} {len(pool):>5} {len(dev):>5} "
          f"{sum(r[3] for r in report):>7} {len(test):>5}")
    if missing:
        print(f"\nnote: forced-dev IDs not in the pool (ignored): {missing}")
    print(f"\nwrote {DEV_PATH}\nwrote {TEST_PATH}")


if __name__ == "__main__":
    main()