"""Translated Menu Scene Type engine plugin (Zone Booth / kinostl, MIT, 1.0.0):
docs/M8_PLUGINS_TRADUITS.md § 3 septies.

The plugin adds a scene type and the engine half of its events:
- states/menu_screen.c: the MENU_SCREEN scene type; its init hides the player
  (the menu cursor), its update does nothing;
- menu_state_system.c: a "menu state" is a row of the menu_screen_states table
  (written by the plugin's events with writeAsset: the variable that holds the
  choice, the menu items, four scripts) that a script selects by id
  (setMenuState), prepares (prepareMenuState: copy, then call On Init) and runs
  once per frame from a thread (invokeMenuState: the player is put on the
  current item, the joypad moves it, On Change / On Select / On Cancel are
  called with vm_call_far);
- actors_as_option.c: items taken from actors at run time (their tile, every
  one enabled), and the actor's script started as a hit of a collision group;
- dynamic_menu_system.c: items taken from variables, drawn on the overlay with
  text the script carries right after the native call;
- text_area.c: text drawn into background tiles (not delivered yet).

NGPC translation (gbvm.c):
- the table is rebuilt in C from the file the events wrote (the plugin's
  toStructArrayDataFile layout), each script named by its bank and offset
  once the scripts are assembled; the scripts it names are placed in the banks
  as if a script called them;
- far pointers are bank and offset words, as everywhere in the V3; the items
  of the current state are one pointer (ROM bank or RAM array);
- the player's HIDDEN flag is set by the scene's actor data (the GB state init
  runs before the init script, as here);
- an actor's script is looked up in a table of the current scene (the
  combined hit script of an actor with a collision group, else its interact
  script).

Refused where used: the wide world (16-bit tile positions); UI_MENU_LAST_0
("cancel on last option"), which GB Studio's own build refuses too (the plugin
writes the assembly constant into C, where it is not declared); the text areas
(not delivered yet); Jump to Menu State without any Define Menu State (GB
Studio does not link either).
"""
import re

from .compiler import CompileError

ID = "menu_scene"
SCENE_TYPE = "MENU_SCREEN"
# menu_state_system.c, actors_as_option.c, dynamic_menu_system.c, text_area.c
# (platform_callbacks.CALL_NATIVES 22..34).
NATIVES = ("setMenuState", "prepareMenuState", "invokeMenuState", "prepareActorMenuState",
           "runActorMenuScript", "runActorScript", "prepareDynamicMenuStateOptions",
           "prepareDynamicMenuState", "finishDynamicMenuState", "cancelDynamicMenuState",
           "clearTextArea", "drawTextArea", "fixTextArea")
TEXT_AREA = ("clearTextArea", "drawTextArea", "fixTextArea")
ACTOR_SCRIPTS = ("runActorMenuScript", "runActorScript")
DYNAMIC = ("prepareDynamicMenuStateOptions", "prepareDynamicMenuState", "finishDynamicMenuState",
           "cancelDynamicMenuState")
STATE = ("setMenuState", "prepareMenuState", "invokeMenuState")
ASSET = "menu_screen_states.c"
# engine/engine.json fields (constants here: no memory index).
FIELDS = ("menu_state_lock_textbox", "menu_state_lock_textbox_height")
# vm.i menu flags as the plugin writes them; UI_MENU_LAST_0 is not declared in C.
OPTIONS = {"UI_MENU_STANDARD": 0, "UI_MENU_CANCEL_B": 2}
# GB Studio MAX_ACTORS (actors_as_option.c arrays).
MAX_ACTORS = 21
# dynamic_menu_system.c arrays: 8 on the Game Boy, where a 9th non-zero slot
# (up to 18) writes past them; 18 here, so nothing else is overwritten.
DYNAMIC_SLOTS = 18
STATE_IDS = 8               # menu_state_idx[8]


def active(project):
    return ID in getattr(project, "translated", {})


def scene_types(project):
    """Scene types of the translated plugins present (scene_init, scene_collisions)."""
    return [t for entry in getattr(project, "translated", {}).values()
            for t in entry["manifest"].get("scene_types", [])]


