"""Custom Projectile engine plugin, translated (ngpcraft/plugins_translated/custom_projectile,
docs/M8_PLUGINS_TRADUITS.md § 3 ter).

The plugin replaces GB Studio 4.1.3's projectiles.c (engine 4.2.0-e1): seven motion
types (arc, boomerang, sine, orbit, hookshot, anchor, custom), bounce on the
collision map, pause / hide / infinite lifetime, a script or variables at removal,
an "ignore player" flag. Its archive states no author and no licence: none of its
files is copied here; this is the behaviour written again on the V3 pool.

Kept from GB Studio 4.1.3 (the plugin's engine), on purpose:
- positions and speeds in 1/16 px (the V3 core counts 1/32): the pool works in
  4.1.3 units, converted at its edges only (launch position >> 1, actor position
  >> 1, player / actor written back << 1, picture >> 4);
- life_time is a byte (4.1.3 projectile_def_t: Math.round(lifeTime * 60) & 255);
- move first checked against the actors (px boxes, 4.1.3 bb_intersects), the first
  overlapping actor taken, then its group checked (4.1.3 actor_overlapping_bb);
- off screen = the screen byte above 160 / the view height (the plugin's 160 x 144
  is the Game Boy screen: 160 x 152 on the NGPC).
Plugin quirks kept: anchor adds delta y to x_offset; hookshot link 3 (up/down)
`P + (head + P) >> 2`; x_offset / y_offset / head_pos shared by all projectiles;
after a removal inside a motion handler, the bounce test runs on the next
projectile. NGPC: when no projectile follows, that test is skipped (the Game
Boy reads through a null pointer); a removal script never set runs nothing.
The plugin's shared values (x/y_offset, head_pos, sine, cosine) are zero at each
scene load (GB Studio: at boot only, its BSS; the NGPC RAM is random).

Every arithmetic operand is a 16-bit short: cc900 computes a char op char in
8 bits (docs/M8_PLUGINS_TRADUITS.md), SDCC in 16.
"""
from .background_rom import c_array
from .compiler import CompileError
from .projectile_motion import projectile_motion_source
from .projectile_runtime import ProjectileDefinition, validate

# engine.json fields (the plugin's), C type of projectiles.h.
FIELDS = (("projectile_type", "unsigned char"), ("projectile_pause", "unsigned char"),
          ("projectile_hide", "unsigned char"), ("projectile_no_lifetime", "unsigned char"),
          ("projectile_no_bounds", "unsigned char"), ("projectile_collision", "unsigned char"),
          ("projectile_bounce", "unsigned char"), ("projectile_gravity", "signed char"),
          ("projectile_actor", "unsigned char"), ("projectile_distance", "signed char"),
          ("projectile_distance2", "signed char"), ("projectile_amplitude", "unsigned char"),
          ("projectile_frequency", "unsigned char"), ("projectile_phase", "unsigned char"),
          ("projectile_hookshot_state", "unsigned char"), ("projectile_delta_x", "unsigned char"),
          ("projectile_delta_y", "unsigned char"), ("projectile_flags", "unsigned char"),
          ("projectile_launch_orbit", "unsigned char"))
# projectiles.h MAX_PROJECTILES of the plugin (GB Studio's is 5).
PLUGIN_CAPACITY = 6
# Per projectile: 4 positions/deltas, life, 3 frame words, tick/flags/group/mask/speed,
# 4 px bounds, 12 plugin bytes (x, y, dir, type, gravity, bounce, collision, flags,
# amplitude, frequency, phase, next).
BYTES_PER_PROJECTILE = 8 + 1 + 6 + 5 + 8 + 12


def ram_bytes(capacity):
    return BYTES_PER_PROJECTILE * capacity + 2 + len(FIELDS)


