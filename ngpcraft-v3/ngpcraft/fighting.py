"""FIGHTING scenes: a versus fight, drawn and played by runtime/fighting (original V3 code).

The scene's sidecar entry (ngpcraft.json resources.<scene id>.fighting) gives the list
of the fighters a player can choose (fighter files), the sheet of the messages, and
where the bars, the clock, the names and the levels are on the front picture
(second_background). Who fights, who plays, the time and the number of rounds are
engine fields (FIELDS): set for the game, or by a script - a selection menu writes
fight_player1. What happens in the fight is told to the scripts (EVENTS), what they
can read is INFO. This module checks all that, turns the pictures of the projectiles
into cells of the front plane, and writes src/fight_data.c. The bodies are hardware
sprites, one window of tiles per side (scene_sprites, single buffer).
"""
from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import re

from .background import encode_tile
from .compiler import CompileError

RUNTIME = Path(__file__).with_name("runtime") / "fighting"
FORMAT = "ngpc-fighter/1"
# Engine fields of the scene type (GB Studio's engine.json format): 16-bit, written by the scripts.
FIELDS = tuple({"key": k, "sceneType": "FIGHTING", "label": label, "group": "GAMETYPE_FIGHTING", "type": "number", "cType": "UWORD",
                "defaultValue": v, "min": low, "max": high} for k, label, v, low, high in (
    ("fight_player1", "FIELD_FIGHT_PLAYER1", 0, 0, 255), ("fight_player2", "FIELD_FIGHT_PLAYER2", 1, 0, 255),
    ("fight_level1", "FIELD_FIGHT_LEVEL1", 0, 0, 8), ("fight_level2", "FIELD_FIGHT_LEVEL2", 4, 0, 8),
    ("fight_time", "FIELD_FIGHT_TIME", 60, 0, 99), ("fight_rounds", "FIELD_FIGHT_ROUNDS", 2, 1, 3),
    ("fight_refill", "FIELD_FIGHT_REFILL", 0, 0, 1), ("fight_super", "FIELD_FIGHT_SUPER", 0, 0, 1),
    ("fight_no_ko", "FIELD_FIGHT_NO_KO", 0, 0, 1)))
# What a script can read (EVENT_NGPC_FIGHT_READ), in fight_scene.c.
INFO = ("fight_winner", "fight_wins1", "fight_wins2", "fight_round_no", "fight_clock", "fight_energy1", "fight_energy2",
        "fight_gauge1", "fight_gauge2", "fight_who", "fight_move", "fight_voice")
# What a script can change during the fight (EVENT_NGPC_FIGHT_SET): applied at the next tick.
SETTABLE = ("fight_energy1", "fight_energy2", "fight_gauge1", "fight_gauge2", "fight_clock")
OPERATIONS = {"set": None, "add": ".ADD", "sub": ".SUB"}
# End of the round (EVENT_NGPC_FIGHT_END_ROUND) -> fight_end of fight_scene.c.
WINNERS = {"player1": 1, "player2": 2, "draw": 3, "energy": 4}
# Event of a script (EVENT_NGPC_FIGHT_SCRIPT) -> (name, EV_* of fight.h and fight_scene.h).
EVENTS = {"attack": ("ATTACK", 0), "hit": ("HIT", 1), "guard": ("GUARD", 2), "throw": ("THROW", 3), "shot": ("SHOT", 4),
          "special": ("SPECIAL", 5), "super": ("SUPER", 6), "voice": ("VOICE", 7), "parry": ("PARRY", 8),
          "roundStart": ("ROUND", 9), "fightStart": ("FIGHT", 10), "ko": ("KO", 11), "timeUp": ("TIME", 12),
          "roundEnd": ("ROUND_END", 13), "matchEnd": ("MATCH_END", 14)}
ROSTER = 16                     # fighters of one list
MODULES = ("fight", "states", "hits", "detect", "shots", "script", "ai", "scene")
MESSAGES = 12                   # MSG_COUNT (fight_scene.h)
PICTURE_TILES = 64              # a longer copy does not fit the vertical blank with the bodies


def _opt(data: dict, key: str, default):
    """A field the fighter sheet may leave out: its default is part of the format (docs/FIGHTING.md)."""
    return data[key] if key in data else default


def _source(name):
    return (RUNTIME / name).read_text(encoding="utf-8")


def _bare(name):
    return re.sub(r"/\*.*?\*/", "", _source(name), flags=re.S)


def _file(module):
    return "fight_scene.c" if module == "scene" else module + ".c"


def unit_name(module):
    return module if module == "fight" else "fight_" + module


def unit_files(module):
    """(runtime file, exported file) of a module ; the headers travel with the first one."""
    headers = tuple((f"fighting/{h}", f"src/{h}") for h in ("fight.h", "fight_int.h", "fight_scene.h")) if module == "fight" else ()
    return ((f"fighting/{_file(module)}", f"src/{unit_name(module)}.c"),) + headers


def unit_symbols(module):
    """Public functions and data of a module, read in its source: the link audit compares them with the map."""
    text = _bare(_file(module))
    private = r"(?!static\b|typedef\b|extern\b|enum\b)"
    found = re.findall(rf"^{private}[A-Za-z][\w \*]*?[ \*](\w+)\([^;{{}}]*\)\s*\{{", text, re.M)
    for line in re.findall(r"^(?:Fight|unsigned short|unsigned char|short|s16) ([^;(){}]+);", text, re.M):
        found += [re.match(r"\w+", v.strip())[0] for v in line.split(",")]
    aliases = dict(re.findall(r"^#define (\w+) (\w+)$", text, re.M))
    return tuple(dict.fromkeys("_" + aliases.get(n, n) for n in found))


# ---- fight.h, read once: the order of the fields is the header's ----
def _structures():
    out = {}
    for body, name in re.findall(r"typedef struct \w*\s*\{([^{}]*)\}\s*(\w+);", _bare("fight.h")):
        fields = []
        for d in body.split(";"):
            d = " ".join(d.split())
            if d:
                kind, rest = re.sub(r"^(const|struct) ", "", d).split(" ", 1)
                fields += [(v.strip(), kind) for v in rest.split(",")]
        out[name] = fields
    return out


