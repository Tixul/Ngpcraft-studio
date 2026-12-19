"""Camera Ex (engine plugin, Mico27) translated camera against the plugin's own C.

Oracle: the plugin's camera_ex.c and vm_camera_ex.c (folder given with --plugin,
never copied into the repository), camera_ex.h included, compiled by Clang (wasm32)
with the stock GBVM camera globals and an actor table. The ROM (cc900, native
emulator, silicon timing, noisy RAM) plays a scenario in a Platformer scene of the
gbs2 sample (Path to Sample Town, 161 tiles): one moving actor, the player, and the
plugin's events in a persistent still actor's On Update:
  phase 1  stock follow (no plugin event yet);
  phase 2  Camera Lock On Actor (the moving actor), smoothing 1 px, direct line;
  phase 3  Camera Lock On Multiple Actors (player, actor, still actor), average, 2 px, diagonal;
  phase 4  Camera Set Smoothing 0.5 px, horizontal first;
  phase 5  Camera Move To (Extended) 10,2 tiles, 2 px/frame, vertical first, no relock;
  phase 6  (move over) 30 frames;
  phase 7  Camera Lock On Actor By Index (1), midpoint, 4 px, direct line, X only;
  phase 8  Camera Lock On Player, instant.
GBVM runs 16 instructions per context and quantum (INSTRUCTIONS_PER_QUANT): an
event's natives may span two frames, as on the Game Boy. So the bench breaks on the
ROM's natives (ngc_camx_*, their arguments read on the stack) and on every
ngc_camera_update (actors and camera read); the oracle replays the same calls in the
same order between the same updates (camera_move_to_frames: one step per call), then
camera_ex_update on the same actor positions; camera x/y compared before and after.
The calls themselves are checked against the scenario (VM side: arguments as pushed).

--witness median: the oracle uses the midpoint for phase 3 (the bench must see it).
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from tools.demo_actor_moves import ev, num
from tools.demo_backgrounds import write_new
from tools.demo_gbs_scene import write_json
from tools.platform_oracle import project_case

ACTOR = "m3-platform"
STATIC = "camx-static"


def phase(k):
    return ev(f"camx-phase-{k}", "EVENT_SET_VALUE", variable="0", value=num(k))


def wait(k, frames):
    return ev(f"camx-wait-{k}", "EVENT_WAIT", units="frames", frames=num(frames))


SCRIPT = [
    phase(1), wait(1, 60),
    phase(2), ev("camx-2", "EVENT_CAMERA_EX_LOCK_ACTOR", actorId=ACTOR, smoothSpeed=1, pathMode=3,
                 axis=["x", "y"], preventScroll=[]), wait(2, 240),
    phase(3), ev("camx-3", "EVENT_CAMERA_EX_LOCK_ACTORS", targetCount=3, median=1, actor0="player", actor1=ACTOR,
                 actor2=STATIC, smoothSpeed=2, pathMode=0, axis=["x", "y"], preventScroll=[]), wait(3, 200),
    phase(4), ev("camx-4", "EVENT_CAMERA_EX_SET_SMOOTHING", smoothSpeed=0.5, pathMode=1), wait(4, 60),
    phase(5), ev("camx-5", "EVENT_CAMERA_EX_MOVE_TO", x=num(10), y=num(2), units="tiles", speed=2, pathMode=2,
                 relock=False),
    phase(6), wait(6, 30),
    phase(7), ev("camx-7", "EVENT_CAMERA_EX_LOCK_ACTOR_BY_INDEX", actorIndex=num(1), smoothSpeed=4, pathMode=3,
                 axis=["x"], preventScroll=[]), wait(7, 200),
    phase(8), ev("camx-8", "EVENT_CAMERA_EX_LOCK_PLAYER", smoothSpeed=0, pathMode=3, axis=["x", "y"],
                 preventScroll=[]), wait(8, 60),
    phase(9), wait(9, 30000),
]
# Phase -> the natives the plugin's events call in that frame (args as pushed).
NATIVE_PHASES = {
    2: [("targets_begin", 0), ("target_add", "actor"), ("set_smooth", 32, 3), ("set_lock", 3)],
    3: [("targets_begin", 1), ("target_add", 0), ("target_add", "actor"), ("target_add", 2), ("set_smooth", 64, 0),
        ("set_lock", 3)],
    4: [("set_smooth", 16, 1)],
    7: [("targets_begin", 0), ("target_add", 1), ("set_smooth", 128, 3), ("set_lock", 1)],
    8: [("targets_begin", 0), ("set_smooth", 0, 3), ("set_lock", 3)],
}


def make_project(root, plugin):
    """gbs2 Path to Sample Town as a Platformer, the moving actor, the plugin, the scenario."""
    # The scenario runs in the still actor's On Update: a scene's On Init holds VM_LOCK
    # until it ends, which would freeze the moving actor for the whole test.
    path = project_case(root, platform=("platform", 40, 900, 104))
    folder = next((path / "project/scenes").rglob("actors"))
    still = json.loads((folder / "m3_platform.gbsres").read_text(encoding="utf-8"))
    still.update(id=STATIC, name="Camera Ex still actor", symbol="actor_camx_static", _index=1, x=600, y=24,
                 updateScript=SCRIPT, collisionExtraFlags=[], persistent=True)
    write_json(folder / "camx_static.gbsres", still)
    target = path / "plugins/CameraExPlugin"
    import shutil
    shutil.copytree(plugin, target)
    return path


# ---------------------------------------------------------------- oracle

def plugin_c(plugin):
    """camera_ex.h + camera_ex.c + vm_camera_ex.c of the plugin, includes removed."""
    eng = Path(plugin) / "engine"
    parts = [(eng / "include/camera_ex.h").read_text(encoding="utf-8"),
             (eng / "src/core/camera_ex.c").read_text(encoding="utf-8"),
             (eng / "src/core/vm_camera_ex.c").read_text(encoding="utf-8")]
    out = []
    for text in parts:
        text = re.sub(r"^#\s*(include|pragma)\b.*$", "", text, flags=re.M)
        if re.search(r"^#ifndef CAMERA_EX_H$", text, flags=re.M):      # the header guard
            text = re.sub(r"^#(ifndef|define) CAMERA_EX_H$", "", text, flags=re.M)
            text = text[:text.rindex("#endif")] + text[text.rindex("#endif") + 6:]
        text = text.replace("inline void camera_ex_reset", "static void camera_ex_reset")
        out.append(text)
    return "\n".join(out)


PRELUDE = r"""
typedef unsigned char UBYTE; typedef signed char BYTE; typedef unsigned short UWORD; typedef short WORD;
typedef unsigned short UINT16; typedef short INT16;
#define BANKED
#define OLDCALL
#define TRUE 1
#define FALSE 0
#define PX_TO_SUBPX(a) ((a) << 5)
#define CAMERA_LOCK_X_FLAG 0x01
#define CAMERA_LOCK_Y_FLAG 0x02
#define CAMERA_LOCK_FLAG 0x03
#define CAMERA_LOCK_X_MIN_FLAG 0x04
#define CAMERA_LOCK_X_MAX_FLAG 0x08
#define CAMERA_LOCK_Y_MIN_FLAG 0x10
#define CAMERA_LOCK_Y_MAX_FLAG 0x20
#define MAX_ACTORS 21
#define CAMERA_EX_SMOOTH
#define CAMERA_EX_MULTI_TARGET
typedef struct { UWORD x, y; } upoint16_t;
typedef struct { upoint16_t pos; } actor_t;
actor_t actors[MAX_ACTORS];
#define PLAYER actors[0]
UINT16 camera_x, camera_y, camera_clamp_x, camera_clamp_y;
BYTE camera_offset_x, camera_offset_y, camera_deadzone_x, camera_deadzone_y;
UBYTE camera_settings;
typedef struct { UWORD *stack_ptr; UBYTE waitable; } SCRIPT_CTX;
#define FN_ARG0 (-1)
#define FN_ARG1 (-2)
#define VM_REF_TO_PTR(idx) ((void *)(THIS->stack_ptr + (idx)))
static void scroll_update(void) {}
"""

DRIVER = r"""
static UWORD stack[8];
static SCRIPT_CTX ctx;
void set_actor(UBYTE i, UWORD x, UWORD y) { actors[i].pos.x = x; actors[i].pos.y = y; }
void set_camera(UWORD x, UWORD y) { camera_x = x; camera_y = y; }
UWORD get_x(void) { return camera_x; }
UWORD get_y(void) { return camera_y; }
void reset(void) { camera_settings = CAMERA_LOCK_FLAG; camera_clamp_x = camera_clamp_y = 0;
  camera_offset_x = camera_offset_y = camera_deadzone_x = camera_deadzone_y = 0; camera_ex_reset(); }