def support(project, text):
    """None (no plugin), or what the scripts use: {"natives", "lock", "lock_h"}."""
    if not active(project):
        return None
    from .gbvm.emit import engine_field
    from .world import wide
    natives = [n for n in NATIVES if f"b_{n}" in text]
    refused = []
    if wide() and natives:
        refused.append("a game with a scene over 255 tiles (the menu cursor is placed by 8-bit tile)")
    area = [n for n in TEXT_AREA if n in natives]
    if area:
        refused.append("Prepare Text Areas / Draw Text Area (text drawn into background tiles) are not "
                       "delivered yet")
    if refused:
        raise CompileError("translated Menu Scene Type: " + "\n  ".join(refused))
    return {"natives": natives, "lock": 1 if engine_field(project, FIELDS[0]) else 0,
            "lock_h": int(engine_field(project, FIELDS[1])) & 0xFF}


def macros(cfg):
    """VM functions the natives call (gbvm.c handlers emitted as if a script used them)."""
    out = set()
    if cfg and any(n in cfg["natives"] for n in ("prepareMenuState", "invokeMenuState")):
        out.add("VM_CALL_FAR")
    if cfg and any(n in cfg["natives"] for n in DYNAMIC):
        out |= {"VM_OVERLAY_CLEAR", "VM_OVERLAY_SETPOS", "VM_OVERLAY_MOVE_TO"}
    return out


# -- the table the events wrote ---------------------------------------------------

_FAR = re.compile(r"TO_FAR_PTR_T\((\w+)\)")


def states(assets, where="menu_screen_states"):
    """[{key: text}] of menu_screen_states.c as eventToStructArray.js writes it."""
    text = (assets or {}).get(ASSET)
    if text is None:
        return []
    m = re.search(r"menu_screen_states\[\] = \{\n(.*)\n\};\n?$", text, re.S)
    if not m:
        raise CompileError(f"{where}: {ASSET} not in the plugin's layout")
    out = []
    for body in re.findall(r"^    \{\n(.*?)\n    \}", m[1], re.S | re.M):
        entry = {}
        for line in body.split(",\n"):
            pair = re.fullmatch(r"\s*\.(\w+) = (.+?)\s*", line)
            if not pair:
                raise CompileError(f"{where}: {ASSET}: unexpected line {line.strip()!r}")
            entry[pair[1]] = pair[2]
        keys = {"set_variable_id", "menu_items", "menu_items_count", "on_init", "on_select", "on_cancel",
                "on_change", "options"}
        if set(entry) != keys:
            raise CompileError(f"{where}: {ASSET}: fields {sorted(entry)}")
        out.append(entry)
    return out


def symbols(entries):
    """Script symbols the table names (placed in the banks with the others)."""
    found = []
    for e in entries:
        for key in ("menu_items", "on_init", "on_select", "on_cancel", "on_change"):
            m = _FAR.fullmatch(e[key])
            if not m:
                raise CompileError(f"{ASSET}: {key} = {e[key]!r} is not a script")
            if m[1] not in found:
                found.append(m[1])
    return found


def _options(text):
    value = 0
    for flag in re.split(r"\s*\|\s*", text.strip("()")):
        if flag == "UI_MENU_LAST_0":
            raise CompileError("Define Menu State with 'cancel on last option': the plugin writes "
                               "UI_MENU_LAST_0 into menu_screen_states.c, a constant C does not declare "
                               "(only vm.i does): GB Studio's own build stops there too")
        if flag not in OPTIONS:
            raise CompileError(f"{ASSET}: menu option {flag!r}")
        value |= OPTIONS[flag]
    return value


def table_source(entries, variables, addresses):
    """C rows of the table: variables {alias: index}, addresses {symbol: ScriptRef}."""
    rows = []
    for i, e in enumerate(entries):
        alias = e["set_variable_id"]
        if alias not in variables:
            raise CompileError(f"menu state {i}: variable {alias!r} is not a global variable (the plugin's "
                               "table is C: a local or argument does not link in GB Studio either)")
        count = int(e["menu_items_count"])
        refs = []
        for key in ("menu_items", "on_init", "on_select", "on_cancel", "on_change"):
            ref = addresses[_FAR.fullmatch(e[key])[1]]
            refs += [f"{ref.bank}u", f"{ref.address}u"]
        rows.append(f"    {{ {_options(e['options'])}u, {variables[alias]}, {count}u, {', '.join(refs)} }}")
    return rows


