/* Minimal adapters around the UNMODIFIED Shmup Reloaded (4.1.2) shmup.c and trigger.c
 * (Shin, WTFPL) and GB Studio 4.1.2 camera.c, for tools/lab_shmup_reloaded.py.
 * GB Studio 4.1.2 types: point16_t is int16_t (16 subpixels per pixel), bounding boxes
 * in pixels, camera_x INT16. Placeholders: @VIEW_H@, @WIDTH@, @HEIGHT@, @MAP@, @ACTORS@,
 * @FIELDS@ (engine field values, 4.1.2 units), @TRIGGER_BODY@, @CAMERA_BODY@, @BODY@.
 * The player is actors[0]; actors[1..] are positioned before each step from what the ROM
 * showed; the actor list is PLAYER.prev -> actors[1] -> actors[2] ...
 * Core behaviour the plugin calls into (actors_handle_player_collision) is the V3 core's,
 * GB Studio 4.3.2 actor.c (collision group mask), as tests/genre_reference.c.
 * Every script_execute is logged as (step, tag, argument).
 * Compiled by Clang for wasm32 (int is 32 bits there; the Game Boy's is 16: the plugin's
 * reachable values do not depend on it, tools/lab_shmup_reloaded.py). */
typedef unsigned char UBYTE; typedef signed char BYTE; typedef unsigned short UWORD; typedef short WORD;
typedef unsigned char UINT8; typedef signed char INT8; typedef unsigned short UINT16; typedef short INT16;
typedef unsigned char uint8_t; typedef signed char int8_t; typedef short int16_t; typedef unsigned short uint16_t;
typedef UBYTE direction_e;
typedef struct { int16_t x, y; } point16_t;
typedef struct { BYTE left, right, top, bottom; } bounding_box_t;
typedef struct { UBYTE bank; const void *ptr; } far_ptr_t;
typedef struct actor_t { point16_t pos; bounding_box_t bounds; UBYTE dir, collision_enabled, collision_group,
    move_speed, animation; far_ptr_t script; struct actor_t *prev, *next; } actor_t;
typedef struct trigger_t { uint8_t x, y, width, height; far_ptr_t script; uint8_t script_flags; } trigger_t;
#define BANKED
#define NONBANKED
#define TRUE 1
#define FALSE 0
#define NULL ((void *)0)
#define MIN(a, b) (((a) < (b)) ? (a) : (b))
#define MAX(a, b) (((a) > (b)) ? (a) : (b))
#define DIR_DOWN 0
#define DIR_RIGHT 1
#define DIR_UP 2
#define DIR_LEFT 3
#define DIR_NONE 4
#define ANGLE_0DEG 0
#define ANGLE_45DEG 32
#define ANGLE_90DEG 64
#define ANGLE_135DEG 96
#define ANGLE_180DEG 128
#define ANGLE_225DEG 160
#define ANGLE_270DEG 192
#define ANGLE_315DEG 224
#define COLLISION_TOP 0x1
#define COLLISION_BOTTOM 0x2
#define COLLISION_LEFT 0x4
#define COLLISION_RIGHT 0x8
#define COLLISION_ALL 0xF
#define COLLISION_GROUP_MASK 0xF
#define PLAYER_HURT_IFRAMES 20
#define CAMERA_LOCK_X_FLAG 0x01
#define CAMERA_LOCK_Y_FLAG 0x02
#define CAMERA_LOCK_FLAG (CAMERA_LOCK_X_FLAG | CAMERA_LOCK_Y_FLAG)
#define SCREEN_WIDTH 160
#define SCREEN_HEIGHT @VIEW_H@
#define SCREEN_WIDTH_HALF 80
#define SCREEN_HEIGHT_HALF (@VIEW_H@ >> 1)
#define MAX_TRIGGERS 31
#define NO_TRIGGER_COLLISON 0xFF
#define TRIGGER_HAS_ENTER_SCRIPT 1
#define TRIGGER_HAS_LEAVE_SCRIPT 2
#define J_RIGHT 0x01
#define J_LEFT 0x02
#define J_UP 0x04
#define J_DOWN 0x08
#define J_A 0x10
#define J_B 0x20
UBYTE joy, last_joy, recent_joy;
#define INPUT_LEFT (joy & J_LEFT)
#define INPUT_RIGHT (joy & J_RIGHT)
#define INPUT_UP (joy & J_UP)
#define INPUT_DOWN (joy & J_DOWN)
#define INPUT_RECENT_LEFT ((recent_joy & J_LEFT) || (!recent_joy && (joy & J_LEFT)))
#define INPUT_RECENT_RIGHT ((recent_joy & J_RIGHT) || (!recent_joy && (joy & J_RIGHT)))
#define INPUT_RECENT_UP ((recent_joy & J_UP) || (!recent_joy && (joy & J_UP)))
#define INPUT_RECENT_DOWN ((recent_joy & J_DOWN) || (!recent_joy && (joy & J_DOWN)))
UINT8 game_time;
#define IS_FRAME_ODD ((game_time & 0x1) == 1)
UBYTE player_moving, player_iframes;
actor_t *player_collision_actor;
#define ACTORS @ACTORS@
actor_t actors[ACTORS];
#define PLAYER actors[0]
UBYTE image_tile_width = @WIDTH@, image_tile_height = @HEIGHT@;
UINT16 image_width = @WIDTH@ * 8, image_height = @HEIGHT@ * 8;
static const UBYTE collision_map[@WIDTH@ * @HEIGHT@] = {@MAP@};

