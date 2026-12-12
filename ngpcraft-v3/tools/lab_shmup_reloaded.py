"""Shmup Reloaded translated (plugins_translated/shmup_reloaded): ROM against the plugin's
own C, tick by tick.

1. A gbs2 Shoot 'Em Up scene (tools.genre_oracle.project_case: Space Battle, scripts
   replaced by counters; walls, triggers, actors added) gets the plugin folder in
   plugins/, is exported and built by cc900.
2. The native emulator drives the hardware buttons (port 0xB0) and reads, at every
   game tick entry, the buttons the ROM saw, the player, its direction and animation,
   the camera, the plugin's state and the counters the scripts increment.
3. The plugin's UNMODIFIED shmup.c and trigger.c, with GB Studio 4.1.2 camera.c,
   collision.h, math.h and actor.c helpers (tests/shmup_reloaded_reference.c), are
   compiled by Clang to wasm32 and fed the buttons the ROM saw. The ROM runs the
   translation in 4.3.2 units: its position and camera must be exactly twice the
   reference's (16 -> 32 subpixels per pixel), its scroll state equal, and every script
   start of the reference must show as its counter.
4. Witness (--witness): the same ROM with the view's scroll speed not halved must fail.

  python -B -m tools.lab_shmup_reloaded --out <new dir> --plugin <Shmup Reloaded (4.1.2) folder>
         --toolchain C:\\t900 --emulator <dir> --bios <file> --clang <clang.exe>
         [--direction right|left|up|down] [--frames N] [--witness]
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))
from tools.demo_gbs_scene import write_json  # noqa: E402
from tools.genre_oracle import (A, DOWN, LEFT, RIGHT, UP, PLAYER_TAG, TRIGGER_TAG, ACTOR_TAG,  # noqa: E402
                                project_case)
from tools.locations import ENGINE_DATA  # noqa: E402
from tools.platform_oracle import c_values, file_locals  # noqa: E402
from tools.probe_rom import power_on_ram, verified_tick  # noqa: E402
from ngpcraft.pipeline import export_project  # noqa: E402
from ngpcraft.project import load_project  # noqa: E402
from ngpcraft.toolchain import build_rom  # noqa: E402

FOLDER = "Shmup Reloaded (4.1.2)"
GBS412 = ENGINE_DATA / "_reference" / "gb-studio-4.1.2-engine" / "appData" / "src" / "gb"
WITNESS = ("#define SR_SCROLL_SPEED ((UBYTE)(shooter_scroll_speed >> 1))",
           "#define SR_SCROLL_SPEED ((UBYTE)(shooter_scroll_speed))")
# Scene cases by scrolling direction: gbs2 Space Battle (255 x 18 tiles), start tile, and
# what the scroll meets. Triggers (x, y, w, h, enter var, leave var): a 3-wide trigger
# (run once, met one column early: trigger_at_tile's (tx + 1) >= x), one off row 0 (never
# met while scrolling right), one met later; walls across the path; one actor of group 1.
CASES = {
    "right": dict(start=(2, 9), direction="right",
                  triggers=[(30, 0, 3, 18, "1", None), (40, 5, 2, 4, "2", None), (52, 0, 1, 18, "3", None)],
                  walls=[(x, 4, 15) for x in range(12, 60)] + [(x, 14, 15) for x in range(12, 60)]
                        + [(36, y, 15) for y in (8, 9, 10)],
                  actors=[(260, 48, "1", None), (330, 72, "2", None), (420, 96, "3", None), (520, 64, "1", None),
                          (640, 80, "2", None), (760, 56, "1", None)],
                  player_hits=True, fields={"shooter_scroll_speed": 96}),
    "left": dict(start=(250, 9), direction="left",
                 triggers=[(222, 0, 3, 18, "1", None), (210, 5, 2, 4, "2", None), (196, 0, 1, 18, "3", None)],
                 walls=[(x, 4, 15) for x in range(190, 245)] + [(x, 14, 15) for x in range(190, 245)]
                       + [(214, y, 15) for y in (8, 9, 10)],
                 actors=[(1760, 48, "1", None), (1690, 72, "2", None), (1600, 96, "3", None), (1500, 64, "1", None),
                         (1380, 80, "2", None)],
                 player_hits=True, fields={"shooter_scroll_speed": 96}),
    # Sample Town (56 x 56 tiles) as a vertical shmup: trigger_activate_at(0, ty): a trigger
    # is met only if it covers column 0 or 1 ((0 + 1) >= x).
    "up": dict(scenery="sample_town", start=(28, 52), direction="up",
               triggers=[(0, 40, 56, 2, "1", None), (5, 30, 3, 1, "2", None), (1, 20, 4, 1, "3", None)],
               actors=[(224, 330, "1", None), (200, 280, "2", None), (250, 230, "3", None), (224, 180, "1", None)],
               player_hits=True, fields={"shooter_scroll_speed": 64}),
    "down": dict(scenery="sample_town", start=(28, 3), direction="down",
                 triggers=[(0, 14, 56, 2, "1", None), (5, 24, 3, 1, "2", None), (1, 34, 4, 1, "3", None)],
                 actors=[(224, 110, "1", None), (200, 160, "2", None), (250, 210, "3", None), (224, 260, "1", None)],
                 player_hits=True, fields={"shooter_scroll_speed": 64}),
}


def install_plugin(project, plugin):
    shutil.copytree(plugin, project / "plugins" / FOLDER)


def rom_trace(export, emulator, bios, frames, schedule, variables, aliases, mutate=None):
    import hashlib
    rom = (export / "rom/game.ngc").read_bytes()
    build = json.loads((export / "rom/build-report.json").read_text(encoding="utf-8"))
    symbols = build["link_audit"]["public_symbols"]
    x_addr, y_addr = symbols["_act_x"]["address"], symbols["_act_y"]["address"]
    source = (export / "src/scene_actors.c").read_text(encoding="utf-8")
    count = int(re.search(r"unsigned short act_x\[(\d+)\];", source).group(1))
    index = json.loads((export / "export.json").read_text(encoding="utf-8"))["variables"]
    index = {v: index[aliases[v]] for v in variables}
    locals_ = file_locals(export, symbols)
    tick = verified_tick(rom, build)
    memory = symbols["_script_memory"]["address"]
    sys.path.insert(0, str(Path(emulator).resolve()))
    from core import native
    if not Path(native.__file__).resolve().is_relative_to(Path(emulator).resolve()):
        raise ValueError("different native emulator binding")
    machine = native.NativeMachine(rom, bios=Path(bios).read_bytes())
    machine.set_timing_silicon(word_wait=10, bios_wait=8)
    machine.reset(bios_handoff=True)
    power_on_ram(machine, "noise")
    machine.set_breakpoints([tick])

    def read(address, size=2, signed=False):
        return int.from_bytes(machine.read(address, size), "little", signed=signed)
    rows = []
    for frame in range(frames + 1):
        stop, _ = machine.run(3_000_000, record=False)
        if stop.stop_status != 40 or stop.stop_pc != tick:
            raise SystemExit(f"tick {frame} not reached")
        row = {"x": read(x_addr), "y": read(y_addr),
               "camera_x": read(symbols["_ngc_camera_x"]["address"]),
               "camera_y": read(symbols["_ngc_camera_y"]["address"]),
               "dir": read(locals_["act_dir"], 1), "anim": read(locals_["act_anim"], 1),
               "actors": [[read(x_addr + 2 * i), read(y_addr + 2 * i)] for i in range(1, count)],
               "ngc_joy": read(symbols["_ngc_joy"]["address"], 1),
               "vars": {v: read(memory + 2 * index[v], 2, True) for v in variables}}
        row.update({k: read(symbols["_" + k]["address"]) for k in
                    ("shooter_pos", "shooter_dest", "shooter_reached_end", "shooter_direction")})
        rows.append(row)
        held = 0
        for start, end, mask in schedule:
            if start <= frame < end:
                held |= mask
        machine.set_breakpoints([])
        machine.run(1, record=False)
        machine.set_breakpoints([tick])
        machine.write(0x00B0, bytes([held]))      # hardware port; never write Sys Lever
    from tools.music_rom import png
    (export.parent / "final.png").write_bytes(png(list(machine.framebuffer())))
    write_json(export.parent / "native-proof.json", {
        "core_sha256": hashlib.sha256(Path(machine._lib._name).read_bytes()).hexdigest(),
        "rom_sha256": hashlib.sha256(rom).hexdigest(), "silicon_timing": {"word_wait": 10, "bios_wait": 8},
        "ticks": frames, "ram": "noise", "witness": bool(mutate)})
    return rows


# SDCC computes with a 16-bit int: an int16_t position against a UWORD sum (or the UINT16
# image width) compares UNSIGNED there; wasm32 promotes both to a signed 32-bit int.
# These comparisons are written with the Game Boy's width (as tools.genre_oracle does for
# pointnclick.c). Met by the lab: a wall at column 1 puts new_pos.x at -113 and
# MIN((image_width - 16) << 4, new_pos.x) is the right edge on the Game Boy (the plugin
# moves the player there, the ROM too); a 3 px scroll ending below shooter_dest makes
# shooter_pos - (80 << 4) + (8 << 4) wrap to 65520.
SDCC_ADAPTERS = {
    "shmup": (
        ("PLAYER.pos.x = MIN((image_width - 15 - 1) << 4, new_pos.x);",
         "PLAYER.pos.x = MIN((UWORD)((image_width - 15 - 1) << 4), (UWORD)new_pos.x);"),
        ("if (PLAYER.pos.x < shooter_pos - (SCREEN_WIDTH_HALF << 4) + (TILE << 4)) {",
         "if ((UWORD)PLAYER.pos.x < (UWORD)(shooter_pos - (SCREEN_WIDTH_HALF << 4) + (TILE << 4))) {"),
        ("} else if (PLAYER.pos.x > shooter_pos + (SCREEN_WIDTH_HALF << 4) - (TILE << 4)) {",
         "} else if ((UWORD)PLAYER.pos.x > (UWORD)(shooter_pos + (SCREEN_WIDTH_HALF << 4) - (TILE << 4))) {"),
        ("if (PLAYER.pos.y < shooter_pos - (SCREEN_HEIGHT_HALF - 16) * 16) {",
         "if ((UWORD)PLAYER.pos.y < (UWORD)(shooter_pos - (SCREEN_HEIGHT_HALF - 16) * 16)) {"),
        ("} else if (PLAYER.pos.y > shooter_pos + (SCREEN_HEIGHT_HALF) * 16) {",
         "} else if ((UWORD)PLAYER.pos.y > (UWORD)(shooter_pos + (SCREEN_HEIGHT_HALF) * 16)) {")),
    # camera.c 4.1.2: INT16 camera_x against UWORD a_x - ...: unsigned on the Game Boy.
    "camera": tuple((f"if (camera_{a} {op} a_{a} {s} (camera_deadzone_{a} << 4) - (camera_offset_{a} << 4)) {{",
                     f"if ((UWORD)camera_{a} {op} (UWORD)(a_{a} {s} (camera_deadzone_{a} << 4) - (camera_offset_{a} << 4))) {{")
                    for a in "xy" for op, s in (("<", "-"), (">", "+"))),
}


def _adapt(text, which):
    for old, new in SDCC_ADAPTERS[which]:
        if text.count(old) != 1:
            raise SystemExit(f"{which}: SDCC adapter not found: {old}")
        text = text.replace(old, new)
    return text


def _strip(text):
    text = re.sub(r"^#(?:include|pragma).*$", "", text.replace("\r\n", "\n"), flags=re.M)
    return re.sub(r"\s+(?:OLDCALL\s+)?(?:BANKED|NONBANKED)\b", "", text)


def reference_source(export, plugin):
    source = (export / "src/scene_actors.c").read_text(encoding="utf-8")
    width = int(re.search(r"#define NGC_COLL_W (\d+)u", source).group(1))
    coll = c_values(source, "coll_map") if "coll_map[" in source else [0] * (width * 18)
    view_h = int(re.search(r"#define SCREEN_HEIGHT (\d+)\n", source).group(1))
    actors = int(re.search(r"unsigned short act_x\[(\d+)\];", source).group(1))
    # Engine field values of the boot, in 4.1.2 units (4.3.2 subpixels >> 1).
    fields = "".join(f"    {name} = (UINT8){int(value) >> 1};\n" for name, value in
                     re.findall(r"^    (shooter_scroll_speed) = \(UBYTE\)(\d+);$", source, re.M))
    trigger = _strip((Path(plugin) / "engine/src/core/trigger.c").read_text(encoding="utf-8"))
    for old in ("trigger_t triggers[MAX_TRIGGERS];", "UBYTE triggers_len = 0;"):
        if trigger.count(old) != 1:
            raise SystemExit(f"plugin trigger.c changed: {old}")
        trigger = trigger.replace(old, "")
    camera = _strip((GBS412 / "src/core/camera.c").read_text(encoding="utf-8"))
    # camera.h 4.1.2 inline camera_reset: dead zones to 0.
    camera = _adapt(camera.replace("camera_reset();", "camera_deadzone_x = camera_deadzone_y = 0;"), "camera")
    body = _adapt(_strip((Path(plugin) / "engine/src/states/shmup.c").read_text(encoding="utf-8")), "shmup")
    sine = json.loads((ENGINE / "ngpcraft/runtime/projectile_motion.json").read_text(encoding="utf-8"))["sine_wave"]
    harness = (ENGINE / "tests/shmup_reloaded_reference.c").read_text(encoding="utf-8")
    return (harness.replace("@VIEW_H@", str(view_h)).replace("@WIDTH@", str(width))
            .replace("@HEIGHT@", str(len(coll) // width)).replace("@MAP@", ",".join(map(str, coll)))
            .replace("@ACTORS@", str(actors)).replace("@FIELDS@", fields)
            .replace("@SINE@", ",".join(map(str, sine)))
            .replace("@TRIGGER_BODY@", trigger).replace("@CAMERA_BODY@", camera).replace("@BODY@", body)), source


def floor32(v):
    return v >> 5          # Python's >> floors negatives, as SR_FLOOR32


RUN_JS = r"""const fs=require('fs');
const e=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(process.argv[2])),{env:{}}).exports;
const c=JSON.parse(fs.readFileSync(process.argv[3]));
c.actors.forEach((a,i)=>e.set_actor(i,...a));c.triggers.forEach((t,i)=>e.set_trigger(i,...t));
e.reset(...c.init);let rows=[];
for(const s of c.steps){s[1].forEach((a,i)=>e.set_pos(i+1,a[0],a[1]));
 e.step(s[0]);rows.push(Array.from({length:14},(_,i)=>e.get(i)));}
