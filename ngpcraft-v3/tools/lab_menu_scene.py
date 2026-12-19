"""Menu Scene Type (ngpcraft/menu_scene.py) against the plugin's own C.

Project: the plugin's example (kinostl/GBS-Plugin---Menu-With-States,
exampleProject "RPG Menu Deux Tre": a start scene, a fight scene and a magic
configuration scene, both MENU_SCREEN) with the published plugin 1.0.0 in
plugins/. Text areas are not delivered on the NGPC: their two events are taken
out (they only draw text into the boxes of the magic scene).

ROM: debug export in the native emulator (silicon timing, noisy RAM), driven by
a joypad schedule (scenarios below). At each VM_CALL_NATIVE of the plugin the
ROM's state is recorded before and after the call: script memory (globals and
every context stack), the context's PC, bank and stack pointer, the five actor
positions, the joypad; VM_ACTOR_DEACTIVATE / VM_ACTOR_ACTIVATE are recorded too
(they set / clear ACTOR_FLAG_DISABLED, which prepareActorMenuState reads).

Oracle: menu_state_system.c, actors_as_option.c and dynamic_menu_system.c of
the plugin, unchanged, compiled by Clang wasm32 with a small GBVM harness
(SCRIPT_CTX, script_memory, actors, MemcpyBanked, vm_call_far and
script_execute as in vm.c, the overlay calls recorded). It runs the SAME calls
in the same order, each on the ROM's state before the call, keeping its own
statics (cmst, menu_state_idx, the option arrays) from call to call; its
menu_screen_states table is the C file the plugin's events wrote (writeAsset),
its symbols resolved to the V3 script addresses. Compared after each call:
script memory, PC, bank, stack pointer, the player's position, the script an
actor call started (bank, address, collision group, lock = its context ID).
Witness: --witness drops the "- 1" of the actor menu's cursor X in the oracle.
"""
import argparse
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from tools import locations

MENU_ZIP = locations.CORPUS / "kinostl_MenuSceneType_1.0.0.zip"
EXAMPLE_ZIP = locations.CORPUS / "kinostl_MenuWithStates_example_main.zip"
TEXT_AREA_EVENTS = ("MENU_PREPARE_TEXT_AREAS", "MENU_DEFINE_TEXT_AREA")
NATIVES = {22: "setMenuState", 23: "prepareMenuState", 24: "invokeMenuState", 25: "prepareActorMenuState",
           26: "runActorMenuScript", 27: "runActorScript", 28: "prepareDynamicMenuStateOptions",
           29: "prepareDynamicMenuState", 30: "finishDynamicMenuState", 31: "cancelDynamicMenuState"}
ACTORS = 5                      # act_x / act_y entries (the largest scene: player + 4)
UP, DOWN, LEFT, RIGHT, A, B = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20   # NGPC port 0xB0
# (frame, buttons held from that frame).
SCENARIOS = {
    # sign "Fight" -> fight scene; Fight -> rock -> A; enemies' turns; menu again (A every 50).
    "fight": [(0, 0), (30, UP), (100, 0)] + [p for f in range(110, 1600, 50) for p in ((f, A), (f + 4, 0))],
    # cat -> magic configuration: change the slot (Left), move, select, then B back to the start scene.
    "magic": [(0, 0), (30, RIGHT), (72, 0), (80, UP), (125, 0), (140, A), (144, 0),
              (260, LEFT), (264, 0), (300, LEFT), (304, 0), (340, RIGHT), (344, 0), (380, DOWN), (384, 0),
              (420, UP), (424, 0), (460, A), (464, 0), (560, B), (564, 0), (640, B), (644, 0)],
}


def make_project(root, text_areas=False, menu_zip=MENU_ZIP, example_zip=EXAMPLE_ZIP):
    """The example project with the published plugin in plugins/Menu Scene Type."""
    root = Path(root)
    with zipfile.ZipFile(example_zip) as z:
        for name in z.namelist():
            if name.startswith("exampleProject/") and not name.endswith("/"):
                target = root / name[len("exampleProject/"):]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(name))
    with zipfile.ZipFile(menu_zip) as z:
        for name in z.namelist():
            if not name.endswith("/"):
                target = root / "plugins" / "Menu Scene Type" / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(name))
    if not text_areas:
        for path in root.rglob("*.gbsres"):
            data = json.loads(path.read_text(encoding="utf-8"))
            if _strip(data):
                path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return root


