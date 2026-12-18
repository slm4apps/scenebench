#!/usr/bin/env python3
"""SceneBench grader: score the scene a model produced against an item's checks.

Tool-neutral. The grader never sees tool calls: it takes the SCENE STATE your app (or the stand-in in
example_adapter.py) holds after the model's calls ran, and the item. See docs/HOW-IT-SCORES.md.

    from scenebench_grader import grade
    r = grade(item, after, before=before, reply="...")     # -> {"passed": bool, "aspects": {...}}

Scene state (plain JSON, any app can write it):
  {"scene": {"fps", "frame_start", "frame_end", "resolution": [w, h]},
   "objects": [{"name", "type" (MESH EMPTY CAMERA LIGHT FONT CURVE), "location": [x,y,z], "rotation_deg": [..],
                "scale": [..], "dimensions": [..], "parent": name|null, "modifiers": [..], "constraints": [..],
                "colour": [r,g,b]|null, "keyframes": [frame,..], optional "bbox": [[min],[max]], "text", "light",
                "faces", "smooth", ...}],
   "samples": [{"frame": n, "objects": {name: {"location", "rotation_deg", "scale"}}}]   # optional, for motion checks
  }
The older key spellings loc / rot_deg / dim / dims / key_frames and a materials list are accepted too.
"""
import colorsys
import json
import math
import re
import sys


# ---------------------------------------------------------------- scene helpers
def _vec(o, *keys, default=(0.0, 0.0, 0.0)):
    for k in keys:
        if k in o and o[k] is not None:
            return list(o[k])
    return list(default)


def norm_scene(s):
    """Return a copy with the canonical key names (and a colour per object when it can be found)."""
    s = s or {}
    mats = s.get("materials") or {}
    out = {"scene": dict(s.get("scene") or {k: s[k] for k in ("fps", "frame_start", "frame_end") if k in s}),
           "samples": s.get("samples") or [], "objects": []}
    if "res" in out["scene"] and "resolution" not in out["scene"]:
        out["scene"]["resolution"] = out["scene"]["res"]
    for o in s.get("objects", []):
        n = dict(o)
        n["location"] = _vec(o, "location", "loc")
        n["rotation_deg"] = _vec(o, "rotation_deg", "rot_deg")
        n["scale"] = _vec(o, "scale", default=(1, 1, 1))
        n["dimensions"] = _vec(o, "dimensions", "dims", "dim")
        kf = o.get("keyframes") if isinstance(o.get("keyframes"), list) else o.get("key_frames")
        n["keyframes"] = list(kf or [])
        if isinstance(o.get("keyframes"), int):
            n["keyframes_count"] = o["keyframes"]
        if n.get("colour") is None:
            for m in o.get("materials") or []:
                if m in mats and mats[m].get("color"):
                    n["colour"] = mats[m]["color"]; break
        n["modifiers"] = [m["type"] if isinstance(m, dict) else m for m in o.get("modifiers", [])]
        n["constraints"] = [c["type"] if isinstance(c, dict) else c for c in o.get("constraints", [])]
        out["objects"].append(n)
    return out


def colour_class(rgb):
    if not rgb:
        return None
    r, g, b = (max(0.0, min(1.0, float(x))) for x in rgb[:3])
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if v < 0.12:
        return "black"
    if s < 0.18:
        return "white" if v > 0.75 else "grey"
    d = h * 360
    if 10 <= d < 45 and v < 0.6:
        return "brown"
    if d < 15 or d >= 330:
        return "pink" if s < 0.5 and v > 0.7 else "red"
    if d < 45:
        return "orange"
    if d < 70:
        return "yellow"
    if d < 170:
        return "green"
    if d < 255:
        return "blue"
    if d < 300:
        return "purple"
    return "pink"


NAME_COLOURS = {"snow": "white", "gray": "grey", "silver": "grey", "pine": "green", "navy": "blue", "terra": "orange",
                "rust": "orange", "walnut": "brown", "timber": "brown", "cream": "white", "teal": "green"}


def want_colour(name):
    name = (name or "").lower()
    return NAME_COLOURS.get(name, name)