def custom_projectile_source(definitions, frames, *, capacity, view_h, coll_w, coll_h, coll_map, actor_count,
                             definition_ids=None, slots=False, where="custom projectile pool"):
    """C lines of the pool (scene_actors.c, after the actor arrays).

    coll_map: the scene's collision bytes: "coll_map" (the actor object's table,
    `coll_map[ty * coll_w + tx]`), a list (emitted here as cp_coll), or None (no
    collision in the scene). actor_count: the scene's actors (projectile_actor
    beyond them reads the player)."""
    validate(definitions, frames, capacity, 20, view_h >> 3, where)
    if view_h not in (144, 152):
        raise CompileError(f"{where}: unsupported viewport height {view_h!r}")
    for name, value, hi in (("coll_w", coll_w, 255), ("coll_h", coll_h, 255), ("actor_count", actor_count, 255)):
        if type(value) is not int or not 1 <= value <= hi:
            raise CompileError(f"{where}: {name} = {value!r}: expected 1..{hi} (wide worlds are not translated)")
    if definition_ids is None:
        definition_ids = tuple(range(len(definitions)))
    n = capacity
    lines = projectile_motion_source()
    lines += ["/* Custom Projectile (engine plugin, 4.1.3 projectiles.c) translated:",
              " * ngpcraft/projectile_custom.py. Positions in 1/16 px (GB Studio 4.1.3). */"]
    lines += [f"{ctype} {name};" for name, ctype in FIELDS]
    lines += ["static unsigned char cp_head;", "static unsigned char cp_free;"]
    for name, ctype, count in (("x", "short", n), ("y", "short", n), ("dx", "short", n), ("dy", "short", n),
                               ("life", "unsigned char", n), ("frame", "unsigned short", n),
                               ("start", "unsigned short", n), ("end", "unsigned short", n),
                               ("tick", "unsigned char", n), ("anim", "unsigned char", n),
                               ("group", "unsigned char", n), ("mask", "unsigned char", n),
                               ("speed", "unsigned char", n), ("bounds", "short", 4 * n),
                               ("px", "signed char", n), ("py", "signed char", n), ("dir", "unsigned char", n),
                               ("type", "unsigned char", n), ("gravity", "signed char", n),
                               ("bounce", "unsigned char", n), ("collision", "unsigned char", n),
                               ("flags", "unsigned char", n), ("amp", "signed char", n),
                               ("freq", "signed char", n), ("phase", "unsigned char", n),
                               ("next", "unsigned char", n)):
        lines.append(f"static {ctype} cp_{name}[{count}];")
    lines += ["static unsigned char cp_i;", "static unsigned char cp_prev;", "static unsigned char cp_moved;",
              "static short cp_sine;", "static short cp_cosine;", "static short cp_xoff;", "static short cp_yoff;",
              "static short cp_head_x;", "static short cp_head_y;"]
    c_array(lines, "proj_frames", frames)
    if slots:
        lines += ["static unsigned short proj_slot[5];",
                  "void ngc_projectile_load_slot(unsigned char dest, unsigned short id)", "{",
                  "    if (dest < 5u) proj_slot[dest] = id;", "}", ""]
    table = None
    if isinstance(coll_map, (list, tuple, bytes)):
        if len(coll_map) != coll_w * coll_h:
            raise CompileError(f"{where}: {len(coll_map)} collision bytes for {coll_w} x {coll_h} tiles")
        c_array(lines, "cp_coll", list(coll_map), "unsigned char")
        table = "cp_coll"
    elif coll_map == "coll_map":
        table = "coll_map"
    elif coll_map is not None:
        raise CompileError(f"{where}: collision table {coll_map!r}")
    tile = ([f"    if (tx >= {coll_w}u || ty >= {coll_h}u) return 15u;",
             f"    return {table}[(unsigned short)ty * {coll_w}u + tx];"] if table else
            [f"    if (tx >= {coll_w}u || ty >= {coll_h}u) return 15u;", "    return 0u;"])
    actor = f"(projectile_actor < {actor_count}u ? projectile_actor : 0u)"
    lines += ["void ngc_projectile_script(unsigned char actor, unsigned char group);",
              "void ngc_vm_projectile_removal(void);",
              "/* script_memory[i], through the VM (gbvm.c) */",
              "unsigned short ngc_vm_variable(unsigned char i);",
              "void ngc_vm_variable_set(unsigned char i, unsigned short value);",
              "void ngc_sprite_draw(unsigned short frame, short x, short y);",
              "/* collision.h tile_at (4.1.3): COLLISION_ALL outside the scene. */",
              "static unsigned char cp_tile(unsigned char tx, unsigned char ty)", "{", *tile, "}", "",
              "void ngc_projectiles_init(void)", "{", "    unsigned short i;",
              "    cp_head = 255u; cp_free = 255u;",
              # GBVM: BSS, zero at boot; the NGPC RAM is random at power-on and the
              # V3 does not clear its statics: zero at each scene load instead.
              "    cp_sine = 0; cp_cosine = 0; cp_xoff = 0; cp_yoff = 0; cp_head_x = 0; cp_head_y = 0;",
              f"    for (i = 0u; i < {n}u; ++i) {{",
              "        cp_next[i] = cp_free; cp_free = (unsigned char)i;", "    }",
              *([f"    proj_slot[{t}] = {t if t in definition_ids else 0xFFFF}u;" for t in range(5)] if slots else []),
              "}", "",
              "/* remove_projectile: the current one (cp_i), cp_i moves to the next. */",
              "static void cp_remove(void)", "{", "    unsigned char next;",
              "    if (cp_flags[cp_i] & 1u) {",
              "        ngc_vm_variable_set(projectile_delta_x, (unsigned short)(short)(cp_x[cp_i] / (short)16));",
              "        ngc_vm_variable_set(projectile_delta_y, (unsigned short)(short)(cp_y[cp_i] / (short)16));", "    }",
              "    if (cp_flags[cp_i] & 2u) ngc_vm_projectile_removal();",
              "    next = cp_next[cp_i];",
              "    if (cp_prev == 255u) cp_head = next; else cp_next[cp_prev] = next;",
              "    cp_next[cp_i] = cp_free; cp_free = cp_i;",
              "    cp_i = next; cp_moved = 1u;", "}", "",
              "static void cp_hook_state(void)", "{",
              "    if (projectile_hookshot_state < 1u) projectile_hookshot_state = 1u;", "}", "",
              "static void cp_phase_step(void)", "{",
              "    cp_phase[cp_i] = (unsigned char)((unsigned short)cp_phase[cp_i] + (unsigned short)(unsigned char)cp_freq[cp_i]);",
              "    cp_sine = (short)((short)(((short)proj_sine[cp_phase[cp_i]] * (short)cp_amp[cp_i]) >> 7) * (short)2);",
              "}", "",
              "static void cp_types(void)", "{", "    unsigned char a;", "    short px;", "    short py;",
              "    short ax;", "    short ay;", "    short k;",
              "    switch (cp_type[cp_i]) {",
              "    case 2u:  /* boomerang */",
              "        switch (cp_dir[cp_i]) {",
              "        case 1u: cp_dx[cp_i] = (short)(cp_dx[cp_i] - (short)projectile_distance); break;",
              "        case 3u: cp_dx[cp_i] = (short)(cp_dx[cp_i] + (short)projectile_distance); break;",
              "        case 2u: cp_dy[cp_i] = (short)(cp_dy[cp_i] - (short)projectile_distance); break;",
              "        case 0u: cp_dy[cp_i] = (short)(cp_dy[cp_i] + (short)projectile_distance); break;", "        }",
              "        break;",
              "    case 3u:  /* sine */",
              "        cp_phase_step();",
              "        if (cp_dir[cp_i] == 1u || cp_dir[cp_i] == 3u) cp_y[cp_i] = (short)(cp_y[cp_i] - cp_sine);",
              "        else cp_x[cp_i] = (short)(cp_x[cp_i] - cp_sine);",
              "        break;",
              "    case 4u:  /* orbit around projectile_actor */",
              "        cp_phase_step();",
              "        cp_cosine = (short)((short)(((short)proj_sine[(unsigned char)((unsigned short)cp_phase[cp_i] + 64u)]"
              " * (short)cp_amp[cp_i]) >> 7) * (short)2);",
              f"        a = {actor};",
              "        if (projectile_launch_orbit) {",
              "            switch (act_dir[a]) {",
              "            case 1u: cp_xoff = (short)(cp_xoff + (short)cp_speed[cp_i]); break;",
              "            case 3u: cp_xoff = (short)(cp_xoff - (short)cp_speed[cp_i]); break;",
              "            case 2u: cp_yoff = (short)(cp_yoff + (short)cp_speed[cp_i]); break;",
              "            case 0u: cp_yoff = (short)(cp_yoff - (short)cp_speed[cp_i]); break;", "            }",
              "        }",
              "        cp_x[cp_i] = (short)((short)(act_x[a] >> 1) + cp_cosine + (short)cp_px[cp_i] + cp_xoff);",
              "        cp_y[cp_i] = (short)((short)(act_y[a] >> 1) + cp_sine + (short)cp_py[cp_i] - cp_yoff);",
              "        break;",
              "    case 5u:  /* hookshot: link 0 is the head, 1..3 the chain */",
              "        if (cp_px[cp_i] != 0) {",
              "            if (projectile_hookshot_state == 5u) { cp_remove(); break; }",
              "            px = (short)(act_x[0] >> 1); py = (short)(act_y[0] >> 1);",
              "            if (cp_dir[cp_i] == 1u || cp_dir[cp_i] == 3u) {",
              "                k = (short)(cp_head_x - px);",
              "                switch (cp_px[cp_i]) {",
              "                case 1: cp_x[cp_i] = (short)(px + (short)((short)(k * (short)3) >> 2)); break;",
              "                case 2: cp_x[cp_i] = (short)((short)(cp_head_x + px) >> 1); break;",
              "                case 3: cp_x[cp_i] = (short)(px + (short)(k >> 2)); break;", "                }",
              "            } else {",
              "                k = (short)(cp_head_y - py);",
              "                switch (cp_px[cp_i]) {",
              "                case 1: cp_y[cp_i] = (short)(py + (short)((short)(k * (short)3) >> 2)); break;",
              "                case 2: cp_y[cp_i] = (short)((short)(cp_head_y + py) >> 1); break;",
              "                /* the plugin's parenthesis: (P + (head + P)) >> 2 */",
              "                case 3: cp_y[cp_i] = (short)((short)(py + (short)(cp_head_y + py)) >> 2); break;",
              "                }", "            }",
              "        } else {",
              "            cp_head_x = cp_x[cp_i]; cp_head_y = cp_y[cp_i];",
              "            switch (projectile_hookshot_state) {",
              "            case 0u: cp_x[cp_i] = (short)(cp_x[cp_i] + cp_dx[cp_i]); cp_y[cp_i] = (short)(cp_y[cp_i] - cp_dy[cp_i]); break;",
              "            case 1u: cp_x[cp_i] = (short)(cp_x[cp_i] - cp_dx[cp_i]); cp_y[cp_i] = (short)(cp_y[cp_i] + cp_dy[cp_i]); break;",
              "            case 2u:  /* the player pulled: 1/16 px delta, 1/32 px actor */",
              "                act_x[0] = (unsigned short)(act_x[0] + ((unsigned short)cp_dx[cp_i] << 1));",
              "                act_y[0] = (unsigned short)(act_y[0] - ((unsigned short)cp_dy[cp_i] << 1)); break;",
              "            case 3u:",
              "                cp_x[cp_i] = (short)(cp_x[cp_i] - cp_dx[cp_i]); cp_y[cp_i] = (short)(cp_y[cp_i] + cp_dy[cp_i]);",
              f"                a = {actor};",
              "                act_x[a] = (unsigned short)((unsigned short)cp_x[cp_i] << 1);",
              "                act_y[a] = (unsigned short)((unsigned short)cp_y[cp_i] << 1); break;",
              "            case 5u:  /* ((pos >> 7) << 7) in 1/16 px: 8 px */",
              "                act_x[0] &= 0xFF00u; act_y[0] &= 0xFF00u;",
              "                cp_remove(); break;", "            }",
              "        }",
              "        break;",
              "    case 6u:  /* anchor to projectile_actor (the plugin adds delta y to x_offset) */",
              "        cp_xoff = (short)(cp_xoff + cp_dx[cp_i]); cp_xoff = (short)(cp_xoff + cp_dy[cp_i]);",
              f"        a = {actor};",
              "        ax = (short)(act_x[a] >> 1); ay = (short)(act_y[a] >> 1);",
              "        px = (short)((short)cp_px[cp_i] * (short)4); py = (short)((short)cp_py[cp_i] * (short)4);",
              "        k = (short)((short)cp_phase[cp_i] * (short)4);",
              "        switch (act_dir[a]) {",
              "        case 1u: cp_x[cp_i] = (short)(ax + k + px + cp_xoff); cp_y[cp_i] = (short)(ay + py); break;",
              "        case 3u: cp_x[cp_i] = (short)(ax - px - k - cp_xoff); cp_y[cp_i] = (short)(ay + py); break;",
              "        case 2u: cp_y[cp_i] = (short)(ay + py - k - cp_xoff); cp_x[cp_i] = (short)(ax + px); break;",
              "        case 0u: cp_y[cp_i] = (short)(ay - py + k + cp_xoff); cp_x[cp_i] = (short)(ax + px); break;",
              "        }",
              "        break;",
              "    case 7u:  /* custom: deltas read from two variables */",
              "        cp_x[cp_i] = (short)(cp_x[cp_i] + (short)ngc_vm_variable(projectile_delta_x));",
              "        cp_y[cp_i] = (short)(cp_y[cp_i] - (short)ngc_vm_variable(projectile_delta_y));",
              "        break;",
              "    default: break;", "    }", "}", "",
              "static void cp_bounce_test(void)", "{", "    unsigned char tx;", "    unsigned char ty;",
              "    if (cp_i == 255u) return;  /* NGPC: no next projectile (GB: null pointer read) */",
              "    if (cp_collision[cp_i] == 0u || (cp_type[cp_i] == 5u && projectile_hookshot_state != 0u)) return;",
              "    tx = (unsigned char)((unsigned short)(cp_x[cp_i] >> 7) + 1u);",
              "    ty = (unsigned char)(cp_y[cp_i] >> 7);",
              "    if (cp_collision[cp_i] == 1u) {",
              "        if (cp_tile(tx, ty) & 15u) {",
              "            if (cp_type[cp_i] == 5u) cp_hook_state(); else cp_remove();", "        }",
              "        return;", "    }",
              "    if (cp_tile(tx, (unsigned char)(ty + 1u)) & 1u) cp_dy[cp_i] = (short)cp_bounce[cp_i];",
              "    if (cp_collision[cp_i] == 3u) return;",
              "    if (cp_tile(tx, (unsigned char)(ty - 1u)) & 2u) cp_dy[cp_i] = (short)(-(short)cp_bounce[cp_i]);",
              "    if (cp_tile((unsigned char)(tx + 1u), ty) & 8u) cp_dx[cp_i] = (short)(-(short)cp_bounce[cp_i]);",
              "    if (cp_tile((unsigned char)(tx - 1u), ty) & 4u) cp_dx[cp_i] = (short)cp_bounce[cp_i];", "}", "",
              "/* 4.1.3 actor_overlapping_bb + bb_intersects, in pixels: the first actor that",
              " * overlaps (collisions on), the player skipped by the ignore flag; 255: none. */",
              "static unsigned char cp_hit(void)", "{", "    unsigned char i = 0u;", "    const short *o;",
              "    const short *b;", "    short x;", "    short y;", "    short ax;", "    short ay;",
              "    b = cp_bounds + ((unsigned short)cp_i << 2);",
              "    x = (short)(cp_x[cp_i] >> 4); y = (short)(cp_y[cp_i] >> 4);",
              "    while (i != 255u) {",
              "        if (((cp_flags[cp_i] & 8u) && i == 0u) || !(act_flags[i] & 8u)) { i = act_prev[i]; continue; }",
              "        o = act_bounds + ((unsigned short)i << 2);",
              "        ax = (short)(act_x[i] >> 5); ay = (short)(act_y[i] >> 5);",
              "        if (!((short)(ax + (short)(o[0] >> 5)) > (short)(x + b[1]) ||",
              "              (short)(ax + (short)(o[1] >> 5)) < (short)(x + b[0]) ||",
              "              (short)(ay + (short)(o[2] >> 5)) > (short)(y + b[3]) ||",
              "              (short)(ay + (short)(o[3] >> 5)) < (short)(y + b[2]))) return i;",
              "        i = act_prev[i];", "    }", "    return 255u;", "}", "",
              "unsigned char ngc_projectile_launch(unsigned short type, unsigned short x, unsigned short y, unsigned char angle)",
              "{", "    unsigned char i;", "    unsigned char direction;", "    unsigned char speed;",
              "    unsigned short offset;", "    short sinv;", "    short cosv;", "    short *bounds;",
              *(["    if (type < 5u) type = proj_slot[type];"] if slots else []),
              "    i = cp_free;", "    if (i == 255u) return 0u;",
              "    direction = ngc_projectile_direction(angle);",
              "    bounds = cp_bounds + ((unsigned short)i << 2);", "    switch (type) {"]
    for index, definition in zip(definition_ids, definitions):
        if not isinstance(definition, ProjectileDefinition):
            raise CompileError(f"{where}: expected resolved definitions")
        flags = int(not definition.loop_animation) | (int(not definition.destroy_on_hit) << 1)
        lines += [f"    case {index}u:",
                  # 4.1.3: uint8_t life_time, Math.round(speed * 16), Math.round(offset * 16).
                  f"        cp_life[i] = {definition.life_frames & 255}u;",
                  f"        cp_tick[i] = {definition.animation_tick_mask}u; cp_anim[i] = {flags}u;",
                  f"        cp_group[i] = {definition.collision_group}u; cp_mask[i] = {definition.collision_mask}u;",
                  f"        speed = {definition.speed_subpx >> 1}u; offset = {definition.initial_offset_subpx >> 1}u;"]
        for j, value in enumerate(definition.bounds_subpx):
            lines.append(f"        bounds[{j}] = {value >> 5};")
        lines.append("        switch (direction) {")
        for j, (start, end) in enumerate(definition.animations):
            lines.append(f"        case {j}u: cp_start[i] = {start}u; cp_end[i] = {(end + 1) & 65535}u; break;")
        lines += ["        }", "        break;"]
    lines += ["    default: return 0u;  /* unreachable for a compiler-resolved type */", "    }",
              "    cp_type[i] = projectile_type; cp_dir[i] = direction; cp_speed[i] = speed;",
              "    cp_frame[i] = cp_start[i];",
              "    cp_x[i] = (short)(x >> 1); cp_y[i] = (short)(y >> 1);",
              "    sinv = (short)proj_sine[angle];",
              "    cosv = (short)proj_sine[(unsigned char)((unsigned short)angle + 64u)];",
              "    while (offset > 255u) {",
              "        cp_x[i] = (short)(cp_x[i] + (short)((short)(sinv * (short)255) >> 7));",
              "        cp_y[i] = (short)(cp_y[i] - (short)((short)(cosv * (short)255) >> 7));",
              "        offset = (unsigned short)(offset - 255u);", "    }",
              "    if (offset > 0u) {",
              "        cp_x[i] = (short)(cp_x[i] + (short)((short)(sinv * (short)offset) >> 7));",
              "        cp_y[i] = (short)(cp_y[i] - (short)((short)(cosv * (short)offset) >> 7));", "    }",
              "    cp_amp[i] = (signed char)projectile_amplitude; cp_freq[i] = (signed char)projectile_frequency;",
              "    cp_phase[i] = projectile_phase; cp_gravity[i] = projectile_gravity; cp_bounce[i] = projectile_bounce;",
              "    cp_collision[i] = projectile_collision; cp_px[i] = projectile_distance; cp_py[i] = projectile_distance2;",
              "    cp_flags[i] = projectile_flags;",
              "    cp_xoff = 0; cp_yoff = 0;",
              "    cp_dx[i] = (short)((short)(sinv * (short)speed) >> 7);",
              "    cp_dy[i] = (short)((short)(cosv * (short)speed) >> 7);",
              "    switch (cp_type[i]) {",
              "    case 1u: cp_dy[i] = (short)cp_py[i]; break;",
              "    case 5u: projectile_hookshot_state = 0u; break;",
              "    case 6u:",
              "        if (cp_dx[i] < 0) cp_dx[i] = (short)(-cp_dx[i]);",
              "        if (cp_dy[i] < 0) cp_dy[i] = (short)(-cp_dy[i]);", "        break;",
              "    default: break;", "    }",
              "    cp_free = cp_next[i]; cp_next[i] = cp_head; cp_head = i;", "    return 1u;", "}", "",
              "void ngc_projectiles_update(unsigned short time, short scroll_x, short scroll_y, unsigned char locked)", "{",
              "    unsigned char hit;", "    unsigned char sx;", "    unsigned char sy;",
              "    cp_i = cp_head; cp_prev = 255u; cp_moved = 0u;",
              "    while (cp_i != 255u) {",
              "        if (!(projectile_pause == 1u || (projectile_pause == 2u && locked))) {",
              "            if (cp_life[cp_i] == 0u) { cp_remove(); continue; }",
              "            if (!projectile_no_lifetime && !(cp_flags[cp_i] & 4u)) --cp_life[cp_i];",
              "            if ((time & (unsigned short)cp_tick[cp_i]) == 0u) {",
              "                cp_frame[cp_i] = (unsigned short)(cp_frame[cp_i] + 1u);",
              "                if (cp_frame[cp_i] == cp_end[cp_i]) {",
              "                    if (!(cp_anim[cp_i] & 1u)) cp_frame[cp_i] = cp_start[cp_i];",
              "                    else cp_frame[cp_i] = (unsigned short)(cp_frame[cp_i] - 1u);", "                }",
              "            }",
              "            if ((time & 1u) == 0u) {",
              "                hit = cp_hit();",
              "                if (hit != 255u && (proj_actor_groups[hit] & cp_mask[cp_i])) {",
              "                    ngc_projectile_script(hit, cp_group[cp_i]);",
              "                    if (!(cp_anim[cp_i] & 2u)) { cp_remove(); continue; }", "                }",
              "                cp_moved = 0u;", "                cp_types();", "                cp_bounce_test();",
              "                if (cp_moved) continue;",
              "                if (cp_gravity[cp_i]) cp_dy[cp_i] = (short)(cp_dy[cp_i] - (short)cp_gravity[cp_i]);",
              "            }",
              "            if (cp_type[cp_i] <= 3u) {",
              "                cp_x[cp_i] = (short)(cp_x[cp_i] + cp_dx[cp_i]);",
              "                cp_y[cp_i] = (short)(cp_y[cp_i] - cp_dy[cp_i]);", "            }",
              "        }",
              "        sx = (unsigned char)((unsigned short)(cp_x[cp_i] >> 4) - (unsigned short)scroll_x + 8u);",
              "        sy = (unsigned char)((unsigned short)(cp_y[cp_i] >> 4) - (unsigned short)scroll_y + 8u);",
              f"        if (!projectile_no_bounds && (sx > 160u || sy > {view_h}u)) {{",
              "            if (cp_type[cp_i] == 5u) cp_hook_state();",
              "            else { cp_remove(); continue; }", "        }",
              "        cp_prev = cp_i; cp_i = cp_next[cp_i];", "    }", "}", "",
              "/* Drawn where the plugin's projectiles_update draws (screen byte - 8). */",
              "void ngc_projectiles_render(short scroll_x, short scroll_y)", "{", "    unsigned char i = cp_head;",
              "    unsigned char sx;", "    unsigned char sy;",
              "    if (projectile_hide) return;",
              "    while (i != 255u) {",
              "        sx = (unsigned char)((unsigned short)(cp_x[i] >> 4) - (unsigned short)scroll_x + 8u);",
              "        sy = (unsigned char)((unsigned short)(cp_y[i] >> 4) - (unsigned short)scroll_y + 8u);",
              "        ngc_sprite_draw(proj_frames[cp_frame[i]], (short)sx - 8, (short)sy - 8); i = cp_next[i];",
              "    }", "}", ""]
    return lines