/* Log of script starts: (step, tag, argument). */
static int step_no, log_n, log_t[4096], log_a[4096], log_b[4096];
static void log_call(int tag, int arg) { if (log_n < 4096) { log_t[log_n] = step_no; log_a[log_n] = tag; log_b[log_n] = arg; } log_n++; }
#define script_execute(bank, ptr, handle, nargs, arg) log_call((int)(unsigned long)(ptr), (int)(arg))

/* GB Studio 4.1.2 actor.h / actor.c (actor_set_anim keeps the animation index here). */
static void actor_set_anim(actor_t *a, UBYTE anim) { a->animation = anim; }
static void actor_set_anim_idle(actor_t *a) { actor_set_anim(a, a->dir); }
static void actor_set_dir(actor_t *a, direction_e dir, UBYTE moving) { a->dir = dir; actor_set_anim(a, moving ? dir + 4 : dir); }
static void player_register_collision_with(actor_t *a) { player_collision_actor = a; }
/* GB Studio 4.1.2 collision.h bb_intersects and tile_at, actor.c actor_overlapping_player. */
static UBYTE bb_intersects(bounding_box_t *bb_a, point16_t *offset_a, bounding_box_t *bb_b, point16_t *offset_b) {
    if (((offset_b->x >> 4) + bb_b->left   > (offset_a->x >> 4) + bb_a->right) ||
        ((offset_b->x >> 4) + bb_b->right  < (offset_a->x >> 4) + bb_a->left)) return FALSE;
    if (((offset_b->y >> 4) + bb_b->top    > (offset_a->y >> 4) + bb_a->bottom) ||
        ((offset_b->y >> 4) + bb_b->bottom < (offset_a->y >> 4) + bb_a->top)) return FALSE;
    return TRUE;
}
static UBYTE tile_at(UBYTE tx, UBYTE ty) {
    if ((tx < image_tile_width) && (ty < image_tile_height))
        return collision_map[(ty * (UINT16)image_tile_width) + tx];
    return COLLISION_ALL;
}
static actor_t *actor_overlapping_player(UBYTE inc_noclip) {
    actor_t *actor = PLAYER.prev;
    while (actor) {
        if (!inc_noclip && !actor->collision_enabled) { actor = actor->prev; continue; };
        if (bb_intersects(&PLAYER.bounds, &PLAYER.pos, &actor->bounds, &actor->pos)) return actor;
        actor = actor->prev;
    }
    return NULL;
}
/* GB Studio 4.1.2 math.h. */
static const int8_t sine_wave[256] = {@SINE@};
#define SIN(a) (sine_wave[(uint8_t)(a)])
#define COS(a) (sine_wave[(uint8_t)((uint8_t)(a) + 64u)])
static void point_translate_angle(point16_t *point, uint8_t angle, uint8_t speed) {
    point->x += ((int16_t)(SIN(angle) * (speed)) >> 7);
    point->y -= ((int16_t)(COS(angle) * (speed)) >> 7);
}
/* V3 core (GB Studio 4.3.2 actor.c), as tests/genre_reference.c. */
static void actors_handle_player_collision(void) {
    if (player_iframes == 0 && player_collision_actor != NULL) {
        if (player_collision_actor->collision_group & COLLISION_GROUP_MASK) {
            if (PLAYER.script.bank) {
                script_execute(PLAYER.script.bank, PLAYER.script.ptr, 0, 1,
                               (UWORD)(player_collision_actor->collision_group & COLLISION_GROUP_MASK));
            }
            if (player_collision_actor->script.bank) {
                script_execute(player_collision_actor->script.bank, player_collision_actor->script.ptr, 0, 1, 0);
            }
            player_iframes = PLAYER_HURT_IFRAMES;
        }
    } else if (player_iframes != 0) {
        player_iframes--;
    }
    player_collision_actor = NULL;
}

