"""Continuous Scene (Mico27) stitched at compile time (docs/M8_PLUGINS_TRADUITS.md §3 octies, option B).

The plugin rewrites GB Studio's scroll engine: when the screen edge leaves a scene,
it draws the neighbouring scene's column or row and loads that scene without a cut.
The NGPC V3 has its own scroll engine, and one scene may span up to 4095 tiles per
axis: the scenes the plugin connects are joined here into ONE wide scene, in a
derived copy of the project, and that copy is exported as any other project.

Connections, as the plugin's events state them:
- Auto Connect Continuous Scene: every scene whose symbol starts with the prefix,
  placed where it sits in the editor's world view (x, y in pixels >> 3);
- Set Continuous Scene in a scene's On Init: a neighbour in one of 8 directions,
  with the plugin's offset (same meaning as the one Auto Connect computes).

What the joined scene keeps:
- picture, tile colours and collisions of every member, at its place (a hole in the
  bounding box: the first member's top-left pixel, collisions solid);
- every actor and trigger, moved by its member's offset; the coordinates the
  member's scripts write (move/set position, camera, Replace Tile, If Actor At
  Position) moved the same way, the positions they read (Store Position) put back
  in the member's frame;
- Change Scene to a member: to the joined scene, the position moved;
- the members' On Init: one script when they are the same (the usual case: only the
  connection events); otherwise the script of the member the game enters, and a
  one-tile trigger strip inside each member along its borders runs that member's
  On Init when the player crosses into it, as the plugin reloads the scene there.

Refused, with the reason: looping worlds, Remove Continuous Scene, Get Scroll Offset,
members that differ in type, palettes, parallax, player sprite or hit scripts, NGPC
extensions (ngpcraft.json) on a member or its background, scroll bounds, If Current
Scene Is naming a member, coordinates in a custom script or prefab a moved member
calls, and entries into members whose On Init differ.
"""
import copy
import hashlib
import json
import shutil
import struct
import tempfile
import zlib
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from .compiler import CompileError

PLUGIN_NAME = "Continuous Scene Plugin"
# translated.engine_files of Mico27/gbs-ContinuousScenePlugin 4.3.9, as one digest.
ENGINE_DIGEST = "397cf67bf38c905f3ddd39687a96c9a9969781e1674942f3d53eb28ce4e948b0"
SET, AUTO = "EVENT_SET_CONTINUOUS_SCENE", "EVENT_AUTO_CONNECT_CONTINUOUS_SCENE"
REFUSED = {"EVENT_REMOVE_CONTINUOUS_SCENE": "Remove Continuous Scene (the joined scene has no seams to cut)",
           "EVENT_GET_SCROLL_OFFSET": "Get Scroll Offset (the joined scene scrolls as one)"}
SEE = "(Help > NGPC differences from GB Studio, 28)"
# Field defaultValue of the events read here (the plugin's events/*.js, GB Studio's
# eventSceneSwitch.js and the position events): a field absent from a saved event is that value.
DEFAULTS = {"direction": "0", "offset": 0, "x": 0, "y": 0}


def _arg(args, key):
    """An event field, or its declared default value (DEFAULTS)."""
    return args[key] if key in args else DEFAULTS[key]

# Events writing an absolute position in the scene: (x key, y key, units key or None).
COORDS = {"EVENT_ACTOR_MOVE_TO": "units", "EVENT_ACTOR_SET_POSITION": "units",
          "EVENT_CAMERA_MOVE_TO": "units", "EVENT_CAMERA_SET_POSITION": "units",
          "EVENT_CAMERA_SET_BOUNDS": "units", "EVENT_IF_ACTOR_AT_POSITION": "units",
          "EVENT_REPLACE_TILE_XY": "tileSize", "EVENT_REPLACE_TILE_XY_SEQUENCE": "tileSize"}
STORE_POSITION = "EVENT_ACTOR_GET_POSITION"
ACTOR_SCRIPTS = ("script", "startScript", "updateScript", "hit1Script", "hit2Script", "hit3Script")
TRIGGER_SCRIPTS = ("script", "leaveScript")
# Scene fields every member must share: the joined scene has one of each.
SHARED = ("type", "colorModeOverride", "paletteIds", "spritePaletteIds", "parallax", "playerSpriteSheetId",
          "playerHit1Script", "playerHit2Script", "playerHit3Script", "spriteMode", "monoBGP", "monoOBP0",
          "monoOBP1", "tilesetId", "autoFadeSpeed")