def boot_lines(values):
    """compileBootstrap script_engine_init: each field's project value, once at boot
    (written by the VM: extern bytes, the signed ones as their byte)."""
    return [f"    {name} = (UBYTE){int(values[name]) & 255}u;  /* engine field */" for name, _ in FIELDS]


def vm_support(project, text, used, memory, variable_ids=None):
    """gbvm.c's part, or None without the translated plugin. used: a scene of the
    export launches projectiles (the pool, which owns the engine fields, is linked).
    variable_ids: variable id -> heap index (the plugin's fields hold a variable's
    number; V3's heap holds only the variables used, GB Studio's is 768 words)."""
    from .translated import runtime
    if runtime(project, "core/projectiles.c") is None:
        return None
    names = [name for name, _ in FIELDS]
    if not used:
        written = sorted(set(names) & set(memory))
        if written or "b_set_removal_script" in text:
            raise CompileError("CustomProjectile: its engine fields (" + ", ".join(written or ["removal script"]) +
                               ") are set but no scene launches a projectile (Launch Projectile)")
        return None
    from .gbvm.emit import engine_field
    values = {}
    for name in names:
        value = engine_field(project, name)
        if type(value) is not int:
            raise CompileError(f"CustomProjectile: engine field {name} = {value!r}: expected a whole number")
        values[name] = value
    ids = [None] * 256
    for key, index in (variable_ids or {}).items():
        if isinstance(key, str) and key.isdecimal() and int(key) < 256:
            ids[int(key)] = index
    return {"boot": values, "removal": "b_set_removal_script" in text, "ids": ids}


