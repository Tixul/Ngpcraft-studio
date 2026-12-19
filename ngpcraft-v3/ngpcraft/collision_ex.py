"""Translated Collision Ex engine plugin (Mico27, MIT, 4.3.10): docs/M8_PLUGINS_TRADUITS.md § 3 quinquies.

The plugin patches the scene states (platform.c, adventure.c, shmup.c,
pointnclick.c, topdown.c) with the macros of its collision_ex.h, and adds
collision_ex.c (5 script slots, 8 engine fields, 2 natives):
- PLAYER_TILE_COL(mask): each tile mask the state tests for the player is
  player_override_tile_collision when that engine field is non-zero;
- COLLISION_EX_HIT(test, dir): a player tile test that hits records the tile
  (collided_tile_x/y from tile_hit_x/y, value, direction) and fires the slot of
  that direction ("Tile Down/Right/Up/Left Collision");
- COLLISION_EX_UPDATE(): at the start of each state update, "Tile Enter" for
  the tile under the player's origin, or each tile its box newly covers;
- COLLISION_EX_INIT(): at the state's init, slots cleared, enter tracking reset.

Translation:
- the four vendored states are GB Studio 4.3.2's with the plugin's patches
  applied (tools/translate_collision_ex.py, plugins_translated/collision_ex);
  the hand-specialized topdown (scene_topdown.py) gets the same edits here;
- the macros, the slot firing and the enter detection are written into each
  scene's state code (state_prelude), the slots, engine fields and natives
  into gbvm.c (vm_source, vm_tail);
- only what the project uses is emitted: with nothing used (no Collision Ex
  event, override 0 and unwritten, no engine field event naming its fields),
  the states are GB Studio's own, byte for byte.

Not delivered (refused where used): the wide world; Tile Enter and Get Tile
Collision with a Point & Click scene (the V3 keeps no collision map there);
the plugin with Platformer+ or Shmup Reloaded where their state is used.
"""
import json
from pathlib import Path
import re

from .compiler import CompileError

ID = "collision_ex"
FOLDER = Path(__file__).with_name("plugins_translated") / ID
STATES = ("platform", "adventure", "shmup", "pointnclick")
SCENE_STATES = {"PLATFORM": "platform", "ADVENTURE": "adventure", "SHMUP": "shmup",
                "POINTNCLICK": "pointnclick", "TOPDOWN": "topdown"}
# collision_ex.c VM_CALL_NATIVE entry points (platform_callbacks.CALL_NATIVES).
CALL = ("vm_get_tile_collision", "vm_assign_player_tile_script")
OVERRIDE = "player_override_tile_collision"
ENTER_FIELDS = ("entered_tile_value", "entered_tile_x", "entered_tile_y")
COLLIDE_FIELDS = ("collided_tile_value", "collided_tile_x", "collided_tile_y", "collided_tile_dir")
FIELDS = (OVERRIDE,) + ENTER_FIELDS + COLLIDE_FIELDS
SWITCHES = {"override": "COLLISION_EX_ENABLE_PLAYER_OVERRIDE", "get": "COLLISION_EX_ENABLE_GET_TILE_COLLISION",
            "collision": "COLLISION_EX_ENABLE_TILE_COLLISION_EVENT", "enter": "COLLISION_EX_ENABLE_TILE_ENTER_EVENT"}
ATTACH, CLEAR, GET = ("COLLISION_EX_EVENT_PLAYER_TILE_SCRIPT", "COLLISION_EX_EVENT_PLAYER_TILE_SCRIPT_CLEAR",
                      "EVENT_GET_TILE_COLLISION")
SLOTS = 5                          # collision_ex.h COLLISION_EX_EVENTS
SLOT_ANY = 5                       # COLLISION_EX_EVENT_COLLISION_ANY


def active(project):
    return ID in getattr(project, "translated", {})


def _events(project):
    """The plugin's events in the project's scripts, commented ones (and what they hold) left out."""
    from .scene_init import _commented
    found = {ATTACH: [], CLEAR: [], GET: []}

    def walk(value):
        if isinstance(value, dict):
            if value.get("command") in found:
                if _commented(value):
                    return
                found[value["command"]].append(value.get("args") or {})
            elif value.get("command") and _commented(value):
                return
            for v in value.values():
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)
    for resource in project.files.values():
        walk(resource)
    return found