# Plugin directions 0..7 -> the neighbour's top-left from the scene's (x, y, w, h), its (w, h), offset.
PLACE = {
    0: lambda x, y, w, h, ow, oh, o: (x - o, y - oh),
    1: lambda x, y, w, h, ow, oh, o: (x + w, y - o),
    2: lambda x, y, w, h, ow, oh, o: (x - o, y + h),
    3: lambda x, y, w, h, ow, oh, o: (x - ow, y - o),
    4: lambda x, y, w, h, ow, oh, o: (x - ow, y - oh),
    5: lambda x, y, w, h, ow, oh, o: (x + w, y - oh),
    6: lambda x, y, w, h, ow, oh, o: (x + w, y + h),
    7: lambda x, y, w, h, ow, oh, o: (x - ow, y + h),
}


def plugin_folder(root):
    """The project's Continuous Scene plugin folder (plugins/<name>), recognised by
    the content of its engine/ files, or None. A modified copy is not recognised:
    translated.recognize then refuses it with the advice."""
    from .plugins import engine_plugins
    from .translated import engine_files
    for name in engine_plugins(root):
        files = engine_files(Path(root) / "plugins" / name)
        if hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest() == ENGINE_DIGEST:
            return name
    return None


@contextmanager
def prepared(root):
    """(directory to export, joined): `root` and None without the plugin, else a derived
    copy with the connected scenes joined (removed when the block ends) and
    {"source": root, "joined": stitch's report} for export.json."""
    from .project import project_file
    folder = plugin_folder(project_file(root)[0])
    if folder is None:
        yield root, None
        return
    with tempfile.TemporaryDirectory(prefix="ngpcraft-continuous-") as tmp:
        out = Path(tmp) / "project"
        report = stitch(root, out)
        yield out, {"source": str(Path(root)), "joined": report}


def stitch(root, out):
    """Write to `out` (new or empty) the project at `root` with every group of
    connected scenes joined into one scene and the plugin removed. Returns the
    report: [{"scene", "members": [[name, x, y]], "width", "height"}]."""
    from .project import load_project, write_project
    project = load_project(root)
    folder = plugin_folder(project.root)
    if folder is None:
        raise CompileError(f"{root}: no Continuous Scene plugin {PLUGIN_NAME} 4.3.9 to stitch")
    stitcher = _Stitcher(project)
    report = stitcher.run()
    write_project(project, out)
    for rel in stitcher.removed:            # write_project copies files that are no resource any more
        gone = (Path(out) / rel).resolve()
        if Path(out).resolve() not in gone.parents:
            raise CompileError(f"{gone}: outside {out}")
        gone.unlink(missing_ok=True)
    plugin = (Path(out) / "plugins" / folder).resolve()
    if Path(out).resolve() not in plugin.parents:
        raise CompileError(f"{plugin}: outside {out}")
    shutil.rmtree(plugin)
    for name, (width, height, rgba) in _Stitcher.pictures.pop(id(project), {}).items():
        _write_png(Path(out) / name, width, height, rgba)
    return report


def _walk(events, visit, where):
    """Every event of a script, nested ones included (children: true/false paths, loops)."""
    for k, event in enumerate(events or ()):
        if not isinstance(event, dict):
            continue
        visit(event, f"{where}[{k}]")
        for key, child in (event.get("children") or {}).items():
            if isinstance(child, list):
                _walk(child, visit, f"{where}[{k}].{key}")


def _strip(events):
    """The script without the plugin's connection events (nested ones too)."""
    out = []
    for event in events or ():
        if isinstance(event, dict) and event.get("command") in (SET, AUTO):
            continue
        if isinstance(event, dict) and event.get("children"):
            event = {**event, "children": {k: _strip(v) if isinstance(v, list) else v
                                           for k, v in event["children"].items()}}
        out.append(event)
    return out


def _plus(value, delta):
    """A script value (or a plain number) plus a constant."""
    if delta == 0:
        return value
    if isinstance(value, (int, float)):
        return value + delta
    if isinstance(value, dict) and value.get("type") == "number" and isinstance(value.get("value"), (int, float)):
        return {**value, "value": value["value"] + delta}
    return {"type": "add", "valueA": value, "valueB": {"type": "number", "value": delta}}


