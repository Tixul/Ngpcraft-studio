"""Translated engine plugin: Shmup Reloaded (Shin, gbstudiolab.neocities.org).

The plugin replaces GB Studio's states/shmup.c with its own Shoot 'Em Up (8-way
movement, scrolling by a screen position shooter_pos, a fixed 16x16 player box
for tiles, triggers met at the screen edge, no A-button interaction) and edits
core/trigger.c: trigger_activate_at no longer re-runs a trigger until ANOTHER
trigger is hit (it remembers last_trigger, not the last tile). In GB Studio
4.1.2 only the plugin's shmup.c calls trigger_activate_at, so that edit is
translated inside the shmup unit (scene_genres.py, sr_trigger_activate_at).

Written for GB Studio 4.1.2 (engine.json 4.2.0-e1); GB Studio 4.3.2 no longer
builds it. Decision of 2026-10-10 (docs/PLAN_PLUGINS_TRADUITS.md): what the
plugin changes is ported onto the V3 core (GB Studio 4.3.2), in an optional unit.
The change is the whole file, vendored as translate_platformer_plus.py vendors
Platformer+: C89 hoisting, then the listed adaptations. The plugin's code keeps
its 4.1.2 units through a view of the player (SR_PRELUDE), as Platformer+:
- 4.1.2 counts 16 subpixels per pixel, 4.3.2 counts 32: 4.1.2 position = 4.3.2
  position >> 1 (point16_t: int16_t, so the view is signed);
- the 4.1.2 -> 4.2 project migration keeps collision boxes in pixels from the
  same origin (410to420.ts migrateFrom420r3To420r4: boundsY = 8 - y - h, and
  4.1.2 compileBounds: top = 8 - (y + h)): the plugin's pixel box constants
  (x 0..15, y -8..7) stay as written;
- speeds: GB Studio 4.1.2 compiles move_speed = moveSpeed * 16 and the scroll
  speed field defaults to 16; 4.3.2 compiles moveSpeed * 32 and defaults the
  field to 32. In the 4.1.2 view both are the 4.3.2 values >> 1.
The camera is GB Studio's in both versions (locked, dead zone 0): 4.3.2
camera_x = 2 x 4.1.3 camera_x for the same player and camera_offset_x.

Source: Shin's gbs-plugins (WTFPL), "Shmup Reloaded (4.1.2)" v1.2.

  python -B -m tools.translate_shmup_reloaded write|check --plugin <plugin dir>
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.extract_gbvm_model import write_json  # noqa: E402
from tools.extract_platform import file_scope_names, hoist_c89, public_variables  # noqa: E402

OUT = ROOT / "ngpcraft" / "plugins_translated" / "shmup_reloaded"
SOURCE = "engine/src/states/shmup.c"
TRIGGER = "engine/src/core/trigger.c"
CORE_RUNTIME = ROOT / "ngpcraft" / "runtime" / "shmup_runtime.json"
UPSTREAM = {"repository": "Shin's gbs-plugins (https://gbstudiolab.neocities.org/)",
            "commit": "v1.2", "path": "Shmup Reloaded (4.1.2) v1.2, 2024-09-28",
            "license": "WTFPL", "copyright": "Shin (attribution appreciated: https://gbstudiolab.neocities.org/)",
            "engine_of_origin": "GB Studio 4.1.2 (engine 4.2.0-e1)"}
LICENSE = """Shmup Reloaded, by Shin - https://gbstudiolab.neocities.org/

Shin's GB Studio plugins are licensed under the WTFPL:

            DO WHAT THE FUCK YOU WANT TO PUBLIC LICENSE
                    Version 2, December 2004

 Everyone is permitted to copy and distribute verbatim or modified
 copies of this license document, and changing it is allowed as long
 as the name is changed.

            DO WHAT THE FUCK YOU WANT TO PUBLIC LICENSE
   TERMS AND CONDITIONS FOR COPYING, DISTRIBUTION AND MODIFICATION

  0. You just DO WHAT THE FUCK YOU WANT TO.

