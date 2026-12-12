"""Custom Projectile (engine plugin) translated pool against the plugin's own C.

Oracle: the plugin's projectiles.c (archive given with --plugin, never copied into
the repository) compiled by Clang (wasm32) with GB Studio 4.1.3's actor_overlapping_bb,
bb_intersects, tile_at, linked lists and sine table (--engine413). The generated
pool (ngpcraft/projectile_custom.py) is compiled into the same module; both are fed
the same operations (launches with random engine fields, updates with scroll, pause
and VM lock, actors moved, variables written) and compared after each one:
the pool lists, every live projectile, the plugin's globals, the actors (the pool
counts 1/32 px: 2 x the 4.1.3 position), hit and removal scripts, the pictures.

Adaptations of the oracle, the same as the translation's (docs/M8_PLUGINS_TRADUITS.md):
the screen height 144 -> the NGPC view (152); handle_bounce returns when no
projectile follows a removal (the Game Boy reads through a null pointer);
projectiles_init zeroes sine, cosine, x/y_offset and head_pos (GBVM: BSS at boot).
Values stay where SDCC's 16-bit int and wasm's 32-bit int agree (positions below
8192 = 512 px, distances below 64 px between a hookshot head and the player).

--native: the same pool, compiled by cc900, replays an operation list in a ROM
(native emulator, silicon timing, noisy RAM) against the oracle's rows.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from ngpcraft.projectile_custom import FIELDS, custom_projectile_source
from ngpcraft.projectile_runtime import ProjectileDefinition as Def
from tools.demo_backgrounds import write_new
from tools.demo_gbs_scene import write_json
from tools.lab_projectile_pool import original_function
from tools.probe_actor_layout import declaration

ENGINE413 = Path(__file__).resolve().parents[3] / "NgpCraft/_Engine/_reference/gb-studio-4.1.3-engine/appData/src/gb"
VIEW_H = 152
COLL_W, COLL_H = 32, 24
ACTORS = 4
FRAMES = tuple(100 + 3 * i for i in range(200))


def box(x, y, w, h):
    """scene_build.sheet_bounds: 1/32 px, right/bottom inclusive."""
    return (x << 5, ((x + w) << 5) - 1, y << 5, ((y + h) << 5) - 1)


def definitions():
    return tuple(Def(bounds, animations, life, speed, offset, tick, loop, destroy, group, mask)
                 for bounds, animations, life, speed, offset, tick, loop, destroy, group, mask in (
        (box(0, 0, 8, 8), ((0, 2), (3, 5), (6, 8), (9, 11)), 60, 64, 0, 3, True, True, 2, 15),
        (box(-4, -4, 8, 8), ((12, 14),) * 4, 300, 32, 128, 1, False, False, 4, 3),
        (box(2, 2, 4, 4), ((15, 15),) * 4, 0, 96, 512, 15, True, True, 8, 1),
        (box(0, 0, 16, 16), ((16, 19),) * 4, 255, 16, 256, 7, False, True, 2, 14),
        (box(-8, -8, 16, 16), ((20, 24),) * 4, 1, 128, 0, 0, True, False, 4, 15)))


def coll_map():
    """A room: walls on the border and a pillar, ladder flags and one-way tops."""
    data = []
    for y in range(COLL_H):
        for x in range(COLL_W):
            if x in (0, COLL_W - 1) or y in (0, COLL_H - 1):
                data.append(15)
            elif 10 <= x <= 12 and 8 <= y <= 14:
                data.append(15)
            elif y == 18 and 4 <= x <= 20:
                data.append(1)
            elif x == 25 and 5 <= y <= 9:
                data.append(4 | 8)
            else:
                data.append(0x10 if (x * 7 + y) % 11 == 0 else 0)
    return data


def reference_source(plugin, engine=ENGINE413, capacity=6):
    """The plugin's projectiles.c on GB Studio 4.1.3's pieces; ref_* harness."""
    source = (Path(plugin) / "engine/src/core/projectiles.c").read_text(encoding="utf-8").replace("\r\n", "\n")
    types = (Path(plugin) / "engine/include/gbs_types.h").read_text(encoding="utf-8")
    actor_c = (engine / "src/core/actor.c").read_text(encoding="utf-8")
    collision_h = (engine / "include/collision.h").read_text(encoding="utf-8")
    math_c = (engine / "src/core/math.c").read_text(encoding="utf-8")
    sine = re.search(r"const int8_t sine_wave\[256\] = \{.*?\};", math_c, re.S)[0]
    body = source[source.index("#define FIXED 7"):source.index("void set_removal_script")]
    for old, new in (("if ((screen_x > 160 || screen_y > 144))", None),):
        pass
    # NGPC view height (the plugin's 144 is the Game Boy screen).
    old = "(screen_x > 160 || screen_y > 144)"
    assert body.count(old) == 1
    body = body.replace(old, f"(screen_x > 160 || screen_y > {VIEW_H})")
    # No projectile after a removal: the Game Boy reads through a null pointer.
    old = "void handle_bounce(void) BANKED {\n"
    assert body.count(old) == 1
    body = body.replace(old, old + "    if (!projectile) return;\n")
    # Shared values zero at each scene load (the NGPC RAM is random at power-on).
    old = "void projectiles_init(void) BANKED {\n"
    assert body.count(old) == 1
    body = body.replace(old, old + "    sine = 0; cosine = 0; x_offset = 0; y_offset = 0; head_pos.x = 0; head_pos.y = 0;\n")
    bb = original_function(collision_h, "bb_intersects")
    tile = original_function(collision_h, "tile_at")
    overlap = original_function(actor_c, "actor_overlapping_bb")
    prefix = f'''typedef unsigned char UBYTE;typedef signed char BYTE;typedef unsigned char UINT8;typedef signed char INT8;
typedef unsigned short UINT16;typedef short INT16;typedef short WORD;typedef unsigned short UWORD;
typedef signed char int8_t;typedef unsigned char uint8_t;typedef short int16_t;typedef unsigned short uint16_t;
typedef _Bool bool;  /* SDCC stdbool: a 1-bit bool field holds (flags & 2) as 1 */
#define true 1
#define false 0
#define TRUE 1
#define FALSE 0
#define NULL ((void*)0)
#define BANKED
#define NONBANKED
#define OLDCALL
typedef struct {{short x,y;}} point16_t;
typedef struct {{BYTE left,right,top,bottom;}} bounding_box_t;
typedef struct {{unsigned char start,end;}} animation_t;
typedef struct {{unsigned char bank;const void *ptr;}} far_ptr_t;
typedef UBYTE collision_group_e;
#define DIR_DOWN 0
#define DIR_RIGHT 1
#define DIR_UP 2
#define DIR_LEFT 3
#define COLLISION_TOP 0x1
#define COLLISION_BOTTOM 0x2
#define COLLISION_LEFT 0x4
#define COLLISION_RIGHT 0x8
#define COLLISION_ALL 0xF
#define SCRIPT_TERMINATED 0x8000
#define MAX_PROJECTILES {capacity}
#define MAX_PROJECTILE_DEFS 5
#define PROJECTILE_ANIM_NOLOOP 0x01
#define PROJECTILE_STRONG 0x02
#define DEVICE_SCREEN_PX_WIDTH 160
#define DEVICE_SCREEN_PX_HEIGHT {VIEW_H}
#define SIN(a)  (sine_wave[(uint8_t)(a)])
#define COS(a)  (sine_wave[(uint8_t)((uint8_t)(a) + 64u)])
#define IS_FRAME_EVEN ((game_time & 0x1) == 0)
#define LL_PUSH_HEAD(head, item) (item)->next = (head); (head) = (item)
#define LL_REMOVE_ITEM(head, item, prev) if (prev) {{ (prev)->next = (item)->next; }} else {{ (head) = (item)->next; }}
#define LL_REMOVE_HEAD(head) if (head) {{ (head) = (head)->next; }}
#define SWITCH_ROM(b) ((void)(b))
#define CURRENT_BANK 0
static UBYTE _current_bank;
{sine}
static inline void point_translate_angle_to_delta(point16_t *point, uint8_t angle, uint8_t speed) {{
    point->x = ((SIN(angle) * (speed)) >> 7);
    point->y = ((COS(angle) * (speed)) >> 7);
}}
typedef struct actor_t {{ bool collision_enabled; point16_t pos; UBYTE dir; bounding_box_t bounds;
  UBYTE collision_group; far_ptr_t script; UWORD hscript_hit; struct actor_t *prev; }} actor_t;
static actor_t actors[{ACTORS}];
#define PLAYER actors[0]
static UBYTE game_time; static UWORD draw_scroll_x, draw_scroll_y; static UBYTE ref_locked;
static short script_memory[256];
static UBYTE image_tile_width = {COLL_W}, image_tile_height = {COLL_H};
static UBYTE ref_coll[{COLL_W * COLL_H}];
#define ReadBankedUBYTE(p, b) (*(p))
static const UBYTE *collision_ptr = ref_coll; static UBYTE collision_bank;
static unsigned ref_count, ref_logs[64], ref_draw_count, ref_draws[{capacity * 3}];
static UBYTE frame_identity[256]; static const UBYTE *metasprites[256];
typedef struct {{const UBYTE **metasprites;}} spritesheet_t;
static spritesheet_t ref_sheet;
static unsigned allocated_hardware_sprites;
typedef struct SCRIPT_CTX SCRIPT_CTX;
static UBYTE VM_ISLOCKED(void) {{ return ref_locked; }}
void *memcpy(void *dst,const void *src,unsigned long len) {{unsigned char *d=dst;const unsigned char *s=src;
while(len--) *d++=*s++;return dst;}}
static void script_execute(UBYTE bank, const void *ptr, UWORD *handle, UBYTE nargs, ...) {{
  if (handle) {{ ref_logs[ref_count*2] = (unsigned)(((char*)handle-(char*)&actors[0].hscript_hit)/sizeof(actor_t));
    *handle = 1; }} else ref_logs[ref_count*2] = 255u;
  ref_logs[ref_count*2+1] = 0; ref_count++; (void)bank; (void)ptr; (void)nargs; }}
static unsigned move_metasprite(const UBYTE *meta, UBYTE base, unsigned allocated, UBYTE x, UBYTE y) {{
  ref_draws[ref_draw_count*3] = 100u + 3u * (*meta); ref_draws[ref_draw_count*3+1] = x;
  ref_draws[ref_draw_count*3+2] = y; ref_draw_count++; (void)base; (void)allocated; return 1; }}
'''
    prefix += declaration(types, "projectile_def_t") + "\n" + declaration(types, "projectile_t") + "\n"
    prefix += bb.replace("static ", "static ", 1) + "\n" + tile + "\n" + overlap + "\n"
    # script_execute(..., group) of a hit: keep its group in the log.
    body = body.replace("script_execute(hit_actor->script.bank, hit_actor->script.ptr, &(hit_actor->hscript_hit), 1, (UWORD)(projectile->def.collision_group));",
                        "{ script_execute(hit_actor->script.bank, hit_actor->script.ptr, &(hit_actor->hscript_hit), 1, (UWORD)(projectile->def.collision_group)); ref_logs[ref_count*2-1] = projectile->def.collision_group; }")
    # C99 forward declarations the GB file gets from its headers.
    prefix += "void remove_projectile(void);\nvoid change_hookshot_state(void);\n"
    harness = "void ref_reset(void) {unsigned i;projectiles_init();ref_count=0;ref_draw_count=0;\n"
    harness += "for(i=0;i<256;i++){frame_identity[i]=(UBYTE)i;metasprites[i]=frame_identity+i;}ref_sheet.metasprites=metasprites;\n"
    harness += "".join(f"ref_coll[{i}]={v};" for i, v in enumerate(coll_map()) if v) + "\n"
    for i, d in enumerate(definitions()):
        p = f"projectile_defs[{i}]"
        harness += f"{p}.sprite.ptr=&ref_sheet;{p}.sprite.bank=1;{p}.base_tile=0;"
        for field, value in (("life_time", d.life_frames & 255), ("move_speed", d.speed_subpx >> 1),
                             ("initial_offset", d.initial_offset_subpx >> 1), ("anim_tick", d.animation_tick_mask),
                             ("collision_group", d.collision_group), ("collision_mask", d.collision_mask)):
            harness += f"{p}.{field}={value};"
        for field, value in zip(("left", "right", "top", "bottom"), d.bounds_subpx):
            harness += f"{p}.bounds.{field}={value >> 5};"
        for j, (start, end) in enumerate(d.animations):
            harness += f"{p}.animations[{j}].start={start};{p}.animations[{j}].end={end};"
        harness += "\n"
    flags = [int(not d.loop_animation) | (int(not d.destroy_on_hit) << 1) for d in definitions()]
    harness += "}\nstatic const UBYTE ref_flags[5]={" + ",".join(map(str, flags)) + "};\n"
    harness += "void ref_begin(void){ref_count=0;ref_draw_count=0;}\n"
    harness += "void ref_field(unsigned k,unsigned v){switch(k){" + "".join(
        f"case {k}:{name}=({ctype})v;break;" for k, (name, ctype) in enumerate(FIELDS)) + "}}\n"
    harness += "unsigned ref_field_get(unsigned k){switch(k){" + "".join(
        f"case {k}:return (UBYTE){name};" for k, (name, _) in enumerate(FIELDS)) + "}return 0;}\n"
    harness += '''void ref_actor(unsigned i,unsigned x,unsigned y,unsigned flags,unsigned bank,unsigned handle,unsigned prev,
 unsigned dir,short l,short r,short t,short b){actors[i].pos.x=(short)(x>>1);actors[i].pos.y=(short)(y>>1);
 actors[i].collision_enabled=(flags&8)!=0;actors[i].collision_group=(UBYTE)(1u<<i);actors[i].script.bank=bank;
 actors[i].hscript_hit=handle;actors[i].prev=prev==255?NULL:actors+prev;actors[i].dir=dir;
 actors[i].bounds.left=l>>5;actors[i].bounds.right=r>>5;actors[i].bounds.top=t>>5;actors[i].bounds.bottom=b>>5;}
void ref_memory(unsigned i,unsigned v){script_memory[i]=(short)v;}
void ref_launch(unsigned type,unsigned x,unsigned y,unsigned angle){point16_t pos;pos.x=(short)(x>>1);pos.y=(short)(y>>1);
 projectile_launch(type,&pos,angle,ref_flags[type]);}
void ref_update(unsigned time,short sx,short sy,unsigned locked){game_time=(UBYTE)time;draw_scroll_x=sx;draw_scroll_y=sy;
 ref_locked=locked;projectiles_update();}
unsigned ref_get(unsigned field,unsigned i){projectile_t *p=projectiles+i;
switch(field){case 0:return projectiles_active_head?(unsigned)(projectiles_active_head-projectiles):255;
case 1:return projectiles_inactive_head?(unsigned)(projectiles_inactive_head-projectiles):255;
case 2:return p->next?(unsigned)(p->next-projectiles):255;
case 3:return (UWORD)p->pos.x;case 4:return (UWORD)p->pos.y;case 5:return (UWORD)p->delta_pos.x;case 6:return (UWORD)p->delta_pos.y;
case 7:return p->def.life_time;case 8:return p->frame;case 9:return p->frame_start;case 10:return p->frame_end;
case 11:return (UBYTE)p->x;case 12:return (UBYTE)p->y;case 13:return p->dir;case 14:return p->type;case 15:return (UBYTE)p->gravity;
case 16:return p->bounce;case 17:return p->collision;case 18:return p->flags;case 19:return (UBYTE)p->amplitude;
case 20:return (UBYTE)p->frequency;case 21:return p->phase;case 22:return p->anim_noloop|(p->strong<<1);
case 30:return ref_count;case 31:return ref_logs[i];case 32:return ref_draw_count;case 33:return ref_draws[i];
case 34:return (UWORD)(actors[i].pos.x<<1);case 35:return (UWORD)(actors[i].pos.y<<1);case 36:return actors[i].hscript_hit;
case 37:return (UWORD)script_memory[i];case 38:return (UWORD)x_offset;case 39:return (UWORD)y_offset;
case 40:return (UWORD)head_pos.x;case 41:return (UWORD)head_pos.y;case 42:return ref_field_get(i);}return 0;}
'''
    return prefix + body + harness


def generated_source(capacity=6, witness=None):
    actors = f'''static unsigned short act_x[{ACTORS}],act_y[{ACTORS}],gen_handles[{ACTORS}];
static short act_bounds[{ACTORS * 4}];static unsigned char act_flags[{ACTORS}],act_prev[{ACTORS}],act_dir[{ACTORS}],gen_banks[{ACTORS}];
static const unsigned char proj_actor_groups[{ACTORS}]={{1,2,4,8}};
unsigned short script_memory[256];
static unsigned char coll_map[{COLL_W * COLL_H}];
static unsigned gen_count,gen_logs[64],gen_draw_count,gen_draws[{capacity * 3}];
void ngc_projectile_script(unsigned char i,unsigned char group){{
if(gen_banks[i]&&(gen_handles[i]&0x8000u)){{gen_logs[gen_count*2]=i;gen_logs[gen_count*2+1]=group;gen_count++;gen_handles[i]=1;}}}}
unsigned short ngc_vm_variable(unsigned char i){{return script_memory[i];}}
void ngc_vm_variable_set(unsigned char i,unsigned short v){{script_memory[i]=v;}}
void ngc_vm_projectile_removal(void){{gen_logs[gen_count*2]=255u;gen_logs[gen_count*2+1]=0;gen_count++;}}
void ngc_sprite_draw(unsigned short frame,short x,short y){{gen_draws[gen_draw_count*3]=frame;
gen_draws[gen_draw_count*3+1]=(unsigned char)(x+8);gen_draws[gen_draw_count*3+2]=(unsigned char)(y+8);gen_draw_count++;}}
'''
    pool = "\n".join(custom_projectile_source(definitions(), FRAMES, capacity=capacity, view_h=VIEW_H,
                                              coll_w=COLL_W, coll_h=COLL_H, coll_map="coll_map", actor_count=ACTORS))
    if witness == "units":       # the V3 core's 1/32 px kept: speeds not halved
        pool = pool.replace("cp_x[i] = (short)(x >> 1); cp_y[i] = (short)(y >> 1);", "cp_x[i] = (short)x; cp_y[i] = (short)y;")
    elif witness == "anchor":    # the plugin's x_offset += delta y "fixed"
        pool = pool.replace("cp_xoff = (short)(cp_xoff + cp_dy[cp_i]);", "cp_yoff = (short)(cp_yoff + cp_dy[cp_i]);")
    elif witness is not None:
        raise ValueError("unknown witness")
    # Same module as the oracle: the plugin's global names get a prefix here.
    pool = re.sub(r"(?<![\w])projectile_(?=(type|pause|hide|no_lifetime|no_bounds|collision|bounce|gravity|actor|"
                  r"distance2?|amplitude|frequency|phase|hookshot_state|delta_x|delta_y|flags|launch_orbit)\b)",
                  "gen_projectile_", pool)
    harness = '''
void gen_reset(void){unsigned i;ngc_projectiles_init();gen_count=0;gen_draw_count=0;
'''
    # The whole map (a RAM copy of the ROM table: zeros included, the RAM is random).
    harness += f"for(i=0;i<{COLL_W * COLL_H};i++)coll_map[i]=gen_coll[i];}}\n"
    harness = ("static const unsigned char gen_coll[" + str(COLL_W * COLL_H) + "]={" +
               ",".join(map(str, coll_map())) + "};\n") + harness
    harness += "void gen_begin(void){gen_count=0;gen_draw_count=0;}\n"
    harness += "void gen_field(unsigned k,unsigned v){switch(k){" + "".join(
        f"case {k}:gen_{name}=({ctype})v;break;" for k, (name, ctype) in enumerate(FIELDS)) + "}}\n"
    harness += "unsigned gen_field_get(unsigned k){switch(k){" + "".join(
        f"case {k}:return (unsigned char)gen_{name};" for k, (name, _) in enumerate(FIELDS)) + "}return 0;}\n"
    harness += '''void gen_actor(unsigned i,unsigned x,unsigned y,unsigned flags,unsigned bank,unsigned handle,unsigned prev,
 unsigned dir,short l,short r,short t,short b){act_x[i]=x;act_y[i]=y;act_flags[i]=flags;gen_banks[i]=bank;gen_handles[i]=handle;
 act_prev[i]=prev;act_dir[i]=dir;act_bounds[i*4]=l;act_bounds[i*4+1]=r;act_bounds[i*4+2]=t;act_bounds[i*4+3]=b;}
void gen_memory(unsigned i,unsigned v){script_memory[i]=v;}
void gen_launch(unsigned type,unsigned x,unsigned y,unsigned angle){ngc_projectile_launch(type,x,y,angle);}
void gen_update(unsigned time,short sx,short sy,unsigned locked){ngc_projectiles_update(time,sx,sy,locked);
 ngc_projectiles_render(sx,sy);}
unsigned gen_get(unsigned field,unsigned i){
switch(field){case 0:return cp_head;case 1:return cp_free;case 2:return cp_next[i];
case 3:return (unsigned short)cp_x[i];case 4:return (unsigned short)cp_y[i];case 5:return (unsigned short)cp_dx[i];case 6:return (unsigned short)cp_dy[i];
case 7:return cp_life[i];case 8:return cp_frame[i];case 9:return cp_start[i];case 10:return cp_end[i];
case 11:return (unsigned char)cp_px[i];case 12:return (unsigned char)cp_py[i];case 13:return cp_dir[i];case 14:return cp_type[i];
case 15:return (unsigned char)cp_gravity[i];case 16:return cp_bounce[i];case 17:return cp_collision[i];case 18:return cp_flags[i];
case 19:return (unsigned char)cp_amp[i];case 20:return (unsigned char)cp_freq[i];case 21:return cp_phase[i];case 22:return cp_anim[i];
case 30:return gen_count;case 31:return gen_logs[i];case 32:return gen_draw_count;case 33:return gen_draws[i];
case 34:return act_x[i];case 35:return act_y[i];case 36:return gen_handles[i];
case 37:return script_memory[i];case 38:return (unsigned short)cp_xoff;case 39:return (unsigned short)cp_yoff;
case 40:return (unsigned short)cp_head_x;case 41:return (unsigned short)cp_head_y;case 42:return gen_field_get(i);}return 0;}
'''
    # The oracle's script_memory is its own (short[256]): the pool's gets a prefix too.
    return re.sub(r"\bscript_memory\b", "gen_script_memory", actors + pool + harness)


# Operations, shared by the wasm comparison and the native replay:
# [kind, args]: reset; field k v; actor i x y flags bank handle prev dir l r t b; memory i v;
# launch type x y angle; update time sx sy locked.
REPLAY = r'''const fs=require('fs'),e=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(process.argv[2]))).exports;
const capacity=Number(process.argv[3]),ops=JSON.parse(fs.readFileSync(process.argv[4]));let checked=0;
const seen={hits:0,removals:0,draws:0,types:new Set(),hookStates:new Set()};
function snapshot(p){const g=e[p+'_get'];let active=[],free=[];
for(let i=g(0,0);i!==255;i=g(2,i)){if(active.length>capacity)throw Error(p+' active cycle');active.push(i);}
for(let i=g(1,0);i!==255;i=g(2,i)){if(free.length>capacity)throw Error(p+' free cycle');free.push(i);}
if(new Set([...active,...free]).size!==capacity)throw Error(p+' lost slot');
return {active,free,slots:active.map(i=>[i,...Array.from({length:20},(_,j)=>g(j+3,i))]),
actors:Array.from({length:4},(_,i)=>[g(34,i),g(35,i),g(36,i)]),logs:Array.from({length:g(30,0)*2},(_,i)=>g(31,i)),
draws:Array.from({length:g(32,0)*3},(_,i)=>g(33,i)),memory:[g(37,1),g(37,2),g(37,3),g(37,4)],
shared:[g(38,0),g(39,0),g(40,0),g(41,0)],fields:Array.from({length:19},(_,i)=>g(42,i))};}
const rows=[];
for(const [op,args] of ops){e.ref_begin();e.gen_begin();e['ref_'+op](...args);e['gen_'+op](...args);
const a=snapshot('ref'),b=snapshot('gen');
if(JSON.stringify(a)!==JSON.stringify(b)){process.stdout.write(JSON.stringify({checked,op,args,expected:a,actual:b,mismatches:1}));process.exit(0);}
checked++;for(let i=0;i<a.logs.length;i+=2){if(a.logs[i]===255)seen.removals++;else seen.hits++;}seen.draws+=a.draws.length/3;
for(const s of a.slots)seen.types.add(s[12]);seen.hookStates.add(a.fields[14]);
if(process.argv[5])rows.push(a);}
if(process.argv[5])fs.writeFileSync(process.argv[5],JSON.stringify(rows));
process.stdout.write(JSON.stringify({checked,mismatches:0,hits:seen.hits,removals:seen.removals,draws:seen.draws,
types:[...seen.types].sort(),hookStates:[...seen.hookStates].sort()}));'''


def operations(seed=4132, steps=40000, capacity=6):
    """Directed cases for each motion type, then a random walk."""
    import random
    rnd = random.Random(seed)
    ops = []
    add = lambda kind, *args: ops.append([kind, list(args)])
    F = {name: k for k, (name, _) in enumerate(FIELDS)}

    def actor(i, x, y, flags=8, bank=1, handle=0x8000, d=None, b=(-256, 255, -256, 255)):
        add("actor", i, x, y, flags, bank, handle, 255 if i == ACTORS - 1 else i + 1, i % 4 if d is None else d, *b)

    def reset():
        add("reset")
        for k, (name, _) in enumerate(FIELDS):
            add("field", k, {"projectile_distance": 6, "projectile_delta_x": 1, "projectile_delta_y": 2}.get(name, 0))
        for i in range(ACTORS):
            actor(i, 4096 + 2048 * i, 3072 + 1024 * i)
        add("memory", 1, 40), add("memory", 2, 65530)

    def run(frames, sx=0, sy=0, start=0, locked=0):
        for t in range(start, start + frames):
            add("update", t & 0xFFFF, sx, sy, locked)

    # One scenario per motion type, each direction, with and without bounce / gravity.
    for ptype in range(8):
        for angle in (0, 64, 128, 192, 40, 150):
            reset()
            add("field", F["projectile_type"], ptype)
            add("field", F["projectile_amplitude"], 40), add("field", F["projectile_frequency"], 9)
            add("field", F["projectile_phase"], 17), add("field", F["projectile_distance2"], 5 if ptype != 1 else 24)
            add("field", F["projectile_gravity"], 2 if ptype == 1 else 0)
            add("field", F["projectile_collision"], (ptype + angle) % 4), add("field", F["projectile_bounce"], 20)
            add("field", F["projectile_actor"], 1 if ptype in (4, 6) else 0)
            add("field", F["projectile_launch_orbit"], angle & 1 or ptype == 4)
            add("field", F["projectile_flags"], (angle >> 4) & 15)
            add("field", F["projectile_distance"], 0)
            add("launch", angle % 5, 4096, 3072, angle)
            if ptype == 5:     # hookshot chain: links 1..3
                for link in (1, 2, 3):
                    add("field", F["projectile_distance"], link)
                    add("launch", 3, 4096, 3072, angle)
            run(20)
            if ptype == 5:
                for state in (1, 2, 3, 5):
                    add("field", F["projectile_hookshot_state"], state)
                    run(6, start=20 + state * 6)
            run(80, start=60)
    # Pause, lock, hide, infinite life, no bounds.
    for pause, locked in ((1, 0), (2, 1), (2, 0)):
        reset()
        for k in range(capacity + 1):
            add("launch", k % 5, 4096 + 64 * k, 3072, (k * 53) & 255)
        add("field", F["projectile_pause"], pause)
        run(10, locked=locked)
        add("field", F["projectile_pause"], 0)
        add("field", F["projectile_hide"], 1), run(4)
        add("field", F["projectile_no_lifetime"], 1), add("field", F["projectile_no_bounds"], 1), run(400, start=10)
    # Hits: each actor in range, script present/absent/busy, ignore player.
    for target in range(ACTORS):
        for flags in (0, 8):
            reset()
            add("field", F["projectile_flags"], flags)
            actor(target, 4096, 3072, b=(-1024, 1024, -1024, 1024))
            for k in range(capacity):
                add("launch", k % 5, 4096, 3072, 64)
            run(12)
    # Random walk.
    reset()
    scroll = [0, 8, 100, 250, 300, 1000]
    for _ in range(steps):
        op = rnd.randrange(14)
        if op < 3:
            add("launch", rnd.randrange(5), 512 + rnd.randrange(14000), 512 + rnd.randrange(14000), rnd.randrange(256))
        elif op < 8:
            add("update", rnd.randrange(65536), rnd.choice(scroll), rnd.choice(scroll), rnd.randrange(2))
        elif op < 11:
            k, (name, _) = (lambda k: (k, FIELDS[k]))(rnd.randrange(len(FIELDS)))
            value = {"projectile_type": rnd.randrange(8), "projectile_pause": rnd.randrange(3),
                     "projectile_hookshot_state": rnd.choice((0, 1, 2, 3, 4, 5)),
                     "projectile_actor": rnd.randrange(ACTORS), "projectile_collision": rnd.randrange(4),
                     "projectile_delta_x": rnd.randrange(1, 5), "projectile_delta_y": rnd.randrange(1, 5),
                     "projectile_distance": rnd.randrange(-3, 4)}.get(name, rnd.randrange(256))
            if name in ("projectile_gravity", "projectile_distance2"):
                value = rnd.randrange(-15, 16) & 255
            add("field", k, value)
        elif op < 13:
            i = rnd.randrange(ACTORS)
            l, t = -32 * rnd.randrange(16), -32 * rnd.randrange(16)
            # 1/32 px of a 4.1.3 position (1/16 px): even.
            actor(i, 1024 + 2 * rnd.randrange(6000), 1024 + 2 * rnd.randrange(6000), rnd.choice((0, 8)), rnd.randrange(2),
                  rnd.choice((0x8000, 1)), rnd.randrange(4), (l, l + 32 * rnd.randrange(1, 32) - 1, t, t + 32 * rnd.randrange(1, 32) - 1))
        elif rnd.randrange(40) == 0:
            reset()
        else:
            add("memory", rnd.randrange(1, 5), rnd.randrange(-40, 41) & 0xFFFF)
    return ops


def run(out, plugin, clang, capacity=6, witness=None, engine=ENGINE413, steps=40000, rows=False):
    out = Path(out)
    if out.exists():
        raise ValueError("output must be new")
    out.mkdir(parents=True)
    source = reference_source(plugin, engine, capacity) + "\n" + generated_source(capacity, witness)
    write_new(out / "comparison.c", source.encode("utf-8"))
    p = subprocess.run([clang, "--target=wasm32", "-nostdlib", "-O2", "-fno-builtin", "-Wl,--no-entry",
                        "-Wl,--export-all", "-Wno-everything", str(out / "comparison.c"), "-o", str(out / "comparison.wasm")],
                       capture_output=True, text=True, timeout=120)
    if p.returncode:
        raise ValueError(p.stderr[-4000:])
    ops = operations(steps=steps, capacity=capacity)
    write_json(out / "operations.json", ops)
    write_new(out / "replay.js", REPLAY.encode("utf-8"))
    args = ["node", str(out / "replay.js"), str(out / "comparison.wasm"), str(capacity), str(out / "operations.json")]
    if rows:
        args.append(str(out / "expected.json"))
    p = subprocess.run(args, capture_output=True, text=True, timeout=600)
    report = {"returncode": p.returncode, "stderr": p.stderr[-4000:], "witness": witness, "operations": len(ops),
              "plugin_sha256": hashlib.sha256((Path(plugin) / "engine/src/core/projectiles.c").read_bytes()).hexdigest(),
              "engine413": str(engine)}
    if not p.returncode:
        report.update(json.loads(p.stdout))
    write_json(out / "comparison.json", report)
    return report


LOG_WORDS = 32
FIELD_COUNT = 20      # slot fields 3..22 of ref_get / gen_get


def snapshot_row(s, capacity):
    """A wasm snapshot (REPLAY) as the native observer's row of words."""
    nxt = {}
    for order in (s["active"], s["free"]):
        for k, i in enumerate(order):
            nxt[i] = order[k + 1] if k + 1 < len(order) else 255
    slots = {row[0]: row[1:] for row in s["slots"]}
    row = [s["active"][0] if s["active"] else 255, s["free"][0] if s["free"] else 255,
           len(s["logs"]) // 2, len(s["draws"]) // 3]
    for a in s["actors"]:
        row += a
    for i in range(capacity):
        row += [nxt[i], int(i in slots)] + (slots[i] if i in slots else [0] * FIELD_COUNT)
    row += (s["logs"] + [0] * LOG_WORDS)[:LOG_WORDS]
    row += (s["draws"] + [0] * (capacity * 3))[:capacity * 3]
    return row + s["memory"] + s["shared"] + s["fields"]


def native_run(out, plugin, clang, toolchain, emulator, bios, capacity=6, steps=600, engine=ENGINE413):
    """The pool compiled by cc900 in a ROM replays the operations; rows against the oracle."""
    from ngpcraft.compiler import analyze
    from ngpcraft.emitter import export
    from ngpcraft.toolchain import build_rom
    from tools.probe_rom import power_on_ram
    out = Path(out)
    report = run(out, plugin, clang, capacity, engine=engine, steps=steps, rows=True)
    if report.get("mismatches") != 0:
        raise ValueError("wasm comparison fails first: " + json.dumps(report)[:2000])
    ops = json.loads((out / "operations.json").read_text(encoding="utf-8"))
    expected = [snapshot_row(s, capacity) for s in json.loads((out / "expected.json").read_text(encoding="utf-8"))]
    manifest = export(analyze({"schema": "ngpcraft-ir/0.1", "start": "probe", "scenes": [{"id": "probe"}]}), out / "export", "rom")
    source = generated_source(capacity)
    # Private test object: every function and variable file-local (the link audit
    # expects the probe export's public symbols only).
    source = re.sub(r"(?m)^(unsigned char|unsigned short|unsigned|void|signed char|short) ((?:ngc_|gen_|cp_)\w+)\(",
                    r"static \1 \2(", source)
    source = re.sub(r"(?m)^(unsigned char|unsigned short|signed char|short) ((?:gen_|cp_)\w+(?:\[\d+\])?;)",
                    r"static \1 \2", source)
    source = re.sub(r"(?m)^(static )?unsigned gen_", "static unsigned gen_", source)
    kinds = {"reset": 0, "field": 1, "actor": 2, "memory": 3, "launch": 4, "update": 5}
    source += "\nstatic unsigned short replay_position;\nstatic const unsigned short replay_ops[" + str(len(ops)) + "][13] = {\n"
    for name, args in ops:
        words = [kinds[name], *[int(v) for v in args]] + [0] * (12 - len(args))
        source += "    {" + ", ".join("0x%04Xu" % (v & 65535) for v in words) + "},\n"
    source += "};\n"
    source += f"""void ngc_game_init(void)
{{
    unsigned short k;
    replay_position = 0u;
    /* the stubs' state, random at power-on (the oracle's wasm memory is zero) */
    gen_reset();
    for (k = 0u; k < {len(FIELDS)}u; ++k) gen_field(k, 0u);
    for (k = 0u; k < 256u; ++k) gen_memory(k, 0u);
    for (k = 0u; k < {ACTORS}u; ++k) gen_actor(k, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0, 0, 0, 0);
    *(volatile unsigned short *)0x6000 = 0xC0DEu; *(volatile unsigned short *)0x6002 = 65535u;
}}
void ngc_game_tick(void)
{{
    const unsigned short *args;
    volatile unsigned short *row;
    unsigned short i;
    unsigned short j;
    unsigned char slot;
    unsigned char active;
    if (replay_position >= {len(ops)}u) return;
    args = replay_ops[replay_position] + 1; gen_begin();
    switch (replay_ops[replay_position][0]) {{
    case 0u: gen_reset(); break;
    case 1u: gen_field(args[0], args[1]); break;
    case 2u: gen_actor(args[0], args[1], args[2], args[3], args[4], args[5], args[6], args[7],
                       (short)args[8], (short)args[9], (short)args[10], (short)args[11]); break;
    case 3u: gen_memory(args[0], args[1]); break;
    case 4u: gen_launch(args[0], args[1], args[2], args[3]); break;
    case 5u: gen_update(args[0], (short)args[1], (short)args[2], args[3]); break;
    }}
    row = (volatile unsigned short *)0x6004;
    *row++ = (unsigned short)gen_get(0u, 0u); *row++ = (unsigned short)gen_get(1u, 0u);
    *row++ = (unsigned short)gen_get(30u, 0u); *row++ = (unsigned short)gen_get(32u, 0u);
    for (i = 0u; i < {ACTORS}u; ++i) {{
        *row++ = (unsigned short)gen_get(34u, i); *row++ = (unsigned short)gen_get(35u, i); *row++ = (unsigned short)gen_get(36u, i);
    }}
    for (i = 0u; i < {capacity}u; ++i) {{
        active = 0u; slot = cp_head;
        while (slot != 255u) {{ if (slot == i) {{ active = 1u; break; }} slot = cp_next[slot]; }}
        *row++ = (unsigned short)gen_get(2u, i); *row++ = active;
        for (j = 3u; j < {3 + FIELD_COUNT}u; ++j) *row++ = active ? (unsigned short)gen_get(j, i) : 0u;
    }}
    for (i = 0u; i < {LOG_WORDS}u; ++i) *row++ = i < gen_count * 2u ? (unsigned short)gen_get(31u, i) : 0u;
    for (i = 0u; i < {capacity * 3}u; ++i) *row++ = i < gen_draw_count * 3u ? (unsigned short)gen_get(33u, i) : 0u;
    *row++ = (unsigned short)gen_get(37u, 1u); *row++ = (unsigned short)gen_get(37u, 2u);
    *row++ = (unsigned short)gen_get(37u, 3u); *row++ = (unsigned short)gen_get(37u, 4u);
    for (i = 38u; i < 42u; ++i) *row++ = (unsigned short)gen_get(i, 0u);
    for (i = 0u; i < {len(FIELDS)}u; ++i) *row++ = (unsigned short)gen_get(42u, i);
    *(volatile unsigned short *)0x6002 = replay_position;
    *(volatile unsigned short *)0x6000 = 0xC0DEu;
    ++replay_position;
}}
"""
    path = out / "export/src/game.c"
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        f.write(source)
    os.replace(tmp, path)
    manifest["sha256"]["src/game.c"] = hashlib.sha256(path.read_bytes()).hexdigest()
    write_json(out / "export/export.json", manifest)
    build = build_rom(out / "export", toolchain)
    if build["link_audit"]["stack"]["static_ram_end"] > 0x6000:
        raise ValueError("observer overlaps linked RAM")
    row_words = len(expected[0])
    if 4 + row_words * 2 > 1024:
        raise ValueError("observer rows exceed the scratch RAM")
    sys.path.insert(0, str(Path(emulator).resolve()))
    from core import native
    rom = (out / "export/rom/game.ngc").read_bytes()
    machine = native.NativeMachine(rom, bios=Path(bios).read_bytes())
    if not Path(machine._lib._name).resolve().is_relative_to(Path(emulator).resolve()):
        raise ValueError("unexpected native core")
    machine.set_timing_silicon(word_wait=10, bios_wait=8)
    machine.reset(bios_handoff=True)
    power_on_ram(machine, "noise")
    machine.set_breakpoints([build["link_audit"]["public_symbols"]["_ngc_game_tick"]["address"]])
    actual, errors = [], []
    for _ in range(len(ops) + 2):
        stop, _ = machine.run(3_000_000, record=False)
        if stop.stop_status != 40:
            raise ValueError("ROM replay tick not reached")
        header = machine.read(0x6000, 4)
        if int.from_bytes(header[:2], "little") != 0xC0DE:
            raise ValueError("observer marker missing")
        index = int.from_bytes(header[2:], "little")
        if index == 65535:
            continue
        if index != len(actual):
            raise ValueError("unexpected replay order")
        data = machine.read(0x6004, row_words * 2)
        row = [int.from_bytes(data[i:i + 2], "little") for i in range(0, len(data), 2)]
        actual.append(row)
        if row != expected[index]:
            errors.append({"index": index, "operation": ops[index],
                           "fields": [[i, x, y] for i, (x, y) in enumerate(zip(expected[index], row)) if x != y]})
        if len(actual) == len(ops):
            break
    if len(actual) != len(ops):
        raise ValueError("native replay incomplete")
    result = {"operations": len(ops), "mismatch_operations": len(errors), "first_errors": errors[:5],
              "rom_sha256": hashlib.sha256(rom).hexdigest(), "silicon": {"word_wait": 10, "bios_wait": 8},
              "ram": "noise", "static_ram_bytes": build["link_audit"]["static_ram_bytes"],
              "scope": "pool compiled by cc900, stub actors/scripts/sprites; no VM, no pixels"}
    write_json(out / "native.json", result)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--plugin", type=Path, required=True)
    p.add_argument("--clang", default=os.environ.get("NGC_TEST_CLANG"))
    p.add_argument("--engine413", type=Path, default=ENGINE413)
    p.add_argument("--witness", choices=("units", "anchor"))
    p.add_argument("--steps", type=int, default=40000)
    p.add_argument("--native", action="store_true", help="cc900 ROM replay (needs --toolchain --emulator --bios)")
    p.add_argument("--toolchain", type=Path)
    p.add_argument("--emulator", type=Path)
    p.add_argument("--bios", type=Path)
    a = p.parse_args()
    if a.native:
        r = native_run(a.out, a.plugin, a.clang, a.toolchain, a.emulator, a.bios, steps=min(a.steps, 600), engine=a.engine413)
        print(json.dumps(r)[:3000])
        raise SystemExit(0 if r["mismatch_operations"] == 0 else 1)
    r = run(a.out, a.plugin, a.clang, witness=a.witness, engine=a.engine413, steps=a.steps)
    print(json.dumps({k: v for k, v in r.items() if k not in ("expected", "actual")})[:3000])
    raise SystemExit(0 if r.get("mismatches") == (1 if a.witness else 0) else 1)


if __name__ == "__main__":
    main()


# Custom Projectile events (the plugin's eventCustomProjectile.js inputs), one per
# launch of tools/lab_projectile_events.plan: each motion type once.
EVENT_ARGS = (
    dict(projectile=3, amplitude=30, frequency=10, phase=64),                        # sine
    dict(projectile=2, distance=2),                                                  # boomerang
    dict(projectile=1, arc_height=40, gravity=6, collision=2, bounce=24),            # arc, bounce
    dict(projectile=0, death=2, script="removal"),                                   # default, script
    dict(projectile=4, actor="player", orbit_amplitude=100, orbit_frequency=20,
         orbit_phase=64, orbit_x_offset=0, orbit_y_offset=0, launch=False, lifetime=True),   # orbit
    dict(projectile=6, actor="gun", orbit_x_offset=8, orbit_y_offset=0, dir_offset=2),       # anchor
    dict(projectile=7, customX="42", customY="43"),                                  # custom deltas
    dict(projectile=0, ignore=True, death=1, varX="40", varY="41"),                  # vars at removal
    dict(projectile=1, arc_height=30, gravity=4, collision=3, bounce=20, bounds=True),
    dict(projectile=5, hookshot_chain=0),                                            # hookshot head
)
# Variables of their own: lab_projectile_events counts hit scripts in 20..31.
REMOVAL_VAR = 44
# Set first: the custom motion's deltas (1/16 px per frame: 0.75 px right, 0.25 px up), and
# the removal position's variables (a variable only named in the plugin's field is not one
# of the export's: projectile_custom.py vm_source).
START_VALUES = {"42": 12, "43": 4, "40": 0, "41": 0}


def demo_project(root, plugin):
    """lab_projectile_events' project (Sample Town, a gun actor launching ten
    projectiles), the plugin in plugins/CustomProjectile, a Custom Projectile
    event before each launch; its removal script counts in REMOVAL_VAR, the
    custom motion and the removal position use START_VALUES' variables."""
    import copy
    import shutil
    from tools.demo_actor_moves import ev, num
    from tools.lab_projectile_events import project_case
    project = project_case(Path(root))
    shutil.copytree(plugin, project / "plugins" / "CustomProjectile")
    gun = next((project / "project/scenes").rglob("actors/gun.gbsres"))
    actor = json.loads(gun.read_text(encoding="utf-8"))
    script, k = [], 0
    for event in actor["updateScript"]:
        if event["command"] == "EVENT_LAUNCH_PROJECTILE":
            args = copy.deepcopy(EVENT_ARGS[k % len(EVENT_ARGS)])
            if args.get("script") == "removal":
                args["script"] = [ev(f"removal-{k}", "EVENT_INC_VALUE", variable=str(REMOVAL_VAR))]
            script.append(ev(f"custom-{k}", "FO_EVENT_CUSTOM_PROJECTILE", **args))
            k += 1
        script.append(event)
    actor["updateScript"] = [ev(f"delta-{v}", "EVENT_SET_VALUE", variable=v, value=num(n))
                             for v, n in START_VALUES.items()] + script
    write_json(gun, actor)
    return project
