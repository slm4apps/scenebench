# How SceneBench scores

SceneBench gives your model a plain-English request about a 3D scene, runs the model's tool calls on a scene, and checks the scene that comes out. This page says what a score means. To run it, see [RUN-IT.md](RUN-IT.md).

Every number below is in `data/bench.json`, and `python3 scripts/verify.py` checks that file against the items. The grader is `grader/scenebench_grader.py`.

## What an item is
One request in plain words, such as "put a red chair next to the table". The model answers with tool calls (or, for Talk, with words). Items are grouped into 10 areas by what a person asks for:

| Area | What is asked |
|---|---|
| OBJ · Make one thing | design one object from its name, as simple shapes |
| LAY · Lay out a scene | put several things in place from a sentence, or build a whole room or scene |
| PIN · Place exactly | an exact sentence: shape, name, position and size typed in |
| CHG · Change what is there | move, resize, recolour, remove, copy, undo on a scene already built |
| FIN · Camera, light, text, finish | the words for cameras, lights, text, aiming, attaching, shading, scene settings |
| MOV · Make it move | animate things: spin, grow, bounce, path |
| TLS · Blender tools | Blender tool operations: three requests for each of 26 tools, plus 18 parenting and 12 geometry-nodes requests, checked on the finished scene |
| CHT · Talk | thanks, praise, small talk and questions: answer in words, leave the scene alone |
| PIC · Picture to scene | a picture in: name what it shows, then build it (thing, count, colour) |
| SHW · Whole scenes | the Christmas street and the station, request by request |

## Checked on the scene
The grader never sees the tool calls, so it does not matter which app or which tools you use. Tool-call items are checked on the scene that results from the calls, not on the text of the calls. TLS compares the scene before and after. Talk items pass when the scene is left alone.

## One check per skill
Each skill keeps its own check (spec checks, assertions on before and after, an exact add, thing / count / colour, expected objects and relations, expected changes, or reply-only). Inside an area, a result file is a "row". A cell in the results table shows the score in percent plus how many of the area's rows have a result ("2 of 3 rows").

## PIN exact
PIN gives an exact sentence with name, place and size typed in. The PIN exact figure is the share of the 204 requests where the result is exactly right. One scorer is used for every version, so the column is comparable.

## Blank cells
A cell with no result file is shown as "not run yet", never as zero. SHW is not run for any listed version, and PIC is not run for 0.2.1.

## Reading the table
- Compare versions inside one row; the area scores are not summed into one headline here.
- The columns are versions of Maris3D for Blender. The 0.3.0 column is the 0.2.2 adapter files with the exact adds read by code, so its PIN cell has 1 of 2 rows.
- An area score is the mean of the result rows measured for that area, not a score over every item in it.

## Scored on
Scored on all items of each test set. Row sizes (items scored per row, same for both versions): OBJ 1,268 / 150 / 40; LAY 716 / 60 / 36 / 24 / 50; PIN 204 / 204; CHG 811 / 150 / 30; FIN 205; MOV 30; TLS 78 / 18 / 12; CHT 152 / 231 / 150; PIC 24 (0.3.0 only). A row can hold more items than its area lists here, because the rows were scored before duplicates were removed from the release set.

## Reproducing the published numbers with the released grader
`python3 grader/reproduce.py` re-grades `data/results/<version>.jsonl` (the scene each version produced) and checks each figure against the published one. Measured:

| Group | Maris3D 0.2.1 grader / published | Maris3D 0.3.0 grader / published |
|---|---|---|
| PIN exact adds (204) | 196 = 96.1% / 96.1% | 203 = 99.5% / 99.5% |
| PIC pictures (24) | not run / not run | 16 = 66.7% / 66.7% |
| Spec items (180, all aspects pass) | 43 = 23.9% / 23.9% | 48 = 26.7% / 26.7% |
| Tool items (78, TLS) | 20 = 25.6% / 25.6% | 23 = 29.5% / 29.5% |

The TLS area score is the mean of its three rows: the 78 tool items (3 for each of 26 tools), the 18 parenting items and the 12 geometry-nodes items (10.4% for 0.2.1, 11.7% for 0.3.0).