def _strip(node):
    """Take the text area events out of every script list (in place); True if any."""
    changed = False
    if isinstance(node, dict):
        for value in node.values():
            changed |= _strip(value)
    elif isinstance(node, list):
        kept = [e for e in node if not (isinstance(e, dict) and e.get("command") in TEXT_AREA_EVENTS)]
        if len(kept) != len(node):
            node[:] = kept
            changed = True
        for value in node:
            changed |= _strip(value)
    return changed


def plugin_dir(out):
    target = Path(out) / "plugin"
    if not target.is_dir():
        with zipfile.ZipFile(MENU_ZIP) as z:
            z.extractall(target)
    return target


def export(project, out, toolchain):
    """Debug export + ROM; the plugin's menu_screen_states.c kept (oracle table)."""
    from ngpcraft.gbvm import emit
    from ngpcraft.pipeline import export_project
    from ngpcraft.toolchain import build_rom
    from tools.demo_gbs_scene import write_json
    captured = {}
    original = emit.menu_scene_states

    def keep(project_):
        if project_.plugin_bridge is not None:
            captured.update(project_.plugin_bridge.assets())
        return original(project_)
    emit.menu_scene_states = keep
    try:
        manifest = export_project(project, out, debug=True)
    finally:
        emit.menu_scene_states = original
    (Path(out) / "menu_screen_states.c").write_text(captured["menu_screen_states.c"], encoding="utf-8")
    write_json(Path(out) / "build.json", build_rom(Path(out), Path(toolchain)))
    return manifest


# ---------------------------------------------------------------- ROM