Attribution to Shin or https://gbstudiolab.neocities.org/ in credits is
appreciated, but not necessary.
"""
# The plugin's trigger.c, as 4.1.2 trigger.c plus this change (checked by `check`).
TRIGGER_CHANGE = ("trigger_activate_at: hit_trigger = trigger_at_tile(tx, ty) first; returns FALSE when "
                  "hit_trigger == last_trigger (not when the tile is unchanged); last_trigger = hit_trigger "
                  "only when a trigger is hit; last_trigger_tx/ty no longer written. In GB Studio 4.1.2 only "
                  "the plugin's shmup.c calls trigger_activate_at: translated in the shmup unit "
                  "(scene_genres.py sr_trigger_activate_at, trigger_at_tile's (tx + 1) >= x test kept)")

VIEW = ("4.1.2 view of the player (SR_PRELUDE): position >> 1 (16 subpixels per pixel, int16_t "
        "point16_t), written back once per update")
SPEED = ("4.1.2 move_speed = moveSpeed * 16, 4.3.2 = moveSpeed * 32 (generateGBVMData compileSceneActors): "
         "the 4.1.2 view moves by the 4.3.2 speed >> 1")
SCROLL = ("engine field shooter_scroll_speed: 4.1.2 default 16, 4.3.2 default 32 (engine.json), both 1 px "
          "per frame: the 4.1.2 view scrolls by the 4.3.2 value >> 1")
U8 = ("UBYTE is 8-bit on the Game Boy and the plugin relies on it (a tile index wraps at 256, the loop "
      "`tile_start != tile_end` with it); scene_platform.PRELUDE's UBYTE is 16-bit: SR_U8 truncates")
HOOK = ("scene engine hook (scene_genres.py), as for GB Studio's shmup.c; trigger_activate_at with the "
        "plugin's trigger.c, ported as sr_trigger_activate_at")
ACTOR = "scene engine actors are indexes in the actor arrays, not actor_t pointers: 255 is GBVM's NULL"
HELPER = "GB Studio 4.1.2 actor.c helper ported on the 4.1.2 view (SR_PRELUDE)"
LOCAL = "file-local function: entered through ngc_shmup_init/update (scene_genres.py)"
CC900 = ("cc900 folds (constant - constant) << n on 8 bits ((80 - 8) << 4 = -128, measured 2026-12-12, "
         "tools/translate_shmup_reloaded.py): the plugin's int constants are typed short, SDCC's 16-bit int, "
         "which cc900 folds on 16 bits and still compares signed")
FIELD = ("engine field (4.3.2 engine.json SHMUP fields kept): set at boot by script_engine_init, as the "
         "plugin's `= 16` initializer is overwritten there in GB Studio 4.1.2")

# After hoisting, in this order: (old, new, count, reason). None: any count.
ADAPTATIONS = (
    ("#define TILE 8", "#define TILE ((short)8)", 1, CC900),
    ("SCREEN_WIDTH_HALF", "SR_SCREEN_WIDTH_HALF", None, CC900),
    ("SCREEN_HEIGHT_HALF", "SR_SCREEN_HEIGHT_HALF", None, CC900),
    ("UINT8 shooter_scroll_speed = 16;", "UBYTE shooter_scroll_speed;", 1, FIELD),
    ("direction_e shooter_direction;", "UBYTE shooter_direction;", 1,
     "direction_e is GBVM's direction enum held in a UBYTE (DIR_DOWN..DIR_NONE)"),
    ("void shmup_init(void)", "static void shmup_init(void)", 1, LOCAL),
    ("void shmup_update(void)", "static void shmup_update(void)", 1, LOCAL),
    ("actor_t *hit_actor;", "unsigned char hit_actor;", 1, ACTOR),
    ("    point16_t new_pos;", "    WORD new_pos_x;\n    WORD new_pos_y;", 1,
     "point16_t (int16_t x, y) as two locals of the 4.1.2 view"),
    ("point_translate_angle(&new_pos, angle, PLAYER.move_speed);",
     "SR_TRANSLATE_ANGLE(new_pos_x, new_pos_y, angle, SR_MOVE_SPEED);", 1,
     "GB Studio 4.1.2 math.h point_translate_angle: x += (SIN(a) * speed) >> 7, y -= (COS(a) * speed) >> 7 "
     "(int products, 16-bit on SDCC), on the 4.1.2 view; " + SPEED),
    ("new_pos.x", "new_pos_x", None, "point16_t as two locals of the 4.1.2 view"),
    ("new_pos.y", "new_pos_y", None, "point16_t as two locals of the 4.1.2 view"),
    ("+= shooter_scroll_speed;", "+= SR_SCROLL_SPEED;", 4, SCROLL),
    ("-= shooter_scroll_speed;", "-= SR_SCROLL_SPEED;", 4, SCROLL),
    ("hit_actor = NULL;", "hit_actor = 255u;", 1, ACTOR),
    ("hit_actor = actor_overlapping_player(FALSE);", "hit_actor = sr_overlap_player();", 1, HELPER),
    ("hit_actor != NULL && hit_actor->collision_group", "hit_actor != 255u && act_collision_group[hit_actor]", 1,
     ACTOR),
    ("player_register_collision_with(hit_actor);", "NGC_PLAYER_COLLISION(hit_actor);", 1, HOOK),
    ("trigger_activate_at(", "SR_TRIGGER_ACTIVATE_AT(", 4, HOOK),
    ("(UBYTE)(tile_y + 1)", "SR_U8(tile_y + 1)", 1, U8),
    ("tile_start++;", "tile_start = SR_U8(tile_start + 1);", 4, U8),
    ("actor_set_dir(&PLAYER,", "actor_set_dir(0u,", 4, "scene engine actor arrays: actor 0 is the player"),
    ("actor_set_anim_idle(&PLAYER);", "actor_set_anim_idle(0u);", 1, "scene engine actor arrays: actor 0 is the player"),
    ("PLAYER.pos.x", "pp_x", None, VIEW),
    ("PLAYER.pos.y", "pp_y", None, VIEW),
    ("PLAYER.dir", "act_dir[0]", 1, "scene engine actor arrays: actor 0 is the player"),
)
# Assignments to the plugin's UBYTE tile indexes: SR_U8(...) around the value (U8).
U8_TARGETS = ("tile_start", "tile_end", "tile_x", "tile_y")

SR_PRELUDE = r"""/* Shmup Reloaded translated (ngpcraft/plugins_translated/shmup_reloaded, WTFPL, Shin,
 * gbstudiolab.neocities.org): its shmup.c keeps GB Studio 4.1.2 units.
 * View of the player: 4.1.2 position = 4.3.2 position >> 1 (16 subpixels per pixel,
 * int16_t); speeds in 4.1.2 units = 4.3.2 values >> 1. Written back after each call. */
