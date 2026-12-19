"""Translated engine plugin: Collision Ex (Mico27, MIT), version 4.3.10.

The plugin patches four GBVM scene states (states/platform.c, adventure.c,
shmup.c, pointnclick.c; topdown.c too, specialized by hand in the V3:
ngpcraft/scene_topdown.py) with three macros of its collision_ex.h:
- PLAYER_TILE_COL(mask): every tile mask the state tests for the player,
  replaced by the engine field player_override_tile_collision when non-zero;
- COLLISION_EX_HIT(test, dir): a player tile test that hits fires the
  "Tile ... Collision" script of that direction;
- COLLISION_EX_INIT() / COLLISION_EX_UPDATE(): slots cleared at the state's
  init, "Tile Enter" detection at the start of each update.
Its collision_ex.c holds the slots, the engine fields and two VM natives
(vm_get_tile_collision, vm_assign_player_tile_script).

The plugin's patches are applied to GB Studio 4.3.2's own state files (the
plugin's engine is 4.3.0-e1, the V3 core's), then each file goes through the
V3's vendoring unchanged (tools/extract_platform.py, tools/extract_genres.py:
same C89 hoisting, same adaptations, checked identical to the core's). The
macros themselves and collision_ex.c are ported in ngpcraft/collision_ex.py.

Source: plugins.gbstudio.dev Mico27/CollisionExPlugin/plugin.zip (MIT, Mico27).

  python -B -m tools.translate_collision_ex write|check --plugin <plugin dir>
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import extract_genres, extract_platform  # noqa: E402
from tools.extract_gbvm_model import write_json  # noqa: E402
from tools.reference import REFERENCE  # noqa: E402

OUT = ROOT / "ngpcraft" / "plugins_translated" / "collision_ex"
STATES = ("platform", "adventure", "shmup", "pointnclick")
CORE = ROOT / "ngpcraft" / "runtime"
UPSTREAM = {"repository": "https://github.com/gb-studio-dev/gb-studio-plugins",
            "commit": "4.3.10",
            "path": ("plugins.gbstudio.dev Mico27/CollisionExPlugin/plugin.zip, version 4.3.10 (engine/ only; "
                     "engineAlt variants for ContinuousScene / MetaTile / DynamicActor / ScreenScroll not translated)"),
            "license": "MIT", "copyright": "Mico27",
            "engine_of_origin": "GB Studio 4.3.x (engine 4.3.0-e1), the V3 core's own"}


def norm_sha(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def engine_files(plugin):
    base = Path(plugin)
    return {p.relative_to(base).as_posix(): norm_sha(p.read_bytes())
            for p in sorted((base / "engine").rglob("*")) if p.is_file()}


def apply_patch(text, patch, where):
    """A unified diff applied hunk by hunk, in order, each on its exact lines
    (context and removed lines must be found after the previous hunk)."""
    hunks = re.split(r"^@@[^\n]*@@\n", patch, flags=re.M)[1:]
    if not hunks:
        raise SystemExit(f"{where}: no hunk")
    pos = 0
    for number, hunk in enumerate(hunks, 1):
        old, new = [], []
        lines = hunk.split("\n")
        while lines and lines[-1] == "":
            lines.pop()
        for line in lines:
            tag, body = (line[0], line[1:]) if line else (" ", "")
            if tag == " ":
                old.append(body)
                new.append(body)
            elif tag == "-":
                old.append(body)
            elif tag == "+":
                new.append(body)
            elif tag != "\\":
                raise SystemExit(f"{where}: hunk {number}: unexpected line {line!r}")
        before, after = "\n".join(old) + "\n", "\n".join(new) + "\n"
        at = text.find(before, pos)
        if at < 0:
            raise SystemExit(f"{where}: hunk {number} does not apply to GB Studio 4.3.2's file")
        text = text[:at] + after + text[at + len(before):]
        pos = at + len(after)
    return text, len(hunks)


def patched_state(plugin, state):
    raw = (REFERENCE / f"appData/engine/gbvm/src/states/{state}.c").read_text(encoding="utf-8")
    patch_path = Path(plugin) / f"engine/src/states/{state}.c.patch"
    patch = patch_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    text, hunks = apply_patch(raw, patch, f"{state}.c.patch")
    data = extract_platform.extract(text) if state == "platform" else extract_genres.extract(state, text)
    # The plugin changes only tile tests and two calls: the vendoring must have done
    # exactly what it does to GB Studio's own file.
    core = json.loads((CORE / f"{state}_runtime.json").read_text(encoding="utf-8"))
    for key in ("adaptations", "c89_hoisting", "public_variables", "unadapted", "fields", "consts"):
        if json.loads(json.dumps(data[key])) != core[key]:
            raise SystemExit(f"{state}: vendoring of the patched file differs from the core's in {key}")
    data["code"], moved = after_declarations(data["code"])
    data["collision_ex_adaptations"] = [{
        "old": "    COLLISION_EX_UPDATE();\n<declarations>", "new": "<declarations>\n    COLLISION_EX_UPDATE();",
        "count": moved,
        "reason": ("C89 (cc900): the plugin calls COLLISION_EX_UPDATE() first in the update, before declarations "
                   "the core's vendoring keeps in place (an index for an actor pointer, constant initializers): "
                   "the call goes after them, nothing it reads or writes is in their initializers")}] if moved else []
    data["plugin_patch"] = {"path": f"engine/src/states/{state}.c.patch",
                            "sha256": norm_sha(patch_path.read_bytes()), "hunks": hunks}
    return data


DECLARATION = re.compile(r"^    (?:unsigned |signed )?(?:UBYTE|BYTE|UWORD|WORD|INT8|UINT8|INT16|UINT16|char|short|int)"
                         r" \w+(?: = (?:\w+|-?\d+u?))?;$")


def after_declarations(code):
    """`COLLISION_EX_UPDATE();` moved below the declarations that follow it (C89)."""
    lines, moved = code.split("\n"), 0
    for i, line in enumerate(lines):
        if line != "    COLLISION_EX_UPDATE();":
            continue
        j = i + 1
        last = None
        while j < len(lines) and (lines[j] == "" or DECLARATION.match(lines[j])):
            if lines[j]:
                last = j
            j += 1
        if last is not None:
            lines.insert(last + 1, lines.pop(i))
            moved += 1
    return "\n".join(lines), moved


def fields(plugin):
    engine = json.loads((Path(plugin) / "engine/engine.json").read_text(encoding="utf-8"))
    return engine["fields"]


def manifest(plugin):
    return {"format": "ngpcraft-translated-plugin/1", "id": "collision_ex", "name": "Collision Ex Plugin",
            "upstream": UPSTREAM, "engine_files": engine_files(plugin), "fields": fields(plugin),
            # Engine fields in the engine memory table after every core index, the NGPC
            # system's and the fight's included: the indexes of an export without the
            # plugin do not move (assembler.ENGINE_MEMORY).
            "memory_fields": "late",
            "script_variables": [], "requires": [],
            # The patched states are chosen by ngpcraft/collision_ex.py, only when the
            # project uses what they change (a project merely carrying the plugin keeps
            # GB Studio's states, byte for byte).
            "replaces": {},
            "patched_states": {f"states/{s}.c": f"{s}_runtime.json" for s in STATES},
            "natives": ["vm_get_tile_collision", "vm_assign_player_tile_script"], "refused_natives": [],
            "change": ("states/platform.c, adventure.c, shmup.c, pointnclick.c and topdown.c: player tile masks through "
                       "PLAYER_TILE_COL (player_override_tile_collision when non-zero), player tile tests through "
                       "COLLISION_EX_HIT (Tile Down/Right/Up/Left Collision scripts), COLLISION_EX_INIT at the state's "
                       "init, COLLISION_EX_UPDATE (Tile Enter, origin point or bounding box) at the start of its "
                       "update; collision_ex.c: 5 script slots, 8 engine fields, natives vm_get_tile_collision and "
                       "vm_assign_player_tile_script. Patches applied to GB Studio 4.3.2's states and vendored as the "
                       "core's (tools/translate_collision_ex.py); macros and collision_ex.c in ngpcraft/collision_ex.py. "
                       "Not delivered: the wide world; the plugin together with another translation replacing a state "
                       "it patches (Platformer+, Shmup Reloaded) where that state is used.")}


def outputs(plugin):
    out = {f"{s}_runtime.json": patched_state(plugin, s) for s in STATES}
    out["manifest.json"] = manifest(plugin)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=("write", "check"))
    p.add_argument("--plugin", required=True, type=Path, help="a project's plugins/CollisionExPlugin")
    args = p.parse_args()
    data = outputs(args.plugin)
    if args.action == "write":
        for name, value in data.items():
            write_json(OUT / name, value)
        print(f"wrote {OUT.relative_to(ROOT)} ({', '.join(data)})")
        return 0
    stale = [name for name, value in data.items()
             if not (OUT / name).is_file()
             or json.loads((OUT / name).read_text(encoding="utf-8")) != json.loads(json.dumps(value))]
    if stale:
        print(f"translated Collision Ex is stale ({', '.join(stale)}): run write")
        return 1
    print("translated Collision Ex up to date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