def _bg_png(project, rel):
    from .png import read_png
    return read_png(project.root / PurePosixPath(rel).with_suffix(""))


def _write_png(path, width, height, rgba):
    raw = b"".join(b"\x00" + b"".join(bytes(p) for p in rgba[y * width:(y + 1) * width]) for y in range(height))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def _encode(values):
    """GB Studio's compress8bitNumberString (inverse of scene_assets.decompress_tile_colors)."""
    out, k = [], 0
    while k < len(values):
        n = 1
        while k + n < len(values) and values[k + n] == values[k]:
            n += 1
        out.append(f"{values[k]:02x}" + ("!" if n == 1 else f"{n:x}+"))
        k += n
    return "".join(out)


class _Stitcher:
    pictures = {}       # id(project) -> {relative image path: (w, h, rgba)}, written after write_project

    def __init__(self, project):
        self.p = project
        self.errors = []
        self.removed = []                   # resource files of the joined members, not written
        self.scenes = {s["id"]: s for s in project.scenes}
        self.rel = {res["id"]: rel for rel, res in project.by_type["scene"]}

    def fail(self, text):
        self.errors.append(text)

    # -- connections -----------------------------------------------------------------
    def connections(self):
        """(edges [(scene id, neighbour id, (dx, dy))], placed {id: (x, y)} by Auto Connect)."""
        edges, placed = [], {}
        for path, res in self.p.files.items():
            def visit(event, where, owner=res, path=path):
                command, args = event.get("command"), event.get("args") or {}
                if command in REFUSED:
                    self.fail(f"{where}: {REFUSED[command]} is not available with joined scenes {SEE}")
                if command not in (SET, AUTO):
                    return
                scene = owner if owner.get("_resourceType") == "scene" else None
                if command == SET:
                    if scene is None or not any(e is event for e in self._top_level(scene.get("script"))):
                        self.fail(f"{where}: Set Continuous Scene outside a scene's On Init: the joined scene "
                                  f"is built before the game runs, so the connection must be fixed {SEE}")
                        return
                    other = self.scenes.get(args.get("sceneId"))
                    if other is None:
                        self.fail(f"{where}: Set Continuous Scene to {args.get('sceneId')!r}: not a scene of the "
                                  f"project (Last Scene cannot be joined at compile time) {SEE}")
                        return
                    direction, offset = int(_arg(args, "direction")), int(_arg(args, "offset"))
                    x, y = PLACE[direction](0, 0, scene["width"], scene["height"], other["width"],
                                            other["height"], offset)
                    edges.append((scene["id"], other["id"], (x, y)))
                    return
                if args.get("loop_horizontally") or args.get("loop_vertically"):
                    self.fail(f"{where}: Auto Connect Continuous Scene loops the world: a joined scene "
                              f"has edges {SEE}")
                prefix = args.get("scene_data_symbol_prefix") or ""
                members = [s for s in self.p.scenes if s["symbol"].startswith(prefix)]
                for s in members:
                    placed.setdefault(s["id"], (s["x"] >> 3, s["y"] >> 3))
                for a in members:
                    for b in members:
                        if a is b:
                            continue
                        ax, ay, bx, by = a["x"] >> 3, a["y"] >> 3, b["x"] >> 3, b["y"] >> 3
                        aw, ah, bw, bh = a["width"], a["height"], b["width"], b["height"]
                        touch_x = ax + aw == bx or bx + bw == ax          # side by side
                        touch_y = ay + ah == by or by + bh == ay          # one above the other
                        cross_y = ay < by + bh and ay + ah > by
                        cross_x = ax < bx + bw and ax + aw > bx
                        if (touch_x and (cross_y or touch_y)) or (touch_y and cross_x):
                            edges.append((a["id"], b["id"], (bx - ax, by - ay)))
            _walk(res.get("script") if isinstance(res, dict) else None, visit, f"{path}.script")
            for key in ("playerHit1Script", "playerHit2Script", "playerHit3Script", "updateScript", "startScript",
                        "hit1Script", "hit2Script", "hit3Script", "leaveScript"):
                if isinstance(res, dict) and key in res:
                    _walk(res[key], visit, f"{path}.{key}")
        return edges, placed

    @staticmethod
    def _top_level(events):
        return [e for e in events or () if isinstance(e, dict)]

    def groups(self, edges):
        """Connected members with their tile positions, relative to the first by _index."""
        links = {}
        for a, b, d in edges:
            links.setdefault(a, []).append((b, d))
            links.setdefault(b, []).append((a, (-d[0], -d[1])))
        order = [s["id"] for s in self.p.scenes]
        seen, out = set(), []
        for start in order:
            if start not in links or start in seen:
                continue
            pos, todo = {start: (0, 0)}, [start]
            while todo:
                a = todo.pop(0)
                for b, (dx, dy) in links[a]:
                    want = (pos[a][0] + dx, pos[a][1] + dy)
                    if b not in pos:
                        pos[b] = want
                        todo.append(b)
                    elif pos[b] != want:
                        self.fail(f"scene {self.scenes[b]['name']}: connected at two places "
                                  f"({pos[b]} and {want} tiles from {self.scenes[start]['name']}) {SEE}")
            seen |= set(pos)
            if len(pos) > 1:
                out.append(sorted(pos.items(), key=lambda kv: order.index(kv[0])))
        return out

    # -- joining ---------------------------------------------------------------------
    def run(self):
        edges, _ = self.connections()
        groups = self.groups(edges) if not self.errors else []
        report = []
        joined = {}         # member id -> (joined scene id, dx, dy)
        for group in groups:
            first = self.scenes[group[0][0]]
            x0 = min(x for _, (x, _y) in group)
            y0 = min(y for _, (_x, y) in group)
            for sid, (x, y) in group:
                joined[sid] = (first["id"], x - x0, y - y0)
        self.joined = joined
        for group in groups:
            report.append(self.join([sid for sid, _ in group]))
        # p.scenes entries are copies of the scene resources (with actors / triggers attached):
        # the resources written are p.files'.
        for scene in self.p.scenes:
            scene["script"] = _strip(scene.get("script"))     # connection events of scenes never joined
            rel = self.rel[scene["id"]]
            resource = {k: v for k, v in scene.items() if k not in ("actors", "triggers")}
            self.p.files[rel] = resource
            self.p.by_type["scene"] = [(r, resource if r == rel else v) for r, v in self.p.by_type["scene"]]
        if not self.errors:
            self.retarget()
        if self.errors:
            raise CompileError("Continuous Scene: the connected scenes cannot be joined into one scene:\n  "
                               + "\n  ".join(self.errors))
        return report

    def join(self, ids):
        p, members = self.p, [self.scenes[i] for i in ids]
        first = members[0]
        where = f"Continuous Scene {first['name']}"
        for key in SHARED:
            values = {json.dumps(m.get(key), sort_keys=True) for m in members}
            if len(values) > 1:
                self.fail(f"{where}: the connected scenes differ in {key} "
                          f"({', '.join(m['name'] for m in members)}): a joined scene has one {SEE}")
        for m in members:
            if m.get("scrollBounds"):
                self.fail(f"scene {m['name']}: scroll bounds in a connected scene: set them on the joined scene {SEE}")
            if p.ngpc.get("resources", {}).get(m["id"]) or p.ngpc.get("resources", {}).get(m["backgroundId"]):
                self.fail(f"scene {m['name']}: NGPC settings (ngpcraft.json) on a connected scene or its picture "
                          f"are not joined yet {SEE}")
        width = max(self.joined[m["id"]][1] + m["width"] for m in members)
        height = max(self.joined[m["id"]][2] + m["height"] for m in members)
        if width > 4095 or height > 4095 or width * height > 65535:
            self.fail(f"{where}: joined scene {width}x{height} tiles, over the NGPC limit "
                      f"(4095 per axis, 65535 cells) {SEE}")
        backgrounds = {res["id"]: (rel, res) for rel, res in p.by_type["background"]}
        missing = [m["name"] for m in members if m["backgroundId"] not in backgrounds]
        if missing:
            self.fail(f"{where}: scenes without a known background: {', '.join(missing)}")
            return {"scene": first["name"], "members": [], "width": width, "height": height}
        flags = {json.dumps([backgrounds[m["backgroundId"]][1].get(k) for k in
                             ("autoColor", "monoOverrideId", "autoTileFlipOverride")]) for m in members}
        if len(flags) > 1:
            self.fail(f"{where}: the connected scenes' pictures differ in colour settings {SEE}")
        if self.errors:
            return {"scene": first["name"], "members": [], "width": width, "height": height}

        # Picture, tile colours, collisions.
        from .scene_assets import decompress_tile_colors
        hole = None
        rgba = None
        attrs = [0] * (width * height)
        cells = [0x0F] * (width * height)
        for m in members:
            _, dx, dy = self.joined[m["id"]]
            rel, bg = backgrounds[m["backgroundId"]]
            w, h, pixels = _bg_png(p, rel)
            if w < m["width"] * 8 or h < m["height"] * 8:
                self.fail(f"scene {m['name']}: picture {w}x{h} smaller than the scene")
                continue
            if rgba is None:
                hole = tuple(pixels[0]) if len(pixels[0]) == 4 else tuple(pixels[0]) + (255,)
                rgba = [hole] * (width * 8 * height * 8)
            for y in range(m["height"] * 8):
                row = (dy * 8 + y) * width * 8 + dx * 8
                for x in range(m["width"] * 8):
                    px = pixels[y * w + x]
                    rgba[row + x] = tuple(px) if len(px) == 4 else tuple(px) + (255,)
            tc = decompress_tile_colors(bg.get("tileColors") or "", rel)
            col = decompress_tile_colors(m.get("collisions") or "", f"scene {m['name']}", "collisions")
            for y in range(m["height"]):
                for x in range(m["width"]):
                    n = (dy + y) * width + dx + x
                    k = y * (w // 8) + x
                    attrs[n] = tc[k] if k < len(tc) else 0
                    k = y * m["width"] + x
                    cells[n] = col[k] if k < len(col) else 0
        if self.errors:
            return {"scene": first["name"], "members": [], "width": width, "height": height}
        rel0, bg0 = backgrounds[first["backgroundId"]]
        name = f"{PurePosixPath(rel0).parent}/continuous_{first['symbol']}.png"
        bg = {**copy.deepcopy(bg0), "id": f"continuous-{first['id']}", "name": f"continuous_{first['symbol']}",
              "symbol": f"bg_continuous_{first['symbol']}", "filename": PurePosixPath(name).name,
              "width": width, "height": height, "imageWidth": width * 8, "imageHeight": height * 8,
              "tileColors": _encode(attrs) if any(attrs) else ""}
        bg_rel = name + ".gbsres"
        p.files[bg_rel] = bg
        p.by_type["background"].append((bg_rel, bg))
        _Stitcher.pictures.setdefault(id(p), {})[name] = (width * 8, height * 8, rgba)

        # Actors and triggers, moved; members' scripts moved to the joined frame.
        folder = str(PurePosixPath(self.rel[first["id"]]).parent)
        actors, triggers = [], []
        inits = {}
        for m in members:
            _, dx, dy = self.joined[m["id"]]
            for kind, out, scripts in (("actors", actors, ACTOR_SCRIPTS), ("triggers", triggers, TRIGGER_SCRIPTS)):
                for res in m[kind]:
                    rel = next(r for r, v in p.files.items() if v is res)
                    del p.files[rel]
                    self.removed.append(rel)
                    pixels = kind == "actors" and res.get("coordinateType") == "pixels"
                    res["x"] += dx * 8 if pixels else dx
                    res["y"] += dy * 8 if pixels else dy
                    for key in scripts:
                        if key in res:
                            res[key] = self.move(_strip(res[key]), dx, dy, f"{rel}.{key}")
                    self.check_shared(res, dx, dy, rel)
                    new = f"{folder}/{kind}/{PurePosixPath(rel).name}"
                    if m is not first:
                        new = f"{folder}/{kind}/{m['symbol']}_{PurePosixPath(rel).name}"
                    out.append((new, res))
            inits[m["id"]] = self.move(_strip(m.get("script")), dx, dy, f"{self.rel[m['id']]}.script")
        for index, (rel, res) in enumerate(actors):
            res["_index"] = index
            p.files[rel] = res
        for index, (rel, res) in enumerate(triggers):
            res["_index"] = index
            p.files[rel] = res

        # The joined scene: the first member's resource, grown.
        first["actors"], first["triggers"] = [r for _, r in actors], [r for _, r in triggers]
        first["script"] = self.init_script(members, inits)      # members' sizes still their own here
        first.update(width=width, height=height, backgroundId=bg["id"], collisions=_encode(cells))
        for m in members[1:]:
            rel = self.rel[m["id"]]
            del p.files[rel]
            self.removed.append(rel)
            p.by_type["scene"] = [(r, v) for r, v in p.by_type["scene"] if r != rel]
            p.scenes.remove(m)
        for kind in ("actor", "trigger"):
            p.by_type[kind] = [(r, v) for r, v in p.files.items() if isinstance(v, dict)
                               and v.get("_resourceType") == kind]
        return {"scene": first["name"], "members": [[m["name"], self.joined[m["id"]][1], self.joined[m["id"]][2]]
                                                   for m in members], "width": width, "height": height}

    def move(self, events, dx, dy, where):
        """The script with its absolute positions moved by (dx, dy) tiles."""
        if dx == 0 and dy == 0:
            return events
        out = []
        for k, event in enumerate(events or ()):
            if not isinstance(event, dict):
                out.append(event)
                continue
            event = copy.deepcopy(event)
            command, args = event.get("command"), event.get("args")
            if isinstance(args, dict) and command in COORDS:
                unit = args.get(COORDS[command])
                if unit == "16px":
                    if dx % 2 or dy % 2:
                        self.fail(f"{where}[{k}]: {command} in 16px tiles in a scene moved by an odd number "
                                  f"of tiles ({dx}, {dy}) {SEE}")
                    sx, sy = dx // 2, dy // 2
                elif unit == "pixels":
                    sx, sy = dx * 8, dy * 8
                else:
                    sx, sy = dx, dy
                args["x"] = _plus(_arg(args, "x"), sx)
                args["y"] = _plus(_arg(args, "y"), sy)
            if isinstance(args, dict) and command == STORE_POSITION:
                sx, sy = (dx * 8, dy * 8) if args.get("units") == "pixels" else (dx, dy)
                out.append(event)
                for key, delta in (("vectorX", sx), ("vectorY", sy)):
                    var = args.get(key)
                    if delta and isinstance(var, str) and var:
                        out.append({"command": "EVENT_SET_VALUE", "id": f"{event['id'] if 'id' in event else 'position'}-continuous-{key}",
                                    "args": {"variable": var, "value": {"type": "sub", "valueA": {
                                        "type": "variable", "value": var}, "valueB": {"type": "number",
                                                                                      "value": delta}}}})
                continue
            if event.get("children"):
                event["children"] = {key: self.move(v, dx, dy, f"{where}[{k}].{key}") if isinstance(v, list) else v
                                     for key, v in event["children"].items()}
            out.append(event)
        return out

    def check_shared(self, res, dx, dy, rel):
        """A prefab's scripts are shared with other scenes: refused when they write positions
        and the member moves."""
        if (dx or dy) and res.get("prefabId"):
            prefab = next((v for v in self.p.files.values() if isinstance(v, dict) and v.get("id") == res["prefabId"]),
                          None)
            if prefab and self._has_coords(prefab):
                self.fail(f"{rel}: prefab {prefab.get('name')!r} writes positions and its actor sits in a "
                          f"connected scene moved by ({dx}, {dy}) tiles {SEE}")

    def _has_coords(self, res):
        found = []
        for key in ACTOR_SCRIPTS + TRIGGER_SCRIPTS:
            _walk(res.get(key), lambda e, w: found.append(w) if e.get("command") in COORDS
                  or e.get("command") == STORE_POSITION else None, key)
        return bool(found)

    def init_script(self, members, inits):
        texts = {json.dumps(v, sort_keys=True) for v in inits.values()}
        if len(texts) == 1:
            return inits[members[0]["id"]]
        entries = self.entries(members)
        entry_texts = {json.dumps(inits[e], sort_keys=True) for e in entries}
        if len(entry_texts) > 1:
            self.fail(f"Continuous Scene {members[0]['name']}: the game enters the connected scenes "
                      f"{', '.join(self.scenes[e]['name'] for e in sorted(entries))}, whose On Init differ: "
                      f"the joined scene has one On Init (put the differences in triggers) {SEE}")
            return []
        start = next(iter(entries)) if entries else members[0]["id"]
        first = members[0]
        for m in members:
            if inits[m["id"]]:
                self.strips(first, m, members, inits[m["id"]])
        return inits[start]

    def entries(self, members):
        """Members the game enters from outside: the start scene, Change Scene targets."""
        ids = {m["id"] for m in members}
        found = set()
        if self.p.settings.get("startSceneId") in ids:
            found.add(self.p.settings["startSceneId"])
        for path, res in self.p.files.items():
            def visit(event, where):
                args = event.get("args") or {}
                if event.get("command") == "EVENT_SWITCH_SCENE" and args.get("sceneId") in ids:
                    found.add(args["sceneId"])
            if isinstance(res, dict):
                for key in ("script",) + ACTOR_SCRIPTS + TRIGGER_SCRIPTS + ("playerHit1Script",):
                    _walk(res.get(key), visit, f"{path}.{key}")
        return found

    def strips(self, first, m, members, script):
        """One-tile triggers inside member m along its borders with the other members:
        crossing into m runs its On Init, as the plugin's scene load does."""
        _, mx, my = self.joined[m["id"]]
        mw, mh = m["width"], m["height"]
        rects = []
        for o in members:
            if o is m:
                continue
            _, ox, oy = self.joined[o["id"]]
            ow, oh = o["width"], o["height"]
            top, bottom = max(my, oy), min(my + mh, oy + oh)
            left, right = max(mx, ox), min(mx + mw, ox + ow)
            if ox + ow == mx and top < bottom:
                rects.append((mx, top, 1, bottom - top))
            if ox == mx + mw and top < bottom:
                rects.append((mx + mw - 1, top, 1, bottom - top))
            if oy + oh == my and left < right:
                rects.append((left, my, right - left, 1))
            if oy == my + mh and left < right:
                rects.append((left, my + mh - 1, right - left, 1))
        folder = str(PurePosixPath(self.rel[first["id"]]).parent)
        for k, (x, y, w, h) in enumerate(rects):
            trigger = {"_resourceType": "trigger", "id": f"continuous-{m['id']}-{k}", "_index": len(first["triggers"]),
                       "name": f"Continuous {m['name']} {k}", "symbol": f"trigger_continuous_{m['symbol']}_{k}",
                       "x": x, "y": y, "width": w, "height": h, "script": copy.deepcopy(script), "leaveScript": [],
                       "prefabId": "", "prefabScriptOverrides": {}}
            rel = f"{folder}/triggers/continuous_{m['symbol']}_{k}.gbsres"
            self.p.files[rel] = trigger
            first["triggers"].append(trigger)

    def retarget(self):
        """Change Scene to a member -> the joined scene; start position; If Current Scene Is refused."""
        joined, p = self.joined, self.p
        start = p.settings.get("startSceneId")
        if start in joined:
            sid, dx, dy = joined[start]
            p.settings["startSceneId"] = sid
            p.settings["startX"] = p.settings["startX"] + dx        # settings: defaults merged at load
            p.settings["startY"] = p.settings["startY"] + dy
            for rel, res in p.by_type["settings"]:
                if "startSceneId" in res:
                    res.update(startSceneId=sid, startX=p.settings["startX"], startY=p.settings["startY"])
        for path, res in p.files.items():
            if not isinstance(res, dict):
                continue

            def visit(event, where):
                args = event.get("args")
                if not isinstance(args, dict) or args.get("sceneId") not in joined:
                    return
                sid, dx, dy = joined[args["sceneId"]]
                if event.get("command") == "EVENT_SWITCH_SCENE":
                    args.update(sceneId=sid, x=_plus(_arg(args, "x"), dx), y=_plus(_arg(args, "y"), dy))
                elif event.get("command") == "EVENT_IF_CURRENT_SCENE_IS":
                    self.fail(f"{where}: If Current Scene Is names a connected scene: they are one scene on "
                              f"the NGPC {SEE}")
                elif event.get("command") not in (SET, AUTO):
                    self.fail(f"{where}: {event.get('command')} names the connected scene "
                              f"{self.scenes[args['sceneId']]['name']} {SEE}")
            for key in ("script",) + ACTOR_SCRIPTS + TRIGGER_SCRIPTS + ("playerHit1Script", "playerHit2Script",
                                                                          "playerHit3Script"):
                _walk(res.get(key), visit, f"{path}.{key}")
