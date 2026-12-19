#!/usr/bin/env python3
"""Draw the pictures in docs/img from data/bench.json. Only numbers from that file are drawn.
Usage: python3 scripts/make_figures.py   (needs matplotlib)"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "img")
os.makedirs(OUT, exist_ok=True)
bench = json.load(open(os.path.join(ROOT, "data", "bench.json")))
INK, PAPER, SIGNAL, SAND, MUTED = "#15130F", "#F6F1E7", "#FF5A1F", "#D9D0BD", "#5b564b"
BLUE = "#2a78d6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 13})
N = bench["total_items"]
NA = len(bench["areas"])


def save(fig, name):
    fig.savefig(os.path.join(OUT, name), dpi=130, facecolor=fig.get_facecolor())
    plt.close(fig)


# 1. banner
fig = plt.figure(figsize=(12, 3.2), facecolor=INK)
fig.text(0.05, 0.62, "SceneBench", color=PAPER, fontsize=38, fontweight="bold", va="center")
fig.text(0.05, 0.36, "A test set for models that build and edit 3D scenes from plain English.", color=SAND, fontsize=17, va="center")
fig.text(0.05, 0.14, "%s requests  |  %d areas  |  checked on the scene that comes out" % (format(N, ","), NA), color=SIGNAL, fontsize=14, va="center")
save(fig, "banner.png")

# 2. how it works
fig, ax = plt.subplots(figsize=(12, 3.6), facecolor="white")
ax.set_xlim(0, 12); ax.set_ylim(0, 3.6); ax.axis("off")
steps = [("Request", "one plain-words\nrequest"), ("Your model", "answers with\ntool calls"), ("Scene", "calls run on the app\nor a stand-in scene"),
         ("Check", "the scene is read back\nand scored per skill")]
for i, (t, s) in enumerate(steps):
    x = 0.3 + i * 3.0
    ax.add_patch(FancyBboxPatch((x, 1.0), 2.4, 1.7, boxstyle="round,pad=0.04,rounding_size=0.12", fc=PAPER if i != 3 else SIGNAL, ec=INK, lw=1.6))
    ax.text(x + 1.2, 2.2, t, ha="center", va="center", fontsize=16, fontweight="bold", color=INK)
    ax.text(x + 1.2, 1.55, s, ha="center", va="center", fontsize=11.5, color=INK)
    if i < 3:
        ax.add_patch(FancyArrowPatch((x + 2.45, 1.85), (x + 2.95, 1.85), arrowstyle="-|>", mutation_scale=18, color=INK, lw=1.6))
ax.text(6, 0.35, "Talk items are the exception: the answer is words, and the scene must stay as it was.", ha="center", fontsize=12, color=MUTED)
save(fig, "how-it-works.png")

# 3. results chart
areas = bench["areas"]
cols = bench["columns"]
fig, ax = plt.subplots(figsize=(12, 6), facecolor="white")
w = 0.38
colors = [SAND, BLUE if False else SIGNAL]
for j, c in enumerate(cols):
    for i, a in enumerate(areas):
        cell = bench["scores"][c["id"]].get(a["code"])
        x = i + (j - 0.5) * w
        if cell is None:
            ax.text(x, 4, "not run yet", ha="center", va="bottom", fontsize=8.5, color=MUTED, rotation=90)
        else:
            ax.bar(x, cell["score_pct"], w * 0.95, color=colors[j], ec=INK, lw=0.8, label=c["label"] if i == 0 or (i == 8 and j == 0) else None)
            ax.text(x, cell["score_pct"] + 1.2, "%.1f" % cell["score_pct"], ha="center", fontsize=8.5, color=INK, rotation=90 if False else 0)
ax.set_xticks(range(len(areas)))
ax.set_xticklabels(["%s\n%s" % (a["code"], format(a["items"], ",")) for a in areas], fontsize=10)
ax.set_ylim(0, 112); ax.set_ylabel("score, percent")
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
h, l = ax.get_legend_handles_labels()
seen = dict(zip(l, h))
ax.legend(seen.values(), seen.keys(), frameon=False, loc="upper left", ncol=2)
ax.set_title("Area scores by version (area code and item count under each group)", loc="left", fontsize=14, fontweight="bold")
fig.text(0.01, 0.01, "Source: data/bench.json. Each score is the mean of the result rows measured for the area; see docs/HOW-IT-SCORES.md.", fontsize=9, color=MUTED)
fig.tight_layout(rect=(0, 0.03, 1, 1))
save(fig, "results.png")

# 4. items per area
fig, ax = plt.subplots(figsize=(12, 4.6), facecolor="white")
srt = sorted(areas, key=lambda a: -a["items"])
ax.barh([a["code"] + "  " + a["name"] for a in srt][::-1], [a["items"] for a in srt][::-1], color=INK)
for i, a in enumerate(srt[::-1]):
    ax.text(a["items"] + 15, i, format(a["items"], ","), va="center", fontsize=10)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.set_xlim(0, max(a["items"] for a in areas) * 1.12)
ax.set_title("%s items in %d areas" % (format(N, ","), NA), loc="left", fontsize=14, fontweight="bold")
fig.text(0.01, 0.01, "Source: data/bench.json", fontsize=9, color=MUTED)
fig.tight_layout(rect=(0, 0.03, 1, 1))
save(fig, "items.png")
print("wrote", sorted(os.listdir(OUT)))
