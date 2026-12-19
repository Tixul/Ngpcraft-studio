"""Translated Fade Street (ngpcraft/fade_street.py) against the plugin's own C, picture by picture.

ROM: the platformer scene of tools/platform_oracle.py (gbs2 Path to Sample Town,
the player only), the Fade Street plugin in the project, a scene On Init that
loads the scene's palettes (Load Palettes), fades them to night (Quick Fade),
fades one background colour and one sprite colour (Single Colour Fade: the
natives set_single_bkg_colour / set_single_sprite_colour), sets every colour
at once (One For All: set_all_palettes), then fades back from white (Quick
Fade). Debug export (public VM_STEP and SCRIPT_CTX layout, docs/M7_DEBUG.md):
the native emulator (silicon timing, noisy RAM) stops at every VM_STEP and
records each VM_LOAD_PALETTE (mask, options, its inline colours) and each
Fade Street native (its three stack words), and at every scene tick the 193
words of the K2GE palette RAM.

Oracle: GB Studio 4.3.2's vm_palette.c and fade_manager.c WITH the plugin's
patches, the plugin's fade_street.c and the fs_copy_pals of its interrupts.c
patch (the VBlank copy), compiled by Clang to wasm32: fade_init, then the same
calls in the same pictures, each picture ending with the VBlank copy. The CGB
palette RAM it ends with, converted through the export's palette map (each
background word = its slot colour, each sprite word 4k+j = sprite colour j of
slot k, RGB555 >> 1 per channel), must equal the K2GE palette RAM at the start
of the next tick; no other word may change after the first tick.

  python -B -m tools.lab_fade_street --out <new dir> --plugin <FadeStreetPlugin dir> --toolchain C:\\t900
         --emulator <dir> --bios <file> --clang <clang.exe> [--case scene|scenes] [--witness]
"""
import argparse
import hashlib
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
from tools.platform_oracle import project_case  # noqa: E402
from tools.reference import REFERENCE  # noqa: E402
from tools.translate_collision_ex import apply_patch  # noqa: E402

CORE = REFERENCE / "appData/engine/gbvm/src/core"
NATIVES = {19: "set_single_sprite_colour", 20: "set_single_bkg_colour", 21: "set_all_palettes"}
SPRITE = "default-sprite"


def _keep_others(prefix, ids):
    return {f"{prefix}{i}_start": ids[i] if i < len(ids) and ids[i] else "keep" for i in range(8)}