def support(project):
    """None (GB Studio's states), or what the export uses of the plugin."""
    if not active(project):
        return None
    from .gbvm.emit import engine_field
    from .translated import _writers
    on = {name: bool(engine_field(project, key)) for name, key in SWITCHES.items()}
    scan = getattr(project, "_collision_ex_scan", None)
    if scan is None:            # the project's scripts do not change during an export
        scan = (_events(project), [key for key in FIELDS if _writers(project, key)])
        try:
            project._collision_ex_scan = scan
        except AttributeError:
            pass
    events, mentioned = scan
    slots = set()
    for args in events[ATTACH]:
        if "tile_event" not in args:
            raise CompileError("Collision Ex: Attach a Script to a Player Tile Event without its tile event")
        try:
            slots.add(int(str(args["tile_event"])))
        except ValueError:
            raise CompileError(f"Collision Ex: Attach a Script to a Player Tile Event, slot {args.get('tile_event')!r}")
    override_value = int(engine_field(project, OVERRIDE))
    cfg = {"enter": on["enter"] and 0 in slots,
           "collision": on["collision"] and bool(slots & {1, 2, 3, 4, SLOT_ANY}),
           "get": on["get"] and bool(events[GET]),
           "assign": bool(events[ATTACH] or events[CLEAR]),
           "override": on["override"] and (override_value != 0 or OVERRIDE in mentioned),
           "override_value": override_value & 0xFF,
           "box": engine_field(project, "COLLISION_EX_TILE_ENTER_DETECTION") == "COLLISION_EX_ENTER_BOUNDING_BOX",
           "fields": mentioned}
    if not (cfg["enter"] or cfg["collision"] or cfg["get"] or cfg["assign"] or cfg["override"] or mentioned):
        return None
    from .world import wide
    refused = []
    if wide():
        refused.append("the wide world (scenes over 255 tiles) is not delivered with Collision Ex")
    types = {scene["type"] for scene in project.scenes}
    for other, scene_type in (("platformer_plus", "PLATFORM"), ("shmup_reloaded", "SHMUP")):
        if other in project.translated and scene_type in types:
            refused.append(f"{project.translated[other]['manifest']['name']} replaces the {scene_type} state "
                           "Collision Ex patches: not delivered together")
    if "POINTNCLICK" in types and (cfg["enter"] or cfg["get"]):
        refused.append("Tile Enter / Get Tile Collision with a Point & Click scene: not delivered (no collision "
                       "map is kept in a Point & Click scene)")
    if refused:
        raise CompileError("translated Collision Ex: " + "\n  ".join(refused))
    return cfg


def runtime(project, state):
    """The plugin-patched state file (vendored like GB Studio's), when the project uses
    the plugin; None: GB Studio's own."""
    if state not in STATES or support(project) is None:
        return None
    return json.loads((FOLDER / f"{state}_runtime.json").read_text(encoding="utf-8"))


def _tile(expr):
    return f"(unsigned char)((unsigned short)({expr}) >> 8)"     # SUBPX_TO_TILE, UBYTE