void update(void) { camera_ex_update(); }
void set_zone(WORD dx, WORD dy, WORD ox, WORD oy) { camera_deadzone_x = dx; camera_deadzone_y = dy;
  camera_offset_x = ox; camera_offset_y = oy; }
static void push1(UWORD a) { ctx.stack_ptr = stack + 1; stack[0] = a; }
void n_targets_begin(UWORD a) { push1(a); vm_camera_targets_begin(&ctx); }
void n_target_add(UWORD a) { push1(a); vm_camera_target_add(&ctx); }
void n_set_lock(UWORD a) { push1(a); vm_camera_set_lock(&ctx); }
void n_set_smooth(UWORD s, UWORD m) { ctx.stack_ptr = stack + 2; stack[0] = s; stack[1] = m; vm_camera_set_smooth(&ctx); }
static UWORD frame[5];
UBYTE n_move(UWORD x, UWORD y, UWORD s, UWORD m, UWORD set) { frame[0] = x; frame[1] = y; frame[2] = s; frame[3] = m;
  frame[4] = set; return camera_move_to_frames(&ctx, 0, frame); }
"""

RUN_JS = r"""
const fs = require('fs');
const e = new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(process.argv[2]))).exports;
const d = JSON.parse(fs.readFileSync(process.argv[3]));
const natives = d.natives, actor = d.actor, move = d.move;
let out = [];
const first = d.rows[0];
e.reset(); e.set_zone(...d.zone); e.set_camera(first.cam_pre[0], first.cam_pre[1]);
for (let k = 0; k < d.rows.length; k++) {
  const r = d.rows[k];
  r.actors.forEach((p, i) => e.set_actor(i, p[0], p[1]));
  for (const c of r.calls) {
    let args = c.slice(1);
    if (d.witness === 'median' && c[0] === 'targets_begin' && args[0] === 1) args = [0];
    e['n_' + c[0]](...args);
  }
  const pre = [e.get_x(), e.get_y()];
  e.update();
  out.push({pre, post: [e.get_x(), e.get_y()]});
}
process.stdout.write(JSON.stringify(out));
"""


def camera_zone(export):
    """Deadzones and offsets the scene sets (platform.c platform_init: deadzone y =
    PLATFORM_CAMERA_DEADZONE_Y; camera_reset / camera_init: 0 otherwise)."""
    source = (export / "src/scene_actors.c").read_text(encoding="utf-8")
    m = re.search(r"^#define PLATFORM_CAMERA_DEADZONE_Y (\d+)$", source, re.M)
    return [0, int(m.group(1)) if m else 0, 0, 0]


# 10, 2 tiles + half a Game Boy screen, in 1/32 px (toCameraSubpx); speed 2 px = 64; vertical first; no relock.
MOVE = [10 * 256 + 80 * 32, 2 * 256 + 72 * 32, 64, 2, 0]


def expected_calls(actor):
    """The scenario's native calls in order (moves apart): what the VM must pass."""
    return [[n[0], *[actor if a == "actor" else a for a in n[1:]]]
            for k in sorted(NATIVE_PHASES) for n in NATIVE_PHASES[k]]


