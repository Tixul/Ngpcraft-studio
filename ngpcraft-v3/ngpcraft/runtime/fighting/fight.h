/* fight.h - fighting engine for the NGPC (our own code, no SNK code or art).
 * C89, no 32x32 multiply, plain tables. Positions are 16.16 fixed point. */
#ifndef FIGHT_H
#define FIGHT_H
typedef unsigned char u8;  typedef signed char s8;
typedef unsigned short u16; typedef signed short s16;
typedef unsigned long u32; typedef signed long s32;   /* 32 bits for cc900 and for the Windows test DLL */

/* ---- character data (ROM) ---- */
#define STEP_BODY 1
#define STEP_ATK  2
typedef struct { u8 dur, image, flags, pad; s8 bx, by; u8 bw, bh; s8 ax, ay; u8 aw, ah; s8 ox, oy; } FightStep;   /* half sizes ; a projectile only has the attack box ; pad: 1 = half a pixel more, 2 = picture turned over ; ox, oy: picture from the feet */
typedef struct { const FightStep *steps; u8 count, loop, last_atk, last_box; } FightAnim;  /* last step with an attack box, with any box ; 0xFF = none */
typedef struct {
    u16 cls;            /* bits 0-1 stance, 2-4 guardable by stand/crouch/air, 5-8 class, 9 hits downed, 10-11 kind */
    u16 react;          /* victim reaction */
    u8 damage, decay, stun, wear, max_hits, rehit, cancel;
    u8 gauge_use, gauge_hit, stop_hit, stop_guard, flags25;
    u8 grab_who; s8 grab_x; u8 grab_w; s8 grab_y; u8 grab_h, pad;
} FightMove;
typedef struct { u16 cmd; u8 flags, cancel, height, move, state, max_air; u16 anim; } FightSpecial;   /* max_air: times per jump, 0 = no limit */
typedef struct { u16 dirs, buttons; u8 flags, cancel, height, move, state, far_on; u16 anim; u8 far_move, far_state; u16 far_anim; } FightNormal;
typedef struct { const FightSpecial *sp; const FightNormal *nm; u8 nsp, nnm; u16 mask, free; } FightCmdTable;    /* free: how many normals ask for no button */
/* a projectile: flies until it hits, meets another one, gets old or leaves the stage ; then plays anim_end */
typedef struct {
    u16 anim, anim_end; u8 move, power, flags, pad;              /* move: its line in FightChar.moves ; flags: SK_* */
    s16 x, y, vx, ax, vy, ay, life;                              /* place from the feet ; speeds in 1/256 pixel ; life in ticks, 0 = no limit */
} FightShotKind;
enum { SK_LIST2=1, SK_FLOOR=2, SK_PIERCE=4, SK_MIRROR=8, SK_BODY=16 };  /* second list, dies on the ground, goes on after a hit, sends projectiles back, follows the fighter */
/* habits of the computer: in a situation, at a distance, one of the rules is drawn according to its weight */
typedef struct { u8 when, near, far, weight, keys, time, cmd, var; } FightAiRule;   /* distances in pixels / 2 ; keys: AK_*, for time ticks ; cmd: command number + 1, var: its version */
enum { AW_END, AW_FREE, AW_SHOT, AW_ATTACK, AW_JUMP, AW_TOUCH, AW_DOWN };    /* nothing special, a projectile comes, it attacks near me, it jumps at me, my blow has touched, it is on the floor */
enum { AK_UP=1, AK_DOWN=2, AK_BACK=4, AK_FWD=8, AK_A=16, AK_B=32 };
typedef struct {
    const FightAnim *anims, *extra; const FightMove *moves;      /* extra: second list, for weapons drawn apart */ FightCmdTable tab[10];
    const u8 *detect; u8 ndetect, wall_jump, id, form_fx;
    s16 roll_hop;                                                /* quick recovery: pixels jumped at once, unseen ; 0 = ordinary roll */
    s16 walk_f, walk_b, jump_vy, jump_g, hop_vy, hop_g, jump_f, jump_b, rjump_f, rjump_b, dash, back_vx, back_vy, back_g;
    u16 defense;
    s8 grab_box[4][4];
    const s16 *const *scripts;                                   /* moves of state 44, by number: see FS_* */
    const s16 *const *poses;                                     /* state 18: 0 to 4 result of the round (R_*), 5 and 6 entrance, 7 taunt, 8 guard counter */
    const FightShotKind *shots;
    const FightAiRule *ai;                                       /* habits of the computer ; 0 = ordinary ones */
} FightChar;

