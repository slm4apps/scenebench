<p align="center"><img src="docs/img/banner.png" alt="SLM4Apps SceneBench: small language models for the apps you already use" width="100%"></p>

# SLM4Apps SceneBench

**Small language models for the apps you already use.**

SceneBench is an app-independent benchmark for small models that drive 3D apps with tools. A request goes in, the model answers with tool calls, and the result is checked on the scene that comes out. 4,269 items in 10 areas, with the items, the answers to check against, and the results of every version measured so far.

![How SceneBench works: request, your model, scene, check](docs/img/how-it-works.png)

## The 10 areas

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

![Items per area](docs/img/items.png)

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

## What is in this repository
- [`data/scenebench-1.0.jsonl`](data/scenebench-1.0.jsonl): the 4,269 items, one per line: `id`, `area`, `skill`, `clean`, `request`, optional `scene_before`, and a tool-neutral check: `checks` (spec checks on the finished scene) or `expect` (the expected end state: objects, counts, relations, size, colour, or "reply only"). 3,128 items are clean test items: held out and checked for overlap with the training sets of the listed versions.
- [`grader/scenebench_grader.py`](grader/scenebench_grader.py): scores any model's scene against an item. [`grader/example_adapter.py`](grader/example_adapter.py): an adapter for any tool-calling chat endpoint with a small stand-in scene. [`grader/reproduce.py`](grader/reproduce.py): re-grades the shipped results.
- [`data/results/`](data/results): the scene each listed version produced for the items the grader covers, and the published numbers they are compared with.
- [`pictures/`](pictures): the 24 pictures of the PIC area (renders of simple hand-built scenes).
- [`data/bench.json`](data/bench.json): the counts and the scores behind every table and picture here.
- [`scripts/verify.py`](scripts/verify.py): checks the files against each other and prints the table. Only Python 3 needed.
- [`scripts/make_figures.py`](scripts/make_figures.py): redraws the pictures from `data/bench.json`.
- [`site/index.html`](site/index.html): the results page as one file.

Try it:

```
python3 scripts/verify.py
python3 grader/reproduce.py
```

## What the scores cover
Each score is over all items of that row's test set. Row sizes (items scored per row, same for both versions): OBJ 1,268 / 150 / 40; LAY 716 / 60 / 36 / 24 / 50; PIN 204 / 204; CHG 811 / 150 / 30; FIN 205; MOV 30; TLS 78 / 18 / 12; CHT 152 / 231 / 150; PIC 24 (0.3.0 only). A row can hold more items than its area lists here, because the rows were scored before duplicates were removed from the release set.

## Docs
- [DATASET-CARD.md](DATASET-CARD.md): the Hugging Face dataset card.
- [docs/HOW-IT-SCORES.md](docs/HOW-IT-SCORES.md): what a score means.
- [docs/RUN-IT.md](docs/RUN-IT.md): how to run a model on it.

## Limits
- 4,151 of the 4,269 items carry a machine check. The other 118 (20 CHG "look" items and the 98 SHW whole-scene requests) are request-only.
- The grader scores a scene state, so one adapter per app is needed. It reproduces the published numbers for PIN, PIC, the spec items and the tool items; `python3 grader/reproduce.py` shows each one next to the published figure (see [docs/HOW-IT-SCORES.md](docs/HOW-IT-SCORES.md)). The word-level areas (most of OBJ, LAY, CHG, FIN, CHT) were scored by earlier scorers on the models' own answer format; the released grader checks the same requests on the finished scene and gives its own numbers.
- Only Maris3D versions are listed. SHW is not run for any version; PIC has one version.
- A cell counts only the rows that were measured, so a score is not the same as a score over the whole area.

## License
Code: Apache-2.0 ([LICENSE](LICENSE)). Items, answers and results: CC BY 4.0 ([LICENSE-DATA.txt](LICENSE-DATA.txt)).

Open. Local. Yours.