def make_project(root, plugin, case="scene"):
    """case "scene": the scenario in one scene; "scenes": the scene loads its palettes,
    then a Switch Scene (a fade, which Fade Street makes nothing) enters a copy of it
    whose On Init runs the rest without loading them: the colours cross the change."""
    path = project_case(root)
    scene_path = next((path / "project/scenes").rglob("scene.gbsres"))
    scene = json.loads(scene_path.read_text(encoding="utf-8"))
    bkg = [p or d for p, d in zip(scene["paletteIds"] + [""] * 8, ["default-bg-1", "default-bg-2", "default-bg-3",
                                                                    "default-bg-4", "default-bg-5", "default-bg-6",
                                                                    "default-bg-6", "default-ui"])]
    starts = {**_keep_others("bkg", bkg), **_keep_others("obj", [SPRITE])}
    look = dict(hue_shift=0, desaturate_intensity=100, night_intensity=75, target_r=0, target_g=0, target_b=0)
    wait = lambda k, n: ev(f"fs-wait-{k}", "EVENT_WAIT", units="frames", frames=num(n))       # noqa: E731
    single = lambda eid, kind, pal, col, steps, frames, start, end: ev(                        # noqa: E731
        eid, "GF_EVENT_FADE_STREET_SINGLE", pal_type=kind, pal_index=str(pal), bkg_colour_index=str(col),
        obj_colour_index=str(col), steps=steps, frames=frames, start_r=start[0], start_g=start[1], start_b=start[2],
        target_r=end[0], target_g=end[1], target_b=end[2], force_initial=True, no_initial_wait=False)
    head = [ev("fs-load", "GF_EVENT_FADE_STREET_LOAD_PALETTES", endpoint="white", **look, **starts), wait(1, 12)]
    tail = [
        ev("fs-night", "GF_EVENT_FADE_STREET_QUICKFADE", tofrom="to", endpoint="night", **look, steps=6, frames=5,
           **starts, force_initial=False, no_initial_wait=False), wait(2, 8),
        single("fs-single-bkg", "background", 1, 0, 8, 3, (25, 29, 31), (31, 10, 2)),
        single("fs-single-obj", "sprite", 0, 1, 5, 4, (1, 1, 1), (31, 2, 31)), wait(3, 6),
        ev("fs-all", "GF_EVENT_FADE_STREET_ONE_FOR_ALL", target_r=4, target_g=8, target_b=16), wait(4, 10),
        ev("fs-back", "GF_EVENT_FADE_STREET_QUICKFADE", tofrom="from", endpoint="white", **look, steps=8, frames=4,
           **starts, force_initial=True, no_initial_wait=False)]
    if case == "scene":
        scene["script"] = head + tail
    else:
        second = dict(scene, id="fs-second-scene", name="Second scene", symbol="scene_fs_second",
                      script=[wait(9, 3)] + tail)
        folder = scene_path.parent.with_name(scene_path.parent.name + "_second")
        folder.mkdir()
        write_json(folder / "scene.gbsres", second)
        scene["script"] = head + [ev("fs-go", "EVENT_SWITCH_SCENE", sceneId=second["id"], x=num(4), y=num(10),
                                     direction="right", fadeSpeed="2")]
    write_json(scene_path, scene)
    shutil.copytree(plugin, path / "plugins/FadeStreetPlugin")
    return path


# ---------------------------------------------------------------- ROM

def rom_trace(export, emulator, bios, frames):
    """Per tick: the 193 palette words, then the loaded scene's index."""
    from ngpcraft.gbvm.emit import macro_opcode
    from ngpcraft.gbvm.assembler import load_model
    from tools.probe_rom import power_on_ram, verified_tick
    model = load_model()
    load_op, native_op = macro_opcode(model, "VM_LOAD_PALETTE"), macro_opcode(model, "VM_CALL_NATIVE")
    rom = (export / "rom/game.ngc").read_bytes()
    build = json.loads((export / "build.json").read_text(encoding="utf-8"))
    symbols = build["link_audit"]["public_symbols"]
    layout = build["debug"]["fields"]        # SCRIPT_CTX offsets cc900 linked (debug_build.read_layout)
    tick = verified_tick(rom, build)
    step = symbols["_VM_STEP"]["address"]
    sys.path.insert(0, str(Path(emulator).resolve()))
    from core import native
    machine = native.NativeMachine(rom, bios=Path(bios).read_bytes())
    machine.set_timing_silicon(word_wait=10, bios_wait=8)
    machine.reset(bios_handoff=True)
    power_on_ram(machine, "noise")
    machine.set_breakpoints([tick, step])

    def read(address, size):
        return int.from_bytes(machine.read(address, size), "little")
    rows, calls = [], []
    while len(rows) < frames:
        stop, _ = machine.run(3_000_000, record=False)
        if stop.stop_status != 40:
            raise SystemExit(f"picture {len(rows)}: stopped with status {stop.stop_status}")
        if stop.stop_pc == step:
            ctx = read(machine.cpu().regs[7] + 4, 4)
            pc = read(ctx + layout["PC"], 4)
            op = read(pc, 1)
            if op == load_op:
                options, mask = read(pc + 1, 1), read(pc + 2, 1)
                data = list(machine.read(pc + 3, 8 * bin(mask).count("1")))
                calls.append({"at": len(rows), "load": [mask, options, data]})
            elif op == native_op:
                ptr = read(pc + 1, 1) << 8 | read(pc + 2, 1)
                if ptr in NATIVES:
                    sp = read(ctx + layout["stack_ptr"], 4)
                    calls.append({"at": len(rows), "native": [ptr, [read(sp - 2 * i, 2) for i in (1, 2, 3)]]})
            continue
        if stop.stop_pc != tick:
            raise SystemExit("tick not reached")
        rows.append([read(0x8200 + 2 * i, 2) for i in range(192)] + [read(0x83E0, 2)] +
                    [read(symbols["_ngc_scene"]["address"], 1) if "_ngc_scene" in symbols else 0])
    return rows, calls, rom, machine


