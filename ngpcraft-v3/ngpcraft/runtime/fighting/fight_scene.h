/* fight_scene.h - what the generator (ngpcraft/fighting.py) gives a FIGHTING scene, and what the scene engine calls. */
#ifndef FIGHT_SCENE_H
#define FIGHT_SCENE_H
#include "fight.h"
/* a picture of the front plane (projectile, message, spark): w x h cells, 0 = nothing, else 1 + tile number | 0x8000 / 0x4000 turned over */
typedef struct { const u16 *tiles; const u16 *cells; u8 n, w, h, pad; } FightPic;
/* a bar: w cells ; kind: which sort of cell each one is ; per kind, the map word of the empty cell and 7 partial tiles */
typedef struct { const u8 *kind; const u16 *full; const u16 *empty; const u16 *part; u16 tile, pal; u8 x, y, w, right; } FightBar;
enum { MSG_ROUND1, MSG_ROUND2, MSG_ROUND3, MSG_FIGHT, MSG_KO, MSG_TIME, MSG_WIN, MSG_LOSE, MSG_DRAW, MSG_SPARK, MSG_COUNT=12 };
/* what a script can wait for: the EV_* of fight.h, then those of the match */
enum { EV_ROUND=9, EV_FIGHT, EV_KO, EV_TIME, EV_ROUND_END, EV_MATCH_END, EV_COUNT };
/* one of the fighters a scene offers. pal: ordinary colours, then those of the second one when both are the same: npal palettes of the body, one of the projectiles, 4 words each ; name: name_w tiles, name_n letters (those of the second one end on the right) ; face: 4 tiles then 4 colours, 0 = none */
typedef struct { const FightChar *ch; const FightPic *pics; const u16 *pal[2]; const u16 *name, *face; u8 name_n, pad; } FightEntry;
typedef struct {
    const FightEntry *who; const FightPic *msgs;
    const u16 *hud;                  /* 5 rows of 20 map words: the 3 upper ones, the 2 lower ones */
    const u16 *tiles;                /* tiles of the engine: empty cells of the bars, digits, mark of a won round */
    FightBar bar[4];                 /* energy of both, gauge of both ; w 0 = none */
    u16 ntiles, tile;                /* how many, and the number of the first */
    u16 digit, mark, blank;          /* map words: digit 0, mark of a won round, empty cell */
    u16 time_pal, level_pal, mark_pal;
    u16 pic_tile, pic_pal[2], msg_pal;   /* the window of the pictures */
    u8 time_x, time_y, level_x[2], level_y[2], mark_x[2], mark_y[2];   /* cells ; x 255 = not shown */
    u16 name_tile, name_pal; u8 name_x[2], name_y[2], name_w;     /* w 0 = not shown */
    u16 face_tile; u8 face_x[2], face_y[2], face_slot[2];        /* x 255 = not shown ; the second one is turned over */
    s16 stage; u8 floor;             /* room for the camera in pixels, -1 = none ; how much lower than usual the floor is drawn */
    u8 nwho, npal, pic_slot[2];      /* palettes of one body ; of the projectiles, on the front plane */
} FightScene;
extern const FightScene *const fight_scenes[];
#endif