def oracle(out, plugin, clang, rows, witness=None, zone=(0, 0, 0, 0)):
    src = PRELUDE + plugin_c(plugin) + DRIVER
    write_new(out / "camera-ex-oracle.c", src.encode())
    p = subprocess.run([clang, "--target=wasm32", "-nostdlib", "-O2", "-Wno-everything", "-Wl,--no-entry",
                        "-Wl,--export-all", str(out / "camera-ex-oracle.c"), "-o", str(out / "camera-ex-oracle.wasm")],
                       capture_output=True, text=True)
    if p.returncode:
        raise ValueError(p.stderr)
    write_json(out / "camera-ex-inputs.json", {"rows": rows, "zone": list(zone), "witness": witness})
    write_new(out / "camera-ex-run.js", RUN_JS.encode())
    p = subprocess.run(["node", str(out / "camera-ex-run.js"), str(out / "camera-ex-oracle.wasm"),
                        str(out / "camera-ex-inputs.json")], capture_output=True, text=True)
    if p.returncode:
        raise ValueError(p.stderr)
    return json.loads(p.stdout)


# ---------------------------------------------------------------- ROM

def rom_rows(export, emulator, bios, frames):
    from tools.probe_rom import power_on_ram, verified_tick
    rom = (export / "rom/game.ngc").read_bytes()
    build = json.loads((export / "build.json").read_text(encoding="utf-8"))
    symbols = build["link_audit"]["public_symbols"]

    def addr(n):
        return symbols["_" + n]["address"]
    sys.path.insert(0, str(Path(emulator).resolve()))
    from core import native
    machine = native.NativeMachine(rom, bios=Path(bios).read_bytes())
    machine.set_timing_silicon(word_wait=10, bios_wait=8)
    machine.reset(bios_handoff=True)
    power_on_ram(machine, "noise")
    tick = verified_tick(rom, build)
    camera = addr("ngc_camera_update")
    count = (addr("act_y") - addr("act_x")) // 2
    # Public entry points of the translation: name -> argument words on the stack.
    natives = {addr(f"ngc_camx_{n}"): (n, k) for n, k in (("targets_begin", 1), ("target_add", 1),
               ("set_smooth", 2), ("set_lock", 1), ("move", 5)) if "_ngc_camx_" + n in symbols}

    def word(a):
        return int.from_bytes(machine.read(a, 2), "little")
    machine.set_breakpoints([tick, camera, *natives])
    rows, pending, calls, pictures = [], None, [], {}
    while len(rows) < frames:
        stop, _ = machine.run(3_000_000, record=False)
        if stop.stop_status != 40:
            raise ValueError("breakpoint not reached")
        if stop.stop_pc in natives:
            name, n = natives[stop.stop_pc]
            xsp = machine.cpu().regs[7]
            args = [word(xsp + 4 + 2 * i) for i in range(n)]
            calls.append([name, *[a if i < 2 and name == "move" else a & 0xFF for i, a in enumerate(args)]])
            continue
        if stop.stop_pc == camera:
            pending = {"marker": word(addr("script_memory")), "calls": calls,
                       "actors": [[word(addr("act_x") + 2 * i), word(addr("act_y") + 2 * i)] for i in range(count)],
                       "cam_pre": [word(addr("ngc_camera_x")), word(addr("ngc_camera_y"))]}
            calls = []
        elif pending is not None:
            pending["cam_post"] = [word(addr("ngc_camera_x")), word(addr("ngc_camera_y"))]
            pending["frame"] = stop.frame_count
            rows.append(pending)
            if len(rows) % 40 == 0:
                pictures[len(rows) - 1] = list(machine.framebuffer())
            pending = None
    return rows, rom, machine, pictures


