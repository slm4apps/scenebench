#!/usr/bin/env python3
"""Check the release files against each other and print the results table.

Usage:  python3 scripts/verify.py
Needs only Python 3. No model, no app. Exit code 0 = everything agrees.
"""
import collections
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
bench = json.load(open(os.path.join(ROOT, "data", "bench.json")))
items_path = os.path.join(ROOT, "data", "scenebench-1.0.jsonl")
problems = []


def check(ok, msg):
    if not ok:
        problems.append(msg)


# 1. the results file agrees with itself
areas = {a["code"]: a for a in bench["areas"]}
check(sum(a["items"] for a in bench["areas"]) == bench["total_items"], "area item counts do not add up to total_items")
for col in bench["columns"]:
    for code, cell in bench["scores"][col["id"]].items():
        check(code in areas, "unknown area %s" % code)
        if cell is not None:
            check(0 <= cell["score_pct"] <= 100, "%s %s: score out of range" % (col["id"], code))
            check(cell["rows_measured"] <= cell["rows_in_area"], "%s %s: more rows measured than rows in the area" % (col["id"], code))

# 2. the items file agrees with the results file
counts, clean = collections.Counter(), collections.Counter()
ids = set()
with open(items_path, "rb") as f:
    digest = hashlib.sha256(f.read()).hexdigest()
for line in open(items_path, encoding="utf-8"):
    r = json.loads(line)
    check(r["id"] not in ids, "duplicate id %s" % r["id"])
    ids.add(r["id"])
    check(r["id"].startswith("SB1-%s-" % r["area"]), "id %s does not match its area" % r["id"])
    counts[r["area"]] += 1
    clean[r["area"]] += bool(r["clean"])
for code, a in areas.items():
    check(counts[code] == a["items"], "%s: %d items in the file, %d in bench.json" % (code, counts[code], a["items"]))
check(sum(counts.values()) == bench["total_items"], "item file total differs from bench.json")

# 2b. pictures and results files exist
for line in open(items_path, encoding="utf-8"):
    r = json.loads(line)
    if r.get("picture"):
        check(os.path.exists(os.path.join(ROOT, r["picture"])), "missing picture " + r["picture"])
for col in bench["columns"]:
    check(os.path.exists(os.path.join(ROOT, "data", "results", col["label"] + ".jsonl")), "missing results file for " + col["label"])

# 3. SHA256SUMS
sums = os.path.join(ROOT, "data", "SHA256SUMS")
if os.path.exists(sums):
    for line in open(sums):
        want, name = line.split()
        have = hashlib.sha256(open(os.path.join(ROOT, "data", name), "rb").read()).hexdigest()
        check(want == have, "checksum differs for %s" % name)

# 4. print the table
cols = bench["columns"]
print("SceneBench: %d items, %d areas (%d clean test items)" % (sum(counts.values()), len(counts), sum(clean.values())))
print("items file sha256: %s\n" % digest)
print("%-34s %6s %6s" % ("Area", "Items", "Clean") + "".join(" %-18s" % c["label"] for c in cols))
for code, a in areas.items():
    row = "%-34s %6d %6d" % (code + " " + a["name"], counts[code], clean[code])
    for c in cols:
        cell = bench["scores"][c["id"]].get(code)
        row += " %-18s" % ("not run yet" if cell is None else "%.1f%% (%d of %d rows)" % (cell["score_pct"], cell["rows_measured"], cell["rows_in_area"]))
    print(row)
row = "%-34s %6d %6s" % ("PIN exact (exactly right)", bench["pin_exact_n"], "")
for c in cols:
    row += " %-18s" % ("%.1f%%" % bench["pin_exact_pct"][c["id"]])
print(row)

if problems:
    print("\nPROBLEMS:")
    for p in problems:
        print(" -", p)
    sys.exit(1)
print("\nOK: results file, items file and checksums agree.")