# ---------------------------------------------------------------- oracle

def _function(text, head):
    """The C function starting at `head`, to its closing brace."""
    at = text.index(head)
    depth, i = 0, text.index("{", at)
    while True:
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
        if depth == 0:
            return text[at:i] + "\n"


def plugin_c(plugin):
    """The plugin's code the oracle runs: patched vm_load_palette and fade_init, the
    VBlank copy fs_copy_pals, fade_street.c's natives."""
    eng = Path(plugin) / "engine/src"
    patched = {}
    for name in ("vm_palette", "fade_manager", "interrupts"):
        text = (CORE / f"{name}.c").read_text(encoding="utf-8").replace("\r\n", "\n")
        patch = (eng / f"core/{name}.c.patch").read_text(encoding="utf-8").replace("\r\n", "\n")
        patched[name], _ = apply_patch(text, patch, name)
    street = (eng / "fade_street/fade_street.c").read_text(encoding="utf-8").replace("\r\n", "\n")
    street = re.sub(r"^\s*#(pragma|include).*$", "", street, flags=re.M)
    return (_function(patched["vm_palette"], "void vm_load_palette(") +
            _function(patched["fade_manager"], "void fade_init(") +
            _function(patched["interrupts"], "void fs_copy_pals(") + street)


PRELUDE = r"""
typedef unsigned char UBYTE; typedef unsigned short UWORD; typedef unsigned char uint8_t;
typedef unsigned short uint16_t; typedef short INT16; typedef _Bool bool;
#define true 1
#define false 0
#define TRUE 1
#define FALSE 0
#define OLDCALL
#define BANKED
#define NONBANKED
#define CGB 1
#define register
#define PALETTE_COMMIT 1u
#define PALETTE_BKG 2u
#define PALETTE_SPRITE 4u
typedef UWORD palette_color_t;
typedef struct { palette_color_t c0, c1, c2, c3; } palette_entry_t;
typedef struct { UBYTE * PC; UWORD * stack_ptr; UBYTE bank; } SCRIPT_CTX;
palette_entry_t BkgPalette[8], SprPalette[8];
UBYTE DMG_palette[3];
UBYTE _is_CGB = 1;
bool refresh_bkg_palettes, refresh_obj_palettes;
UWORD script_memory[16];
#define FN_ARG0 -1
#define FN_ARG1 -2
#define FN_ARG2 -3
#define VM_REF_TO_PTR(idx) (void *)(((idx) < 0) ? THIS->stack_ptr + (idx) : script_memory + (idx))
/* CGB palette RAM: BCPS/OCPS 128 = index 0, auto-increment; BCPD/OCPD write a byte. */
UBYTE hw_bkg[64], hw_obj[64];
unsigned bi, oi;
#define BCPS_REG bi
#define OCPS_REG oi
#define BCPD_REG hw_bkg[(bi++) & 63u]
#define OCPD_REG hw_obj[(oi++) & 63u]
static void * memset(void * d, int c, unsigned long n) { UBYTE * p = d; while (n--) *p++ = (UBYTE)c; return d; }
UBYTE ReadBankedUBYTE(const void * p, UBYTE bank) { (void)bank; return *(const UBYTE *)p; }
void MemcpyBanked(void * d, const void * s, unsigned n, UBYTE bank) { UBYTE * a = d; const UBYTE * b = s; (void)bank; while (n--) *a++ = *b++; }
static void set_bkg_palette_entry(UBYTE p, UBYTE i, UWORD c) { hw_bkg[(p * 4 + i) * 2] = (UBYTE)c; hw_bkg[(p * 4 + i) * 2 + 1] = (UBYTE)(c >> 8); }
static void set_sprite_palette_entry(UBYTE p, UBYTE i, UWORD c) { hw_obj[(p * 4 + i) * 2] = (UBYTE)c; hw_obj[(p * 4 + i) * 2 + 1] = (UBYTE)(c >> 8); }
void fs_copy_pals(void);
static int witness;
/* core.c: every picture ends with a VBlank (VBL_isr: fs_copy_pals). */
void wait_vbl_done(void) { if (!witness) fs_copy_pals(); }
"""

