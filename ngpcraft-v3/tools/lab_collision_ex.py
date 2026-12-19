"""Translated Collision Ex (ngpcraft/collision_ex.py) against the plugin's own C, tick by tick.

ROM: the platformer scene of tools/platform_oracle.py (gbs2 Path to Sample Town,
no actors), the Collision Ex plugin in the project, a scene On Init that attaches
a script to "Tile Any Collision" and to "Tile Enter" (each increments a
variable) and reads one tile with "Get Tile Collision". The native emulator
(silicon timing, noisy RAM) drives the buttons of platform_oracle.SCHEDULE and
records, at every tick, the player and platform.c's state, and at every entry of
ngc_vm_tile_event (a slot fired by the state) the slot and the plugin's engine
fields (collided_tile_*, entered_tile_*).

Oracle: GB Studio 4.3.2's platform.c WITH the plugin's platform.c.patch, the
plugin's collision_ex.h and collision_ex.c, GBVM's collision.c, compiled by
Clang to wasm32 around tests/platform_reference.c (platform_oracle), with the
export's defines, engine fields and collision map; fed the buttons the ROM saw
and the override field's value the ROM had. Every tick (player, state) and
every slot fired (tick, slot, fields) must match.

Cases: events (origin point), box (bounding box enter detection), override
(player_override_tile_collision = 1 from the start: every tile is a top-only
platform), runtime (the Tile Enter script sets the override to 1 by Engine
Field Update, the Any Collision script sets it back to 0).

  python -B -m tools.lab_collision_ex --out <new dir> --plugin <CollisionExPlugin dir> --toolchain C:\\t900
         --emulator <dir> --bios <file> --clang <clang.exe> [--case events|box|override|runtime] [--witness]
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))
from tools.demo_actor_moves import ev, num  # noqa: E402
from tools.demo_gbs_scene import write_json  # noqa: E402
from tools.platform_oracle import (SCHEDULE, c_values, compare, file_locals, player_addresses, project_case,  # noqa: E402
                                   reference_source)
from tools.probe_rom import power_on_ram, verified_tick  # noqa: E402
from tools.reference import REFERENCE  # noqa: E402
from tools.translate_collision_ex import apply_patch  # noqa: E402

FIELDS = ("collided_tile_value", "collided_tile_x", "collided_tile_y", "collided_tile_dir",
          "entered_tile_value", "entered_tile_x", "entered_tile_y")
# Tags the oracle's slots run (tests/platform_reference.c logs the script pointer).
TAG = 500


def _attach(eid, slot, body):
    event = ev(eid, "COLLISION_EX_EVENT_PLAYER_TILE_SCRIPT", tile_event=str(slot), __scriptTabs="scriptinput")
    event["children"] = {"script": body}
    return event


def _field(eid, value):
    return ev(eid, "EVENT_ENGINE_FIELD_SET", engineFieldKey="player_override_tile_collision", value=num(value))


def make_project(root, plugin, case="events", scene_type=None):
    inc = lambda eid, v: ev(eid, "EVENT_INC_VALUE", variable=v)       # noqa: E731
    any_body, enter_body = [inc("cx-i1", "0")], [inc("cx-i2", "1")]
    if case == "runtime":
        enter_body.append(_field("cx-f1", 1))
        any_body.append(_field("cx-f0", 0))
    script = [_attach("cx-any", 5, any_body), _attach("cx-enter", 0, enter_body),
              ev("cx-get", "EVENT_GET_TILE_COLLISION", tileX=num(3), tileY=num(14), variable="2")]
    fields = {}
    if case == "box":
        fields["COLLISION_EX_TILE_ENTER_DETECTION"] = "COLLISION_EX_ENTER_BOUNDING_BOX"
    if case == "override":
        fields["player_override_tile_collision"] = 1
    path = project_case(root, script=script, fields=fields or None)
    if scene_type is not None:          # the same scene as another scene type (smoke run)
        scene_path = next((path / "project/scenes").rglob("scene.gbsres"))
        scene = json.loads(scene_path.read_text(encoding="utf-8"))
        scene["type"] = scene_type
        write_json(scene_path, scene)
    shutil.copytree(plugin, path / "plugins/CollisionExPlugin")
    return path


# ---------------------------------------------------------------- ROM

def rom_trace(export, emulator, bios, frames, schedule):
    rom = (export / "rom/game.ngc").read_bytes()
    x_addr, y_addr, build = player_addresses(export)
    tick = verified_tick(rom, build)
    symbols = build["link_audit"]["public_symbols"]
    sys.path.insert(0, str(Path(emulator).resolve()))
    from core import native
    machine = native.NativeMachine(rom, bios=Path(bios).read_bytes())
    machine.set_timing_silicon(word_wait=10, bios_wait=8)
    machine.reset(bios_handoff=True)
    power_on_ram(machine, "noise")
    plat = symbols["_ngc_platform_update"]["address"]
    fire = symbols["_ngc_vm_tile_event"]["address"]
    locals_ = file_locals(export, symbols)
    machine.set_breakpoints([tick, plat, fire])
    memory = symbols["_script_memory"]["address"]

    def read(address, size, signed=False):
        return int.from_bytes(machine.read(address, size), "little", signed=signed)
    rows, events = [], []
    for frame in range(frames + 1):
        while True:
            stop, _ = machine.run(3_000_000, record=False)
            if stop.stop_status != 40:
                raise SystemExit(f"tick {frame}: stopped with status {stop.stop_status}")
            if stop.stop_pc == plat:
                if rows:
                    rows[-1]["platform_scroll_x"] = read(symbols["_ngc_scroll_next"]["address"], 2)
                    rows[-1]["override_at_update"] = read(symbols["_player_override_tile_collision"]["address"], 1)
                continue
            if stop.stop_pc == fire:
                sp = machine.cpu().regs[7]
                events.append({"frame": frame, "slot": read(sp + 4, 2) & 0xFF,
                               **{k: read(symbols["_" + k]["address"], 1) for k in FIELDS}})
                continue
            break
        if stop.stop_pc != tick:
            raise SystemExit(f"tick {frame} not reached")
        row = {"x": read(x_addr, 2), "y": read(y_addr, 2), "actors": [],
               **{name: read(address, 1, name == "cam_deadzone_x") for name, address in locals_.items()},
               "anim_set": read(symbols["_ngc_player_anim_set"]["address"], 1) if "_ngc_player_anim_set" in symbols else 0,
               "vars": [read(memory + 2 * i, 2, True) for i in range(3)]}
        for key, size in (("ngc_joy", 1), ("ngc_joy_pressed", 1), ("plat_state", 1), ("plat_vel_x", 2),
                          ("plat_vel_y", 2), ("plat_grounded", 1)):
            row[key] = read(symbols["_" + key]["address"], size, size == 2)
        rows.append(row)
        held = 0
        for start, end, mask in schedule:
            if start <= frame < end:
                held |= mask
        machine.write(0x00B0, bytes([held]))
    return rows, events


# ---------------------------------------------------------------- oracle

def plugin_c(plugin, defines, witness=False):
    eng = Path(plugin) / "engine"
    header = (eng / "include/collision_ex.h").read_text(encoding="utf-8")
    source = (eng / "src/collision_ex.c").read_text(encoding="utf-8")
    strip = lambda t: re.sub(r"^#\s*(include|pragma)\b.*$", "", t, flags=re.M)        # noqa: E731
    header = re.sub(r"^#(ifndef|define) COLLISION_EX_H$", "", strip(header), flags=re.M)
    header = header[:header.rindex("#endif")] + header[header.rindex("#endif") + 6:]
    source = strip(source)
    if witness:      # the witness: a tile entered reports the tile of the previous one
        source = source.replace("entered_tile_x = tx;", "entered_tile_x = tx + 1;")
    return "\n".join([*defines, header, "#define script_execute cx_log_execute", source, "#undef script_execute"])


LOG = r"""
/* Collision Ex slots fired (the plugin's collision_ex_run calls script_execute). */
static unsigned cx_n, cx_log[4096][9];
UBYTE entered_tile_value, entered_tile_x, entered_tile_y, collided_tile_value, collided_tile_x,
      collided_tile_y, collided_tile_dir;