trigger_t triggers[MAX_TRIGGERS]; UBYTE triggers_len;
UBYTE trigger_at_tile(UBYTE tx_a, UBYTE ty_a);
@TRIGGER_BODY@
@CAMERA_BODY@
@BODY@

void set_actor(int i, int x, int y, int l, int r, int t, int b, int collision, int group, int tag) {
    actors[i].pos.x = (int16_t)x; actors[i].pos.y = (int16_t)y;
    actors[i].bounds.left = (BYTE)l; actors[i].bounds.right = (BYTE)r;
    actors[i].bounds.top = (BYTE)t; actors[i].bounds.bottom = (BYTE)b;
    actors[i].collision_enabled = (UBYTE)collision; actors[i].collision_group = (UBYTE)group;
    actors[i].script.bank = (UBYTE)(tag != 0); actors[i].script.ptr = (const void *)(unsigned long)tag;
}
void set_pos(int i, int x, int y) { actors[i].pos.x = (int16_t)x; actors[i].pos.y = (int16_t)y; }
void set_trigger(int i, int x, int y, int w, int h, int flags, int tag) {
    triggers[i].x = (UBYTE)x; triggers[i].y = (UBYTE)y; triggers[i].width = (UBYTE)w; triggers[i].height = (UBYTE)h;
    triggers[i].script_flags = (UBYTE)flags; triggers[i].script.bank = 1;
    triggers[i].script.ptr = (const void *)(unsigned long)tag;
    if (i + 1 > triggers_len) triggers_len = (UBYTE)(i + 1);
}
/* load_scene: camera_init, trigger_reset, player_iframes = 0, state_init, then
 * core.c camera_update. */
void reset(int dir, int speed) {
    int i;
    for (i = 0; i < ACTORS; i++) { actors[i].prev = i + 1 < ACTORS ? &actors[i + 1] : NULL; actors[i].next = i ? &actors[i - 1] : NULL; }
    PLAYER.dir = (UBYTE)dir; PLAYER.move_speed = (UBYTE)speed;
@FIELDS@
    game_time = 0; player_iframes = 0; player_collision_actor = NULL; log_n = 0; step_no = 0;
    joy = last_joy = recent_joy = 0;
    camera_init(); trigger_reset();
    shmup_init();
    camera_update();
}
/* core.c 4.1.2: input_update, state_update, camera_update, ..., actors_handle_player_collision, game_time++. */
void step(int j) {
    last_joy = joy; joy = (UBYTE)j;
    if ((joy ^ last_joy) & 0x0F) recent_joy = (UBYTE)((joy & ~last_joy) & 0x0F);
    shmup_update();
    camera_update();
    actors_handle_player_collision();
    game_time++;
    step_no++;
}
int get(int i) {
    switch (i) {
    case 0: return PLAYER.pos.x; case 1: return PLAYER.pos.y; case 2: return PLAYER.dir;
    case 3: return camera_x; case 4: return camera_y; case 5: return player_iframes;
    case 6: return PLAYER.animation; case 7: return shooter_pos; case 8: return shooter_dest;
    case 9: return shooter_reached_end; case 10: return shooter_direction; case 11: return last_trigger;
    case 12: return (BYTE)camera_offset_x; case 13: return (BYTE)camera_offset_y;
    default: return -1; }
}
int log_count(void) { return log_n; }
int log_get(int i, int k) { return k == 0 ? log_t[i] : k == 1 ? log_a[i] : log_b[i]; }