const log=Array.from({length:e.log_count()},(_,i)=>[e.log_get(i,0),e.log_get(i,1),e.log_get(i,2)]);
process.stdout.write(JSON.stringify({rows,log}));"""


def reference_run(root, export, project, plugin, rom_rows, clang):
    source, c = reference_source(export, plugin)
    (root / "reference.c").write_text(source, encoding="utf-8")
    proc = subprocess.run([clang, "--target=wasm32", "-nostdlib", "-O2", "-Wno-everything",
                           "-Wl,--no-entry", "-Wl,--export-all", "-Wl,--allow-undefined",
                           str(root / "reference.c"), "-o", str(root / "reference.wasm")],
                          capture_output=True, text=True)
    if proc.returncode:
        raise SystemExit("clang: " + proc.stderr[-3000:])
    bounds = c_values(c, "act_bounds")
    flags = c_values(c, "act_init_flags")
    groups = c_values(c, "act_collision_group")
    xs, ys, dirs = c_values(c, "act_init_x"), c_values(c, "act_init_y"), c_values(c, "act_init_dir")
    speeds = c_values(c, "act_init_speed")
    scripted = [0] * len(flags)
    if "act_hit_addr[" in c:
        scripted = c_values(c, "act_hit_addr")
    player = re.search(r"ngc_vm_hit\((\d+)u, \(unsigned short\)\(act_collision_group", c)
    # 4.1.2 units: positions >> 1, boxes in pixels (floor of 1/32 px), move speed >> 1.
    actors = [[xs[i] >> 1, ys[i] >> 1, *[floor32(v) for v in bounds[4 * i:4 * i + 4]],
               1 if (flags[i] & 0x08) or i == 0 else 0, groups[i],
               (PLAYER_TAG if player else 0) if i == 0 else (ACTOR_TAG + i if scripted[i] else 0)]
              for i in range(len(flags))]
    from ngpcraft.scene_triggers import build_triggers
    triggers = [[t.trigger["x"], t.trigger["y"], t.trigger["width"], t.trigger["height"],
                 (1 if t.trigger["script"] else 0) | (2 if t.trigger["leaveScript"] else 0), TRIGGER_TAG + t.index]
                for t in build_triggers(project)]
    # Entry k shows the buttons input_update read in tick k-1 and the actor positions its
    # scripts left: reference step k-1 is fed entry k's (tools.genre_oracle).
    steps = [[r["ngc_joy"], [[a[0] >> 1, a[1] >> 1] for a in r["actors"]]] for r in rom_rows[1:]]
    write_json(root / "steps.json", {"init": [dirs[0], speeds[0] >> 1], "actors": actors, "triggers": triggers,
                                     "steps": steps})
    (root / "run.js").write_text(RUN_JS, encoding="utf-8")
    proc = subprocess.run(["node", str(root / "run.js"), str(root / "reference.wasm"), str(root / "steps.json")],
                          capture_output=True, text=True)
    if proc.returncode:
        raise SystemExit("node: " + proc.stderr[-2000:])
    return json.loads(proc.stdout)


def compare(rom_rows, ref_rows):
    mismatches = []
    for k, ref in enumerate(ref_rows, start=1):
        rom = rom_rows[k]
        expected = {"x": (2 * ref[0]) & 0xFFFF, "y": (2 * ref[1]) & 0xFFFF, "dir": ref[2], "anim": ref[6],
                    "camera_x": (2 * ref[3]) & 0xFFFF, "camera_y": (2 * ref[4]) & 0xFFFF,
                    "shooter_pos": ref[7], "shooter_dest": ref[8], "shooter_reached_end": ref[9],
                    "shooter_direction": ref[10]}
        actual = {key: rom[key] for key in expected}
        if actual != expected:
            mismatches.append({"tick": k, "expected": expected, "actual": actual})
    return mismatches


def run(out, plugin, toolchain, emulator, bios, clang, frames, schedule, witness=False, **case):
    if out.exists():
        raise ValueError("output must be new")
    out.mkdir(parents=True)
    project, events = project_case(out, "shmup", keep_actors=False, **case)
    install_plugin(project, plugin)
    import ngpcraft.translated as translated
    original = translated.runtime
    if witness:
        def runtime(project_, target):
            data = original(project_, target)
            if data and target == "states/shmup.c":
                if data["prelude"].count(WITNESS[0]) != 1:
                    raise SystemExit("witness: SR_SCROLL_SPEED not found")
                data = dict(data, prelude=data["prelude"].replace(*WITNESS))
            return data
        translated.runtime = runtime
    try:
        manifest = export_project(project, out / "export")
    finally:
        translated.runtime = original
    if "plugin:shmup_reloaded" not in manifest["features"]:
        raise SystemExit("the export did not take the translated plugin")
    build_rom(out / "export", Path(toolchain))
    write_json(out / "inputs.json", schedule)
    variables = sorted(set(events.values()), key=int)
    loaded = load_project(project)
    aliases = {v["id"]: v["symbol"].upper() for _, resource in loaded.by_type["variables"]
               for v in resource["variables"]}
    rom_rows = rom_trace(out / "export", emulator, bios, frames, schedule, variables, aliases, witness)
    ref = reference_run(out, out / "export", loaded, plugin, rom_rows, clang)
    mismatches = compare(rom_rows, ref["rows"])
    expected = [(tick, events[(tag, arg)]) for tick, tag, arg in ref["log"] if (tag, arg) in events
                for _ in range({2: 1, 4: 2, 8: 3}[arg] if tag == PLAYER_TAG else 1)]
    expected.sort(key=lambda pair: (pair[0], int(pair[1])))
    unexpected = [[tick, tag, arg] for tick, tag, arg in ref["log"] if (tag, arg) not in events]
    seen = []
    for k in range(1, len(rom_rows)):
        for var in variables:
            for _ in range(rom_rows[k]["vars"][var] - rom_rows[k - 1]["vars"][var]):
                seen.append((k, var))
    delays = sorted({k - tick for (tick, _), (k, _) in zip(expected, seen)})
    result = {"ticks": len(ref["rows"]), "mismatches": len(mismatches), "first": mismatches[:3],
              "script_starts": [[t, tag, arg] for t, tag, arg in ref["log"]][:20],
              "expected_counter_increments": len(expected), "kinds": [v for _, v in expected],
              "counter_sequence_matches": [v for _, v in expected] == [v for _, v in seen], "seen": len(seen),
              "unexpected_reference_starts": unexpected[:5], "delays": delays,
              "passed": not mismatches and not unexpected and [v for _, v in expected] == [v for _, v in seen]
                        and all(0 <= d <= 3 for d in delays),
              "witness": witness, "features": manifest["features"],
              "x_px": [min(r[0] for r in ref["rows"]) >> 4, max(r[0] for r in ref["rows"]) >> 4],
              "y_px": [min(r[1] for r in ref["rows"]) >> 4, max(r[1] for r in ref["rows"]) >> 4],
              "reached_end": any(r[9] for r in ref["rows"])}
    write_json(out / "comparison.json", {**result, "expected": expected, "seen": seen, "log": ref["log"],
                                          "rom": rom_rows, "reference": ref["rows"]})
    return result


SCHEDULE = [(10, 50, UP | LEFT), (60, 100, DOWN | RIGHT), (110, 150, UP | RIGHT), (160, 200, DOWN | LEFT),
            (220, 260, LEFT), (280, 320, RIGHT), (340, 380, UP), (400, 440, DOWN), (450, 520, UP | RIGHT),
            (530, 600, DOWN | LEFT), (610, 700, RIGHT), (700, 760, UP), (770, 840, DOWN | RIGHT),
            (850, 851, A)]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--plugin", type=Path, required=True)
    p.add_argument("--toolchain", type=Path, required=True)
    p.add_argument("--emulator", type=Path, required=True)
    p.add_argument("--bios", type=Path, required=True)
    p.add_argument("--clang", default=os.environ.get("NGC_TEST_CLANG"))
    p.add_argument("--direction", choices=sorted(CASES), default="right")
    p.add_argument("--frames", type=int, default=900)
    p.add_argument("--witness", action="store_true")
    args = p.parse_args()
    if not args.clang:
        p.error("--clang or NGC_TEST_CLANG is required")
    result = run(args.out, args.plugin, args.toolchain, args.emulator, args.bios, args.clang, args.frames,
                 SCHEDULE, witness=args.witness, **CASES[args.direction])
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] != args.witness else 1


if __name__ == "__main__":
    raise SystemExit(main())