/* ---- one fighter (RAM) ---- */
/* script of a move: words. FS_WAIT ends the tick, then, from the next one, moves the body until its condition is met ; all the others are done at once */
enum { FS_END,                    /* the move is over */
    FS_WAIT,                      /* until (FW_*), value, motion (FM_*) */
    FS_ANIM,                      /* number */
    FS_POSE,                      /* from the next tick: 0 standing, 1 crouched, 2 in the air ; +4: cannot be touched, nor counted as attacking ; +8: at once */
    FS_VEL, FS_ACC,               /* forwards, downwards ; 1/256 pixel */
    FS_STOP, FS_FLOOR,
    FS_STEP,                      /* moves at once: forwards, downwards ; pixels */
    FS_MOVE,                      /* goes on as another move: its damage, reaction... ; a new blow */
    FS_AGAIN,                     /* the same blow may touch again */
    FS_MORE,                      /* 1 = other attack boxes will come in a later animation ; 0 = this one is the last */
    FS_SAFE,                      /* 1 = cannot be touched, 2 = cannot be thrown, 0 = normal */
    FS_THRU,                      /* 1 = goes through the other */
    FS_SHOT,                      /* number in FightChar.shots */
    FS_FLASH,                     /* ticks: everything else stops */
    FS_PAY,                       /* one level of the gauge */
    FS_TURN, FS_SHAKE,            /* ticks */
    FS_ROOM,                      /* steps back until so many pixels are free in front of me ; negative: behind me */
    FS_STATUS,                    /* on me: state (ST_*), ticks */
    FS_CURSE,                     /* the same, on the other */
    FS_PARRY,                     /* sends back: 0 nothing, 2 low, 4 high, 6 special, 8 normal */
    FS_GOTO,                      /* word number in the script */
    FS_IFHIT, FS_IFGUARD, FS_IFLINK,   /* word number: touched, was guarded, came from another move */
    FS_IFVAR, FS_IFKEYS,          /* value, word number: version of the command (1 weak, 2 strong...) ; buttons held */
    FS_WEAK,                      /* damage, stun, wear of this blow */
    FS_CLS, FS_REACT,             /* bits added to the class ; other reaction */
    FS_REHIT,                     /* time before the same blow touches again, 16 = 1 unit of the cards ; 0xFF0 = at every image */
    FS_GRAB,                      /* move: from now on a throw, when the other is in range ; then FS_IFHIT, FW_HIT */
    FS_COUNT,                     /* sets the counter */
    FS_LOOP,                      /* word number: goes there until the counter is 0 */
    FS_SOUND,                     /* number, left in Fighter.sound */
    /* throws: the script of the thrower moves the victim */
    FV_ANIM, FV_AT,               /* at: forwards, downwards from the thrower ; pixels */
    FV_TURN,                      /* 1 = back turned to me */
    FV_HURT,                      /* damage of the current move */
    FV_OUT,                       /* from now on the victim can get out */
    FV_HOLD,                      /* no more */
    FV_DROP,                      /* lets go: forwards, downwards, gravity ; 1/256 pixel */
    FV_LIE                        /* leaves it on the floor: ticks */
};
enum { FW_ANIM, FW_STEP, FW_TIME, FW_FLOOR, FW_HALT, FW_HIT, FW_HITHALT, FW_FALL, FW_FLASH, FW_BLOCKFLOOR };   /* end of the animation ; its step reaches value ; ticks ; feet on the ground ; speed used up ; touched something ; one or the other ; top of the jump ; end of FS_FLASH ; guarded, or feet on the ground */
enum { FM_X=1, FM_SLOW=2, FM_ACC=4, FM_Y=8, FM_GROUND=16, FM_GO=32 };      /* x += speed ; ACC brakes ; ACC speeds up ; y and gravity ; stays above the ground ; the next wait starts in the same tick */
typedef struct { u16 value; s16 life, step, a, b, c; u8 d, e; } FightDetect;
#define FIGHT_DETECT 16
#define FIGHT_HISTORY 128
#define FIGHT_RUNS 64
struct Fight; struct Shot;
typedef struct Fighter {
    /* the first 250 bytes hold no pointer: move scripts reach them by offset */
    s32 x, y, px, py, vx, ax, vy, ay, fx, fx2, fy, fy2;
    u16 a36; s16 a38; u16 a40, a42; u32 a44, a48;                /* free for the running move ; a36 low byte = phase */
    u32 hit_list;                                                /* what a blow that grabs runs on its victim */
    u16 held, pressed, cmd_ok;       /* low byte = pad, high byte = side-relative keys */
    u16 stage, stage2, state, state_arg, variant;
    u16 hits_no, recv_no, shot_no, shot_ser;
    u16 stun_ph;
    s16 distance, energy, gauge, level, stun, stun_t, stun_lock, wear, wear_t, throw_safe;
    s16 rehit_t, rehit, combo, combo_pts;
    s16 z20, z22, z24, z26, z28, z30;
    u16 anim; s16 anim_t; u16 grab, grab_move, grab_state, grab_anim, pend_cmd, react_in, cls_in, guard_in;
    u16 cls, react, atk_coef;
    u8 posture, side, buf, tech, guard_cancel, cancel_t;
    u8 hitfl, age, move, recv, pend_move, damage, decay, stun_v, wear_v, nhits, max_hits, cancel;
    u8 gauge_use, gauge_hit, stop_hit, stop_guard, flags25, refill, linked, fl179, has_move;
    u8 step, anim_fl, n_flags, r6, r7, hold_a, hold_b, hist_i;
    u8 status, own_dt, dt, anim_dt, form; s16 status_t, form_t;  /* form: 1 = has the looks and moves of another character, 2 = turning back */
                  /* status: see fight_int.h ; dt = pace of this fighter */
    u8 sound;                                                    /* asked by the script ; the game plays it and puts 0 back */
    u16 det_slow;                                                /* commands that follow the pad at every tick: run, hop, charges */
    u16 det_key[5];                                              /* those a key can end: quick A, quick B, both, A down, B down */
    u16 det_on;                                                   /* a command is recognized: all are looked at again */
    u8 det_of;                                                   /* det_slow is the one of this character (id + 1) */
    u8 unsupported, me, threat, air_used;                        /* threat: 8 = a projectile is coming, 4 = it is close */
    s16 n_x, n_y;
    u32 hit_list_in, grab_list;
    const FightStep *n_step;
    const FightChar *ch, *own;                                   /* own: without any transformation */
    struct Fighter *foe;
    FightDetect det[FIGHT_DETECT];
    u8 hist[FIGHT_HISTORY];
    u8 run_dir[FIGHT_RUNS], run_len[FIGHT_RUNS];                 /* the same directions, held how long: 0 = before the start */
    u8 run_i, run_pad;
} Fighter;