#define TILE_SIZE_PX 8
#define ACTOR_FLAG_COLLISION 0x08
#ifndef INPUT_RECENT_LEFT
extern unsigned char ngc_recent_joy;      /* scene_input: input.c recent_joy */
#define INPUT_RECENT_LEFT ((ngc_recent_joy & J_LEFT) || (!ngc_recent_joy && (ngc_joy & J_LEFT)))
#define INPUT_RECENT_RIGHT ((ngc_recent_joy & J_RIGHT) || (!ngc_recent_joy && (ngc_joy & J_RIGHT)))
#define INPUT_RECENT_UP ((ngc_recent_joy & J_UP) || (!ngc_recent_joy && (ngc_joy & J_UP)))
#define INPUT_RECENT_DOWN ((ngc_recent_joy & J_DOWN) || (!ngc_recent_joy && (ngc_joy & J_DOWN)))
#endif
#define SR_U8(v) ((UBYTE)(unsigned char)(v))
/* SDCC int constants, typed: cc900 folds (80 - 8) << 4 on 8 bits otherwise. */
#define SR_SCREEN_WIDTH_HALF ((short)SCREEN_WIDTH_HALF)
#define SR_SCREEN_HEIGHT_HALF ((short)SCREEN_HEIGHT_HALF)
#define SR_MOVE_SPEED ((UBYTE)(act_speed[0] >> 1))
#define SR_SCROLL_SPEED ((UBYTE)(shooter_scroll_speed >> 1))
/* GB Studio 4.1.2 image_width / image_height: the scene in pixels (UINT16). */
#define image_width ((UWORD)(NGC_COLL_W << 3))
#define image_height ((UWORD)(NGC_COLL_H << 3))
/* math.h 4.1.2 point_translate_angle on SDCC: int8 * uint8 as a 16-bit int, >> 7. */
#define SR_TRANSLATE_ANGLE(x, y, a, speed) do { \
    (x) += (WORD)((short)((short)SIN(a) * (short)(speed)) >> 7); \
    (y) -= (WORD)((short)((short)COS(a) * (short)(speed)) >> 7); } while (0)