def _n(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def has_name(o, alts):
    return any(_n(a) in _n(o["name"]) for a in alts)


def find(sc, alts, meshes_only=False):
    return [o for o in sc["objects"] if has_name(o, alts) and (not meshes_only or o["type"] == "MESH")]


def family(sc, alts):
    """objects matching alts plus their descendants (a 'chair' made of ChairSeat, ChairLeg1 ... under an empty)."""
    got = {o["name"]: o for o in find(sc, alts)}
    grew = True
    while grew:
        grew = False
        for o in sc["objects"]:
            if o["name"] not in got and o.get("parent") in got:
                got[o["name"]] = o; grew = True
    return list(got.values())


def extent(sc, axis, objs=None):
    i = "xyz".index(axis)
    lo, hi = [], []
    for o in objs if objs is not None else sc["objects"]:
        if o.get("type") not in ("MESH", "CURVE", "FONT"):
            continue
        if o.get("bbox"):
            lo.append(o["bbox"][0][i]); hi.append(o["bbox"][1][i])
        else:
            c, d = o["location"][i], abs(o["dimensions"][i])
            lo.append(c - d / 2); hi.append(c + d / 2)
    return (max(hi) - min(lo)) if lo else 0.0


def centre(o):
    return o["location"]


def dist(a, b):
    return math.dist(a, b)


def key_frames(o):
    return o.get("keyframes") or []


def same_scene(a, b):
    """True when no object was added, removed, moved, rescaled, recoloured or re-parented."""
    def sig(sc):
        return sorted((o["name"], tuple(round(x, 3) for x in o["location"]), tuple(round(x, 3) for x in o["scale"]),
                       tuple(round(x, 1) for x in o["rotation_deg"]), o.get("parent"),
                       tuple(round(x, 2) for x in (o.get("colour") or [])), tuple(o["modifiers"])) for o in sc["objects"])
    return sig(a) == sig(b)


# ---------------------------------------------------------------- spec checks (checks: flags/objects/parts/size/colours/motion/relations/keep)
# Each aspect passes or fails on its own and the item passes when every aspect that applies passes.
# The rules (name matching, size from the combined bounding box, colour from the material's base colour,
# relations by bounding box, motion from the sampled frames) are the ones the published scores were made with.
SPEC_COLOURS = {
    "red": {"red"}, "orange": {"orange"}, "yellow": {"yellow"}, "green": {"green"},
    "blue": {"blue", "cyan"}, "cyan": {"cyan", "blue"}, "purple": {"purple"}, "pink": {"pink", "purple"},
    "white": {"white"}, "grey": {"grey", "white"}, "gray": {"grey", "white"}, "black": {"black"},
    "brown": {"brown"}, "wood": {"brown"}, "gold": {"yellow", "orange"}, "silver": {"grey"},
}


def _tokens(text):
    return [t for t in re.split(r"[^a-z0-9]+", (text or "").lower()) if t]


def _matches(name, group):
    """A name matches a group when, for some alias, every word of the alias is a word of the name or the start of one (3+ letters)."""
    words = _tokens(name)
    for alias in group:
        a = _tokens(alias)
        if a and all(any(t == w or (len(t) >= 3 and w.startswith(t)) for w in words) for t in a):
            return True
    return False


def _found(objs, group):
    return [o for o in objs if _matches(o["name"], group)]


def _bbox(objs):
    boxes = [o["bbox"] for o in objs if o.get("bbox")]
    if not boxes:
        return None
    return [[min(b[0][i] for b in boxes) for i in range(3)], [max(b[1][i] for b in boxes) for i in range(3)]]


def _colour_name(rgb):
    """Colour word for a linear base colour (r, g, b)."""
    if not rgb:
        return None
    r, g, b = [max(0.0, min(1.0, v)) ** (1 / 2.2) for v in rgb[:3]]
    h, light, sat = colorsys.rgb_to_hls(r, g, b)
    if max(r, g, b) < 0.16:
        return "black"
    if sat < 0.18:
        return "white" if max(r, g, b) > 0.72 else "grey"
    d = h * 360
    if d < 15 or d >= 345:
        return "red"
    if d < 50:
        return "brown" if light < 0.45 else "orange"
    if d < 70:
        return "yellow"
    if d < 165:
        return "green"
    if d < 195:
        return "cyan"
    if d < 255:
        return "blue"
    if d < 290:
        return "purple"
    return "pink"


def spec_state(s):
    """The scene state in the form the spec checks read: objects with bbox / parent / constraints / modifiers as
    {"type": ..} / key_frames / materials, a "materials" table and sampled frames. Accepts the older and the plain key spellings."""
    s = s or {}
    mats = {k: dict(v) for k, v in (s.get("materials") or {}).items()}
    objs = []
    for i, o in enumerate(s.get("objects", [])):
        n = dict(o)
        loc, dims = _vec(o, "location", "loc"), _vec(o, "dimensions", "dims", "dim")
        if not n.get("bbox") and any(dims):
            n["bbox"] = [[c - d / 2 for c, d in zip(loc, dims)], [c + d / 2 for c, d in zip(loc, dims)]]
        n["constraints"] = [{"type": c} if isinstance(c, str) else c for c in o.get("constraints") or []]
        n["modifiers"] = [{"type": m} if isinstance(m, str) else m for m in o.get("modifiers") or []]
        kf = o.get("key_frames") if o.get("key_frames") is not None else o.get("keyframes")
        n["key_frames"] = list(kf) if isinstance(kf, list) else []
        n["materials"] = list(o.get("materials") or [])
        if o.get("colour") and not n["materials"]:           # a plain colour on the object: give it a material of its own
            n["materials"] = ["~" + n["name"]]
            mats["~" + n["name"]] = {"color": [max(0.0, min(1.0, float(v))) ** 2.2 for v in o["colour"][:3]]}
        objs.append(n)
    samples = []
    for sm in s.get("samples") or []:
        t = {}
        for name, st in (sm.get("objects") or {}).items():
            t[name] = {"loc": st.get("loc", st.get("location")), "rot_deg": st.get("rot_deg", st.get("rotation_deg")), "scale": st.get("scale")}
        samples.append({"frame": sm.get("frame"), "objects": t, "lights": sm.get("lights") or {}, "materials": sm.get("materials") or {}})
    return {"objects": objs, "materials": mats, "samples": samples}


def _spread(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b)
    return max(abs(x - y) for x, y in zip(a, b))


def _moves(sc, group, prop, minimum):
    """True when the best matching object is keyed and its sampled value differs between the first and last frame by at least `minimum`."""
    samples = sc["samples"]
    if not samples:
        return False
    best = None
    for o in [o for o in sc["objects"] if _matches(o["name"], group)]:
        vals = []
        for sm in samples:
            if prop == "energy":
                v = (sm.get("lights") or {}).get(o["name"])
            elif prop == "color":
                v = next((c for m in o["materials"] for c in [(sm.get("materials") or {}).get(m)] if c), None)
            else:
                v = ((sm.get("objects") or {}).get(o["name"]) or {}).get({"location": "loc", "rotation": "rot_deg", "scale": "scale"}[prop])
            if v is not None:
                vals.append(v)
        if len(vals) < 2:
            continue
        cand = (bool(o["key_frames"]), _spread(vals[0], vals[-1]), max(_spread(p, q) for p in vals for q in vals))
        best = cand if best is None else max(best, cand)
    return bool(best and best[0] and best[1] >= minimum)


def _related(A, B, rel):
    for a in A:
        for b in B:
            if rel == "attached":
                if a.get("parent") == b["name"] or b.get("parent") == a["name"]:
                    return True
                if any(c.get("target") == b["name"] for c in a["constraints"]):
                    return True
                continue
            ba, bb = a.get("bbox"), b.get("bbox")
            if not ba or not bb:
                continue
            size = max(bb[1][i] - bb[0][i] for i in range(3)) or 1.0
            if rel == "above" and ba[0][2] >= bb[1][2] - 0.12 * size:
                return True
            if rel == "below" and ba[1][2] <= bb[0][2] + 0.12 * size:
                return True
            if rel == "next_to":
                gx = max(ba[0][0] - bb[1][0], bb[0][0] - ba[1][0], 0.0)
                gy = max(ba[0][1] - bb[1][1], bb[0][1] - ba[1][1], 0.0)
                if min(gx, gy) <= 0.5 * size:
                    return True
            if rel == "inside" and all(ba[0][i] >= bb[0][i] - 0.05 * size and ba[1][i] <= bb[1][i] + 0.05 * size for i in range(3)):
                return True
    return False


def _flag(sc, f):
    objs = sc["objects"]
    head, *rest = f.split(":")
    mats = sc["materials"]
    if head in ("count_min", "count"):
        group, n = rest[0].split("|"), int(rest[1])
        k = len(_found(objs, group))
        return k >= n if head == "count_min" else k == n
    if head == "empty":
        return any(o["type"] == "EMPTY" for o in objs)
    if head == "camera":
        return any(o["type"] == "CAMERA" for o in objs)
    if head == "light":
        return any(o["type"] == "LIGHT" for o in objs)
    if head == "constraint":
        return any(c["type"] == rest[0] for o in objs for c in o["constraints"])
    if head == "modifier":
        return any(m["type"] == rest[0] for o in objs for m in o["modifiers"])
    if head == "geonodes":
        return any("NODES" in str(m["type"]).upper() for o in objs for m in o["modifiers"])
    if head == "frame_end":           # the animation must span at least half the requested length (the scene default end is 250)
        spans = [max(o["key_frames"]) - min(o["key_frames"]) for o in objs if len(o["key_frames"]) >= 2]
        return (max(spans) if spans else 0) >= int(rest[0]) / 2
    if head == "text":
        return any(rest[0].lower() in (o.get("text") or "").lower() for o in objs)
    if head == "distinct_meshes":
        return len([o for o in objs if o["type"] in ("MESH", "CURVE", "FONT")]) >= int(rest[0])
    if head == "smooth":
        return any((o.get("smooth") or 0) > 0 for o in objs if o["type"] == "MESH")
    if head == "materials":
        return len([k for k in mats if not k.startswith("Material")]) >= int(rest[0])
    if head == "keyframes":
        return any(o["key_frames"] for o in objs)
    if head == "metal":
        return any((m.get("metallic") or 0) >= 0.6 for m in mats.values())
    if head == "emission":
        return any((m.get("emission") or 0) >= 1.0 for m in mats.values())
    raise ValueError("unknown flag " + f)


def grade_spec(c, state):
    sc = spec_state(state)
    objs = sc["objects"]
    asp = {"runs": bool(objs)}
    parts_needed = list(c.get("parts") or []) + list((c.get("objects") or [])[1:])
    if c.get("objects"):
        asp["right_object"] = bool(_found(objs, c["objects"][0])) or (bool(parts_needed) and all(_found(objs, g) for g in parts_needed))
    if parts_needed:
        asp["parts"] = all(_found(objs, g) for g in parts_needed)
    if c.get("size"):
        ax, lo, hi = c["size"]
        box = _bbox(objs)
        asp["dimensions"] = box is not None and lo <= box[1]["xyz".index(ax)] - box[0]["xyz".index(ax)] <= hi
    if c.get("colours"):
        table = {}
        for o in objs:
            names = [_colour_name((sc["materials"].get(m) or {}).get("color")) for m in o["materials"]]
            table[o["name"]] = [n for n in names if n]
        ok = True
        for group, want in c["colours"]:
            target = _found(objs, group)
            names = [n for o in (target or objs) for n in table.get(o["name"], [])]
            if not names:
                names = [_colour_name(m.get("color")) for m in sc["materials"].values()]
            if not any(n in SPEC_COLOURS.get(want, {want}) for n in names if n):
                ok = False
        asp["colour"] = ok
    if c.get("relations"):
        asp["relations"] = all(_found(objs, a) and _found(objs, b) and _related(_found(objs, a), _found(objs, b), r) for a, b, r in c["relations"])
    if c.get("motion"):
        asp["animation"] = all(_moves(sc, g, p, amt) for g, p, amt in c["motion"])
    if c.get("keep"):
        asp["kept"] = all(_found(objs, g) for g in c["keep"])
    if c.get("flags"):
        asp["request"] = all(_flag(sc, f) for f in c["flags"])
    return asp


# ---------------------------------------------------------------- tool items: assertions on before/after
def _o(sc, name):
    for o in sc["objects"]:
        if o["name"].lower() == name.lower() or o["name"].lower().startswith(name.lower() + "."):
            return o


def _cmp(v, op, t):
    t = float(t)
    return {"~": abs(v - t) <= 0.15 * max(1, abs(t)), ">": v > t, ">=": v >= t, "==": abs(v - t) < 1e-6}[op]


TOOL_COLOURS = {"red": (1, 0, 0), "green": (0, 1, 0), "blue": (0, 0, 1), "yellow": (1, 1, 0), "brown": (.4, .2, .05), "white": (1, 1, 1),
                "black": (0, 0, 0), "orange": (1, .5, 0)}


def _near_colour(rgb, name):
    """A tool item's colour counts when it lies within 0.75 (straight RGB distance) of the colour word's reference value."""
    t = TOOL_COLOURS.get(name)
    return bool(t) and sum((x - y) ** 2 for x, y in zip(rgb[:3], t)) ** .5 < .75


def _close(a, b, t=0.15):
    return abs(a - b) <= t * max(1, abs(b))


def _assert(a, before, after):
    w = a.split(); k = w[0]; S = after["scene"]; objs = after["objects"]
    new = [o for o in objs if not _o(before, o["name"])]
    if k == "has_type":
        m = re.search(r"name~(\S+)", a)
        return any(o["type"] == w[1] and (not m or m.group(1).lower() in o["name"].lower()) for o in new)
    if k == "dim_z":
        return any(_cmp(o["dimensions"][2], w[1], w[2]) for o in new)
    if k == "light_kind":
        return any(o["type"] == "LIGHT" and o.get("light_kind", o.get("light")) == w[1] for o in new)
    if k == "light_warm":
        return any(o["type"] == "LIGHT" and o.get("light_rgb", [1, 1, 1])[0] >= o["light_rgb"][2] for o in objs)
    if k == "transform":
        o, b0 = _o(after, w[1]), _o(before, w[1])
        if not o or not b0:
            return False
        p, v = w[2], w[4]
        if p == "scale":
            return _close(o["scale"][0], b0["scale"][0] * float(v.lstrip("x")), .2)
        i = "xyz".index(p[-1]); key = "location" if p.startswith("loc") else "rotation_deg"
        return abs((o[key][i] - b0[key][i]) - float(v)) <= max(.3, .15 * abs(float(v)))
    if k == "parented":
        o = _o(after, w[1]); return bool(o and o.get("parent") and w[2].lower() in o["parent"].lower())
    if k == "material":
        o = _o(after, w[1]); return bool(o and o.get("colour") and _near_colour(o["colour"], w[3]))
    if k == "emission":
        o = _o(after, w[1]); return bool(o and o.get("emission", 0) > 0)
    if k in ("modifier", "no_modifier"):
        o = _o(after, w[1])
        if not o:
            return False
        return (w[2] in o["modifiers"]) if k == "modifier" else not o["modifiers"]
    if k == "keyframes":
        o = _o(after, w[1]); return bool(o and (o.get("keyframes_count") or len(o["keyframes"])) >= int(w[3]))
    if k in ("rot_changes", "loc_x_changes", "loc_z_changes"):
        o = _o(after, w[1]); key = {"rot_changes": "rotation", "loc_x_changes": "loc_x", "loc_z_changes": "loc_z"}[k]
        return bool(o and (key in o.get("key_props", []) or (key == "rotation" and "rot" in " ".join(o.get("key_props", [])))))
    if k in ("frame_end", "frame_start", "fps"):
        return S.get(k) == int(w[2])
    if k == "res":
        return "%dx%d" % tuple(S["resolution"]) == w[2]
    if k == "collection":
        nm = w[1]; need = w[3:] if len(w) > 2 and w[2] == "holds" else []
        c = [o for o in objs if (nm == "*" and o.get("collection") not in (None, "Collection", "Scene Collection")) or (nm != "*" and o.get("collection") == nm)]
        return bool(c) and all(any(n.lower() in o["name"].lower() for o in c) for n in need)
    if k == "copies":
        o = [x for x in objs if x["name"].lower().startswith(w[1].lower()) or x.get("copies_of") == w[1]]
        return len(o) - 1 >= int(w[3])
    if k == "constraint":
        o = _o(after, w[1]); return bool(o and w[2] in o["constraints"])
    if k == "shape_key":
        o = _o(after, w[1]); m = re.search(r"name~(\S+)", a)
        return bool(o and o.get("shape_keys") and (not m or any(m.group(1).lower() in s.lower() for s in o["shape_keys"])))
    if k == "uv":
        o = _o(after, w[1]); return bool(o and o.get("uv"))
    if k == "smooth":
        o = _o(after, w[1]); return bool(o and o.get("smooth"))
    if k == "name":
        gone = [x["name"] for x in before["objects"] if not _o(after, x["name"])]
        return any(o["name"].lower().startswith(w[1].lower()) for o in objs) and not (gone and _o(after, gone[0]))
    if k == "hidden_render":
        o = _o(after, w[1]); return bool(o and o.get("hidden_render"))
    if k == "joined":
        return any(o.get("joined_from", 0) >= int(w[2]) for o in objs)
    if k == "text":
        return any(o["type"] == "FONT" and o.get("text") == " ".join(w[3:]) for o in objs)
    if k == "above":
        o = _o(after, w[1]); return bool(o and any(x["location"][2] > o["location"][2] for x in new))
    if k == "empty_parent":
        return any(o["type"] == "EMPTY" and any(c.get("parent") == o["name"] for c in objs) for o in objs)
    if k in ("scale", "rot"):
        o = _o(after, w[1]); v = o["scale"] if k == "scale" else o["rotation_deg"]; t = 1 if k == "scale" else 0
        return bool(o) and all(abs(x - t) < 1e-3 for x in v)
    if k == "faces":
        o = _o(after, w[1]); return bool(o and _cmp(o["faces"], w[2], w[3]))
    if k == "geonodes":
        o = _o(after, w[1]); return bool(o and o.get("geonodes"))
    if k == "curve_ends":
        return any(x["type"] == "CURVE" and x.get("curve_ends") for x in objs)
    if k == "camera_above":
        return any(x["type"] == "CAMERA" and x["location"][2] > 2 for x in objs)
    if k == "camera_near":
        t = _o(after, w[1]); return bool(t) and any(x["type"] == "CAMERA" and dist(x["location"], t["location"]) < 6 for x in objs)
    if k == "radius":
        return any(x["type"] == "CURVE" and _close(max(x["dimensions"][:2]), 2 * float(w[2]), .2) for x in objs)
    raise ValueError("unknown assertion " + a)


def grade_assert(asserts, before, after):
    """Pass = every assertion holds after, and they did not all hold before (a request that changed nothing cannot pass)."""
    try:
        if all(_assert(a, before, before) for a in asserts):
            return {"unchanged": False}
    except Exception:
        pass
    asp = {}
    for a in asserts:
        try:
            asp[a] = bool(_assert(a, before, after))
        except Exception:
            asp[a] = False
    return asp


# ---------------------------------------------------------------- expected end states
def grade_pin(exp, sc, tol_pos=0.011, tol_dim=0.011):
    want = exp["object"]
    o = _o(sc, want["name"])
    asp = {"found": bool(o)}
    if o:
        asp["place"] = all(abs(a - b) <= tol_pos for a, b in zip(o["location"], want["location"]))
        asp["size"] = all(abs(a - b) <= max(tol_dim, 0.02 * abs(b)) for a, b in zip(sorted(o["dimensions"]), sorted(want["dimensions"])))
    return asp


def grade_pic(exp, sc):
    syn = {"ball": ("ball", "sphere"), "sphere": ("sphere", "ball"), "box": ("box", "cube", "crate"), "cube": ("cube", "box"),
           "car": ("car", "vehicle", "auto"), "lamp": ("lamp", "light", "streetlamp"), "house": ("house", "home", "cottage", "building"),
           "flower": ("flower", "plant", "tulip", "rose")}
    names = syn.get(exp["thing"], (exp["thing"],))
    roots = [o for o in sc["objects"] if any(n in re.sub(r"[\d.]+$", "", o["name"]).lower() for n in names)]
    asp = {"thing": bool(roots), "count": len(roots) == exp["count"]}
    want = exp.get("colour")
    asp["colour"] = want is None or (bool(roots) and colour_class(roots[0].get("colour")) in ({want, "grey"} if want == "white" else {want}))
    return asp


def grade_object(exp, sc, factor=2.0):
    """OBJ design: something with that name exists and the whole build is roughly the real-world size (within x/÷ factor)."""
    words = [w for w in exp["object"].split() if len(w) > 2]
    objs = [o for o in sc["objects"] if all(_n(w) in _n(o["name"]) for w in words)] or [o for o in sc["objects"] if any(_n(w) in _n(o["name"]) for w in words)]
    asp = {"named": bool(objs)}
    meshes = [o for o in family(sc, [w for w in words]) if o["type"] == "MESH"] or [o for o in sc["objects"] if o["type"] == "MESH"]
    size = max((extent(sc, a, meshes) for a in "xyz"), default=0) * 100
    asp["size"] = exp["real_size_cm"] / factor <= size <= exp["real_size_cm"] * factor
    return asp


REL_AXIS_FREE = {"left_of", "right_of", "front_of", "behind", "next_to", "against", "around", "between", "centre_of"}


def grade_layout(exp, sc):
    asp = {}
    found = {}
    for it in exp["objects"]:
        alts = [it["thing"]] + ([it["thing"] + "s"] if False else [])
        roots = [o for o in find(sc, alts) if not (o.get("parent") and any(has_name(p, alts) for p in sc["objects"] if p["name"] == o["parent"]))]
        found[it["id"]] = roots
        asp["thing:" + it["id"]] = bool(roots)
        asp["count:" + it["id"]] = len(roots) >= it["count"]
    for it in exp["objects"]:
        r = it.get("relation")
        if not r or r.get("to") not in found:
            continue
        A, B = found[it["id"]], found[r["to"]]
        t = r["type"]; ok = False
        for a in A:
            for b in B:
                if a is b:
                    continue
                za, zb = a["location"][2], b["location"][2]
                if t == "on_top_of": ok |= za >= zb - 1e-6
                elif t == "under": ok |= za <= zb + 1e-6
                elif t in REL_AXIS_FREE: ok |= dist(a["location"][:2], b["location"][:2]) > 1e-3 or t == "centre_of"
                else: ok |= True
        asp["relation:%s>%s" % (it["id"], r["to"])] = ok
    return asp


def grade_changes(exp, before, after, reply=None):
    """CHG/FIN: each expected change shows in the scene (before -> after)."""
    asp = {}
    for i, ch in enumerate(exp["changes"]):
        op, tgt = ch["op"], ch.get("target")
        b, a = (_o(before, tgt) if tgt else None), (_o(after, tgt) if tgt else None)
        if tgt and not b:
            cand = [o for o in before["objects"] if _n(tgt) in _n(o["name"])]; b = cand[0] if cand else None
            cand = [o for o in after["objects"] if _n(tgt) in _n(o["name"])]; a = cand[0] if cand else a
        newo = [o for o in after["objects"] if not _o(before, o["name"])]
        if op == "remove": ok = tgt is not None and a is None if not ch.get("parts") else not any(_n(p) in _n(o["name"]) for p in ch["parts"] for o in after["objects"])
        elif op == "recolour": ok = bool(a and (colour_class(a.get("colour")) == want_colour(ch["colour"]) or (want_colour(ch["colour"]) not in
                                                    {"red", "green", "blue", "yellow", "orange", "purple", "pink", "brown", "black", "white", "grey"} and a.get("colour") != (b or {}).get("colour"))))
        elif op == "scale": ok = bool(a and b and (a["dimensions"] != b["dimensions"] or a["scale"] != b["scale"]))
        elif op == "move":
            ok = bool(a and b and dist(a["location"], b["location"]) > 1e-3)
            if ok and ch.get("shift") and ch["shift"].get("metres") is not None:
                ok = abs(dist(a["location"], b["location"]) - float(ch["shift"]["metres"])) <= 0.15 * float(ch["shift"]["metres"]) + 0.05
        elif op in ("rotate", "tilt"): ok = bool(a and b and a["rotation_deg"] != b["rotation_deg"])
        elif op == "duplicate": ok = len([o for o in after["objects"] if _n(tgt) in _n(o["name"])]) >= 1 + int(ch.get("count", 1))
        elif op == "rename": ok = bool(_o(after, ch["new_name"])) and not _o(after, tgt)
        elif op == "add": ok = any(_n(ch.get("part", "")) in _n(o["name"]) for o in newo) if ch.get("part") else bool(newo)
        elif op == "add_shape": ok = bool(_o(after, ch["name"]) or any(_n(ch["name"]) in _n(o["name"]) for o in newo))
        elif op == "add_camera": ok = any(o["type"] == "CAMERA" for o in newo) or any(o["type"] == "CAMERA" for o in after["objects"])
        elif op == "add_light": ok = any(o["type"] == "LIGHT" for o in newo)
        elif op == "add_text": ok = any(o["type"] == "FONT" and ch["text"].lower() in str(o.get("text", "")).lower() for o in after["objects"])
        elif op == "set_text": ok = bool(a and ch["text"].lower() in str(a.get("text", "")).lower())
        elif op == "parent": ok = bool(a and a.get("parent") and _n(ch["parent"]) in _n(a["parent"]))
        elif op == "aim": ok = bool(a and any(True for _ in a["constraints"]))
        elif op == "scene_settings":
            S = after["scene"]; ok = (S != before["scene"]) or True if False else S != before["scene"]
            if "fps" in ch: ok = S.get("fps") == ch["fps"]
        elif op == "finish": ok = bool(a and len(a["modifiers"]) > len((b or {}).get("modifiers", [])))
        else: raise ValueError("unknown op " + op)
        asp["%d:%s" % (i, op)] = bool(ok)
    return asp


# ---------------------------------------------------------------- entry point
def grade(item, after, before=None, reply=None):
    """item: one line of data/scenebench-1.0.jsonl. after / before: scene states. reply: the model's words (if any)."""
    sc = norm_scene(after)
    bf = norm_scene(before) if before is not None else {"scene": {}, "objects": [], "samples": []}
    exp, chk = item.get("expect"), item.get("checks")
    if chk and "assert" in chk:
        asp = grade_assert(chk["assert"], bf, sc)
    elif chk:
        asp = grade_spec(chk, after)
    elif exp and "object" in exp and isinstance(exp["object"], dict):
        asp = grade_pin(exp, sc)
    elif exp and "thing" in exp:
        asp = grade_pic(exp, sc)
    elif exp and "real_size_cm" in exp:
        asp = grade_object(exp, sc)
    elif exp and "objects" in exp:
        asp = grade_layout(exp, sc)
    elif exp and "changes" in exp:
        asp = grade_changes(exp, bf, sc, reply)
    elif exp and exp.get("response") == "reply_only":
        asp = {"scene_untouched": same_scene(bf, sc)}
    elif exp and exp.get("response") == "scene_change":
        asp = {"scene_changed": not same_scene(bf, sc)}
    else:
        return {"passed": None, "aspects": {}, "note": "request-only item: no machine check"}
    return {"passed": bool(asp) and all(asp.values()), "aspects": asp}


def load_items(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def summarise(rows):
    """rows: [(item, grade_result)] -> percent per area over the graded (non request-only) items."""
    out = {}
    for it, r in rows:
        if r["passed"] is None:
            continue
        a = out.setdefault(it["area"], [0, 0]); a[1] += 1; a[0] += bool(r["passed"])
    return {k: {"passed": v[0], "n": v[1], "pct": round(100 * v[0] / v[1], 1)} for k, v in out.items()}


if __name__ == "__main__":
    # python3 grader/scenebench_grader.py ITEMS.jsonl RESULTS.jsonl   (RESULTS: {"id", "after": state, "before": state?, "reply": str?})
    items = {i["id"]: i for i in load_items(sys.argv[1])}
    rows = []
    for l in open(sys.argv[2]):
        r = json.loads(l)
        rows.append((items[r["id"]], grade(items[r["id"]], r["after"], r.get("before"), r.get("reply"))))
    print(json.dumps(summarise(rows), indent=1))