static void *cx_log_execute(UBYTE bank, const UBYTE *ptr, UWORD *handle, UBYTE nargs, ...);
"""
DRIVER = r"""
static void *cx_log_execute(UBYTE bank, const UBYTE *ptr, UWORD *handle, UBYTE nargs, ...) {
    (void)bank; (void)handle; (void)nargs;
    if (cx_n < 4096) {
        unsigned *r = cx_log[cx_n];
        r[0] = game_time; r[1] = (unsigned)(unsigned long)ptr - 500u;
        r[2] = collided_tile_value; r[3] = collided_tile_x; r[4] = collided_tile_y; r[5] = collided_tile_dir;
        r[6] = entered_tile_value; r[7] = entered_tile_x; r[8] = entered_tile_y;
    }
    cx_n++; return NULL;
}
void cx_attach_all(void) {
    unsigned i;
    for (i = 0; i < COLLISION_EX_EVENTS; i++) {
        collision_ex_events[i].script_bank = 1; collision_ex_events[i].script_addr = (const UBYTE *)(unsigned long)(500u + i);
    }
}
void cx_set_override(unsigned v) { player_override_tile_collision = (UBYTE)v; }
unsigned cx_count(void) { return cx_n; }
/* A tick whose state update did not run (the VM locked by the scene's On Init: core.c). */
void idle_step(void) { game_time++; }
unsigned cx_get(unsigned i, unsigned k) { return cx_log[i][k]; }
"""
RUN_JS = r"""const fs=require('fs');
const e=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(process.argv[2]))).exports;
const c=JSON.parse(fs.readFileSync(process.argv[3]));
e.reset(...c.init);e.cx_attach_all();let rows=[];
for(const s of c.steps){if(!s[4]){e.idle_step();}else{e.set_scroll(s[2]);e.cx_set_override(s[3]);e.step(s[0],s[1]);}rows.push(Array.from({length:13},(_,i)=>e.get(i)));}
const log=Array.from({length:e.cx_count()},(_,i)=>Array.from({length:9},(_,k)=>e.cx_get(i,k)));
process.stdout.write(JSON.stringify({rows,log}));"""


def switches(project):
    """collision_ex.h's #defines as GB Studio compiles them (compileStateDefines: a checkbox
    define when truthy, a select define as its value)."""
    from ngpcraft.gbvm.emit import engine_field
    out = []
    for key in ("COLLISION_EX_ENABLE_PLAYER_OVERRIDE", "COLLISION_EX_ENABLE_TILE_COLLISION_EVENT",
                "COLLISION_EX_ENABLE_TILE_ENTER_EVENT"):
        if engine_field(project, key):
            out.append(f"#define {key} 1")
    mode = engine_field(project, "COLLISION_EX_TILE_ENTER_DETECTION")
    out += ["#define COLLISION_EX_ENTER_ORIGIN_POINT 0", "#define COLLISION_EX_ENTER_BOUNDING_BOX 1",
            f"#define COLLISION_EX_TILE_ENTER_DETECTION {mode}"]
    return out


def reference_run(root, export, project, plugin, clang, rom_rows, witness=False):
    source, c = reference_source(export, project)
    core = (REFERENCE / "appData/engine/gbvm/src/states/platform.c").read_text(encoding="utf-8")
    patch = (Path(plugin) / "engine/src/states/platform.c.patch").read_text(encoding="utf-8").replace("\r\n", "\n")
    strip = lambda t: re.sub(r"^#(?:include|pragma).*$", "", t, flags=re.M)          # noqa: E731
    body = strip(core)
    # The harness's header comment names @BODY@ too: the code is the last copy.
    if body not in source:
        raise SystemExit("platform.c not found in the reference source")
    patched = strip(apply_patch(core, patch, "platform.c.patch")[0])
    # The plugin's engine fields are its own variables here: the harness's are removed.
    plug = plugin_c(plugin, switches(project), witness).replace(
        "UBYTE entered_tile_value;\nUBYTE entered_tile_x;\nUBYTE entered_tile_y;\nUBYTE collided_tile_value;\n"
        "UBYTE collided_tile_x;\nUBYTE collided_tile_y;\nUBYTE collided_tile_dir;\n", "")
    at = source.rindex(body)
    source = source[:at] + LOG + plug + "\n" + patched + DRIVER + source[at + len(body):]
    (root / "reference.c").write_text(source, encoding="utf-8")
    proc = subprocess.run([clang, "--target=wasm32", "-nostdlib", "-ffreestanding", "-O2", "-Wno-everything",
                           "-Wl,--no-entry", "-Wl,--export-all", str(root / "reference.c"),
                           "-o", str(root / "reference.wasm")], capture_output=True, text=True)
    if proc.returncode:
        raise SystemExit("clang: " + proc.stderr[-3000:])
    x0, y0 = c_values(c, "act_init_x")[0], c_values(c, "act_init_y")[0]
    init = [x0, y0, *c_values(c, "act_bounds")[:4], c_values(c, "act_init_dir")[0]]
    # Entry k-1 -> k ran ngc_platform_update when its breakpoint was met in between.
    steps = [[r["ngc_joy"], r["ngc_joy_pressed"], prev.get("platform_scroll_x", 0), prev.get("override_at_update", 0),
              int("platform_scroll_x" in prev)]
             for prev, r in zip(rom_rows, rom_rows[1:])]
    write_json(root / "steps.json", {"init": init, "steps": steps})
    (root / "run.js").write_text(RUN_JS, encoding="utf-8")
    proc = subprocess.run(["node", str(root / "run.js"), str(root / "reference.wasm"), str(root / "steps.json")],
                          capture_output=True, text=True)
    if proc.returncode:
        raise SystemExit("node: " + proc.stderr[-2000:])
    return json.loads(proc.stdout)


def compare_events(rom_events, ref_log):
    """ROM: ngc_vm_tile_event entries (frame = rows recorded so far); oracle: (game_time, slot, fields)."""
    rom = [(e["frame"], e["slot"], *[e[k] for k in FIELDS]) for e in rom_events]
    ref = [tuple(r) for r in ref_log]
    if not rom or not ref:
        return {"rom": len(rom), "reference": len(ref), "offset": None, "mismatches": max(len(rom), len(ref))}
    offset = rom[0][0] - ref[0][0]
    bad = [k for k, (a, b) in enumerate(zip(rom, ref)) if (a[0] - offset, *a[1:]) != b]
    bad += list(range(min(len(rom), len(ref)), max(len(rom), len(ref))))
    return {"rom": len(rom), "reference": len(ref), "offset": offset, "mismatches": len(bad),
            "first": [{"rom": rom[k] if k < len(rom) else None, "reference": ref[k] if k < len(ref) else None}
                      for k in bad[:5]]}


def run(out, plugin, toolchain, emulator, bios, clang, case="events", frames=720, witness=False):
    from ngpcraft.pipeline import export_project
    from ngpcraft.project import load_project
    from ngpcraft.toolchain import build_rom
    if out.exists():
        raise SystemExit("output must be new")
    out.mkdir(parents=True)
    project = make_project(out, plugin, case)
    manifest = export_project(project, out / "export")
    if "plugin:collision_ex" not in manifest["features"]:
        raise SystemExit("the export does not use the translated Collision Ex")
    build_rom(out / "export", Path(toolchain))
    rom_rows, rom_events = rom_trace(out / "export", emulator, bios, frames, SCHEDULE)
    from ngpcraft import plugins, translated
    loaded = load_project(project)
    loaded.translated = translated.recognize(loaded.root, plugins.engine_plugins(loaded.root))
    ref = reference_run(out, out / "export", loaded, plugin, clang, rom_rows, witness)
    for row in rom_rows:
        row["actors"] = []
    ticks = compare(rom_rows, ref["rows"])
    events = compare_events(rom_events, ref["log"])
    slots = sorted({e["slot"] for e in rom_events})
    last = rom_rows[-1]["vars"]
    result = {"case": case, "witness": witness, "ticks": len(ref["rows"]), "tick_mismatches": len(ticks),
              "first_ticks": ticks[:3], "events": events, "slots_fired": slots,
              "states_seen": sorted({r[3] for r in ref["rows"]}),
              "variables": {"any_collision_runs": last[0], "enter_runs": last[1], "get_tile_collision": last[2]}}
    write_json(out / "comparison.json", {**result, "rom_events": rom_events})
    return result


# Smoke run of another scene type: walk into walls both ways, then up and down.
UP, DOWN, LEFT, RIGHT = 1, 2, 4, 8
SMOKE = [[20, 140, RIGHT], [150, 270, LEFT], [280, 360, UP], [370, 450, DOWN], [460, 560, RIGHT]]


def smoke(out, plugin, toolchain, emulator, bios, scene_type, frames=600):
    """TOPDOWN / ADVENTURE / SHMUP: the patched state built, run, its slots firing
    (no oracle: the state is the same file with the same macros as the platformer's)."""
    from ngpcraft.pipeline import export_project
    from ngpcraft.toolchain import build_rom
    if out.exists():
        raise SystemExit("output must be new")
    out.mkdir(parents=True)
    project = make_project(out, plugin, "events", scene_type)
    manifest = export_project(project, out / "export")
    if "plugin:collision_ex" not in manifest["features"]:
        raise SystemExit("the export does not use the translated Collision Ex")
    build_rom(out / "export", Path(toolchain))
    rom = (out / "export/rom/game.ngc").read_bytes()
    build = json.loads((out / "export/rom/build-report.json").read_text(encoding="utf-8"))
    symbols = build["link_audit"]["public_symbols"]
    tick = verified_tick(rom, build)
    sys.path.insert(0, str(Path(emulator).resolve()))
    from core import native
    machine = native.NativeMachine(rom, bios=Path(bios).read_bytes())
    machine.set_timing_silicon(word_wait=10, bios_wait=8)
    machine.reset(bios_handoff=True)
    power_on_ram(machine, "noise")
    fire = symbols["_ngc_vm_tile_event"]["address"]
    machine.set_breakpoints([tick, fire])
    read = lambda a, n: int.from_bytes(machine.read(a, n), "little")          # noqa: E731
    events = []
    for frame in range(frames):
        while True:
            stop, _ = machine.run(3_000_000, record=False)
            if stop.stop_status != 40:
                raise SystemExit(f"tick {frame}: stopped with status {stop.stop_status}")
            if stop.stop_pc == fire:
                sp = machine.cpu().regs[7]
                events.append({"frame": frame, "slot": read(sp + 4, 2) & 0xFF,
                               **{k: read(symbols["_" + k]["address"], 1) for k in FIELDS}})
                continue
            break
        held = 0
        for start, end, mask in SMOKE:
            if start <= frame < end:
                held |= mask
        machine.write(0x00B0, bytes([held]))
    memory = symbols["_script_memory"]["address"]
    result = {"scene_type": scene_type, "frames": frames, "events": len(events),
              "slots_fired": sorted({e["slot"] for e in events}),
              "collisions_by_dir": {d: sum(1 for e in events if e["slot"] == d and e["collided_tile_dir"] == d)
                                    for d in (1, 2, 3, 4)},
              "variables": [read(memory + 2 * i, 2) for i in range(3)]}
    write_json(out / "smoke.json", {**result, "rom_events": events})
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--plugin", required=True, type=Path)
    p.add_argument("--toolchain", required=True)
    p.add_argument("--emulator", required=True)
    p.add_argument("--bios", required=True)
    p.add_argument("--clang", required=True)
    p.add_argument("--case", default="events", choices=("events", "box", "override", "runtime"))
    p.add_argument("--frames", type=int, default=720)
    p.add_argument("--witness", action="store_true")
    p.add_argument("--smoke", choices=("TOPDOWN", "ADVENTURE", "SHMUP"),
                   help="build and run that scene type instead (no oracle)")
    a = p.parse_args()
    if a.smoke:
        print(json.dumps(smoke(a.out, a.plugin, a.toolchain, a.emulator, a.bios, a.smoke), indent=1))
        return 0
    result = run(a.out, a.plugin, a.toolchain, a.emulator, a.bios, a.clang, a.case, a.frames, a.witness)
    print(json.dumps({k: v for k, v in result.items()}, indent=1))
    ok = result["tick_mismatches"] == 0 and result["events"]["mismatches"] == 0
    return 0 if ok != a.witness else 1


if __name__ == "__main__":
    raise SystemExit(main())
