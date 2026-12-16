#ifndef FIGHT_INT_H
#define FIGHT_INT_H
#include "fight.h"
enum { FREE=0, SAFE=4, BLOCK=8, ATTACK=12, HURT=20 };   /* posture bits 2-4 */
enum { CROUCH=1, AIR=2, DOWN=3 };                        /* posture bits 0-1, 0 = standing */
enum { DONE=0, AGAIN=1, NOPICK=2, ENDS=3 };                      /* a state returns: done, run the new state, done without choosing a move */
/* cc900 -O3 computes u8 op constant on 8 bits: widen BEFORE a shift, a product or a sum that can pass 255 */
#define STANCE(f) ((u8)((f)->posture&3))
#define COND(f) ((u8)((f)->posture&0x1C))
#define ME(g,f) ((f)->me)
#define FROZEN(g,f) ((g)->walls&(0x10<<(f)->me))
#define GROUND 0x7C0000L
#define SCALE(f,v) ((s32)(s16)((v)>>8)*((s16)(f)->dt<<4))  /* 16x16 multiply only */
#define MUL(a,b) ((u32)(u16)(a)*(u16)(b))      /* same: cc900 has no 32-bit multiply */
#define SHOT_X(side,p) ((s16)(((side)&0x80)?(s16)(-(s16)(p)->ax-(s16)((p)->pad&1)):(s16)(p)->ax))   /* pad bit 0: the width is odd */
#define SHOT_ANIM(s) ((s)->list?&(s)->by->extra[(s)->anim]:&(s)->by->anims[(s)->anim])
#define PX(v) ((s16)((v)>>16))
u8 fight_fwd(Fight *g, Fighter *f);
u8 fight_back(Fight *g, Fighter *f);
void fight_turn(Fight *g, Fighter *f);
void fight_anim(Fighter *f, u16 n);
void fight_anim_run(Fight *g, Fighter *f);
void fight_clear_move(Fighter *f);
void fight_gauge(Fight *g, Fighter *f, u16 v);
void fight_react_hit(Fight *g, Fighter *f);
void fight_react_block(Fight *g, Fighter *f);
extern s16 fight_stage;                                          /* hits.c: room for the camera ; -1 = none, 0 = usual */
s32 fight_edge(void);
u8 fight_state(Fight *g, Fighter *f);
void fight_settle(Fight *g, Fighter *f);
void fight_detect(Fight *g, Fighter *f, u8 was_frozen, u8 frozen);
#define EVENT(g,f,e) ((g)->events|=(u16)(1<<(e)), (g)->ev_who=(f)->me, (g)->ev_move=(f)->move)
void fight_meet(Fight *g);
void fight_set_move(Fighter *f, u8 move);
void fight_flip(Fighter *f);
u8 fight_must_turn(Fight *g, Fighter *f);
u16 fight_rand(Fight *g);
u8 fight_fly(Fighter *f);
void fight_to_lie(Fighter *f, u16 t);
void fight_to_bounce(Fighter *f);
u8 fight_to_stand(Fighter *f, u8 crouch);
u8 fight_tech(Fighter *f);
void fight_escape(Fight *g, Fighter *f);
void fight_pushed(Fighter *f);
void fight_rise(Fighter *f);
void fight_form(Fight *g, Fighter *f, const FightChar *ch);
u8 fight_wants_out(Fighter *f);
u8 fight_grab_start(Fight *g, Fighter *f);
typedef struct { u16 cls, flags; u8 damage, decay, stun_v, wear_v; } Blow;
/* status: 1 timer only, 2 faster and stronger, 3, 8, 10 last until the script ends them (3 and 10: or a blow), 4 cannot guard,
 * 5 slower, 6 free supers, 7 not moved by blows, 9 gauge fills up, 11 hops all the time */
enum { ST_TIMER=1, ST_STRONG=2, ST_HELD=3, ST_OPEN=4, ST_SLOW=5, ST_FREE=6, ST_ROCK=7, ST_LONG=8, ST_CHARGE=9, ST_HELD2=10, ST_HOP=11 };
enum { B_STRIKE, B_SHOT, B_THROW };
void fight_drop(Fighter *f, s32 vx, s32 vy, s32 ay);
void fight_hurt(Fight *g, Fighter *a, Fighter *v, Blow *b, u8 kind);
void fight_throw_hurt(Fight *g, Fighter *a, Fighter *v);
/* shots.c */
Shot *fight_shot_new(Fight *g, Fighter *f, u8 body);
void fight_shot_move(Shot *s, Fighter *f, u8 move);
void fight_shot_anim(Shot *s, u16 n);
void fight_shot_anim_run(Shot *s);
#define KO_EFFECT 166
void fight_round(Fight *g);
void fight_shot_record(Shot *s);
void fight_shot_rehit(Fight *g, Shot *s);
void fight_shots(Fight *g);
void fight_shot_hits(Fight *g, u8 i);
void fight_shot_clash(Fight *g);
void fight_threats(Fight *g);
u8 fight_shot_near(Fight *g, Fighter *f);
/* script.c: the moves themselves */
u8 fight_script(Fight *g, Fighter *f);
void fight_shot_script(Shot *s, u8 n);
u8 fight_script_grabbed(Fight *g, Fighter *f);
void fight_script_shot(Fight *g, Shot *s);
void fight_hits(Fight *g);
u8 fight_ai(Fight *g, Fighter *f);
void fight_ai_cmd(Fight *g, Fighter *f);
#ifdef FIGHT_BENCH
extern u8 (*fight_bench)(Fight *g, Fighter *f, int kind);    /* test bench only: plays the recorded scripts */
#endif
#endif