def state_prelude(cfg, code, tile_at="tile_at", coll=None):
    """collision_ex.h's macros and collision_ex.c's state side, before a state's code.
    code: that state's code (only the macros it uses get a body that needs the map).
    coll: (width, height) C expressions when the file has no tile_at of its own."""
    lines = ["/* Collision Ex (translated: ngpcraft/collision_ex.py; MIT, Mico27): collision_ex.h. */",
             "#define COLLISION_EX_DIR_DOWN 1u", "#define COLLISION_EX_DIR_RIGHT 2u",
             "#define COLLISION_EX_DIR_UP 3u", "#define COLLISION_EX_DIR_LEFT 4u"]
    if cfg["override"]:
        lines += [f"extern unsigned char {OVERRIDE};",
                  f"#define PLAYER_TILE_COL(mask) ({OVERRIDE} ? {OVERRIDE} : (mask))"]
    else:
        lines.append("#define PLAYER_TILE_COL(mask) (mask)")
    fire = cfg["enter"] or (cfg["collision"] and "COLLISION_EX_HIT(" in code)
    if fire:
        lines.append("void ngc_vm_tile_event(unsigned char slot);   /* gbvm.c: collision_ex_run */")
    if coll is not None and (cfg["enter"] or cfg["get"]):
        w, h = coll
        tile_at = "cx_tile_at"
        lines += ["/* collision.h tile_at: COLLISION_ALL outside the scene. */",
                  "static unsigned char cx_tile_at(unsigned char tx, unsigned char ty)", "{",
                  f"    if (tx >= {w} || ty >= {h}) return 0x0Fu;",
                  f"    return coll_map[(unsigned short)ty * {w} + tx];", "}"]
    if cfg["collision"] and "COLLISION_EX_HIT(" in code:
        lines += [f"extern unsigned char {name};" for name in COLLIDE_FIELDS]
        lines += ["static unsigned char collision_ex_hit;",
                  "/* collision_ex_tile_collision: the tile the test returned, where it stopped. */",
                  "static void collision_ex_tile_collision(unsigned char tile, unsigned char dir)", "{",
                  "    collided_tile_x = (unsigned char)tile_hit_x;", "    collided_tile_y = (unsigned char)tile_hit_y;",
                  "    collided_tile_value = tile;", "    collided_tile_dir = dir;", "    ngc_vm_tile_event(dir);", "}",
                  "#define COLLISION_EX_HIT(test, dir) ((collision_ex_hit = (unsigned char)(test)) ? "
                  "(collision_ex_tile_collision(collision_ex_hit, (unsigned char)(dir)), collision_ex_hit) : 0u)"]
    else:
        lines.append("#define COLLISION_EX_HIT(test, dir) (test)")
    if cfg["enter"]:
        box = cfg["box"]
        lines += [f"extern unsigned char {name};" for name in ENTER_FIELDS]
        lines += ["static unsigned char cx_prev_x0;", "static unsigned char cx_prev_y0;",
                  *(["static unsigned char cx_prev_x1;", "static unsigned char cx_prev_y1;"] if box else []),
                  "static unsigned char cx_prev_valid;",
                  "static void collision_ex_enter(unsigned char tx, unsigned char ty)", "{",
                  "    entered_tile_x = tx;", "    entered_tile_y = ty;",
                  f"    entered_tile_value = (unsigned char){tile_at}(tx, ty);", "    ngc_vm_tile_event(0u);", "}",
                  "/* collision_ex_tile_update, "
                  + ("bounding box: every tile the box covers that it did not cover last frame. */" if box
                     else "origin point: the tile under the player's position. */"),
                  "static void collision_ex_tile_update(void)", "{"]
        if box:
            lines += ["    unsigned char x0 = " + _tile("act_x[0] + (unsigned short)act_bounds[0]") + ";",
                      "    unsigned char x1 = " + _tile("act_x[0] + (unsigned short)act_bounds[1]") + ";",
                      "    unsigned char y0 = " + _tile("act_y[0] + (unsigned short)act_bounds[2]") + ";",
                      "    unsigned char y1 = " + _tile("act_y[0] + (unsigned short)act_bounds[3]") + ";",
                      "    unsigned char tx;", "    unsigned char ty;",
                      "    if (!cx_prev_valid) {",
                      "        cx_prev_x0 = x0; cx_prev_x1 = x1; cx_prev_y0 = y0; cx_prev_y1 = y1;",
                      "        cx_prev_valid = 1u;", "        return;", "    }",
                      "    if (x0 == cx_prev_x0 && x1 == cx_prev_x1 && y0 == cx_prev_y0 && y1 == cx_prev_y1) return;",
                      "    ty = y0;", "    for (;;) {", "        tx = x0;", "        for (;;) {",
                      "            if (tx < cx_prev_x0 || tx > cx_prev_x1 || ty < cx_prev_y0 || ty > cx_prev_y1)",
                      "                collision_ex_enter(tx, ty);",
                      "            if (tx == x1) break;", "            tx++;", "        }",
                      "        if (ty == y1) break;", "        ty++;", "    }",
                      "    cx_prev_x0 = x0; cx_prev_x1 = x1; cx_prev_y0 = y0; cx_prev_y1 = y1;", "}"]
        else:
            lines += ["    unsigned char tx = " + _tile("act_x[0]") + ";",
                      "    unsigned char ty = " + _tile("act_y[0]") + ";",
                      "    if (!cx_prev_valid) {", "        cx_prev_x0 = tx;", "        cx_prev_y0 = ty;",
                      "        cx_prev_valid = 1u;", "        return;", "    }",
                      "    if (tx == cx_prev_x0 && ty == cx_prev_y0) return;",
                      "    cx_prev_x0 = tx;", "    cx_prev_y0 = ty;", "    collision_ex_enter(tx, ty);", "}"]
        lines.append("#define COLLISION_EX_UPDATE() collision_ex_tile_update()")
    else:
        lines.append("#define COLLISION_EX_UPDATE() ((void)0)")
    if cfg["assign"] or cfg["enter"]:
        if cfg["assign"]:
            lines.append("void ngc_vm_tile_events_reset(void);   /* gbvm.c */")
        lines += ["/* collision_ex_init: the slots cleared, the enter tracking reset (each scene load). */",
                  "static void collision_ex_init(void)", "{",
                  *(["    ngc_vm_tile_events_reset();"] if cfg["assign"] else []),
                  *(["    cx_prev_valid = 0u;"] if cfg["enter"] else []), "}",
                  "#define COLLISION_EX_INIT() collision_ex_init()"]
    else:
        lines.append("#define COLLISION_EX_INIT() ((void)0)")
    if cfg["get"]:
        lines += ["/* vm_get_tile_collision's read (gbvm.c): the scene's tile_at. */",
                  "unsigned char ngc_cx_tile_at(unsigned char tx, unsigned char ty)", "{",
                  f"    return (unsigned char){tile_at}(tx, ty);", "}"]
    return lines