DRIVER = r"""
static SCRIPT_CTX ctx;
static UWORD stack[8];
UBYTE data[64];
void set_witness(int w) { witness = w; }
void boot(void) { fade_init(); }
void load(UBYTE mask, UBYTE options) { ctx.PC = data; ctx.bank = 0; vm_load_palette(&ctx, mask, options); }
void native(int n, UWORD a0, UWORD a1, UWORD a2) {
  stack[0] = a2; stack[1] = a1; stack[2] = a0; ctx.stack_ptr = stack + 3;
  if (n == 19) set_single_sprite_colour(&ctx);
  else if (n == 20) set_single_bkg_colour(&ctx);
  else set_all_palettes(&ctx);
}
void vbl(void) { wait_vbl_done(); }
UWORD bkg(int i) { return (UWORD)(hw_bkg[2 * i] | (hw_bkg[2 * i + 1] << 8)); }
UWORD obj(int i) { return (UWORD)(hw_obj[2 * i] | (hw_obj[2 * i + 1] << 8)); }
"""

RUN_JS = r"""
const fs = require('fs');
const mem = new WebAssembly.Memory({initial: 2});
const e = new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(process.argv[2]))).exports;
const d = JSON.parse(fs.readFileSync(process.argv[3]));
const bytes = () => new Uint8Array(e.memory.buffer);
e.set_witness(d.witness ? 1 : 0);
e.boot();
const out = [];
let c = 0;
for (let k = 0; k < d.pictures; k++) {
  for (; c < d.calls.length && d.calls[c].at <= k; c++) {   // made during the picture before row k
    const call = d.calls[c];
    if (call.load) {
      bytes().set(call.load[2], e.data.value);
      e.load(call.load[0], call.load[1]);
    } else {
      e.native(call.native[0], ...call.native[1]);
    }
  }
  if (k > 0) e.vbl();          // that picture ended
  const b = [], o = [];
  for (let i = 0; i < 32; i++) { b.push(e.bkg(i)); o.push(e.obj(i)); }
  out.push({bkg: b, obj: o});
}
process.stdout.write(JSON.stringify(out));
"""