def _none(ids):
    """The table's "not a variable" mark: 255, or 0xFFFF past 255 variables."""
    return "0xFFFFu" if any(i is not None and i >= 255 for i in ids) else "255u"


def _id_table(ids):
    wide = _none(ids) == "0xFFFFu"
    values = [(0xFFFF if wide else 255) if i is None else i for i in ids]
    ctype = "unsigned short" if wide else "unsigned char"
    rows = [", ".join(f"{v}u" for v in values[k:k + 16]) for k in range(0, 256, 16)]
    return [f"static const {ctype} ngc_cp_var[256] = {{", *[f"    {r}," for r in rows], "};"]


def vm_source(support):
    """Removal script (the plugin's set_removal_script native, script_execute at
    removal), script_memory for the pool, the engine fields at boot."""
    lines = ["/* CustomProjectile (translated, ngpcraft/projectile_custom.py). */",
             *[f"extern UBYTE {name};" for name, _ in FIELDS],
             "static UWORD ngc_cp_removal_bank;", "static UWORD ngc_cp_removal_addr;", "static UBYTE ngc_cp_removal_set;",
             "/* The plugin stores a variable's NUMBER in its fields (engineFieldSetToValue): GB Studio",
             "   numbers the heap in order of use, so that number is the variable only by chance there,",
             "   and V3's heap holds only the variables used (a raw index would reach the script stacks).",
             "   Here the number is the variable's id; not a variable of the export: reads 0, writes nothing. */",
             *_id_table(support["ids"]),
             "unsigned short ngc_vm_variable(unsigned char i)", "{",
             f"    if (ngc_cp_var[i] == {_none(support['ids'])}) return 0u;", "    return script_memory[ngc_cp_var[i]];", "}",
             "void ngc_vm_variable_set(unsigned char i, unsigned short value)", "{",
             f"    if (ngc_cp_var[i] != {_none(support['ids'])}) script_memory[ngc_cp_var[i]] = value;", "}",
             "/* remove_projectile: script_execute(script_bank, script_address, 0, 0); never set: nothing. */",
             "void ngc_vm_projectile_removal(void)", "{",
             "    if (ngc_cp_removal_set)",
             "        (void)script_execute((UBYTE)ngc_cp_removal_bank,"
             " (UBYTE *)(ngc_banks[ngc_cp_removal_bank] + ngc_cp_removal_addr), 0, 0u);", "}"]
    if support["removal"]:
        lines += ["#ifndef FN_ARG0", "#define FN_ARG0 (-1)", "#define FN_ARG1 (-2)", "#endif",
                  "#ifndef VM_REF_TO_PTR",
                  "#define VM_REF_TO_PTR(idx) (void *)(((idx) < 0) ? THIS->stack_ptr + (idx) : script_memory + (idx))",
                  "#endif",
                  "/* the plugin's native: bank and address of the sub-script (NGPC: two words). */",
                  "static void set_removal_script(SCRIPT_CTX *THIS)", "{",
                  "    UWORD *bank = VM_REF_TO_PTR(FN_ARG1);", "    UWORD *ptr = VM_REF_TO_PTR(FN_ARG0);",
                  "    ngc_cp_removal_bank = *bank; ngc_cp_removal_addr = *ptr; ngc_cp_removal_set = 1u;", "}"]
    lines += ["static void ngc_cp_boot(void)", "{", *boot_lines(support["boot"]),
              "    ngc_cp_removal_set = 0u;", "}"]
    return lines