def run(out, plugin, toolchain, emulator, bios, clang, frames=1100, witness=None):
    from ngpcraft.pipeline import export_project
    from ngpcraft.toolchain import build_rom
    if out.exists():
        raise ValueError("output must be new")
    out.mkdir(parents=True)
    path = make_project(out, plugin)
    manifest = export_project(path, out / "export")
    build = build_rom(out / "export", toolchain)
    write_json(out / "export/build.json", build)
    rows, rom, machine, pictures = rom_rows(out / "export", emulator, bios, frames)
    from tools.probe_rom import write_frame
    for k, picture in pictures.items():
        write_frame(out / f"frame-{k:04d}-phase-{rows[k]['marker']}.ppm", picture)
    ref = oracle(out, plugin, clang, rows, witness, camera_zone(out / "export"))
    seen = [c for r in rows for c in r["calls"]]
    moves = [c[1:] for c in seen if c[0] == "move"]
    calls_ok = ([c for c in seen if c[0] != "move"] == expected_calls(1)
                and bool(moves) and all(m == MOVE for m in moves))
    pre = [k for k, (r, o) in enumerate(zip(rows, ref)) if r["cam_pre"] != o["pre"]]
    post = [k for k, (r, o) in enumerate(zip(rows, ref)) if r["cam_post"] != o["post"]]
    moved = len({tuple(r["cam_post"]) for r in rows})
    result = {"frames": len(rows), "phases_seen": sorted({r["marker"] for r in rows}),
              "native_calls": len(seen), "move_steps": len(moves), "calls_as_scripted": calls_ok,
              "calls_split_over_frames": sum(1 for k in range(1, len(rows)) if rows[k]["calls"]
                                             and rows[k - 1]["calls"] and rows[k]["calls"][0][0] != "move"),
              "camera_positions": moved, "pre_mismatch": len(pre), "post_mismatch": len(post),
              "first_mismatch": [{"k": k, "rom": rows[k], "oracle": ref[k]} for k in sorted(set(pre) | set(post))[:3]],
              "features": manifest["features"], "rom_sha256": hashlib.sha256(rom).hexdigest(),
              "emulator_core_sha256": hashlib.sha256(Path(machine._lib._name).read_bytes()).hexdigest(),
              "silicon_timing": {"word_wait": 10, "bios_wait": 8}, "witness": witness}
    write_json(out / "comparison.json", result)
    write_json(out / "rows.json", rows)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ("out", "plugin", "toolchain", "emulator", "bios"):
        p.add_argument("--" + k, type=Path, required=True)
    p.add_argument("--clang", required=True)
    p.add_argument("--frames", type=int, default=1100)
    p.add_argument("--witness", choices=("median",))
    a = p.parse_args()
    r = run(a.out, a.plugin, a.toolchain, a.emulator, a.bios, a.clang, a.frames, a.witness)
    print(json.dumps({k: v for k, v in r.items() if k != "first_mismatch"}, indent=1))
    if r["first_mismatch"]:
        print(json.dumps(r["first_mismatch"], indent=1))
    return int(bool(r["pre_mismatch"] or r["post_mismatch"] or not r["calls_as_scripted"]))


if __name__ == "__main__":
    raise SystemExit(main())