# topdown.c's patched tests: (V3 call, plugin direction) for the four of scene_topdown.topdown_source.
TOPDOWN_TESTS = (("col_range_y(8u,", "COLLISION_EX_DIR_LEFT"), ("col_range_y(4u,", "COLLISION_EX_DIR_RIGHT"),
                 ("col_range_x(2u,", "COLLISION_EX_DIR_UP"), ("col_range_x(1u,", "COLLISION_EX_DIR_DOWN"))


def patch_topdown(lines, cfg, width, height):
    """topdown.c.patch on the specialized top-down state (scene_topdown.topdown_source):
    the four player tile tests, COLLISION_EX_INIT first in topdown_init and
    COLLISION_EX_UPDATE first in topdown_update."""
    out = []
    found = {call: 0 for call, _ in TOPDOWN_TESTS}
    for line in lines:
        for call, direction in TOPDOWN_TESTS:
            if call in line:
                mask = call.split("(")[1].rstrip(",")
                head, rest = line.split(call, 1)
                args, tail = rest.split(")) player_moving = 0u;", 1)
                line = (f"{head}COLLISION_EX_HIT({call.split('(')[0]}(PLAYER_TILE_COL({mask}),{args}), "
                        f"{direction})) player_moving = 0u;{tail}")
                found[call] += 1
        out.append(line)
    init = out.index("void ngc_topdown_init(void)")
    update = out.index("void ngc_topdown_update(void)")
    if any(n != 1 for n in found.values()) or out[init + 1] != "{" or out[update + 1] != "{":
        raise CompileError("translated Collision Ex: the top-down state is not the one translated")
    out.insert(init + 2, "    COLLISION_EX_INIT();")
    update = out.index("void ngc_topdown_update(void)")
    # After the declarations (C89): topdown.c calls it before anything else.
    at = update + 2
    declaration = re.compile(r"^    (?:unsigned |signed )?(?:char|short|int|long) \w+(?: = [^;()]+)?;$")
    while declaration.match(out[at]):
        at += 1
    out.insert(at, "    COLLISION_EX_UPDATE();")
    code = "\n".join(out)
    return state_prelude(cfg, code, coll=(f"{width}u", f"{height}u")) + out


def vm_prototypes(natives):
    """gbvm.c, before vm_call_native: the natives it dispatches to (bodies in vm_tail)."""
    return [f"static void {name}(SCRIPT_CTX *THIS);   /* Collision Ex (collision_ex.py) */" for name in natives]