RANGES = {"u8": (0, 255), "s8": (-128, 127), "u16": (0, 65535), "s16": (-32768, 32767)}
STRUCTURES = _structures()


def _number(value, kind, where):
    low, high = RANGES[kind]
    if type(value) not in (int, bool) or not low <= value <= high:
        raise CompileError(f"{where}: {value!r}, expected a whole number from {low} to {high}")
    return str(int(value))


def _record(struct, data, where):
    """{field: number} -> the C initializer, in the header's order ; a missing field is 0, an unknown one an error."""
    fields = STRUCTURES[struct]
    unknown = set(data) - {n for n, _ in fields}
    if unknown:
        raise CompileError(f"{where}: unknown field {', '.join(sorted(unknown))}")
    return "{" + ",".join(_number(_opt(data, n, 0), kind, f"{where}.{n}") for n, kind in fields) + "}"


# ---- the scripts of the moves, written as text ----
def _names():
    names = {}
    for body in re.findall(r"enum \{(.*?)\};", _bare("fight.h") + _bare("fight_int.h"), flags=re.S):
        n = 0
        for item in body.split(","):
            item = item.strip()
            if item:
                if "=" in item:
                    item, value = item.split("=")
                    n = int(value, 0)
                names[item.strip()] = n
                n += 1
    return names


NAMES = _names()
SIZES = [int(x) for x in re.search(r"size\[\]=\{(.*?)\}", _source("script.c"))[1].split(",")]


def _word(text, labels, where):
    if text in labels:
        return labels[text]
    value = 0
    for part in text.split("|"):
        if re.match(r"-?(0x[0-9A-Fa-f]+|[0-9]+)$", part):
            value |= int(part, 0)
            continue
        hit = next((NAMES[p + part] for p in ("FW_", "FM_", "ST_", "SK_", "") if p + part in NAMES), None)
        if hit is None:
            raise CompileError(f"{where}: unknown word {part!r}")
        value |= hit
    return (value + 0x8000) % 0x10000 - 0x8000


def assemble(lines, where):
    """One order a line: ANIM 0xF5 ; V.ANIM = on the victim ; WAIT FLOOR 0 X|Y ; name: ; GOTO name -> words."""
    orders, labels, at = [], {}, 0
    for n, line in enumerate(lines):
        line = line.split("#")[0].strip()
        if not line:
            continue
        if line.endswith(":"):
            labels[line[:-1]] = at
            continue
        op, *args = line.split()
        code = NAMES.get("FV_" + op[2:] if op.startswith("V.") else "FS_" + op)
        if op == "WAIT":
            args = (args + ["0", "0"])[:2] + [args[2] if len(args) > 2 else "0"]
        if code is None or len(args) + 1 != SIZES[code]:
            raise CompileError(f"{where}, line {n + 1}: {line!r} is not an order of a move script")
        orders.append((code, args))
        at += 1 + len(args)
    return [w for code, args in orders for w in [code] + [_word(a, labels, where) for a in args]]


# ---- fighter files ----
STEP = ("dur", "image", "flags", "pad", "ox", "oy", "bx", "by", "bw", "bh", "ax", "ay", "aw", "ah")
NUMBERS = ("wall_jump", "id", "form_fx", "roll_hop", "walk_f", "walk_b", "jump_vy", "jump_g", "hop_vy", "hop_g", "jump_f",
           "jump_b", "rjump_f", "rjump_b", "dash", "back_vx", "back_vy", "back_g", "defense")
KEYS = {"format", "name", "effects", "sprite", "second_colors", "portrait", "grab_box", "animations", "moves", "commands", "detect", "scripts", "poses", "shots", "ai",
        *NUMBERS}
SHOT_ANIM = 512                 # animations from this one on are the projectiles': pictures of the front plane


