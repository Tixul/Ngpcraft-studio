/* ai.c - the computer plays with the same pad as a human. It looks at the situation, draws a rule, holds its keys.
 * The level changes three things: how often it reacts, how long it rests between two ideas, and its cancels. */
#include "fight.h"
#include "fight_int.h"
static const FightAiRule common[]={
 {AW_FREE, 70,255,6, AK_FWD,20,0,0}, {AW_FREE, 70,255,2, AK_FWD|AK_UP,4,0,0}, {AW_FREE, 70,255,1, 0,16,0,0},
 {AW_FREE, 24,70, 5, AK_FWD,12,0,0}, {AW_FREE, 24,70, 2, AK_FWD|AK_UP,4,0,0}, {AW_FREE, 24,70, 2, AK_BACK,12,0,0}, {AW_FREE, 24,40,2, AK_B,8,0,0},
 {AW_FREE, 0,24,  4, AK_A,3,0,0}, {AW_FREE, 0,24, 3, AK_B,3,0,0}, {AW_FREE, 0,24, 3, AK_DOWN|AK_A,3,0,0}, {AW_FREE, 0,24, 2, AK_DOWN|AK_B,8,0,0},
 {AW_FREE, 0,24,  1, AK_FWD|AK_B,8,0,0}, {AW_FREE, 0,24, 2, AK_BACK,14,0,0}, {AW_FREE, 0,24, 1, AK_A|AK_B,4,0,0},
 {AW_SHOT, 0,255, 4, AK_BACK,20,0,0}, {AW_SHOT, 30,255,3, AK_FWD|AK_UP,4,0,0}, {AW_SHOT, 0,255,1, AK_A|AK_B,4,0,0},
 {AW_ATTACK,0,60, 5, AK_BACK,14,0,0}, {AW_ATTACK,0,60,4, AK_BACK|AK_DOWN,14,0,0}, {AW_ATTACK,0,60,1, AK_A|AK_B,4,0,0},
 {AW_JUMP, 0,50,  4, AK_BACK,18,0,0}, {AW_JUMP, 0,30, 3, AK_B,8,0,0},
 {AW_TOUCH,0,40,  3, AK_B,8,0,0}, {AW_TOUCH,0,40, 2, AK_DOWN|AK_B,8,0,0},
 {AW_DOWN, 0,255, 3, AK_BACK,14,0,0}, {AW_DOWN,30,255,3, AK_FWD,14,0,0}, {AW_DOWN,0,255,2, 0,16,0,0},
 {AW_END,0,0,0,0,0,0,0}};
static const FightAiRule *draw(Fight *g, Fighter *f, const FightAiRule *r, u8 when, u8 d) {   /* 0 = no rule for this */
    const FightAiRule *q; u16 sum=0, n;
    for (q=r;q->when;q++) if (q->when==when && d>=q->near && d<=q->far && (!q->cmd || (f->ch->tab[0].mask>>(q->cmd-1)&1))) sum+=q->weight;
    if (!sum) return 0;
    n=(u16)(fight_rand(g)&0xFF); n=(u16)((n*sum)>>8);            /* weights: 255 in all at the most */
    for (q=r;q->when;q++) if (q->when==when && d>=q->near && d<=q->far && (!q->cmd || (f->ch->tab[0].mask>>(q->cmd-1)&1))) {
        if (n<q->weight) return q;
        n=(u16)(n-q->weight);
    }
    return 0;
}
static u8 look(Fight *g, Fighter *f, u8 d) {
    Fighter *o=f->foe;
    if ((f->hitfl&4) && COND(f)==ATTACK) return AW_TOUCH;
    if ((f->threat&8) && fight_shot_near(g,f)) return AW_SHOT;
    if (COND(o)==ATTACK && d<=60 && !(o->hitfl&0x10)) return AW_ATTACK;
    if (STANCE(o)==AIR && COND(o)==FREE && d<=50) return AW_JUMP;
    if (STANCE(o)==DOWN) return AW_DOWN;
    return AW_FREE;
}
u8 fight_ai(Fight *g, Fighter *f) {
    FightAi *a=&g->ai[f->me]; const FightAiRule *r=0; u8 d, w, k;
    a->cmd=0; if (g->phase!=PH_FIGHT) { a->time=0; return 0; }
    if (f->stun_ph==0xC000) return (u8)(g->odd && (fight_rand(g)&7)<a->level?0x1C:0);     /* dizzy: shakes the pad */
    if (COND(f)==HURT) { a->time=0; a->seen=0; return (u8)((fight_rand(g)&31)<a->level?0x30:0); }     /* tries to roll up */
    d=(u8)(f->distance>510?255:f->distance>>1); w=look(g,f,d);
    if (w!=a->seen) {                                            /* something new: does it react? */
        a->seen=w; if (w!=AW_FREE && (fight_rand(g)&15)<(u16)(a->level*2)-1) { r=draw(g,f,f->ch->ai?f->ch->ai:common,w,d); if (r) a->rest=0; }
    }
    if (!r) {
        if (a->time) a->time--;
        else if (a->rest) { a->rest--; a->keys=0; }
        else if (COND(f)==FREE) r=draw(g,f,f->ch->ai?f->ch->ai:common,AW_FREE,d);
        else a->keys=0;
    }
    if (r) {
        a->keys=r->keys; a->time=r->time; a->cmd=r->cmd; a->var=r->var; a->rest=(u8)((8-a->level)*3);
        if ((r->keys&0x30) && !(a->keys&AK_DOWN) && a->rest<2) a->rest=2;      /* lets go of the button */
    }
    k=(u8)(a->keys&0x33);
    if (a->keys&AK_FWD) k|=fight_fwd(g,f);
    if (a->keys&AK_BACK) k|=fight_back(g,f);
    return k;
}
void fight_ai_cmd(Fight *g, Fighter *f) {                        /* a special move: as if the pad had just given it */
    const FightAi *a=&g->ai[f->me]; u8 k=(u8)(a->cmd-1), v=a->var; u16 bit=(u16)(1<<k); FightDetect *d=&f->det[k];
    d->value=v; d->life=2; f->det_on|=bit; f->cmd_ok|=bit;
}