def oracle(out, plugin, clang, calls, pictures, witness):
    src = PRELUDE + plugin_c(plugin) + DRIVER
    (out / "fade-street-oracle.c").write_text(src, encoding="utf-8")
    p = subprocess.run([clang, "--target=wasm32", "-nostdlib", "-O2", "-Wno-everything", "-Wl,--no-entry",
                        "-Wl,--export-all", str(out / "fade-street-oracle.c"), "-o", str(out / "fade-street-oracle.wasm")],
                       capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(p.stderr)
    write_json(out / "fade-street-inputs.json", {"calls": calls, "pictures": pictures, "witness": witness})
    (out / "fade-street-run.js").write_text(RUN_JS, encoding="utf-8")
    p = subprocess.run(["node", str(out / "fade-street-run.js"), str(out / "fade-street-oracle.wasm"),
                        str(out / "fade-street-inputs.json")], capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(p.stderr)
    return json.loads(p.stdout)


def rgb444(c):
    return ((c >> 1) & 0xF) | (((c >> 6) & 0xF) << 4) | (((c >> 11) & 0xF) << 8)


def expected_words(entries, state):
    """{K2GE word: value} the GB palette RAM `state` gives through the export's map."""
    words = {index: rgb444(state["bkg"][slot * 4 + colour]) for index, slot, colour in entries}
    for k in range(8):
        for j in (1, 2, 3):
            words[4 * k + j] = rgb444(state["obj"][4 * k + j])
    return words


def run(out, plugin, toolchain, emulator, bios, clang, frames=300, witness=False, case="scene"):
    from ngpcraft.pipeline import export_project
    from ngpcraft.toolchain import build_rom
    if out.exists():
        raise SystemExit("output must be new")
    out.mkdir(parents=True)
    path = make_project(out, plugin, case)
    manifest = export_project(path, out / "export", debug=True)
    if "plugin:fade_street" not in manifest["features"]:
        raise SystemExit("the export does not use the translated Fade Street")
    build = build_rom(out / "export", Path(toolchain))
    write_json(out / "export/build.json", build)
    rows, calls, rom, machine = rom_trace(out / "export", emulator, bios, frames)
    ref = oracle(out, plugin, clang, calls, len(rows), witness)
    engine = manifest["scene_engine"]
    maps = [[tuple(e) for e in s["palette_entries"]] for s in engine["scenes"]] if "scenes" in engine else \
        [[tuple(e) for e in engine["palette_entries"]]]
    mapped = set().union(*(expected_words(entries, ref[0]) for entries in maps))
    mismatches, others = [], 0
    for k in range(1, len(rows)):
        for word, value in expected_words(maps[rows[k][193]], ref[k]).items():
            if rows[k][word] != value:
                mismatches.append({"picture": k, "word": word, "rom": rows[k][word], "oracle": value})
        others += sum(1 for w in range(193) if w not in mapped and rows[k][w] != rows[1][w])
    result = {"pictures": len(rows), "palette_loads": sum(1 for c in calls if "load" in c),
              "natives": {NATIVES[n]: sum(1 for c in calls if c.get("native", [0])[0] == n) for n in NATIVES},
              "case": case, "scenes_seen": sorted({r[193] for r in rows}), "mapped_words": len(mapped), "distinct_palettes": len({tuple(r) for r in rows}),
              "mismatches": len(mismatches), "mismatch_pictures": sorted({m["picture"] for m in mismatches})[:40],
              "first_mismatches": mismatches[:5], "unmapped_word_changes": others,
              "features": manifest["features"], "rom_sha256": hashlib.sha256(rom).hexdigest(),
              "emulator_core_sha256": hashlib.sha256(Path(machine._lib._name).read_bytes()).hexdigest(),
              "silicon_timing": {"word_wait": 10, "bios_wait": 8}, "witness": witness}
    write_json(out / "comparison.json", result)
    write_json(out / "calls.json", calls)
    write_json(out / "rows.json", rows)
    write_json(out / "oracle.json", ref)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ("out", "plugin", "toolchain", "emulator", "bios"):
        p.add_argument("--" + k, type=Path, required=True)
    p.add_argument("--clang", required=True)
    p.add_argument("--frames", type=int, default=300)
    p.add_argument("--witness", action="store_true", help="oracle without the VBlank copy: must differ")
    p.add_argument("--case", choices=("scene", "scenes"), default="scene")
    a = p.parse_args()
    r = run(a.out, a.plugin, a.toolchain, a.emulator, a.bios, a.clang, a.frames, a.witness, a.case)
    print(json.dumps(r, indent=1))
    return int(bool(r["mismatches"] or r["unmapped_word_changes"]))


if __name__ == "__main__":
    sys.exit(main())