# -- gbvm.c ---------------------------------------------------------------------------

def vm_prototypes(cfg):
    """Before vm_call_native: the natives it dispatches to (bodies in vm_tail)."""
    return [f"static void {name}(SCRIPT_CTX *THIS);   /* Menu Scene Type (menu_scene.py) */"
            for name in cfg["natives"]]


def vm_tail(cfg, table, actor_scripts, scenes=False):
    """gbvm.c, after the runner: the plugin's state and natives.
    table: table_source rows; actor_scripts: None, or [[(bank, addr)] per actor] per scene."""
    n = cfg["natives"]
    lines = ["/* Menu Scene Type (translated: ngpcraft/menu_scene.py; MIT, Zone Booth). */",
             "#ifndef FN_ARG0", "#define FN_ARG0 (-1)", "#define FN_ARG1 (-2)", "#endif",
             "#ifndef FN_ARG2", "#define FN_ARG2 (-3)", "#endif",
             "#ifndef VM_REF_TO_PTR",
             "#define VM_REF_TO_PTR(idx) (void *)(((idx) < 0) ? THIS->stack_ptr + (idx) : script_memory + (idx))",
             "#endif",
             "#define NGC_MS_HIDDEN 0x02u      /* ACTOR_FLAG_HIDDEN */",
             "#define NGC_MS_DISABLED 0x40u    /* ACTOR_FLAG_DISABLED */",
             "void ngc_actor_set_pos(unsigned char i, unsigned short x, unsigned short y);",
             "void ngc_actor_set_flags(unsigned char i, unsigned char flags, unsigned char mask);",
             "/* engine.json fields (constants: no Engine Field Update). */",
             f"#define menu_state_lock_textbox {cfg['lock']}u",
             f"#define menu_state_lock_textbox_height {cfg['lock_h']}u",
             "/* menu_screen_t.h menu_screen_state_t: far pointers as bank and offset. */",
             "typedef struct ngc_ms_state_t {",
             "    UBYTE options;", "    INT16 set_variable_id;", "    UWORD menu_items_count;",
             "    UBYTE items_bank;", "    UWORD items;", "    UBYTE init_bank;", "    UWORD init;",
             "    UBYTE select_bank;", "    UWORD select;", "    UBYTE cancel_bank;", "    UWORD cancel;",
             "    UBYTE change_bank;", "    UWORD change;", "} ngc_ms_state_t;",
             "static ngc_ms_state_t cmst;",
             "/* cmst.menu_items: a script bank's .MENUITEM rows, or a RAM array (6 bytes per item). */",
             "static const UBYTE *ngc_ms_items;",
             "#ifndef MAX", "#define MAX(a, b) (((a) > (b)) ? (a) : (b))", "#endif",
             "#ifndef MIN", "#define MIN(a, b) (((a) < (b)) ? (a) : (b))", "#endif",
             "#ifndef INPUT_RIGHT_PRESSED",
             "#define INPUT_RIGHT_PRESSED (ngc_joy_pressed & 0x01u)",
             "#define INPUT_LEFT_PRESSED (ngc_joy_pressed & 0x02u)",
             "#define INPUT_UP_PRESSED (ngc_joy_pressed & 0x04u)",
             "#define INPUT_DOWN_PRESSED (ngc_joy_pressed & 0x08u)", "#endif",
             "#ifndef INPUT_A_PRESSED", "extern unsigned char ngc_joy_pressed;",
             "#define INPUT_A_PRESSED (ngc_joy_pressed & 0x10u)",
             "#define INPUT_B_PRESSED (ngc_joy_pressed & 0x20u)", "#endif",
             "/* menu_screen_t.h clampedMenuIndex */",
             "static UBYTE ngc_ms_clamped(INT16 index, UBYTE length)", "{",
             "    if (index < 0) return 0u;",
             "    if (index > (INT16)length - 1) return length;",
             "    return (UBYTE)(index + 1);", "}"]
    overlay = "prepareMenuState" in n
    if overlay:
        lines += ["/* ui.c show_actors_on_overlay, TRUE while a menu state runs (menu_state_system.c):",
                  " * read by ngc_sprites_commit (menu_scene.overlay_commit). */",
                  "unsigned char ngc_ms_on_overlay;", "static UBYTE ngc_ms_save_overlay;"]
    if any(x in n for x in STATE):
        if not table:
            raise CompileError("Jump to Menu State without any Define Menu State: the menu_screen_states "
                               "table does not exist (GB Studio does not link either)")
        lines += [f"static const ngc_ms_state_t menu_screen_states[{len(table)}] = {{", ",\n".join(table), "};",
                  f"static UWORD menu_state_idx[{STATE_IDS}];"]
    if "setMenuState" in n:
        lines += ["/* NGPC: an id over 8 writes past menu_state_idx on the Game Boy; ignored here. */",
                  "static void setMenuState(SCRIPT_CTX *THIS)", "{",
                  "    UWORD menu_id = *(UWORD *)VM_REF_TO_PTR(FN_ARG1);",
                  "    UWORD state_id = (UWORD)(*(UWORD *)VM_REF_TO_PTR(FN_ARG0) - 1u);",
                  f"    if (state_id < {STATE_IDS}u) menu_state_idx[state_id] = menu_id;", "}"]
    if "prepareMenuState" in n:
        lines += ["static void prepareMenuState(SCRIPT_CTX *THIS)", "{",
                  "    UWORD state_id = (UWORD)(*(UWORD *)VM_REF_TO_PTR(FN_ARG0) - 1u);",
                  f"    UWORD menu_id = (state_id < {STATE_IDS}u) ? menu_state_idx[state_id] : 0u;",
                  f"    if (menu_id >= {len(table)}u) menu_id = 0u;   /* NGPC: past the table on the Game Boy */",
                  "    cmst = menu_screen_states[menu_id];",
                  "    ngc_ms_items = ngc_banks[cmst.items_bank] + cmst.items;",
                  "    ngc_ms_save_overlay = ngc_ms_on_overlay;",
                  "    ngc_ms_on_overlay = 1u;   /* show_actors_on_overlay = TRUE */",
                  "    vm_call_far(THIS, cmst.init_bank, (UBYTE *)(ngc_banks[cmst.init_bank] + cmst.init));", "}"]
    if "invokeMenuState" in n:
        lines += ["static void invokeMenuState(SCRIPT_CTX *THIS)", "{",
                  "    INT16 menu_status_id;", "    UBYTE *status;", "    INT16 *set_variable;",
                  "    UWORD id;", "    const UBYTE *item;", "    UBYTE x;",
                  "    ngc_actor_set_flags(0u, 0u, NGC_MS_HIDDEN);",
                  "    menu_status_id = *(INT16 *)VM_REF_TO_PTR(FN_ARG0);",
                  "    /* menu_screen_status_e: SDCC gives an enum of values 0..3 one byte (newEnumType);",
                  "     * the status is the low byte of the script's local, little-endian on both. */",
                  "    status = (UBYTE *)VM_REF_TO_PTR(menu_status_id);",
                  "    set_variable = (INT16 *)VM_REF_TO_PTR(cmst.set_variable_id);",
                  "    /* MAX(1, MIN(count, *set_variable)): unsigned, as SDCC compares them */",
                  "    id = MIN(cmst.menu_items_count, (UWORD)*set_variable);",
                  "    if (id < 1u) id = 1u;",
                  "    item = ngc_ms_items + (UWORD)(id - 1u) * 6u;",
                  "    ngc_actor_set_pos(0u, (UWORD)item[0] << 8, (UWORD)item[1] << 8);   /* TILE_TO_SUBPX */",
                  "    if (INPUT_UP_PRESSED) {",
                  "        if (item[4] > 0u) { *set_variable = item[4]; *status = 2u; }",
                  "    } else if (INPUT_DOWN_PRESSED) {",
                  "        if (item[5] > 0u) { *set_variable = item[5]; *status = 2u; }",
                  "    } else if (INPUT_LEFT_PRESSED) {",
                  "        if (item[2] > 0u) { *set_variable = item[2]; *status = 2u; }",
                  "        else { *set_variable = 1; *status = 2u; }",
                  "    } else if (INPUT_RIGHT_PRESSED) {",
                  "        if (item[3] > 0u) { *set_variable = item[3]; *status = 2u; }",
                  "    } else if (INPUT_A_PRESSED) {",
                  "        if (((UWORD)*set_variable == cmst.menu_items_count) && (cmst.options & 1u)) *status = 1u;",
                  "        else *status = 3u;",
                  "    } else if (INPUT_B_PRESSED && (cmst.options & 2u)) {",
                  "        *status = 1u;",
                  "    } else {", "        *status = 0u;", "    }",
                  "    x = (UBYTE)*status;",
                  "    if (x == 2u) {   /* CHOICE_CHANGED */",
                  "        vm_call_far(THIS, cmst.change_bank, (UBYTE *)(ngc_banks[cmst.change_bank] + cmst.change));",
                  "        *status = 0u;",
                  "    } else if (x == 3u) {   /* CHOICE_SELECTED */",
                  "        vm_call_far(THIS, cmst.select_bank, (UBYTE *)(ngc_banks[cmst.select_bank] + cmst.select));",
                  "        ngc_actor_set_flags(0u, NGC_MS_HIDDEN, NGC_MS_HIDDEN);",
                  *(["        ngc_ms_on_overlay = ngc_ms_save_overlay;"] if overlay else []),
                  "    } else if (x == 1u) {   /* CHOICE_CANCELLED */",
                  "        vm_call_far(THIS, cmst.cancel_bank, (UBYTE *)(ngc_banks[cmst.cancel_bank] + cmst.cancel));",
                  "        ngc_actor_set_flags(0u, NGC_MS_HIDDEN, NGC_MS_HIDDEN);",
                  *(["        ngc_ms_on_overlay = ngc_ms_save_overlay;"] if overlay else []), "    }", "}"]
    if "prepareActorMenuState" in n or any(x in n for x in ACTOR_SCRIPTS):
        lines += [f"static UBYTE actor_menu_options[{MAX_ACTORS * 6}];",
                  f"static UBYTE actor_menu_actors[{MAX_ACTORS}];"]
    if "prepareActorMenuState" in n:
        lines += ["unsigned char ngc_actor_menu_cell(unsigned char i, unsigned char *x, unsigned char *y);",
                  "/* NGPC: more than MAX_ACTORS actors writes past the arrays on the Game Boy; ignored here. */",
                  "static void prepareActorMenuState(SCRIPT_CTX *THIS)", "{",
                  "    UWORD menu_actors_length = *(UWORD *)VM_REF_TO_PTR(FN_ARG0);",
                  "    UWORD active_actor_count = menu_actors_length;",
                  "    UBYTE i;", "    UBYTE k = 0u;", "    UBYTE actor_id;", "    UBYTE x;", "    UBYTE y;",
                  "    UBYTE *o;",
                  "    for (i = 0u; i < menu_actors_length; i++) {",
                  "        actor_id = (UBYTE)*(UWORD *)VM_REF_TO_PTR(FN_ARG1 - (INT16)i);",
                  f"        if (k >= {MAX_ACTORS}u) break;",
                  "        actor_menu_actors[k] = actor_id;",
                  "        if (ngc_actor_menu_cell(actor_id, &x, &y) & NGC_MS_DISABLED) {",
                  "            active_actor_count--;", "            continue;", "        }",
                  "        o = actor_menu_options + (UWORD)k * 6u;",
                  "        o[0] = (UBYTE)(x - 1u);", "        o[1] = y;", "        k++;", "    }",
                  "    for (i = 0u; i < active_actor_count && i < k; i++) {",
                  "        o = actor_menu_options + (UWORD)i * 6u;",
                  "        o[2] = 1u;", "        o[3] = (UBYTE)active_actor_count;",
                  "        o[4] = ngc_ms_clamped((INT16)i - 1, (UBYTE)active_actor_count);",
                  "        o[5] = ngc_ms_clamped((INT16)i + 1, (UBYTE)active_actor_count);", "    }",
                  "    ngc_ms_items = actor_menu_options;",
                  "    cmst.menu_items_count = active_actor_count;", "}"]
    if any(x in n for x in ACTOR_SCRIPTS):
        if actor_scripts is None:
            raise CompileError("Run Actor Script (Menu Scene Type): no actor script table (internal)")
        flat, base = [], []
        for per_scene in actor_scripts:
            base.append(len(flat) // 2)
            for bank, addr in per_scene:
                flat += [bank, addr]
        if not flat:
            flat = [0xFFFF, 0]
        lines += ["/* actor_t.script of each actor of each scene (bank, offset; bank 0xFFFF = none):",
                  " * the combined hit script of an actor with a collision group, else its interact script. */",
                  f"static const UWORD ngc_ms_actor_script[{len(flat)}] = {{ {', '.join(f'{v}u' for v in flat)} }};",
                  f"static const UWORD ngc_ms_actor_base[{len(base)}] = {{ {', '.join(f'{v}u' for v in base)} }};",
                  *(["extern unsigned char ngc_scene;"] if scenes else []),
                  "/* script_execute(actor->script.bank, actor->script.ptr, lock, 1, collision_group).",
                  " * NGPC: an actor without a script starts nothing and its lock reads as finished (the Game",
                  " * Boy hands script_execute a null pointer: the lock is never written, VM_JOIN waits on",
                  " * whatever the local holds). */",
                  "static void ngc_ms_run_actor(UBYTE actor, UWORD *lock, UWORD group)", "{",
                  "    const UWORD *s;", "    SCRIPT_CTX *ctx;",
                  f"    s = ngc_ms_actor_script + ((UWORD)(ngc_ms_actor_base[{'ngc_scene' if scenes else '0'}] + actor) << 1);",
                  "    if (s[0] == 0xFFFFu) { if (lock) *lock = SCRIPT_TERMINATED; return; }",
                  "    ctx = script_execute((UBYTE)s[0], (UBYTE *)(ngc_banks[s[0]] + s[1]), lock, 0u);",
                  "    if (ctx) *(ctx->stack_ptr++) = group;", "}"]
    if "runActorMenuScript" in n:
        lines += ["static void runActorMenuScript(SCRIPT_CTX *THIS)", "{",
                  "    UWORD set_var = *(UWORD *)VM_REF_TO_PTR(cmst.set_variable_id);",
                  "    INT16 lock_var = *(INT16 *)VM_REF_TO_PTR(FN_ARG1);",
                  "    UWORD *lock = (UWORD *)VM_REF_TO_PTR(lock_var);",
                  "    UWORD collision_group = *(UWORD *)VM_REF_TO_PTR(FN_ARG0);",
                  f"    ngc_ms_run_actor(actor_menu_actors[(UBYTE)(set_var - 1u) % {MAX_ACTORS}u], lock, collision_group);",
                  "}"]
    if "runActorScript" in n:
        lines += ["static void runActorScript(SCRIPT_CTX *THIS)", "{",
                  "    INT16 lock_var = *(INT16 *)VM_REF_TO_PTR(FN_ARG2);",
                  "    UWORD collision_group = *(UWORD *)VM_REF_TO_PTR(FN_ARG1);",
                  "    UWORD actor_id = *(UWORD *)VM_REF_TO_PTR(FN_ARG0);",
                  "    UWORD *lock = (UWORD *)VM_REF_TO_PTR(lock_var);",
                  "    ngc_ms_run_actor((UBYTE)actor_id, lock, collision_group);", "}"]
    if any(x in n for x in DYNAMIC):
        lines += [f"static INT16 dynamic_menu_options[{DYNAMIC_SLOTS}];",
                  f"static UBYTE dynamic_menu_items[{DYNAMIC_SLOTS * 6}];"]
    if "prepareDynamicMenuStateOptions" in n:
        lines += ["static void prepareDynamicMenuStateOptions(SCRIPT_CTX *THIS)", "{",
                  "    UWORD count = *(UWORD *)VM_REF_TO_PTR(FN_ARG0);",
                  "    UBYTE option_count = 0u;", "    UBYTE i;", "    INT16 slot;", "    UBYTE *o;",
                  "    for (i = 0u; i < count; i++) {",
                  "        slot = *(INT16 *)VM_REF_TO_PTR(FN_ARG1 - (INT16)i);",
                  "        if (slot == 0) continue;",
                  f"        if (option_count >= {DYNAMIC_SLOTS}u) break;",
                  "        dynamic_menu_options[option_count] = slot;", "        option_count++;", "    }",
                  "    for (i = 0u; i < option_count; i++) {",
                  "        o = dynamic_menu_items + (UWORD)i * 6u;",
                  "        o[0] = 1u;",
                  "        o[1] = (UBYTE)((15u - (menu_state_lock_textbox ? menu_state_lock_textbox_height : option_count)) + i + 2u);",
                  "        o[4] = ngc_ms_clamped((INT16)i - 1, option_count);",
                  "        o[5] = ngc_ms_clamped((INT16)i + 1, option_count);",
                  "        o[2] = 0u;", "        o[3] = option_count;", "    }",
                  "    ngc_ms_items = dynamic_menu_items;",
                  "    cmst.menu_items_count = option_count;",
                  "    if (menu_state_lock_textbox) {",
                  "        vm_overlay_clear(THIS, 0u, 0u, 20u, (UBYTE)(menu_state_lock_textbox_height + 2u), TRUE, UI_DRAW_FRAME);",
                  "        vm_overlay_setpos(THIS, 0u, (UBYTE)(16u - menu_state_lock_textbox_height));",
                  "    } else {",
                  "        vm_overlay_clear(THIS, 0u, 0u, 20u, (UBYTE)(option_count + 2u), TRUE, UI_DRAW_FRAME);",
                  "        vm_overlay_setpos(THIS, 0u, 18u);", "    }", "}"]
    if "prepareDynamicMenuState" in n:
        lines += ["/* The script carries `count` strings of `longest` bytes after the call. */",
                  "static void prepareDynamicMenuState(SCRIPT_CTX *THIS)", "{",
                  "    UWORD count = *(UWORD *)VM_REF_TO_PTR(FN_ARG1);",
                  "    UWORD longest = *(UWORD *)VM_REF_TO_PTR(FN_ARG0);",
                  "    const UBYTE *text = THIS->PC;", "    unsigned char *d = ui_text_data;",
                  "    const UBYTE *s;", "    UWORD k;", "    UBYTE i;",
                  "    *d++ = 1u;", "    *d++ = 1u;",
                  "    for (i = 0u; i < cmst.menu_items_count; i++) {",
                  "        *d++ = 3u;", "        *d++ = 3u;", "        *d++ = (unsigned char)(i + 2u);",
                  "        s = text + (UWORD)(dynamic_menu_options[i] - 1) * longest;",
                  "        for (k = 0u; k < longest; k++) d[k] = s[k];   /* MemcpyBanked */",
                  "        d += longest - 1u;", "    }",
                  "    if (!menu_state_lock_textbox)",
                  "        vm_overlay_move_to(THIS, 0u, (UBYTE)(16u - cmst.menu_items_count), UI_IN_SPEED);",
                  "    THIS->PC += count * longest;", "}"]
    if "finishDynamicMenuState" in n:
        lines += ["static void finishDynamicMenuState(SCRIPT_CTX *THIS)", "{",
                  "    INT16 variable = *(INT16 *)VM_REF_TO_PTR(FN_ARG0);",
                  "    INT16 *choice = (INT16 *)VM_REF_TO_PTR(variable);",
                  f"    *choice = dynamic_menu_options[(UBYTE)(*choice - 1) % {DYNAMIC_SLOTS}u];",
                  "    if (menu_state_lock_textbox)",
                  "        vm_overlay_clear(THIS, 0u, 0u, 20u, (UBYTE)(menu_state_lock_textbox_height + 2u), TRUE, UI_DRAW_FRAME);",
                  "    else",
                  "        vm_overlay_move_to(THIS, 0u, 18u, UI_OUT_SPEED);", "}"]
    if "cancelDynamicMenuState" in n:
        lines += ["static void cancelDynamicMenuState(SCRIPT_CTX *THIS)", "{",
                  "    if (menu_state_lock_textbox)",
                  "        vm_overlay_clear(THIS, 0u, 0u, 20u, (UBYTE)(menu_state_lock_textbox_height + 2u), TRUE, UI_DRAW_FRAME);",
                  "    else",
                  "        vm_overlay_move_to(THIS, 0u, 18u, UI_OUT_SPEED);", "}"]
    # GBVM's statics start at zero (the Game Boy start-up clears .bss); a console
    # powers on with random RAM. Called by ngc_vm_start (emit.py).
    lines += ["static void ngc_ms_boot(void)", "{",
              *([f"    UBYTE i;", f"    for (i = 0u; i < {STATE_IDS}u; ++i) menu_state_idx[i] = 0u;"]
                if any(x in n for x in STATE) else []),
              *(["    ngc_ms_on_overlay = 0u;", "    ngc_ms_save_overlay = 0u;"] if overlay else []), "}"]
    return lines


def overlay_commit(sprites_c, where):
    """scene_sprites.c: while ngc_ms_on_overlay is set (show_actors_on_overlay), the sprites
    between the planes (PR.C = 10: under the text box of the front plane, as GBVM hides actors on
    the window's lines) are copied in front of both planes (PR.C = 11): GBVM then draws the actors
    over the window, the menu cursor first. A GB priority sprite (PR.C = 01) stays behind."""
    old = "void ngc_sprites_commit(void)\n{"
    if sprites_c.count(old) != 1:
        raise CompileError(f"{where}: Menu Scene Type: ngc_sprites_commit changed (internal)")
    return sprites_c.replace(old, "static void ngc_ms_sprites_commit(void)\n{") + "\n".join([
        "", "/* Menu Scene Type (menu_scene.overlay_commit): show_actors_on_overlay. */",
        "extern unsigned char ngc_ms_on_overlay;",
        "void ngc_sprites_commit(void)", "{",
        "    volatile unsigned char *a;", "    unsigned char i;",
        "    ngc_ms_sprites_commit();",
        "    if (!ngc_ms_on_overlay) return;",
        "    a = (volatile unsigned char *)0x8801;",
        "    for (i = (unsigned char)ngc_soam_count; i != 0u; --i, a += 4)",
        "        if ((*a & 0x18u) == 0x10u) *a |= 0x08u;", "}", ""])


def actor_cell_source(bounds_name, bounds=None):
    """scene_actors.c: an actor's tile (pos + bounds left/top, SUBPX_TO_TILE) and its flags."""
    lines = []
    if bounds is not None:
        from .background_rom import c_array
        c_array(lines, bounds_name, [v for box in bounds for v in box], "short")
    lines += ["/* Menu Scene Type actors_as_option.c: SUBPX_TO_TILE(pos + bounds.left/top), flags. */",
              "unsigned char ngc_actor_menu_cell(unsigned char i, unsigned char *x, unsigned char *y)", "{",
              f"    const short *b = {bounds_name} + ((unsigned short)i << 2);",
              "    *x = (unsigned char)((unsigned short)(act_x[i] + b[0]) >> 8);",
              "    *y = (unsigned char)((unsigned short)(act_y[i] + b[2]) >> 8);",
              "    return act_flags[i];", "}"]
    return lines


def public_symbols(cfg):
    return ((["ngc_actor_menu_cell"] if cfg and "prepareActorMenuState" in cfg["natives"] else []) +
            (["ngc_ms_on_overlay"] if cfg and "prepareMenuState" in cfg["natives"] else []))
