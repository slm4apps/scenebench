---
pretty_name: SLM4Apps SceneBench
language:
- en
license: cc-by-4.0
size_categories:
- 1K<n<10K
task_categories:
- text-generation
tags:
- tool-calling
- 3d
- benchmark
- small-language-models
viewer: false
---

<p align="center"><img src="docs/img/banner.png" alt="SLM4Apps SceneBench" width="100%"></p>

# SLM4Apps SceneBench

**Small language models for the apps you already use.**

An app-independent benchmark for small models that drive 3D apps with tools. Task: tool-calling. 4,269 items (size category 1K<n<10K) in 10 areas.

![How SceneBench works](docs/img/how-it-works.png)

## Areas and item counts

| Code | Area | Items | What it asks |
|---|---|---:|---|
| OBJ | Make one thing | 1,212 | design one object from its name, as simple shapes |
| LAY | Lay out a scene | 1,031 | put several things in place from a sentence, or build a whole room or scene |
| PIN | Place exactly | 204 | an exact sentence: shape, name, position and size typed in |
| CHG | Change what is there | 841 | move, resize, recolour, remove, copy, undo on a scene already built |
| FIN | Camera, light, text, finish | 377 | the words for cameras, lights, text, aiming, attaching, shading, scene settings |
| MOV | Make it move | 30 | animate things: spin, grow, bounce, path |
| TLS | Blender tools | 108 | one request per Blender tool operation (26 tools), checked on the finished scene |
| CHT | Talk | 344 | thanks, praise, small talk and questions: answer in words, leave the scene alone |
| PIC | Picture to scene | 24 | a picture in: name what it shows, then build it; thing, count, colour |
| SHW | Whole scenes | 98 | the Christmas street and the station, request by request |
| | **Total** | **4,269** | |

Each item is one request. The areas group items by what a person asks for, from making one object to talking without touching the scene.

![Items per area](docs/img/items.png)

## The file
`data/scenebench-1.0.jsonl` has one item per line: `id` (`SB1-<AREA>-<nnnn>`), `area`, `skill`, `clean`, `request`, optional `turns` (multi-turn edits), `scene_before` (the scene the request starts from), `tools` (the tool operations the item exercises) and one tool-neutral check: `checks` (spec checks on the finished scene, or assertions on the scene before and after) or `expect` (the expected end state: objects, counts, relations, real-world size, colour, or "reply only / scene change"). PIC items point to `pictures/PIC-nn.png`. SHW items are request-only, with their position in the script. The check differs per area, so read the file line by line with `json.loads`. `clean: true` marks 3,128 held-out items that passed the overlap check against the training sets of the listed versions. `data/SHA256SUMS` holds the checksums.

## Results

![Area scores by version](docs/img/results.png)

| Area | Maris3D 0.2.1 | Maris3D 0.3.0 |
|---|---|---|
| OBJ · Make one thing | 68.9% (3 of 3 rows) | 72.2% (3 of 3 rows) |
| LAY · Lay out a scene | 22.2% (5 of 5 rows) | 29.6% (5 of 5 rows) |
| PIN · Place exactly | 93.7% (2 of 2 rows) | 99.5% (1 of 2 rows) |
| CHG · Change what is there | 58.8% (3 of 3 rows) | 65.4% (3 of 3 rows) |
| FIN · Camera, light, text, finish | 6.8% (1 of 1 rows) | 96.6% (1 of 1 rows) |
| MOV · Make it move | 53.3% (1 of 1 rows) | 43.3% (1 of 1 rows) |
| TLS · Blender tools | 10.4% (3 of 3 rows) | 11.7% (3 of 3 rows) |
| CHT · Talk | 85.7% (3 of 3 rows) | 96.4% (3 of 3 rows) |
| PIC · Picture to scene | not run yet | 66.7% (1 of 1 rows) |
| SHW · Whole scenes | not run yet | not run yet |
| PIN exact (n = 204) | 96.1% | 99.5% |

Each cell is the score in percent and how many of the area's rows have a result. "not run yet" means no result exists, never zero. The columns are versions of Maris3D for Blender. The 0.3.0 column is the 0.2.2 adapter files with the exact adds read by code, so PIN shows 1 of 2 rows. PIN exact is the share of the 204 exact requests answered exactly right, one scorer for every version. Every number is in [`data/bench.json`](data/bench.json).

## How items are scored
See `docs/HOW-IT-SCORES.md`. In short: each skill keeps its own check, the model answers with tool calls, and the check is made on the finished scene by `grader/scenebench_grader.py`. Talk items must leave the scene alone.

## Scored on
Scored on all items of each test set. Row sizes (items scored per row, same for both versions): OBJ 1,268 / 150 / 40; LAY 716 / 60 / 36 / 24 / 50; PIN 204 / 204; CHG 811 / 150 / 30; FIN 205; MOV 30; TLS 78 / 18 / 12; CHT 152 / 231 / 150; PIC 24 (0.3.0 only). A row can hold more items than its area lists here, because the rows were scored before duplicates were removed from the release set.

## Limits
- 4,151 of the 4,269 items carry a machine check; 118 (20 CHG, 98 SHW) are request-only.
- The released grader (`grader/`) scores a scene state. It reproduces the published numbers for PIN, PIC, the spec items and the tool items (see `docs/HOW-IT-SCORES.md`).
- Only Maris3D versions are listed. SHW is not run for any version; PIC has one version.
- A cell counts only the rows that were measured ("2 of 3 rows"), so a score is not the same as a score over the whole area.

## License
CC BY 4.0 for the items, answers and results. The code in the GitHub repository is Apache-2.0.

Open. Local. Yours.
