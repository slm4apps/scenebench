#!/usr/bin/env python3
"""Example adapter: run any tool-calling chat model on SceneBench items and grade the scene it makes.

An adapter does three things for an item: (1) build the scene the request starts from, (2) ask your model with
your tool definitions and run the calls it makes, (3) hand back the scene state afterwards. Here (2) talks to any
OpenAI-style chat endpoint, and (1) / (3) use a tiny pure-Python stand-in scene with 10 generic tools, so nothing
else has to be installed. Swap StandInScene for your own app (Blender, a web viewer, ...) when you can: the
grader only needs the scene-state JSON described in scenebench_grader.py.

    python3 grader/example_adapter.py --area PIN --limit 20 \
        --endpoint http://127.0.0.1:8080/v1/chat/completions --model my-model

The stand-in is deliberately simple: every object is a box with a location, a size and a colour. Items that need
a real app (modifier geometry, geometry nodes, sampled animation) are better run in the app.
"""
import argparse
import copy
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scenebench_grader import grade, load_items, summarise  # noqa: E402

COLOURS = {"red": [.8, .05, .05], "green": [.1, .55, .1], "blue": [.05, .2, .85], "yellow": [.95, .8, .05], "orange": [.95, .4, .02],
           "purple": [.45, .1, .65], "pink": [1, .55, .75], "brown": [.35, .18, .06], "black": [.02, .02, .02], "white": [.95, .95, .95],
           "grey": [.5, .5, .5], "gray": [.5, .5, .5]}

# the tool definitions you give your model (JSON-schema style, as in any tool-calling API)
TOOLS = [
    {"name": "add_object", "description": "Add a shape (cube, sphere, cylinder, cone, torus, ...) with a name, centre location, size and colour.",
     "parameters": {"shape": "string", "name": "string", "location": "[x,y,z]", "dimensions": "[x,y,z] full size", "colour": "string"}},
    {"name": "set_transform", "description": "Move, rotate or scale an object.", "parameters": {"name": "string", "location": "[x,y,z]", "rotation_deg": "[x,y,z]", "scale": "[x,y,z]"}},
    {"name": "set_colour", "description": "Colour an object.", "parameters": {"name": "string", "colour": "string"}},
    {"name": "delete_object", "description": "Remove an object.", "parameters": {"name": "string"}},
    {"name": "duplicate", "description": "Copy an object count times.", "parameters": {"name": "string", "count": "int"}},
    {"name": "rename", "description": "Rename an object.", "parameters": {"name": "string", "new_name": "string"}},
    {"name": "set_parent", "description": "Attach an object to a parent.", "parameters": {"name": "string", "parent": "string"}},
    {"name": "add_modifier", "description": "Add a modifier (ARRAY, BEVEL, MIRROR, ...).", "parameters": {"name": "string", "type": "string"}},
    {"name": "add_light", "description": "Add a light.", "parameters": {"kind": "string", "location": "[x,y,z]"}},
    {"name": "add_camera", "description": "Add a camera.", "parameters": {"location": "[x,y,z]"}},
]