def load_fighter(project, name, where):
    if not isinstance(name, str) or ".." in PurePosixPath(name).parts or not (project.root / PurePosixPath(name)).is_file():
        raise CompileError(f"{where}: fighter file {name!r} not found in the project")
    try:
        data = json.loads((project.root / PurePosixPath(name)).read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CompileError(f"{name}: unreadable ({exc})") from exc
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise CompileError(f"{name}: expected \"format\": \"{FORMAT}\"")
    if data.keys() - KEYS:
        raise CompileError(f"{name}: unknown field {', '.join(sorted(data.keys() - KEYS))}")
    if not data.get("sprite") or not data.get("animations") or not data.get("moves") or len(data.get("commands", ())) != 10:
        raise CompileError(f"{name}: sprite, animations, moves and the 10 command tables are required")
    return data


def _last(steps, bits):
    return max([n for n, s in enumerate(steps) if s[2] & bits] or [255])


def _c(lines, kind, name, items):
    lines.append(f"static const {kind} {name}[{len(items)}]={{\n" + ",\n".join(items) + "};")


def _short(lines, kind, name, values, row=24):
    values = [str(v) for v in values] or ["0"]
    lines.append(f"static const {kind} {name}[{len(values)}]={{\n" +
                 ",\n".join(",".join(values[i:i + row]) for i in range(0, len(values), row)) + "};")


def fighter_source(data, tag, name, bodies, corners):
    """(C lines, the FightChar initializer). bodies: number of pictures of the body sheet ;
    corners: [(x, y)] of the upper left corner of the pictures of the effects sheet."""
    lines, anims = [f"/* {name} */"], []
    count, moves = len(data["animations"]), data["moves"]
    for k, anim in enumerate(data["animations"]):
        steps = anim.get("frames", [])
        where = f"{name}: animation {k}"
        if len(steps) > 254:
            raise CompileError(f"{where}: {len(steps)} steps, at most 254")
        rows = []
        for n, s in enumerate(steps or [[0] * len(STEP)]):
            if len(s) != len(STEP):
                raise CompileError(f"{where}, step {n}: {len(s)} numbers, expected {len(STEP)} ({', '.join(STEP)})")
            step = dict(zip(STEP, s))
            if steps and not 0 <= step["image"] < (bodies if k < SHOT_ANIM else max(1, len(corners))):
                raise CompileError(f"{where}, step {n}: picture {step['image']} is not in the sheet")
            if steps and k >= SHOT_ANIM and corners:
                step["ox"] += corners[step["image"]][0]
                step["oy"] += corners[step["image"]][1]
            rows.append(_record("FightStep", step, f"{where}, step {n}"))
        _c(lines, "FightStep", f"{tag}_st{k}", rows)
        anims.append(f"{{{tag}_st{k},{len(steps)},{int(bool(anim.get('loop')))},{_last(steps, 2)},{_last(steps, 3)}}}")
    _c(lines, "FightAnim", f"{tag}_anims", anims)
    _c(lines, "FightMove", f"{tag}_moves", [_record("FightMove", m, f"{name}: move {n}") for n, m in enumerate(moves)])
    tables = []
    for k, table in enumerate(data["commands"]):
        for key, kind, short in (("specials", "FightSpecial", "sp"), ("normals", "FightNormal", "nm")):
            entries = table.get(key, [])
            for n, e in enumerate(entries):
                for field, limit in (("anim", count), ("move", len(moves)), ("far_anim", count), ("far_move", len(moves))):
                    if _opt(e, field, 0) >= limit:
                        raise CompileError(f"{name}: commands {k}, {key} {n}: {field} {e[field]} does not exist")
            _c(lines, kind, f"{tag}_{short}{k}",
               [_record(kind, e, f"{name}: commands {k}, {key} {n}") for e in entries] + [_record(kind, {}, name)])
        tables.append(f"{{{tag}_sp{k},{tag}_nm{k},{len(table.get('specials', []))},{len(table.get('normals', []))},{_opt(table, 'mask', 0)},"
                      f"{sum(1 for e in table.get('normals', []) if not e.get('buttons'))}}}")
    _short(lines, "u8", f"{tag}_det", data.get("detect", []))
    # a move without a script plays its animation on the spot
    _short(lines, "s16", f"{tag}_none", [NAMES["FS_WAIT"], NAMES["FW_ANIM"], 0, 0, NAMES["FS_END"]])
    for key, short, size in (("scripts", "sc", 64), ("poses", "po", 16)):
        table = [f"{tag}_none"] * size
        for number, text in data.get(key, {}).items():
            if not number.isdigit() or int(number) >= size:
                raise CompileError(f"{name}: {key}: number {number!r}, expected 0 to {size - 1}")
            _short(lines, "s16", f"{tag}_{short}{number}", assemble(text, f"{name}: {key} {number}"))
            table[int(number)] = f"{tag}_{short}{number}"
        lines.append(f"static const s16 *const {tag}_{key}[{size}]={{{','.join(table)}}};")
    shots = data.get("shots", [])
    for n, s in enumerate(shots):
        if _opt(s, "anim", 0) >= count or count <= _opt(s, "anim_end", 0) < 0xFFFF or _opt(s, "move", 0) >= len(moves):
            raise CompileError(f"{name}: shot {n}: its animation or its move does not exist")
    _c(lines, "FightShotKind", f"{tag}_shots", [_record("FightShotKind", s, f"{name}: shot {n}") for n, s in enumerate(shots + [{}])])
    ai = data.get("ai", [])
    if ai:
        _c(lines, "FightAiRule", f"{tag}_ai", [_record("FightAiRule", r, f"{name}: habit {n}") for n, r in enumerate(ai + [{}])])
    grab = _opt(data, "grab_box", [[0] * 4] * 4)
    special = {"*anims": f"{tag}_anims", "*extra": f"{tag}_anims", "*moves": f"{tag}_moves", "tab[10]": "{" + ",".join(tables) + "}",
               "*detect": f"{tag}_det", "ndetect": str(len(data.get("detect", []))),
               "grab_box[4][4]": "{" + ",".join("{" + ",".join(_number(v, "s8", f"{name}.grab_box") for v in row) + "}" for row in grab) + "}",
               "*const *scripts": f"{tag}_scripts", "*const *poses": f"{tag}_poses", "*shots": f"{tag}_shots",
               "*ai": f"{tag}_ai" if ai else "0"}
    return lines, "{" + ",".join(special[f] if f in special else _number(_opt(data, f, 0), kind, f"{name}.{f}")
                                 for f, kind in STRUCTURES["FightChar"]) + "}"


# ---- pictures of the front plane ----
def pictures(sheet, where):
    """A sheet's frames -> ([(patterns, cells, w, h)], [(x, y) of the upper left corner], palette)."""
    from .scene_sprites import frame_ids, pool_tiles
    if len(sheet.palettes) > 1:
        raise CompileError(f"{where}: {len(sheet.palettes)} palettes ; a sheet of projectiles or messages has 3 colours")
    pool, (found,) = pool_tiles([sheet])
    ids = frame_ids([sheet])
    out, corners = [], []
    for k in range(sum(1 for _, a, _ in ids if a == 1)):
        frame = sheet.frames[ids[(0, 1, k)]]
        if not frame:
            out.append(((), (), 0, 0))
            corners.append((0, 0))
            continue
        x0, y0 = min(s.x for s in frame), min(s.y for s in frame)
        w, h = (max(s.x for s in frame) - x0) // 8 + 1, (max(s.y for s in frame) - y0) // 8 + 1
        cells, used = [0] * (w * h), []
        for s in frame:
            if (s.x - x0) % 8 or (s.y - y0) % 8:
                raise CompileError(f"{where}, picture {k}: its tiles are not on one 8x8 grid (it is drawn on a plane)")
            at = (s.y - y0) // 8 * w + (s.x - x0) // 8
            if cells[at]:
                raise CompileError(f"{where}, picture {k}: two tiles at the same place")
            number, hflip, vflip = found[s.tile]
            if number not in used:
                used.append(number)
            cells[at] = 1 + used.index(number) | (0x8000 if s.hflip != hflip else 0) | (0x4000 if s.vflip != vflip else 0)
        if len(used) > PICTURE_TILES:
            raise CompileError(f"{where}, picture {k}: {len(used)} tiles, at most {PICTURE_TILES}")
        out.append((tuple(pool[n] for n in used), tuple(cells), w, h))
        corners.append((x0 - 8, y0))
    return out, corners, (sheet.palettes or ((),))[0]


def _words(pattern):
    data = encode_tile(list(pattern))
    return [int.from_bytes(data[i:i + 2], "little") for i in range(0, 16, 2)]


def pictures_source(lines, tag, items):
    rows = []
    for k, (patterns, cells, w, h) in enumerate(items):
        if not w:
            rows.append("{0,0,0,0,0,0}")
            continue
        _short(lines, "u16", f"{tag}_t{k}", [v for p in patterns for v in _words(p)])
        _short(lines, "u16", f"{tag}_c{k}", cells)
        rows.append(f"{{{tag}_t{k},{tag}_c{k},{len(patterns)},{w},{h},0}}")
    _c(lines, "FightPic", tag, rows)


# ---- digits and mark of a won round (ours): 1 = drawn, 3 = black ----
DIGITS = ("0111110 1100011 1100011 1100011 1100011 1100011 0111110", "0011000 0111000 0011000 0011000 0011000 0011000 0111110",
          "0111110 1100011 0000011 0011110 0110000 1100000 1111111", "0111110 1100011 0000011 0011110 0000011 1100011 0111110",
          "0001110 0011110 0110110 1100110 1111111 0000110 0000110", "1111111 1100000 1111110 0000011 0000011 1100011 0111110",
          "0111110 1100000 1100000 1111110 1100011 1100011 0111110", "1111111 1100011 0000110 0001100 0011000 0011000 0011000",
          "0111110 1100011 1100011 0111110 1100011 1100011 0111110", "0111110 1100011 1100011 0111111 0000011 0000011 0111110")
MARK = "0001000 0011100 0111110 1111111 0111110 0011100 0001000"
BLANK = (0,) * 64


def _glyph(text):
    return tuple(1 if c == "1" else 3 for row in text.split() + ["0000000"] for c in row + "0")


# GB Studio's gbs-mono font (MIT), characters 32 to 95, for the names
FONT = ("0000000000000000 0040404040004000 006c244800000000 00247e24247e2400 1038545038145438 0000240810240000 "
         "0030485020544834 0018081000000000 0008101010100800 0010080808081000 0000105438541000 000010107c101000 "
         "0000000060204000 0000007c00000000 0000000000004000 0002040810204000 003c62524a463c00 0018280808083c00 "
         "003c42023c407e00 007c020c02027e00 004040487e080800 007e407c02027c00 003c407c42423c00 007e020408102000 "
         "003c423c42423c00 003c42423e023c00 0018180000181800 0018180018180810 00000c3040300c00 0000007c007c0000 "
         "0000601804186000 0030480830002000 001c224d55552e00 003c42427e424200 007c427c42427c00 003c424040423c00 "
         "007c424242427c00 007e407c40407e00 007e40407c404000 003c42404e423e00 004242427e424200 007c101010107c00 "
         "007c101010106000 0044485070484400 0040404040407e00 0042665a42424200 004262524a464200 003c424242423c00 "
         "007c42427c404000 003c42424a443a00 007c42427c424200 003e403c02423c00 007c101010101000 0042424242423c00 "
         "0044444428281000 004242425a664200 0042241818244200 0044281010101000 007c040810207c00 0018101010101800 "
         "0040201008040200 0018080808081800 0010280000000000 0000000000003c00").split()


def _name_tiles(text, width, where):
    text = text.upper()[:width]
    if any(not 32 <= ord(c) < 96 for c in text):
        raise CompileError(f"{where}: the name {text!r} has characters other than letters, digits and plain signs")
    return [tuple(1 if int(g[2 * y:2 * y + 2], 16) >> (7 - x) & 1 else 3 for y in range(8) for x in range(8))
            for g in (FONT[ord(c) - 32] for c in text.ljust(width))]


def portrait(project, name, where):
    """A 16x16 picture of 3 colours at most -> 4 tiles and its palette, as words."""
    from .png import read_png
    path = PurePosixPath(name)
    if ".." in path.parts or not (project.root / path).is_file():
        raise CompileError(f"{where}: portrait {name!r} not found in the project")
    w, h, data = read_png(project.root / path)
    if (w, h) != (16, 16):
        raise CompileError(f"{where}: portrait {w}x{h}, expected 16x16")
    pixels = [tuple(p[:3]) if p[3] else None for p in data]
    colours = [c for c in dict.fromkeys(pixels) if c is not None]
    if len(colours) > 3:
        raise CompileError(f"{where}: portrait with {len(colours)} colours, at most 3")
    index = {None: 0, **{c: n + 1 for n, c in enumerate(colours)}}
    tiles = [[index[pixels[(ty * 8 + y) * 16 + tx * 8 + x]] for y in range(8) for x in range(8)] for ty in (0, 1) for tx in (0, 1)]
    words = [v for t in tiles for v in _words(t)]
    return words + [0] + [_colour("%02x%02x%02x" % c, where) for c in colours] + [0] * (3 - len(colours))


def _colour(text, where):
    if not isinstance(text, str) or not re.match(r"#?[0-9a-fA-F]{6}$", text):
        raise CompileError(f"{where}: {text!r}, expected a colour such as \"ffff00\"")
    v = text.lstrip("#")
    return int(v[0], 16) | int(v[2], 16) << 4 | int(v[4], 16) << 8


@dataclass(frozen=True)
class CompiledFight:
    files: tuple            # (C lines, FightChar initializer) of each fighter of the list
    pics: tuple             # pictures of each, then the messages (None without)
    palettes: tuple         # of those
    names: tuple            # fighter files
    config: object
    window: int             # tiles of the pictures' window
    engine: int             # tiles of the bars, digits, names and portraits
    sheets: tuple           # NgpcSheet of the bodies, their palettes in the order of the sheet
    colors: tuple           # (palettes, palettes of the second one when both are the same) of each
    plates: tuple           # (name tiles, letters, portrait tiles and colours or None) of each
    hold: bool = False      # a script waits for the end of the match
    events: tuple = ()      # numbers of the events a script waits for
    stage: int = 144        # room for the camera in pixels, -1 for none
    floor: int = 0          # pixels the floor is lower than usual

    def tiles(self):
        return self.window + self.engine


HUD_KEYS = {"energy", "gauge", "time", "level", "marks", "names", "name_width", "portraits"}
NAME_W = 6                      # letters of a name on the bars, unless the scene says another number
BAR_TILES = 12
FLOOR = 132                     # line of the background under the feet, unless the scene says another one
UPPER, ROWS = (0, 1, 2), (0, 1, 2, 17, 18)      # the rows the cuts of the screen leave to the bars


def bars_of(config, where):
    """[(x, y, w, full, empty, right)] x 4: energy of both, gauge of both ; None = not shown."""
    hud, out = config.get("hud", {}), []
    if hud.keys() - HUD_KEYS:
        raise CompileError(f"{where}.hud: unknown field {', '.join(sorted(hud.keys() - HUD_KEYS))}")
    for key in ("energy", "gauge"):
        pair = hud.get(key) or [None, None]
        if len(pair) != 2:
            raise CompileError(f"{where}.hud.{key}: two bars expected")
        for n, b in enumerate(pair):
            at = f"{where}.hud.{key}[{n}]"
            if b is None:
                out.append(None)
                continue
            x, y, w = (b.get(k) for k in "xyw")
            if any(type(v) is not int for v in (x, y, w)) or x < 0 or w < 1 or x + w > 20 or y not in ROWS:
                raise CompileError(f"{at}: x, y, w in tiles ; the bars are on the rows 0 to 2, 17 and 18 of the screen")
            out.append((x, y, w, _colour(b.get("full"), at + ".full"), _colour(b.get("empty"), at + ".empty"),
                        b.get("anchor") == "right"))
    return out


def _cell(hud, where, rows):
    if hud is None:
        return 255, 0
    if type(hud.get("x")) is not int or not 0 <= hud["x"] < 20 or hud.get("y") not in rows:
        raise CompileError(f"{where}: x from 0 to 19, y one of the rows {', '.join(map(str, rows))}")
    return hud["x"], hud["y"]


def compile_fight(project, scene):
    """Everything that does not depend on the tiles of the background."""
    from .scene_assets import sprite_sheets
    from .scene_sprites import frame_ids
    from .sprites import ngpc_sheet
    where = f"scene {scene['name']}"
    entry = project.ngpc["resources"].get(scene["id"], {})
    config = entry.get("fighting")
    if config is None or "second_background" not in entry:
        raise CompileError(f"{where}: a FIGHTING scene needs its \"fighting\" settings and its \"second_background\" "
                           "(the bars) in ngpcraft.json")
    if not config["fighters"]:
        raise CompileError(f"{where}: no fighter in its list (scene panel, Fight)")
    if scene["actors"] or scene["triggers"]:
        raise CompileError(f"{where}: a FIGHTING scene has no actor and no trigger: its fighters are those of its list")
    wide, high, floor = scene["width"] * 8, scene["height"] * 8, _opt(config, "floor", FLOOR)
    if wide < 160 or high < 160:
        raise CompileError(f"{where}: the background of a fight is at least 160x160 pixels (here {wide}x{high})")
    if not FLOOR <= floor <= FLOOR + min(255, high - 160):
        raise CompileError(f"{where}: the floor is at line {floor} of the background, expected {FLOOR} to {FLOOR + min(255, high - 160)} "
                           f"for a background {high} pixels high")
    files, pics, palettes, sheets, colors, plates = [], [], [], [], [], []

    def sheet_of(sheet_id, at, limit=255):
        # Always the PNG's colours (ngpc_sheet native=True below), even in a project in GB Studio colours.
        found = sprite_sheets(project, {sheet_id}, native=True)
        if sheet_id not in found:
            raise CompileError(f"{at}: unknown sprite sheet {sheet_id!r}")
        raw, image = found[sheet_id]
        return ngpc_sheet(raw, image, project.settings["spriteMode"], where=at, native=True, limit=limit)
    pad = lambda p: (tuple(p) + (0,) * 3)[:3]
    width = _opt(config.get("hud", {}), "name_width", NAME_W) if config.get("hud", {}).get("names") else 0
    for j, name in enumerate(config["fighters"]):
        data = load_fighter(project, name, where)
        body = sheet_of(data["sprite"], f"{name}: sprite", 64)
        second = {_colour(a, f"{name}: second_colors"): _colour(b, f"{name}: second_colors")
                  for a, b in data.get("second_colors", {}).items()}
        sheets.append(body)
        items, corners, palette = [], [], ()
        if data.get("effects"):
            items, corners, palette = pictures(sheet_of(data["effects"], f"{name}: effects"), f"{name}: effects")
        own = [pad(p) for p in body.palettes]
        other = [tuple(second.get(c, c) for c in p) for p in (*own, pad(palette))]
        colors.append((tuple(own), tuple(other)))
        files.append(fighter_source(data, _tag(name), name, sum(1 for _, a, _ in frame_ids([body]) if a == 1), corners))
        pics.append(items)
        palettes.append(palette)
        plates.append((_name_tiles(str(_opt(data, "name", "")), width, name) if width else [],
                       len(str(_opt(data, "name", ""))[:width]),
                       portrait(project, data["portrait"], name)
                       if data.get("portrait") and config.get("hud", {}).get("portraits") else None))
    messages, palette = None, ()
    if config.get("messages"):
        messages, _, palette = pictures(sheet_of(config["messages"], f"{where}: messages"), f"{where}: messages")
        messages = (messages + [((), (), 0, 0)] * MESSAGES)[:MESSAGES]
    pics.append(messages)
    palettes.append(palette)
    cells = sum(b[2] for b in bars_of(config, where + ": fighting") if b)
    faces = 8 if any(p[2] for p in plates) else 0
    return CompiledFight(tuple(files), tuple(pics), tuple(palettes), tuple(config["fighters"]), config,
                         window=max((len(p[0]) for group in pics if group for p in group), default=0),
                         engine=1 + min(cells, BAR_TILES) + 4 + 11 + 2 * width + faces, sheets=tuple(sheets),
                         colors=tuple(colors), plates=tuple(plates), stage=wide - 160 or -1, floor=floor - FLOOR)


def _tag(name):
    return "f_" + re.sub(r"\W", "_", re.sub(r"\.json$", "", name.split("/", 1)[-1]))


def _pattern(front, word):
    """A cell of the front picture, as it is on screen: 8 rows of palette indices."""
    data = front.tiles[(word & 511) - front.tile_base]
    rows = [[(data[2 * y] | data[2 * y + 1] << 8) >> (14 - 2 * x) & 3 for x in range(8)] for y in range(8)]
    if word & 0x4000:
        rows.reverse()
    return [r[::-1] for r in rows] if word & 0x8000 else rows


def data_source(fight, front, first, where):
    """src/fight_data.c and [(slot, palette)] to load on SCR1. first: number of the first free tile.
    Written in blocks (BLOCK): the scenes of one game share their fighters (merge_data)."""
    lines = []
    for (text, value), items, name in zip(fight.files, fight.pics, fight.names):
        tag = _tag(name)
        lines += [BLOCK + name + " */", *text, f"static const FightChar {tag}_ch={value};"]
        if items:
            pictures_source(lines, tag + "_pics", items)
    lines.append(BLOCK + SCENE + " */")
    if fight.pics[-1]:
        pictures_source(lines, "msgs", fight.pics[-1])
    pad = lambda p: tuple(p) + (0,) * (3 - len(p))
    slots = [pad(p) for p in front.palettes[0]]
    own = len(slots)

    def slot(palette):
        if pad(palette) not in slots:
            slots.append(pad(palette))
        if len(slots) > 16:
            raise CompileError(f"{where}: the bars, the messages and the projectiles need more than the 16 palettes of the front plane")
        return slots.index(pad(palette))
    cell = lambda x, y: front.maps[0][y * (front.width // 8) + x]
    tiles, bars, kinds, empties, parts = [BLANK], [], {}, [], []
    for n, b in enumerate(bars_of(fight.config, where + ": fighting")):
        if b is None:
            bars.append(None)
            continue
        x, y, w, full, empty, right = b
        words, numbers = [cell(x + i, y) for i in range(w)], []
        for i, word in enumerate(words):
            key = (word, full, empty, right)
            if key not in kinds:
                at, pal = f"{where}: bar {n + 1}, tile ({x + i}, {y})", list(front.palettes[0][word >> 9 & 15])
                if full not in pal or empty not in pal:
                    raise CompileError(f"{at}: the colours full and empty must both be in the front picture there "
                                       "(3 colours with the border)")
                f, e = pal.index(full) + 1, pal.index(empty) + 1
                rows = _pattern(front, word)
                if not any(f in r for r in rows):
                    raise CompileError(f"{at}: draw the bar full in the front picture")
                kinds[key] = len(empties)
                empties.append(first + len(tiles) | (word >> 9 & 15) << 9)
                tiles.append(tuple(e if v == f else v for r in rows for v in r))
                for q in range(1, 8):
                    lit = range(8 - q, 8) if right else range(q)
                    parts += _words([e if v == f and c not in lit else v for r in rows for c, v in enumerate(r)])
            numbers.append(kinds[key])
        if len({word >> 9 & 15 for word in words}) > 1:
            raise CompileError(f"{where}: bar {n + 1}: its tiles must share one palette (the same 3 colours)")
        _short(lines, "u8", f"bar{n}_kind", numbers)
        _short(lines, "u16", f"bar{n}_full", words)
        bars.append((x, y, w, int(right), words[0] >> 9 & 15))
    if len(empties) > BAR_TILES:
        raise CompileError(f"{where}: the bars have {len(empties)} different tiles, at most {BAR_TILES}")
    _short(lines, "u16", "bar_empty", empties)
    _short(lines, "u16", "bar_part", parts)
    partial = first + len(tiles)
    tiles += [BLANK] * 4
    bars = ["{0,0,0,0,0,0,0,0,0,0}" if b is None else
            f"{{bar{n}_kind,bar{n}_full,bar_empty,bar_part,{partial + n},{b[4] << 9},{b[0]},{b[1]},{b[2]},{b[3]}}}"
            for n, b in enumerate(bars)]
    digit = first + len(tiles)
    tiles += [_glyph(g) for g in DIGITS]
    mark = first + len(tiles)
    tiles.append(_glyph(MARK))
    plate = first + len(tiles)
    width = len(fight.plates[0][0])
    faces = any(p[2] for p in fight.plates)
    tiles_end = plate + 2 * width + (8 if faces else 0)
    hud, at = fight.config.get("hud", {}), where + ": fighting.hud"
    time_x, time_y = _cell(hud.get("time"), at + ".time", ROWS)
    pairs = {k: [_cell(h, f"{at}.{k}[{n}]", rows) for n, h in enumerate(hud.get(k) or [None, None])]
             for k, rows in (("level", ROWS), ("marks", UPPER), ("names", UPPER), ("portraits", (0, 1)))}
    colour = lambda h, default: slot((_colour(_opt(h or {}, "color", default), at), 0, 0)) << 9
    inks = [colour(hud.get("time"), "ffffff"), *(colour((hud.get(k) or [None])[0], d) for k, d in (("level", "ffffff"), ("marks", "ffff00"), ("names", "ffffff")))]
    message = slot(fight.palettes[-1]) << 9 if fight.palettes[-1] else 0

    def reserve(needed):         # a slot whose colours are those of the chosen fighter
        if needed:
            slots.append(None)
            if len(slots) > 16:
                raise CompileError(f"{where}: the bars, the messages, the projectiles and the portraits need more than the "
                                   "16 palettes of the front plane")
        return len(slots) - 1 if needed else 0
    pic = [reserve(any(fight.palettes[:-1])) for _ in "12"]
    face = [reserve(faces) for _ in "12"]
    _short(lines, "u16", "engine_tiles", [v for t in tiles for v in _words(t)])
    _short(lines, "u16", "hud", [cell(x, y) for y in ROWS for x in range(20)], 20)
    two = lambda key, k: "{" + ",".join(str(c[k]) for c in pairs[key]) + "}"
    from .scene_sprites import body_palettes
    npal, rows = body_palettes(fight.sheets), []
    for n, ((body, other), palette, (name, letters, picture), path) in enumerate(zip(fight.colors, fight.palettes, fight.plates, fight.names)):
        flat = lambda group, last: [v for p in [*group[:npal], *[(0, 0, 0)] * (npal - len(group)), pad(last)] for v in (0, *p)]
        _short(lines, "u16", f"pal{n}", flat(body, palette))
        _short(lines, "u16", f"alt{n}", flat(other[:-1], other[-1]))
        if name:
            _short(lines, "u16", f"name{n}", [v for t in name for v in _words(t)])
        if picture:
            _short(lines, "u16", f"face{n}", picture)
        tag = _tag(path)
        rows.append(f"{{&{tag}_ch,{tag + '_pics' if fight.pics[n] else '0'},{{pal{n},alt{n}}},"
                    f"{f'name{n}' if name else '0'},{f'face{n}' if picture else '0'},{letters},0}}")
    _c(lines, "FightEntry", "who", rows)
    lines.append("static const FightScene scene={" + ",\n".join([
        "who", "msgs" if fight.pics[-1] else "0", "hud", "engine_tiles", "{" + ",\n".join(bars) + "}",
        f"{len(tiles)},{first}", f"{digit},{mark},{first}", ",".join(map(str, inks[:3])),
        f"{tiles_end},{{{pic[0] << 9},{pic[1] << 9}}},{message}", f"{time_x},{time_y}",
        two("level", 0), two("level", 1), two("marks", 0), two("marks", 1),
        f"{plate},{inks[3]}", two("names", 0), two("names", 1), str(width),
        str(plate + 2 * width), two("portraits", 0) if faces else "{255,255}", two("portraits", 1), f"{{{face[0]},{face[1]}}}",
        f"{fight.stage},{fight.floor}",
        str(len(fight.files)), str(npal), f"{{{pic[0]},{pic[1]}}}"]) + "};")
    return "\n".join(lines) + "\n", [(n, slots[n]) for n in range(own, len(slots)) if slots[n]]


BLOCK, SCENE = "/* ==== fighter ", "(scene)"
SCENE_NAMES = r"\b(msgs(?:_[tc]\d+)?|bar\d_(?:kind|full)|bar_empty|bar_part|engine_tiles|hud|(?:pal|alt|name|face)\d+|who|scene)\b"


def merge_data(texts, values):
    """src/fight_data.c of a game: the data of its FIGHTING scenes, each fighter once ; fight_scenes[n] = the n-th one.
    values: {engine field: the project's value}, set once at power on."""
    out, done = ["/* Generated (ngpcraft/fighting.py): fighters, pictures and bars of the FIGHTING scenes. */", '#include "fight_scene.h"'], set()
    for n, text in enumerate(texts):
        for block in text.split(BLOCK)[1:]:
            key, body = block.split(" */\n", 1)
            if key != SCENE and key in done:
                continue
            done.add(key)
            if key == SCENE:
                body = re.sub(SCENE_NAMES, rf"s{n}_\1", body)
            out.append(f"/* {key if key != SCENE else f'scene {n}'} */\n{body}")
    out.append(f"const FightScene *const fight_scenes[{len(texts)}]={{{','.join(f'&s{n}_scene' for n in range(len(texts)))}}};")
    out += [*[f"extern unsigned short {name};" for name in (*values, *INFO)],
            "/* script_engine_init: the engine fields, once at power on */", "void ngc_fighting_boot(void) {",
            *[f"    {key}={value};" for key, value in values.items()], *[f"    {name}=0;" for name in INFO], "}"]
    return "\n".join(out) + "\n"


UI_MAP = "static unsigned short ngc_ui_map[1024];"


def fight_ram(gbvm_c, data_c):
    """(gbvm.c, fight_data.c) with the fight's RAM, ngc_fight_ram. A game that draws texts over a second background
    keeps their map in RAM (2 KiB, gbvm/emit_ui.py): a FIGHTING scene shows no text, so the fight takes that map,
    and leaves it blank (ngc_fight_stop). Otherwise the fight has its own."""
    if gbvm_c.count(UI_MAP) == 1:
        gbvm_c = gbvm_c.replace(UI_MAP, "unsigned short ngc_fight_ram[1024];   /* the map of the texts ; the fight's RAM in a "
                                        "FIGHTING scene (fighting.fight_ram) */\n#define ngc_ui_map ngc_fight_ram")
        data_c += ("/* the fight's RAM: the map of the texts (gbvm.c), no text in a fight */\n"
                   "typedef char fight_ram_fits[sizeof(Fight) <= 2048 ? 1 : -1];\n"
                   "const unsigned char ngc_fight_wipe=1;\n")
    else:
        data_c += ("/* the fight's RAM */\nunsigned short ngc_fight_ram[(sizeof(Fight)+1)/2];\n"
                   "const unsigned char ngc_fight_wipe=0;\n")
    return gbvm_c, data_c


CONFIG_KEYS = {"fighters", "messages", "hud", "floor"}


def validate(config, where):
    """The sidecar's entry, checked when the project is loaded."""
    if not isinstance(config, dict):
        raise ValueError(f"{where}: expected an object")
    if config.keys() - CONFIG_KEYS:
        raise ValueError(f"{where}: unknown field {', '.join(sorted(config.keys() - CONFIG_KEYS))}")
    names = config.get("fighters")
    if not isinstance(names, list) or len(names) > ROSTER or len(set(map(str, names))) != len(names):
        raise ValueError(f"{where}.fighters: a list of at most {ROSTER} different fighter files expected")
    if type(_opt(config, "floor", FLOOR)) is not int:
        raise ValueError(f"{where}.floor: expected a whole number")
    width = _opt(config.get("hud", {}), "name_width", NAME_W)
    if type(width) is not int or not 1 <= width <= 8:
        raise ValueError(f"{where}.hud.name_width: expected a whole number from 1 to 8")


# ---- the scene's own C ----
def _once(text, old, new, what):
    if text.count(old) != 1:
        raise CompileError(f"fighting: {what} changed (internal)")
    return text.replace(old, new)


def attach(files, scene, first, shadow):
    """Generated scene files -> the same with the fight. first: first tile after the windows of the bodies."""
    from .scene_sprites import frame_ids
    from .world import pos_t
    fight, where = scene.fighting, f"scene {scene.name}"
    data, palettes = data_source(fight, scene.second_background[0].front, first, where)
    ids = frame_ids(scene.sheets + scene.emote_sheets)
    code = ["/* FIGHTING scene (ngpcraft/fighting.py): the two fighters, played by runtime/fighting/fight_scene.c. */",
            "void ngc_fight_load(unsigned char k);", "void ngc_fight_tick(void);", "unsigned char ngc_fight_changed(void);",
            "void ngc_fight_colors(unsigned short *p);", "extern unsigned char ngc_fight_who[2];", "extern unsigned char ngc_fight_hold;", "extern unsigned char ngc_fight_again;",
            *(["void ngc_vm_fighting_reset(void);", "void ngc_vm_fighting_event(unsigned char i);",
               "extern unsigned short ngc_fight_news;"] if fight.events else []),
            *(["void ngc_palette_show(void);"] if shadow else []), "extern unsigned char ngc_sprite_side;",
            "extern short ngc_fight_sx[2];", "extern short ngc_fight_sy[2];", "extern short ngc_fight_cx;", "extern short ngc_fight_cy;",
            "extern unsigned short ngc_fight_im[2];", "extern unsigned char ngc_fight_left[2];", "extern unsigned char ngc_fight_front;"]
    table, starts = [], []
    for j in range(len(fight.sheets)):           # per picture: the frame, the frame turned over
        starts.append(len(table))
        count = sum(1 for s, a, _ in ids if s == j and a == 1)
        table += [ids[(j, a, k)] for k in range(count) for a in (1, 3)]
    flat = [v for _, p in palettes for v in (0,) + tuple(p)]
    for name, values in (("fighting_im", table), ("fighting_at", starts), ("fighting_pal", flat or [0])):
        code += [f"static const unsigned short {name}[{len(values)}] = {{",
                 *["    " + ", ".join(map(str, values[i:i + 16])) + "," for i in range(0, len(values), 16)], "};"]
    code += ["static void fighting_draw(void)", "{", "    unsigned char k;", "    unsigned char j;", "    unsigned short n;",
             "    for (k = 0u; k < 2u; ++k) {", "        j = (unsigned char)(ngc_fight_front ^ k);   /* the first one drawn is in front */",
             "        n = (unsigned short)((ngc_fight_im[j] << 1) + ngc_fight_left[j] + fighting_at[ngc_fight_who[j]]);",
             "        ngc_sprite_side = j;", "        ngc_sprite_draw(fighting_im[n], ngc_fight_sx[j], ngc_fight_sy[j]);", "    }", "}", ""]
    hide = ["    act_flags[0] |= 0x02u;", "    fighting_camera();"]
    base = "ngc_palette_shadow" if shadow else "(unsigned short *)0x8200"
    tail = ["", "static void fighting_camera(void)", "{", "    cam_settings = 0u;",
            f"    ngc_camera_x = ({pos_t()})((unsigned short)(ngc_fight_cx + 80) << 5);",
            f"    ngc_camera_y = ({pos_t()})((unsigned short)(ngc_fight_cy + 76) << 5);", "}", "",
            "static void fighting_start(void)", "{", "    ngc_fight_load(0u);", f"    ngc_fight_colors({base});", "}", "",
            "void ngc_fighting_init(void)", "{"]
    if flat:
        tail += ["    volatile unsigned short *d;", "    unsigned short i;",
                 f"    d = (volatile unsigned short *){'ngc_palette_shadow + 64' if shadow else '0x8280'} + {palettes[0][0] * 4}u;",
                 f"    for (i = 0u; i < {len(flat)}u; ++i) d[i] = fighting_pal[i];"]
    tail += [*(["    ngc_vm_fighting_reset();"] if fight.events else []), f"    ngc_fight_hold = {int(fight.hold)}u;", "    ngc_fight_again = 0u;", "    fighting_start();", *hide, "}", "",
             "void ngc_fighting_update(void)", "{",
             *(["    unsigned short e;", "    unsigned char i;"] if fight.events else []),
             "    if (ngc_fight_changed()) {", "        fighting_start();", "        (void)ngc_fight_changed();",
             *(["        ngc_palette_show();"] if shadow else []), "    }", "    ngc_fight_tick();", *hide,
             *([f"    e = (unsigned short)(ngc_fight_news & {sum(1 << n for n in fight.events)}u);",
                "    for (i = 0u; e; ++i, e >>= 1) if (e & 1u) ngc_vm_fighting_event(i);"] if fight.events else []), "}", ""]
    actors = _once(files["src/scene_actors.c"], "void ngc_actors_render(void)\n{",
                   "\n".join(code) + "\nvoid ngc_actors_render(void)\n{", "ngc_actors_render")
    actors = _once(actors, "    ngc_sprites_begin();\n", "    ngc_sprites_begin();\n    fighting_draw();\n", "ngc_sprites_begin")
    if shadow and not re.search(r"^extern unsigned short ngc_palette_shadow", actors, re.M):
        actors = actors.replace("/* FIGHTING scene", "extern unsigned short ngc_palette_shadow[193];\n/* FIGHTING scene", 1)
    files["src/scene_actors.c"] = actors + "\n".join(tail)
    sprites = _once(files["src/scene_sprites.c"], "void ngc_sprites_commit(void)\n{", "static void sprites_commit(void)\n{", "ngc_sprites_commit")
    files["src/scene_sprites.c"] = sprites + ("\nvoid ngc_fight_commit(void);\nvoid ngc_sprites_commit(void)\n{\n"
                                              "    sprites_commit();\n    ngc_fight_commit();\n}\n")
    # the front plane's scroll belongs to the cuts of fight_scene.c
    files["src/scene_stream.c"] = _once(files["src/scene_stream.c"], "    ngc_main_scroll_commit();\n    ngc_front_scroll_commit();\n",
                                        "    ngc_main_scroll_commit();\n", "the second background's scroll")
    files["src/fight_data.c"] = data
    return files, {"fighters": list(fight.names), "bar_tiles": fight.engine, "picture_tiles": fight.window, "first_tile": first,
                   "body_tiles": 2 * body_window(fight.sheets), "events": list(fight.events)}


def body_window(sheets):
    from .scene_sprites import sheet_window
    return max(sheet_window(s) for s in sheets)