def rom_trace(out, emulator, bios, schedule, frames):
    from ngpcraft.gbvm.assembler import load_model
    from ngpcraft.gbvm.emit import macro_opcode
    from tools.probe_rom import power_on_ram, verified_tick
    model = load_model()
    native_op = macro_opcode(model, "VM_CALL_NATIVE")
    deact_op, act_op = macro_opcode(model, "VM_ACTOR_DEACTIVATE"), macro_opcode(model, "VM_ACTOR_ACTIVATE")
    rom = (out / "rom/game.ngc").read_bytes()
    build = json.loads((out / "build.json").read_text(encoding="utf-8"))
    symbols = build["link_audit"]["public_symbols"]
    layout = build["debug"]["fields"]
    tick = verified_tick(rom, build)
    step = symbols["_VM_STEP"]["address"]
    modal = symbols["_ngc_ui_modal_commit"]["address"] if "_ngc_ui_modal_commit" in symbols else None
    memory, words = symbols["_script_memory"]["address"], None
    gbvm = (out / "src/gbvm.c").read_text(encoding="utf-8")
    import re
    heap = int(re.search(r"#define VM_HEAP_SIZE (\d+)", gbvm)[1])
    contexts = int(re.search(r"#define VM_MAX_CONTEXTS (\d+)", gbvm)[1])
    stack = int(re.search(r"#define VM_CONTEXT_STACK_SIZE (\d+)", gbvm)[1])
    words = heap + contexts * stack
    sys.path.insert(0, str(Path(emulator).resolve()))
    from core import native
    machine = native.NativeMachine(rom, bios=Path(bios).read_bytes())
    machine.set_timing_silicon(word_wait=10, bios_wait=8)
    machine.reset(bios_handoff=True)
    power_on_ram(machine, "noise")
    machine.set_breakpoints([tick, step] + ([modal] if modal else []))

    def read(address, size):
        return int.from_bytes(machine.read(address, size), "little")

    def state(ctx):
        raw = machine.read(memory, 2 * words)
        return {"mem": [raw[2 * i] | raw[2 * i + 1] << 8 for i in range(words)],
                "pc": read(ctx + layout["PC"], 4), "bank": read(ctx + layout["bank"], 1),
                "sp": (read(ctx + layout["stack_ptr"], 4) - memory) // 2,
                "x": [read(symbols["_act_x"]["address"] + 2 * i, 2) for i in range(ACTORS)],
                "y": [read(symbols["_act_y"]["address"] + 2 * i, 2) for i in range(ACTORS)],
                "scene": read(symbols["_ngc_scene"]["address"], 1),
                "joy": read(symbols["_ngc_joy_pressed"]["address"], 1)}

    def contexts_now():
        base, size = symbols["_CTXS"]["address"], build["debug"]["sizeof"]
        out_ = []
        for i in range(contexts):
            c = base + i * size
            out_.append({"addr": c, "id": read(c + layout["ID"], 1), "pc": read(c + layout["PC"], 4),
                         "bank": read(c + layout["bank"], 1),
                         "base": (read(c + layout["base_addr"], 4) - memory) // 2,
                         "sp": (read(c + layout["stack_ptr"], 4) - memory) // 2})
        return out_

    events, pending, frame, held = [], None, 0, 0
    sched = dict(schedule)
    while frame < frames:
        stop, _ = machine.run(3_000_000, record=False)
        if stop.stop_status != 40:
            raise SystemExit(f"frame {frame}: stopped with status {stop.stop_status}")
        if pending is not None:
            ctx = pending.pop("_ctx")
            pending["after"] = state(ctx)
            pending["contexts"] = contexts_now()
            events.append(pending)
            pending = None
        if stop.stop_pc == step:
            ctx = read(machine.cpu().regs[7] + 4, 4)
            pc = read(ctx + layout["PC"], 4)
            op = read(pc, 1)
            if op == native_op:
                ptr = read(pc + 1, 1) << 8 | read(pc + 2, 1)
                if ptr in NATIVES:
                    pending = {"frame": frame, "native": NATIVES[ptr], "before": state(ctx), "_ctx": ctx}
            elif op in (deact_op, act_op):
                idx = int.from_bytes(machine.read(pc + 1, 2), "big", signed=True)
                sp = read(ctx + layout["stack_ptr"], 4)
                where = sp + 2 * idx if idx < 0 else memory + 2 * idx
                events.append({"frame": frame, "actor_flag": "deactivate" if op == deact_op else "activate",
                               "actor": read(where, 1)})
            continue
        if stop.stop_pc not in (tick, modal):
            raise SystemExit("tick not reached")
        frame += 1
        held = sched.get(frame, held)
        machine.write(0x00B0, bytes([held]))
        machine.write(0x6F82, bytes([held]))
    banks = []
    count = json.loads((out / "export.json").read_text(encoding="utf-8"))["debug"]["banks"]["count"]
    table = symbols["_ngc_banks"]["address"]
    manifest = json.loads((out / "export.json").read_text(encoding="utf-8"))
    for b in range(count):
        size = max(s["address"] + s["bytes"] for s in manifest["scripts"].values() if s["bank"] == b)
        banks.append(list(machine.read(read(table + 4 * b, 4), size)))
    return events, banks, {"words": words, "heap": heap, "stack": stack,
                           "bank_addresses": [read(table + 4 * b, 4) for b in range(count)]}


# ---------------------------------------------------------------- oracle

HARNESS = r"""
/* GBVM, as much as the plugin's natives touch (vm.h, actor.h, ui.h, bankdata.h). */
#include <stdint.h>
#include <stddef.h>
void *memcpy(void *d, const void *s, size_t n);
void *memset(void *d, int c, size_t n);
typedef uint8_t UBYTE; typedef int8_t BYTE; typedef uint16_t UWORD; typedef int16_t WORD; typedef int16_t INT16;
typedef uint8_t BOOLEAN;
#define TRUE 1
#define FALSE 0
#define BANKED
#define OLDCALL
#define NONBANKED
#define BANK(x) 0
typedef struct { UBYTE bank; void *ptr; } far_ptr_t;
typedef struct SCRIPT_CTX { const UBYTE *PC; UBYTE bank; UWORD *stack_ptr; UWORD *base_addr; } SCRIPT_CTX;
#define FN_ARG0 -1
#define FN_ARG1 -2
#define FN_ARG2 -3
#define WORDS %(words)d
extern UWORD script_memory[WORDS];
#define VM_REF_TO_PTR(idx) (void *)(((idx) < 0) ? THIS->stack_ptr + (idx) : script_memory + (idx))
typedef struct { WORD left, right, top, bottom; } rect16_t;
typedef struct { UWORD x, y; } upoint16_t;
typedef struct actor_t { upoint16_t pos; rect16_t bounds; UBYTE flags; far_ptr_t script; } actor_t;
#define MAX_ACTORS 21
extern actor_t actors[MAX_ACTORS];
#define PLAYER actors[0]
#define ACTOR_FLAG_HIDDEN 0x02
#define ACTOR_FLAG_DISABLED 0x40
#define SET_FLAG(a, f) ((a) |= (f))
#define CLR_FLAG(a, f) ((a) &= ~(f))
#define CHK_FLAG(a, f) ((a) & (f))
#define TILE_TO_SUBPX(a) ((UWORD)((UBYTE)(a)) << 8)
#define SUBPX_TO_TILE(a) ((a) >> 8)
#define MAX(a, b) (((a) > (b)) ? (a) : (b))
#define MIN(a, b) (((a) < (b)) ? (a) : (b))
typedef struct menu_item_t { UBYTE X, Y, iL, iR, iU, iD; } menu_item_t;
#define MENU_CANCEL_LAST 1
#define MENU_CANCEL_B 2
#define UI_DRAW_FRAME 1
#define UI_IN_SPEED -1
#define UI_OUT_SPEED -2
#define TEXT_MAX_LENGTH 255
extern UBYTE joy;
#define INPUT_RIGHT_PRESSED (joy & 0x01)
#define INPUT_LEFT_PRESSED (joy & 0x02)
#define INPUT_UP_PRESSED (joy & 0x04)
#define INPUT_DOWN_PRESSED (joy & 0x08)
#define INPUT_A_PRESSED (joy & 0x10)
#define INPUT_B_PRESSED (joy & 0x20)
extern UBYTE show_actors_on_overlay;
extern unsigned char ui_text_data[TEXT_MAX_LENGTH];
void MemcpyBanked(void *to, const void *from, size_t n, UBYTE bank);
void vm_call_far(SCRIPT_CTX *THIS, UBYTE bank, UBYTE *pc);
void *script_execute(UBYTE bank, UBYTE *pc, UWORD *handle, UBYTE nargs, ...);
void vm_overlay_clear(SCRIPT_CTX *THIS, UBYTE x, UBYTE y, UBYTE w, UBYTE h, UBYTE color, UBYTE options);
void vm_overlay_setpos(SCRIPT_CTX *THIS, UBYTE x, UBYTE y);
void vm_overlay_move_to(SCRIPT_CTX *THIS, INT16 x, INT16 y, INT16 speed);
"""

RUNTIME = r"""
#include <stdarg.h>
UWORD script_memory[WORDS];
actor_t actors[MAX_ACTORS];
UBYTE joy, show_actors_on_overlay;
unsigned char ui_text_data[TEXT_MAX_LENGTH];
SCRIPT_CTX ctx;
/* V3 script banks: far pointers of the table carry bank + 1 (0 = RAM, as on the Game Boy). */
#define BANKS %(banks)d
unsigned char bank_data[%(bank_bytes)d];
UWORD bank_start[BANKS];
static unsigned char *bank_base(UBYTE bank) { return bank_data + bank_start[bank - 1]; }
void MemcpyBanked(void *to, const void *from, size_t n, UBYTE bank) { (void)bank; memcpy(to, from, n); }
/* vm.c vm_call_far as V3 writes it: return offset in the bank, then the bank. */
void vm_call_far(SCRIPT_CTX *THIS, UBYTE bank, UBYTE *pc) {
    *(THIS->stack_ptr++) = (UWORD)(THIS->PC - bank_base(THIS->bank));
    *(THIS->stack_ptr++) = (UWORD)(THIS->bank - 1);
    THIS->PC = pc;
    THIS->bank = bank;
}
int32_t started[4], started_n;
void *script_execute(UBYTE bank, UBYTE *pc, UWORD *handle, UBYTE nargs, ...) {
    va_list va; va_start(va, nargs);
    started[0] = bank - 1; started[1] = bank ? (int32_t)(pc - bank_base(bank)) : 0;
    started[2] = nargs ? va_arg(va, int) : -1;
    started[3] = handle ? (int32_t)(handle - script_memory) : -1;
    started_n++;
    va_end(va);
    return (void *)1;
}
int32_t overlay[64]; int32_t overlay_n;
void vm_overlay_clear(SCRIPT_CTX *THIS, UBYTE x, UBYTE y, UBYTE w, UBYTE h, UBYTE color, UBYTE options) {
    (void)THIS; if (overlay_n < 58) { overlay[overlay_n++] = 1; overlay[overlay_n++] = h; overlay[overlay_n++] = options; }
}
void vm_overlay_setpos(SCRIPT_CTX *THIS, UBYTE x, UBYTE y) {
    (void)THIS; if (overlay_n < 58) { overlay[overlay_n++] = 2; overlay[overlay_n++] = x; overlay[overlay_n++] = y; }
}
void vm_overlay_move_to(SCRIPT_CTX *THIS, INT16 x, INT16 y, INT16 speed) {
    (void)THIS; if (overlay_n < 58) { overlay[overlay_n++] = 3; overlay[overlay_n++] = y; overlay[overlay_n++] = speed; }
}
/* The harness entry points (Node). */
UWORD *memory_ptr(void) { return script_memory; }
SCRIPT_CTX *ctx_ptr(void) { return &ctx; }
actor_t *actors_ptr(void) { return actors; }
unsigned char *banks_ptr(void) { return bank_data; }
UWORD *bank_start_ptr(void) { return bank_start; }
int32_t *started_ptr(void) { return started; }
int32_t *overlay_ptr(void) { return overlay; }
int32_t actor_size(void) { return sizeof(actor_t); }
int32_t actor_offsets(int32_t k) {
    switch (k) { case 0: return (int32_t)(uintptr_t)&((actor_t *)0)->pos.x; case 1: return (int32_t)(uintptr_t)&((actor_t *)0)->pos.y;
    case 2: return (int32_t)(uintptr_t)&((actor_t *)0)->bounds.left; case 3: return (int32_t)(uintptr_t)&((actor_t *)0)->bounds.top;
    case 4: return (int32_t)(uintptr_t)&((actor_t *)0)->flags; case 5: return (int32_t)(uintptr_t)&((actor_t *)0)->script.bank;
    default: return (int32_t)(uintptr_t)&((actor_t *)0)->script.ptr; }
}
void set_joy(int32_t j) { joy = (UBYTE)j; }
void set_ctx(int32_t sp, int32_t bank, int32_t pc) { ctx.stack_ptr = script_memory + sp; ctx.bank = (UBYTE)(bank + 1); ctx.PC = bank_base(ctx.bank) + pc; }
int32_t ctx_sp(void) { return (int32_t)(ctx.stack_ptr - script_memory); }
int32_t ctx_bank(void) { return ctx.bank - 1; }
int32_t ctx_pc(void) { return (int32_t)(ctx.PC - bank_base(ctx.bank)); }
void set_lock(int32_t on, int32_t h) { menu_state_lock_textbox = (BOOLEAN)on; menu_state_lock_textbox_height = (UBYTE)h; }
void reset_calls(void) { started_n = 0; overlay_n = 0; }
int32_t started_count(void) { return started_n; }
int32_t overlay_count(void) { return overlay_n; }
"""

RUNNER = r"""
const fs = require('fs');
const [wasmPath, callsPath] = process.argv.slice(2);
const input = JSON.parse(fs.readFileSync(callsPath, 'utf8'));
WebAssembly.instantiate(fs.readFileSync(wasmPath), {env: {}}).then(({instance}) => {
  const e = instance.exports, mem = () => new DataView(e.memory.buffer);
  const u8 = () => new Uint8Array(e.memory.buffer);
  input.banks.forEach((bytes, b) => { u8().set(bytes, e.banks_ptr() + input.bank_start[b]);
                                     mem().setUint16(e.bank_start_ptr() + 2 * b, input.bank_start[b], true); });
  e.set_lock(input.lock, input.lock_h);
  const size = e.actor_size(), off = [0, 1, 2, 3, 4, 5, 6].map(k => e.actor_offsets(k));
  const out = [];
  for (const c of input.calls) {
    const m = mem(), base = e.memory_ptr();
    c.before.mem.forEach((v, i) => m.setUint16(base + 2 * i, v, true));
    const actors = e.actors_ptr();
    c.actors.forEach((a, i) => {
      const p = actors + i * size;
      m.setUint16(p + off[0], a.x, true); m.setUint16(p + off[1], a.y, true);
      m.setInt16(p + off[2], a.left, true); m.setInt16(p + off[3], a.top, true);
      m.setUint8(p + off[4], a.flags); m.setUint8(p + off[5], a.script_bank === null ? 0 : a.script_bank + 1);
      m.setUint32(p + off[6], a.script_ptr === null ? 0 : e.banks_ptr() + input.bank_start[a.script_bank] + a.script_ptr, true);
    });
    e.set_joy(c.before.joy); e.set_ctx(c.before.sp, c.before.bank, c.before.pc_offset); e.reset_calls();
    e[c.native](e.ctx_ptr());
    const n = mem(), r = {mem: [], x: n.getUint16(actors + off[0], true), y: n.getUint16(actors + off[1], true),
               hidden: n.getUint8(actors + off[4]) & 2, sp: e.ctx_sp(), bank: e.ctx_bank(), pc_offset: e.ctx_pc(),
               started: [], overlay: []};
    for (let i = 0; i < c.before.mem.length; i++) r.mem.push(n.getUint16(base + 2 * i, true));
    if (e.started_count()) for (let i = 0; i < 4; i++) r.started.push(n.getInt32(e.started_ptr() + 4 * i, true));
    for (let i = 0; i < e.overlay_count(); i++) r.overlay.push(n.getInt32(e.overlay_ptr() + 4 * i, true));
    out.push(r);
  }
  process.stdout.write(JSON.stringify(out));
});
"""


def _resolve_table(text, scripts, variables, bank_start):
    """menu_screen_states.c as the plugin wrote it -> C for the oracle (V3 addresses, bank + 1)."""
    import re
    lines = ["#include \"oracle.h\"", "#include \"data/menu_screen_t.h\"", "extern unsigned char bank_data[];"]
    body = text[text.index("menu_screen_states[]"):]
    def far(m):
        s = scripts[m[1]]
        return "{ %d, (void *)(bank_data + %d) }" % (s["bank"] + 1, bank_start[s["bank"]] + s["address"])
    body = re.sub(r"TO_FAR_PTR_T\((\w+)\)", far, body)
    for name, index in sorted(variables.items(), key=lambda kv: -len(kv[0])):
        body = re.sub(rf"\b{name}\b", str(index), body)
    body = body.replace("UI_MENU_STANDARD", "0").replace("UI_MENU_LAST_0", "1").replace("UI_MENU_CANCEL_B", "2")
    return "\n".join(lines) + "\nconst menu_screen_state_t " + body


def oracle(out, plugin, clang, calls, banks, layout, scripts, variables, lock, witness=False):
    out = Path(out) / "oracle"
    if out.exists():
        shutil.rmtree(out)
    inc = out / "include"
    for sub in ("asm/types.h", "bankdata.h", "gb/gb.h", "gb/hardware.h", "gbs_types.h", "input.h", "math.h",
                "ui.h", "vm.h", "vm_ui.h", "macro.h", "actor.h", "game_time.h", "interrupts.h", "scroll.h",
                "data/game_globals.h", "data/menu_screen_states.h"):
        (inc / sub).parent.mkdir(parents=True, exist_ok=True)
        (inc / sub).write_text("#include \"oracle.h\"\n", encoding="utf-8")
    (inc / "data/menu_screen_states.h").write_text(
        "#include \"oracle.h\"\n#include \"data/menu_screen_t.h\"\nextern const menu_screen_state_t menu_screen_states[];\n",
        encoding="utf-8")
    (inc / "oracle.h").write_text("#ifndef ORACLE_H\n#define ORACLE_H\n" + HARNESS % {"words": layout["words"]} +
                                  "extern UBYTE menu_state_lock_textbox_height;\nextern BOOLEAN menu_state_lock_textbox;\n"
                                  "#endif\n", encoding="utf-8")
    src = out / "src"
    src.mkdir(parents=True)
    bank_start, total = [], 0
    for b in banks:
        bank_start.append(total)
        total += len(b)
    engine = Path(plugin) / "engine"
    for name in ("menu_state_system.c", "actors_as_option.c", "dynamic_menu_system.c"):
        text = (engine / "src/lib/menu_states" / name).read_text(encoding="utf-8")
        if witness and name == "actors_as_option.c":
            text = text.replace("bounds.left) - 1;", "bounds.left);")
        (src / name).write_text(text, encoding="utf-8")
    (src / "states.c").write_text("#include \"oracle.h\"\n#include \"data/menu_screen_t.h\"\nmenu_screen_state_t cmst;\n",
                                  encoding="utf-8")
    (src / "table.c").write_text(_resolve_table((Path(out).parent / "export" / "menu_screen_states.c").read_text(encoding="utf-8"),
                                                scripts, variables, bank_start), encoding="utf-8")
    (src / "runtime.c").write_text("#include \"oracle.h\"\n" + RUNTIME % {"banks": len(banks), "bank_bytes": max(total, 1)},
                                   encoding="utf-8")
    exports = ["memory_ptr", "ctx_ptr", "actors_ptr", "banks_ptr", "bank_start_ptr", "started_ptr", "overlay_ptr", "actor_size",
               "actor_offsets", "set_joy", "set_ctx", "ctx_sp", "ctx_bank", "ctx_pc", "set_lock", "reset_calls",
               "started_count", "overlay_count", *sorted(set(NATIVES.values()))]
    cmd = [clang, "--target=wasm32", "-O1", "-nostdlib", "-std=gnu99", "-fshort-enums", "-Dinline=static inline",
           "-Wno-pragma-pack", "-Wno-unknown-pragmas", "-Wno-incompatible-pointer-types",
           "-I", str(inc), "-I", str(engine / "include"),
           "-Wl,--no-entry", "-Wl,--allow-undefined", *[f"-Wl,--export={n}" for n in exports],
           *[str(p) for p in sorted(src.glob("*.c"))], "-o", str(out / "oracle.wasm")]
    # memcpy / memset: freestanding, provided below
    (src / "libc.c").write_text(
        "#include <stddef.h>\nvoid *memcpy(void *d, const void *s, size_t n) { unsigned char *a = d; const unsigned char *b = s;"
        " while (n--) *a++ = *b++; return d; }\nvoid *memset(void *d, int c, size_t n) { unsigned char *a = d;"
        " while (n--) *a++ = (unsigned char)c; return d; }\n", encoding="utf-8")
    cmd.insert(-2, str(src / "libc.c"))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("oracle build failed:\n" + r.stderr[-4000:])
    (out / "run.js").write_text(RUNNER, encoding="utf-8")
    (out / "calls.json").write_text(json.dumps({"calls": calls, "banks": banks, "bank_start": bank_start,
                                                "lock": lock[0], "lock_h": lock[1]}), encoding="utf-8")
    p = subprocess.run(["node", str(out / "run.js"), str(out / "oracle.wasm"), str(out / "calls.json")],
                       capture_output=True, text=True)
    if p.returncode:
        raise SystemExit("oracle run failed:\n" + p.stderr[-4000:])
    return json.loads(p.stdout)


# ---------------------------------------------------------------- comparison

def actor_inputs(out, project):
    """Per scene index: [(left, top, script bank, script offset)] per actor, player first."""
    from ngpcraft.scene_build import sheet_bounds
    manifest = json.loads((out / "export.json").read_text(encoding="utf-8"))
    by_id, sheets = {}, {}
    for path in Path(project).rglob("*.gbsres"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("_resourceType") == "actor":
            by_id[data["id"]] = data
        elif data.get("_resourceType") == "sprite":
            sheets[data["id"]] = data
    scenes = []
    for k, scene in enumerate(manifest["scene_engine"]["scenes"]):
        row = []
        for actor_id in scene["actors"]:
            if actor_id == "player":        # the cursor: never one of the menu's actors here
                row.append((0, 0, None, None))
                continue
            actor = by_id[actor_id]
            sheet, symbol = actor["spriteSheetId"], actor["symbol"] + "_interact"
            left, _, top, _ = sheet_bounds(sheets[sheet], f"scene {k}")
            script = manifest["scripts"].get(symbol) if symbol else None
            row.append((left, top, script["bank"] if script else None, script["address"] if script else None))
        scenes.append(row)
    return scenes


def run(out, toolchain, emulator, bios, clang, scenario="fight", frames=None, witness=False):
    from ngpcraft.gbvm.emit import engine_field  # noqa: F401  (the engine fields through the project)
    from ngpcraft.project import load_project
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    project = make_project(out / "project")
    manifest = export(project, out / "export", toolchain)
    exp = out / "export"
    schedule = SCENARIOS[scenario]
    frames = frames or schedule[-1][0] + 120
    events, banks, layout = rom_trace(exp, emulator, bios, schedule, frames)
    scenes = actor_inputs(exp, project)
    calls, flags, last_scene = [], [0] * 21, None
    for e in events:
        if "actor_flag" in e:
            if e["actor"] < len(flags):
                flags[e["actor"]] = flags[e["actor"]] | 0x40 if e["actor_flag"] == "deactivate" and e["actor"] else \
                    flags[e["actor"]] & ~0x40
            continue
        b = e["before"]
        if b["scene"] != last_scene:
            flags, last_scene = [0] * 21, b["scene"]     # load_scene: actors from the scene data
        # the native runs after its instruction (VM_CALL_NATIVE: opcode, address, bank)
        b["pc_offset"] = b["pc"] + 4 - layout["bank_addresses"][b["bank"]]
        actors = [{"x": b["x"][i] if i < ACTORS else 0, "y": b["y"][i] if i < ACTORS else 0,
                   "left": a[0], "top": a[1], "flags": flags[i], "script_bank": a[2], "script_ptr": a[3]}
                  for i, a in enumerate(scenes[b["scene"]])]
        calls.append({"native": e["native"], "before": b, "actors": actors, "frame": e["frame"],
                      "after": e["after"], "contexts": e["contexts"]})
    from ngpcraft.gbvm.emit import engine_field
    from ngpcraft.pipeline import _with_plugins
    loaded = _with_plugins(load_project(project))
    try:
        lock = (1 if engine_field(loaded, "menu_state_lock_textbox") else 0,
                int(engine_field(loaded, "menu_state_lock_textbox_height") or 0))
    finally:
        if loaded.plugin_bridge is not None:
            loaded.plugin_bridge.close()
    ref = oracle(out, plugin_dir(out), clang, [{k: c[k] for k in ("native", "before", "actors")} for c in calls],
                 banks, layout, manifest["scripts"], manifest["variables"], lock, witness)
    mismatches, counts = [], {}
    for c, r in zip(calls, ref):
        counts[c["native"]] = counts.get(c["native"], 0) + 1
        a = c["after"]
        got = {"sp": a["sp"], "bank": a["bank"], "pc_offset": a["pc"] - layout["bank_addresses"][a["bank"]],
               "x": a["x"][0], "y": a["y"][0]}
        want = {k: r[k] for k in got}
        mem_rom, mem_ref = list(a["mem"]), list(r["mem"])
        if r["started"] and r["started"][0] < 0:
            # an actor without a script: GB hands script_execute a null pointer and the lock is
            # never written; V3 starts nothing and marks the lock finished (menu_scene.py)
            handle = r["started"][3]
            got["started"] = ["no script", mem_rom[handle]]
            want["started"] = ["no script", 0x8000]
            mem_ref[handle] = mem_rom[handle]
        elif r["started"]:
            bank, ptr, group, handle = r["started"]
            ctx = next((x for x in c["contexts"] if handle >= 0 and x["id"] == mem_rom[handle]), None)
            got["started"] = None if ctx is None else [ctx["bank"], ctx["pc"] - layout["bank_addresses"][ctx["bank"]],
                                                     a["mem"][ctx["base"]] if ctx["sp"] > ctx["base"] else None]
            want["started"] = [bank, ptr, group]
            mem_ref[handle] = mem_rom[handle]     # the context ID the ROM's runner gave
            if ctx is not None:
                mem_ref[ctx["base"]] = group      # script_execute(..., 1, group): its first stack word
        if c["native"] in ("runActorMenuScript", "runActorScript") and not r["started"]:
            got["started"] = "none"; want["started"] = "none"
        diff = [i for i, (u, v) in enumerate(zip(mem_rom, mem_ref)) if u != v]
        if got != want or diff:
            mismatches.append({"frame": c["frame"], "native": c["native"], "rom": got, "oracle": want,
                               "memory_words": [(i, mem_rom[i], mem_ref[i]) for i in diff[:8]]})
    return {"scenario": scenario, "frames": frames, "calls": len(calls), "natives": counts,
            "actor_flag_events": sum(1 for e in events if "actor_flag" in e),
            "mismatches": mismatches[:20], "mismatch_count": len(mismatches)}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ("out", "toolchain", "emulator", "bios"):
        p.add_argument("--" + k, type=Path, required=True)
    p.add_argument("--clang", required=True)
    p.add_argument("--scenario", choices=sorted(SCENARIOS), default="fight")
    p.add_argument("--frames", type=int)
    p.add_argument("--witness", action="store_true", help="oracle cursor X without the plugin's - 1: must differ")
    a = p.parse_args()
    r = run(a.out, a.toolchain, a.emulator, a.bios, a.clang, a.scenario, a.frames, a.witness)
    print(json.dumps(r, indent=1))
    return int(bool(r["mismatch_count"]))


if __name__ == "__main__":
    sys.exit(main())