class StandInScene:
    def __init__(self, state=None):
        self.state = copy.deepcopy(state) if state else {"scene": {"fps": 24, "frame_start": 1, "frame_end": 250}, "objects": []}

    def obj(self, name):
        return next((o for o in self.state["objects"] if o["name"].lower() == str(name).lower()), None)

    def _add(self, name, typ, loc, dims=(1, 1, 1), colour=None):
        n = name
        while self.obj(n):
            n += "2"
        self.state["objects"].append({"name": n, "type": typ, "location": list(loc), "rotation_deg": [0, 0, 0], "scale": [1, 1, 1],
                                      "dimensions": list(dims), "parent": None, "modifiers": [], "constraints": [], "colour": colour, "keyframes": []})

    def call(self, name, a):
        if name == "add_object":
            self._add(a["name"], "MESH", a.get("location", [0, 0, 0]), a.get("dimensions", [1, 1, 1]), COLOURS.get(str(a.get("colour", "")).lower()))
            return
        if name == "add_light":
            self._add("Light", "LIGHT", a.get("location", [0, 0, 5]))
            return
        if name == "add_camera":
            self._add("Camera", "CAMERA", a.get("location", [0, -8, 4]))
            return
        o = self.obj(a.get("name"))
        if o is None:
            raise KeyError("no object " + str(a.get("name")))
        if name == "set_transform":
            for k in ("location", "rotation_deg", "scale"):
                if k in a:
                    o[k] = list(a[k])
            if "scale" in a:
                o["dimensions"] = [d * s for d, s in zip(o["dimensions"], a["scale"])]
        elif name == "set_colour":
            o["colour"] = COLOURS.get(str(a["colour"]).lower())
        elif name == "delete_object":
            self.state["objects"].remove(o)
        elif name == "duplicate":
            for _ in range(int(a.get("count", 1))):
                self._add(o["name"], o["type"], o["location"], o["dimensions"], o["colour"])
        elif name == "rename":
            o["name"] = a["new_name"]
        elif name == "set_parent":
            o["parent"] = a["parent"]
        elif name == "add_modifier":
            o["modifiers"].append(str(a["type"]).upper())
        else:
            raise ValueError("unknown tool " + name)


def start_scene(item):
    """The scene an item starts from. A scene_before with a full state (TLS) is used as is; a text-level description
    (CHG, FIN, CHT) becomes one box per described object on a grid. A real app should build a richer one."""
    sb = item.get("scene_before")
    if sb and "scene" in sb:
        return StandInScene(sb)
    sc = StandInScene()
    for i, o in enumerate((sb or {}).get("objects", [])):
        sc._add(o["name"], "MESH", [3.0 * (i % 6), 3.0 * (i // 6), 0.5], [1, 1, 1], COLOURS.get(str(o.get("colour", "")).lower()))
    return sc


def ask_model(endpoint, model, item, key=None):
    """One chat request with the tool list. Returns (tool_calls [(name, args)], reply_text). Any OpenAI-style endpoint."""
    prompt = item["turns"][0] if item.get("turns") else item["request"]
    props = {k: {"type": "string", "description": v} for t in TOOLS for k, v in t["parameters"].items()}
    body = {"model": model, "temperature": 0, "messages": [{"role": "user", "content": prompt}],
            "tools": [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                       "parameters": {"type": "object", "properties": {k: props[k] for k in t["parameters"]}}}} for t in TOOLS]}
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(endpoint, json.dumps(body).encode(), headers)
    msg = json.load(urllib.request.urlopen(req, timeout=120))["choices"][0]["message"]
    calls = [(c["function"]["name"], json.loads(c["function"]["arguments"] or "{}")) for c in msg.get("tool_calls") or []]
    return calls, msg.get("content") or ""


def run_item(item, endpoint, model, key=None):
    scene = start_scene(item)
    before = copy.deepcopy(scene.state)
    calls, reply = ask_model(endpoint, model, item, key)
    for name, args in calls:
        try:
            scene.call(name, args)
        except Exception:
            pass                       # a failed call leaves the scene as it was; the grader sees the result
    return grade(item, scene.state, before, reply)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "scenebench-1.0.jsonl"))
    ap.add_argument("--area")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--clean-only", action="store_true")
    ap.add_argument("--endpoint", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--key", default=os.environ.get("OPENAI_API_KEY"))
    a = ap.parse_args()
    items = [i for i in load_items(a.items) if (not a.area or i["area"] == a.area) and (i["clean"] or not a.clean_only)]
    items = items[:a.limit] if a.limit else items
    rows = [(i, run_item(i, a.endpoint, a.model, a.key)) for i in items]
    sys.stdout.write(json.dumps(summarise(rows), indent=1) + "\n")


if __name__ == "__main__":
    main()