def vm_tail(cfg, natives):
    """gbvm.c, after the runner (script_execute, ngc_banks): collision_ex.c's engine
    fields, slots and natives, the slots' firing and clearing, the boot."""
    lines = ["/* Collision Ex (translated: ngpcraft/collision_ex.py; MIT, Mico27): collision_ex.c. */",
             *[f"unsigned char {name};" for name in FIELDS]]
    if cfg["assign"]:
        lines += [f"static UWORD ngc_cx_bank[{SLOTS}];", f"static UWORD ngc_cx_addr[{SLOTS}];",
                  f"static UWORD ngc_cx_handle[{SLOTS}];"]
    if natives:
        lines += ["#ifndef FN_ARG0", "#define FN_ARG0 (-1)", "#define FN_ARG1 (-2)", "#endif",
                  "#ifndef FN_ARG2", "#define FN_ARG2 (-3)", "#endif",
                  "#ifndef VM_REF_TO_PTR",
                  "#define VM_REF_TO_PTR(idx) (void *)(((idx) < 0) ? THIS->stack_ptr + (idx) : script_memory + (idx))",
                  "#endif"]
    if "vm_assign_player_tile_script" in natives:
        lines += ["/* args (push order): script ptr, script bank, slot. NGPC: bank and offset words, offset 0",
                  "   = no script (the plugin's null pointer: Remove a Script pushes 0, 0). */",
                  "static void vm_assign_player_tile_script(SCRIPT_CTX *THIS)", "{",
                  "    UBYTE slot = (UBYTE)*(UWORD *)VM_REF_TO_PTR(FN_ARG2);",
                  "    UWORD bank = (UBYTE)*(UWORD *)VM_REF_TO_PTR(FN_ARG1);",
                  "    UWORD addr = *(UWORD *)VM_REF_TO_PTR(FN_ARG0);", "    UBYTE i;",
                  f"    if (slot == {SLOT_ANY}u) {{",
                  "        for (i = 1u; i <= 4u; ++i) { ngc_cx_bank[i] = bank; ngc_cx_addr[i] = addr; }",
                  "        return;", "    }",
                  f"    if (slot >= {SLOTS}u) return;",
                  "    ngc_cx_bank[slot] = bank;", "    ngc_cx_addr[slot] = addr;", "}"]
    if "vm_get_tile_collision" in natives:
        lines += ["unsigned char ngc_cx_tile_at(unsigned char tx, unsigned char ty);   /* scene_actors.c */",
                  "/* args (push order): tileX, tileY, dest. Out of the scene: COLLISION_ALL. */",
                  "static void vm_get_tile_collision(SCRIPT_CTX *THIS)", "{",
                  "    UBYTE tile_x = (UBYTE)*(UWORD *)VM_REF_TO_PTR(FN_ARG0);",
                  "    UBYTE tile_y = (UBYTE)*(UWORD *)VM_REF_TO_PTR(FN_ARG1);",
                  "    INT16 idx = *(INT16 *)VM_REF_TO_PTR(FN_ARG2);", "    UWORD *A;",
                  "    if (idx < 0) A = THIS->stack_ptr + idx - 3; else A = script_memory + idx;",
                  "    *A = ngc_cx_tile_at(tile_x, tile_y);", "}"]
    if cfg["assign"]:
        lines += ["/* collision_ex_run: one thread per slot, a firing while it runs is skipped. */",
                  "void ngc_vm_tile_event(unsigned char slot)", "{",
                  "    if (!ngc_cx_addr[slot]) return;",
                  "    if (ngc_cx_handle[slot] == 0u || (ngc_cx_handle[slot] & 0x8000u))",
                  "        (void)script_execute((UBYTE)ngc_cx_bank[slot],"
                  " (UBYTE *)(ngc_banks[ngc_cx_bank[slot]] + ngc_cx_addr[slot]), &ngc_cx_handle[slot], 0u);", "}",
                  "void ngc_vm_tile_events_reset(void)", "{", "    UBYTE i;",
                  f"    for (i = 0u; i != {SLOTS}u; ++i) {{ ngc_cx_bank[i] = 0u; ngc_cx_addr[i] = 0u; ngc_cx_handle[i] = 0u; }}",
                  "}"]
    lines += ["/* script_engine_init: the engine fields (BSS 0, then the override's value). */",
              "static void ngc_cx_boot(void)", "{",
              *[f"    {name} = 0u;" for name in FIELDS[1:]],
              f"    {OVERRIDE} = {cfg['override_value']}u;",
              *([f"    for (i = 0u; i != {SLOTS}u; ++i) {{ ngc_cx_bank[i] = 0u; ngc_cx_addr[i] = 0u; ngc_cx_handle[i] = 0u; }}"]
                if cfg["assign"] else []), "}"]
    if cfg["assign"]:
        lines.insert(lines.index("static void ngc_cx_boot(void)") + 2, "    UBYTE i;")
    return lines


def public_symbols(cfg, natives):
    """Public symbols of the translation (scene report extra_publics), without the leading _."""
    names = list(FIELDS)
    if cfg["assign"]:
        names += ["ngc_vm_tile_event", "ngc_vm_tile_events_reset"]
    if cfg["get"]:
        names.append("ngc_cx_tile_at")
    return names
