# Run a model on SceneBench

SceneBench is a set of plain-English requests for models that build and edit 3D scenes. You send each request to your model, run its tool calls on a scene, and grade the scene with the grader in this repository. This page gives the steps. What a score means is in [HOW-IT-SCORES.md](HOW-IT-SCORES.md).

## What you need
- A model that answers with tool calls (or words, for Talk, the area where the answer is words and the scene must stay as it was).
- A scene you can run the calls on and read back as JSON (the format is in `grader/scenebench_grader.py`). A 3D app is best; `grader/example_adapter.py` has a pure-Python stand-in with 10 generic tools for a first run.
- `data/scenebench-1.0.jsonl`: one item per line, `request`, optional `scene_before` / `turns` / `picture`, and the check (`checks` or `expect`).

## Steps
0. Check your copy: `python3 scripts/verify.py`.
1. Pick an area, or all 10 (4,269 items; 4,151 carry a machine check, and the other 118 are request-only and are not graded).
2. For each item, build the start scene (`scene_before`, or an empty scene), send the request with the same tool definitions and decoding settings for every model you compare (greedy decoding keeps runs repeatable).
3. Run the calls and read the scene back.
4. `grade(item, after, before=before, reply=text)` from `grader/scenebench_grader.py` returns `passed` and the aspects behind it. `summarise` gives percent per area.
5. Report the score per area with how many items were behind it, and say whether you ran all items or only the `clean` ones. Leave unmeasured cells as "not run yet".
6. PIC: show the picture in `pictures/` to your picture-capable model, let it build, grade the scene.

Example with a chat endpoint that supports tool calls:

```
python3 grader/example_adapter.py --area PIN --limit 20 --endpoint http://127.0.0.1:8080/v1/chat/completions --model my-model
```

## Rules for fair numbers
- Same items, same tools, same settings for every model.
- Publish the number of items behind every score.
- Do not fill a blank cell with an estimate.

Open. Local. Yours.