/* ---- projectile or attached effect (RAM): one of each per fighter ---- */
typedef struct Shot {
    s32 x, y, vx, ax, vy, ay;
    u32 hit_list; const FightChar *by;                           /* whose animations: stays when the foe sends it back */
    u16 anim; s16 anim_t; u16 cls, react, power, move, hits_no, ser, no;   /* power: bigger wins a clash ; 0xFFFE, 0xFFFF = part of the body */
    s16 rehit_t, rehit;
    u8 flags, side, anim_fl, step, damage, stun_v, wear_v, decay, nhits, max_hits, gauge_use, gauge_hit;   /* flags: 4 spent, 8 no body */
    const FightShotKind *kind;
    u8 fl86, stop_hit, stop_guard, flags25, r6, r7, n_flags, alive, owner, has_box, list, dt, anim_dt;    /* list 1: animations of ch->extra */
    s16 n_x, n_y; const FightStep *n_step;
    s16 life; u8 ending;                                         /* ticks left, 0 = no limit ; plays its last animation */
} Shot;

enum { EV_ATTACK, EV_HIT, EV_GUARD, EV_THROW, EV_SHOT, EV_SPECIAL, EV_SUPER, EV_VOICE, EV_PARRY };   /* a blow starts, touches, is guarded ; throw, projectile, special move, super move, FS_SOUND, blow sent back */
enum { PH_FIGHT=4, PH_KO=5, PH_TIME=6, PH_WIN=7 };
enum { R_WIN=0, R_TIME_WIN=1, R_LOSE=2, R_TIME_LOSE=3, R_TIME_EVEN=4 };
typedef struct { u8 level, keys, time, rest, seen, cmd, var, pad; } FightAi;     /* level: 0 = a human, 1 (easy) to 8 */
typedef struct Fight {
    Fighter f[2];
    Shot sh[4];                      /* f0 effect, f0 projectile, f1 effect, f1 projectile */
    s32 cam_x, cam_y;
    u32 seed[2];
    FightAi ai[2];
    u16 flash[2], shake;             /* flash: super move, everything else waits */
    u8 order[4];                     /* projectiles, oldest first */
    u8 stop[4], stop2[2];            /* hit stop: f0 attack, f0 projectile, f1 attack, f1 projectile */
    u8 nsh;                          /* how many projectiles */
    u8 was_frozen;                   /* bits 4-7 of walls, one tick ago */
    u8 walls;                        /* bit0 f1 right, 1 f1 left, 2 f0 right, 3 f0 left ; 4 f0 stopped, 5 f1, 6 f0 shots, 7 f1 shots */
    u8 edges;                        /* same four ; bit 7 = f1 drawn in front */
    u8 loose;                        /* bit0 f0, 1 f1 may leave the stage this tick ; 2, 3 = last tick */
    u8 first;                        /* who is updated first: the last thrower */
    u8 odd;                          /* changes every tick */
    s16 hit_x, hit_y;                /* middle of the last contact, for the sparks */
    u8 dt, training;                 /* training: 1 refill energy, 2 refill gauge, 4 nobody dies */
    u8 phase, locked, result[2], stepn;   /* PH_* ; locked: the pads are dead ; result of each: R_* */
    s16 wait;
    u16 freeze, slow, slow4;         /* after a K.O.: full stop, one tick out of two, one out of four */
    s16 time; u8 time_t;             /* seconds left, -1 = no limit */
    u8 effect;                       /* ticks left of the picture of a K.O. by a super move: the round waits */
    u16 events; u8 ev_who, ev_move;  /* bits EV_*, left for the game, which puts 0 back ; the last one: whose (0, 1), and its move */
} Fight;
void fight_start(Fight *g, const FightChar *c0, const FightChar *c1);
void fight_tick(Fight *g, u8 pad0, u8 pad1);
#endif