static WORD pp_x;
static WORD pp_y;
static WORD pp_x_in;
static WORD pp_y_in;
/* The 4.1.2 values last written: an int16_t position (-2048..2047 px) does not fit the
 * 4.3.2 UWORD once doubled (-1 px and 2047 px are both 65504): the view keeps its own
 * value and reads act_x/act_y again only when something else moved the player. */
static WORD pp_x_out;
static WORD pp_y_out;
#define SR_FLOOR32(v) ((WORD)(((short)(v) >= 0) ? ((short)(v) >> 5) : -(((short)-(v) + 31) >> 5)))
#define SR_AX(i) ((WORD)(act_x[i] >> 1))
#define SR_AY(i) ((WORD)(act_y[i] >> 1))
#define SR_AB(i, k) SR_FLOOR32(act_bounds[((unsigned short)(i) << 2) + (k)])
static void sr_view_reset(void)
{
    pp_x_out = SR_AX(0);
    pp_y_out = SR_AY(0);
}
static void sr_sync_in(void)
{
    if (act_x[0] != (unsigned short)((UWORD)pp_x_out << 1)) pp_x_out = SR_AX(0);
    if (act_y[0] != (unsigned short)((UWORD)pp_y_out << 1)) pp_y_out = SR_AY(0);
    pp_x = pp_x_in = pp_x_out;
    pp_y = pp_y_in = pp_y_out;
}
static void sr_sync_out(void)
{
    if (pp_x != pp_x_in) act_x[0] = (unsigned short)((UWORD)pp_x << 1);
    if (pp_y != pp_y_in) act_y[0] = (unsigned short)((UWORD)pp_y << 1);
    pp_x_out = pp_x;
    pp_y_out = pp_y;
}
/* collision.h 4.1.2 bb_intersects, pixels: (pos >> 4) + bounds on both boxes. */
static UBYTE sr_intersects(unsigned char i)
{
    WORD bx = (WORD)(SR_AX(i) >> 4);
    WORD by = (WORD)(SR_AY(i) >> 4);
    if (bx + SR_AB(i, 0u) > (pp_x >> 4) + SR_AB(0, 1u) || bx + SR_AB(i, 1u) < (pp_x >> 4) + SR_AB(0, 0u)) return FALSE;
    if (by + SR_AB(i, 2u) > (pp_y >> 4) + SR_AB(0, 3u) || by + SR_AB(i, 3u) < (pp_y >> 4) + SR_AB(0, 2u)) return FALSE;
    return TRUE;
}
/* actor.c 4.1.2 actor_overlapping_player(FALSE): from PLAYER.prev, collision enabled only. */
static unsigned char sr_overlap_player(void)
{
    unsigned char i = act_prev[0];
    while (i != 255u) {
        if ((act_flags[i] & ACTOR_FLAG_COLLISION) && sr_intersects(i)) return i;
        i = act_prev[i];
    }
    return 255u;
}
"""


def norm_sha(data):
    """SHA-256 of a text file with CRLF read as LF (a checkout's line endings are not a change)."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def engine_files(plugin):
    base = Path(plugin)
    return {p.relative_to(base).as_posix(): norm_sha(p.read_bytes())
            for p in sorted((base / "engine").rglob("*")) if p.is_file()}


def replace(text, table, applied):
    for old, new, count, reason in table:
        found = text.count(old)
        if (count is not None and found != count) or found == 0:
            raise SystemExit(f"adaptation {old[:60]!r}: expected {count}, found {found}")
        text = text.replace(old, new)
        applied.append({"old": old, "new": new, "count": found, "reason": reason})
    return text


def wrap_u8(text, applied):
    """`tile_x = <expr>;` -> `tile_x = SR_U8(<expr>);` for the plugin's UBYTE tile indexes."""
    total = 0
    for name in U8_TARGETS:
        text, n = re.subn(r"^(\s*" + name + r")\s*=(?!\s*SR_U8\()\s*(.+);$", r"\1 = SR_U8(\2);", text, flags=re.M)
        total += n
    if total != 8:
        raise SystemExit(f"UBYTE tile assignments: expected 8, found {total}")
    applied.append({"old": "<tile index> = <expr>;", "new": "<tile index> = SR_U8(<expr>);", "count": total,
                    "reason": U8})
    return text


def check_trigger(plugin):
    """The plugin's trigger.c must be the one translated (TRIGGER_CHANGE)."""
    text = (Path(plugin) / TRIGGER).read_text(encoding="utf-8").replace("\r\n", "\n")
    expected = ("\thit_trigger = trigger_at_tile(tx, ty);\n\n    // Don't reactivate trigger if not changed tile\n"
                "    if (!force && (last_trigger == hit_trigger)) {\n        return FALSE;\n    }\n\n"
                "    if (hit_trigger != NO_TRIGGER_COLLISON) {\n\t\tlast_trigger = hit_trigger;\n"
                "        trigger_interact(hit_trigger);\n        return TRUE;\n    }")
    at_tile = "if ((tx_a + 1) >= tx_b && tx_a <= tx_c && ty_a >= ty_b && ty_a <= ty_c) {"
    if expected not in text or at_tile not in text:
        raise SystemExit("trigger.c of the plugin is not the translated one")


def core_fields():
    data = json.loads(CORE_RUNTIME.read_text(encoding="utf-8"))
    return data["fields"], data["consts"]


def extract(plugin):
    check_trigger(plugin)
    raw = (Path(plugin) / SOURCE).read_text(encoding="utf-8").replace("\r\n", "\n")
    applied = []
    text = re.sub(r"^#(?:include|pragma).*\n", "", raw, flags=re.M)
    text = re.sub(r"\s+(?:OLDCALL\s+)?(?:BANKED|NONBANKED)\b", "", text)
    text, hoisted = hoist_c89(text, file_scope_names(text), rename_conflicts=True)
    text, n = re.subn(r"^((?:static )?void \w+\(void\))\s*\{[ \t]*$", r"\1\n{", text, flags=re.M)
    applied.append({"old": "<function header>{", "new": "<function header>\\n{", "count": n,
                    "reason": "one function header form, the one scene_link.py parses"})
    text = replace(text, ADAPTATIONS, applied)
    text = wrap_u8(text, applied)
    bare = re.sub(r"//.*", "", re.sub(r"/\*.*?\*/", "", text, flags=re.S))      # code only
    leftover = sorted(set(re.findall(r"\w+->\w+|PLAYER\.\w+|&PLAYER|\bactor_t\b|\bscript_execute\b|"
                                     r"\bpoint16_t\b|\bnew_pos\.\w+|\btrigger_activate_at\b", bare)))
    fields, consts = core_fields()
    names = sorted(file_scope_names(text) | set(public_variables(text)))
    return {"plugin": "Shmup Reloaded", "upstream": UPSTREAM, "engine_version": "4.2.0-e1",
            "source": SOURCE, "source_sha256": norm_sha(raw.encode("utf-8")),
            "trigger_source": TRIGGER, "trigger_change": TRIGGER_CHANGE,
            "license": LICENSE, "fields": fields, "consts": consts,
            "public_variables": public_variables(text), "boot_clear": names,
            "prelude": SR_PRELUDE, "c89_hoisting": hoisted, "adaptations": applied,
            "unadapted": leftover, "code": text}


def manifest(plugin):
    return {"format": "ngpcraft-translated-plugin/1", "id": "shmup_reloaded", "name": "Shmup Reloaded",
            "upstream": UPSTREAM, "engine_files": engine_files(plugin), "fields": [],
            "script_variables": [], "requires": [],
            "replaces": {"states/shmup.c": "shmup_runtime.json"},
            "natives": [], "refused_natives": [],
            "change": ("states/shmup.c replaced as a whole (8-way movement, scroll by shooter_pos, 16x16 tile box, "
                       "triggers at the screen edge, no A interaction); core/trigger.c: " + TRIGGER_CHANGE)}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=("write", "check"))
    p.add_argument("--plugin", required=True, type=Path, help="a project's plugins/Shmup Reloaded (4.1.2)")
    args = p.parse_args()
    data, man = extract(args.plugin), manifest(args.plugin)
    if args.action == "write":
        write_json(OUT / "shmup_runtime.json", data)
        write_json(OUT / "manifest.json", man)
        print(f"wrote {OUT.relative_to(ROOT)}; unadapted: {data['unadapted']}")
        return 0
    stale = [name for name, value in (("shmup_runtime.json", data), ("manifest.json", man))
             if json.loads((OUT / name).read_text(encoding="utf-8")) != json.loads(json.dumps(value))]
    if stale:
        print(f"translated Shmup Reloaded is stale ({', '.join(stale)}): run write")
        return 1
    print("translated Shmup Reloaded up to date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
