#!/usr/bin/env python3
"""Re-grade the shipped result files with the released grader and check the numbers against the published ones.

    python3 grader/reproduce.py

data/results/<version>.jsonl holds, per graded item, the scene state a version produced ("after", and "before" for
the tool items). Covers the 180 spec-checked items, the 78 tool items, the 204 exact adds and (0.3.0) the 24 picture items.
Prints each group next to the published figure and exits with 1 if any figure differs.
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from scenebench_grader import grade, load_items  # noqa: E402

items = {i["id"]: i for i in load_items(os.path.join(ROOT, "data", "scenebench-1.0.jsonl"))}
pub = json.load(open(os.path.join(ROOT, "data", "results", "published-rows.json")))
bench = json.load(open(os.path.join(ROOT, "data", "bench.json")))
COLUMN = {"0.2.1": "v021", "0.3.0": "v030"}


def has_geonodes(i):
    return any(f.startswith("geonodes") for f in i["checks"].get("flags", []))


GROUPS = [("spec items (OBJ single, LAY multi, CHG edit, MOV, TLS parenting + geonodes)", "yardstick_all_pass", lambda i: "checks" in i and "assert" not in i["checks"]),
          ("tool items (TLS, 26 tools x 3)", "tool_probe", lambda i: "checks" in i and "assert" in i["checks"]),
          ("exact adds (PIN)", "pin_exact", lambda i: i["area"] == "PIN"),
          ("picture items (PIC)", "pic", lambda i: i["area"] == "PIC")]
TLS_ROWS = [lambda i: i["area"] == "TLS" and "assert" in i["checks"],
            lambda i: i["area"] == "TLS" and "assert" not in i["checks"] and not has_geonodes(i),
            lambda i: i["area"] == "TLS" and "assert" not in i["checks"] and has_geonodes(i)]
bad = 0
lines = []
for col in ("0.2.1", "0.3.0"):
    tally = collections.defaultdict(lambda: [0, 0])
    tls = [[0, 0] for _ in TLS_ROWS]
    for line in open(os.path.join(ROOT, "data", "results", col + ".jsonl")):
        r = json.loads(line)
        it = items[r["id"]]
        res = grade(it, r["after"], r.get("before"))
        for name, _, test in GROUPS:
            if test(it):
                tally[name][1] += 1
                tally[name][0] += bool(res["passed"])
        for k, test in enumerate(TLS_ROWS):
            if test(it):
                tls[k][1] += 1
                tls[k][0] += bool(res["passed"])
    lines.append("Maris3D " + col)
    for name, key, _ in GROUPS:
        p, n = tally[name]
        if n:
            got, want = round(100 * p / n, 1), pub[col][key]
            bad += got != want
            lines.append("  %-80s %3d / %3d = %5.1f%%   published %5.1f%%  %s" % (name, p, n, got, want, "same" if got == want else "DIFFERENT"))
    area = round(sum(100 * p / n for p, n in tls) / len(tls), 1)
    want = bench["scores"][COLUMN[col]]["TLS"]["score_pct"]
    bad += area != want
    lines.append("  %-80s %5.1f%%   in bench.json %5.1f%%  %s" % ("TLS area (mean of the three TLS rows: 78, 18, 12 items)", area, want, "same" if area == want else "DIFFERENT"))
lines.append("all figures reproduced" if not bad else "%d figure(s) differ" % bad)
sys.stdout.write("\n".join(lines) + "\n")
sys.exit(1 if bad else 0)
