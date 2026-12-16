/* states.c - fighter states and hit reactions (free, jump, run, dodge, guard, hurt, down, attack). */
#include "fight.h"
#include "fight_int.h"

/* ---- direction helpers ---- */
static u8 walls_of(Fight *g, Fighter *f) { /* bit0 foe at right wall, 1 foe left, 2 own right, 3 own left */
    u8 w = g->walls;
    return ME(g,f) ? (u8)(((w&3)<<2)|((w>>2)&3)) : w;
}
u8 fight_fwd(Fight *g, Fighter *f) {
    s32 d = f->foe->x - f->x; u8 w = walls_of(g,f);
    if (d<0 || (d==0 && (f->side&0x80))) return (u8)((w&9)?8:4);
    return (u8)((w&6)?4:8);
}
u8 fight_back(Fight *g, Fighter *f) { return (u8)(fight_fwd(g,f)^12); }
u8 fight_must_turn(Fight *g, Fighter *f) {
    s32 d = f->foe->x - f->x; u8 w = walls_of(g,f), l = (u8)(f->side&0x80);
    if (d==0) return 0;
    if (d<0) return (u8)(l ? (w&9)!=0 : (w&9)==0);
    return (u8)(l ? (w&6)==0 : (w&6)!=0);
}
void fight_flip(Fighter *f) {
    f->side ^= 0x80;
    if (f->held&0x300) f->held ^= 0x300;
    if (f->pressed&0x300) f->pressed ^= 0x300;
}
void fight_turn(Fight *g, Fighter *f) { if (fight_must_turn(g,f)) fight_flip(f); }

/* ---- animation ---- */
void fight_anim(Fighter *f, u16 n) { f->anim=n; f->step=0; f->anim_t=0; f->anim_fl=0x80; f->anim_dt=f->dt; }
void fight_anim_run(Fight *g, Fighter *f) {
    const FightAnim *a; s16 c, d;
    if (!(f->anim_fl&0x80) || (f->anim_fl&0x40)) return;
    a=&f->ch->anims[f->anim]; c=(s16)(f->anim_t+(f->anim_dt?f->anim_dt:g->dt)); f->anim_t=c; d=(s16)((u16)a->steps[f->step].dur<<4);
    if (c+8<d) return;
    if (f->step+1>=a->count) { if (!a->loop) { f->anim_fl|=0x60; return; } f->step=0; } else f->step++;
    f->anim_t=(s16)(c-d); f->anim_fl|=0x20;
}
#define ENDED(f) ((f)->anim_fl&0x40)
static void need_anim(Fighter *f, u16 n) { if (f->anim!=n) fight_anim(f,n); }

/* ---- small helpers ---- */
static void halt(Fighter *f) { f->vx=f->ax=f->fx=f->vy=f->ay=0; }
void fight_clear_move(Fighter *f) {
    f->posture&=0xE3; f->move=0; f->hitfl=0; f->age=0; f->cls=0; f->react=0; f->damage=f->decay=0; f->stun_v=f->wear_v=0;
    f->nhits=f->max_hits=0; f->rehit_t=0; f->rehit=0; f->cancel=0; f->variant=0; f->state_arg=0;
    f->grab=0; f->grab_move=0; f->grab_state=0; f->grab_anim=0;
    f->hit_list=0; f->gauge_use=f->gauge_hit=0; f->stop_hit=f->stop_guard=0; f->flags25=0; f->pend_move=0; f->pend_cmd=0; f->has_move=0;
    f->a36=0; f->a38=0; f->a40=0;
}
void fight_gauge(Fight *g, Fighter *f, u16 v) {
    if (!v || f->gauge==-1 || f->level>=3 || g->phase!=PH_FIGHT) return;
    v=(u16)(v*192); if ((s16)v<0x80) v=0x80;
    f->gauge=(s16)(f->gauge+v);
    if (f->gauge>=0x4000) { f->level++; f->gauge=0; }
}
static void recover(Fighter *f) { f->side&=0xF7; f->throw_safe=0x50; f->refill=0x2D; }
static void combo_end(Fighter *f) { f->foe->combo=0; f->foe->combo_pts=0; }
static void move_x(Fighter *f) { f->x+=SCALE(f,f->vx); }
#define fly fight_fly
#define to_lie fight_to_lie
#define to_bounce fight_to_bounce
u8 fight_fly(Fighter *f) { /* 1 = falling and on the floor */
    move_x(f); f->y+=SCALE(f,f->vy); f->vy+=SCALE(f,f->ay);
    return (u8)(f->vy>=0 && f->y>=GROUND);
}
static u8 test_guard(Fight *g, Fighter *f) { /* 1 = enter the guard stance */
    u8 b=fight_back(g,f), q=COND(f); Fighter *o=f->foe;
    f->side&=0xFC;
    if (f->status==ST_OPEN || (q && q!=BLOCK) || !(f->held&b)) return 0;
    f->side|=STANCE(f)==AIR?3:(f->held&2)?2:1;
    if (COND(o)==ATTACK && f->distance<0x68 && o->has_move && (o->ch->moves[o->has_move-1].cls&0x1C)) return 1;
    return (u8)((f->threat&8) && fight_shot_near(g,f));
}
static u8 unsupported(Fighter *f, u8 st) { f->state=st; f->unsupported=1; return DONE; }

/* ---- transitions: they set the state; AGAIN = the caller runs it at once ---- */
static u8 to_ground(Fighter *f, u8 st, u8 stage) {
    f->state=st; f->stage=f->stage2=stage; f->y=GROUND; halt(f); return AGAIN;
}
#define TO_STAND(f)  to_ground(f,0,0)
#define TO_CROUCH(f) to_ground(f,1,1)
#define TO_DUCK(f)   to_ground(f,2,1)
#define TO_RISE(f)   to_ground(f,3,0)
static u8 to_turn(Fighter *f, u8 st) { f->state=st; f->y=GROUND; halt(f); return AGAIN; }
static u8 to_block(Fight *g, Fighter *f) {
    if (STANCE(f)==AIR) { f->state=22; return AGAIN; }
    f->stage=f->stage2=STANCE(f)?0x18:0x17; fight_turn(g,f); return to_turn(f,21);
}
static u8 to_jump(Fight *g, Fighter *f) {
    f->z22=(s16)((f->stage==12||f->stage==14||(f->cmd_ok&2))?1:0);
    fight_turn(g,f); return to_ground(f,5,2);
}
static u8 to_dodge(Fight *g, Fighter *f) {
    u16 n=0x2B;
    f->side|=0x20; g->edges=(u8)((g->edges&0x7F)|(f->me?0:0x80)); fight_turn(g,f);
    if ((f->held&12)==fight_back(g,f)) { n=0x2E; f->a36=4; }
    else f->a36=(u16)((f->stage==12||f->stage==14||f->stage==16)?1:0);
    f->a38=0; fight_anim(f,n); return to_ground(f,14,0x12);
}
static u8 to_run(Fight *g, Fighter *f) { fight_turn(g,f); f->z20=(s16)f->det[0].value; return to_turn(f,9); }
static u8 land(Fighter *f) {
    f->y=GROUND; fight_anim(f,4); f->state=8; f->stage=f->stage2=11; f->posture&=0xE0; f->fl179=0; return DONE;
}
static void clear_work(Fighter *f) { f->variant=0; f->a36=0; f->a38=0; f->a40=f->a42=0; f->a44=f->a48=0; }
static u8 to_taunt(Fight *g, Fighter *f) {
    fight_turn(g,f); fight_anim(f,0x26); f->y=GROUND; halt(f); f->z20=f->z22=0; f->state=18; f->stage=f->stage2=0x14; f->state_arg=7;
    f->a36=0; f->a38=0; f->a40=f->a42=0; f->a44=f->a48=0; f->fl179&=1; return AGAIN;
}
static u8 guard_counter(Fight *g, Fighter *f) {  /* A+B while guarding, for one gauge level */
    const FightMove *m=&f->ch->moves[0x1A];
    f->side&=0xF7; f->throw_safe=0x50; f->refill=0x2D; f->level--; f->posture=(u8)((f->posture&0xE0)|ATTACK); fight_turn(g,f); f->y=GROUND;
    clear_work(f); f->pend_move=0; f->pend_cmd=0; f->fl179&=0xBF; f->move=0x1B; f->state_arg=8; f->state=18; f->stage=0x1E; fight_anim(f,0x33);
    fight_set_move(f,0x1B); f->cancel=0; f->hitfl=0x80; f->age=5; f->hits_no++; f->flags25=m->flags25; f->linked=0; return AGAIN;
}
/* what a free fighter can do ; can: 1 jump, 2 run, 4 guard ; 2 = nothing done */
static u8 free_act(Fight *g, Fighter *f, u8 can) {
    if ((can&4) && test_guard(g,f)) return to_block(g,f);
    if ((can&1) && ((f->buf&8) || (f->cmd_ok&2))) return to_jump(g,f);
    if (f->buf&0x30) return to_dodge(g,f);
    if ((f->held&15) && (f->pressed&0x40)) return to_taunt(g,f);
    if ((can&2) && (f->cmd_ok&1)) return to_run(g,f);
    return 2;
}
#define TRY(can) { u8 r_=free_act(g,f,(can)); if (r_!=2) return r_; }

/* ---- knock-back: duration, speed split in 16 bit halves, distance factor ---- */
typedef struct { u16 time, hi, lo, len; } Push;
static const Push push_hit[4]  ={{0x80,0x71C,0x71C7,8},{0xC0,0x348,0x3483,12},{0x100,0x1E1,0x1E1E,16},{0x140,0x138,0x1381,20}};
static const Push push_hit2[4] ={{0x90,0x5B0,0x5B05,9},{0xD0,0x2D0,0x2D02,13},{0x110,0x1AC,0x5701,17},{0x150,0x11B,0xB4A4,21}};
static const Push push_blk[4]  ={{0x70,0x1111,0x1111,5},{0xB0,0x5B0,0x5B05,9},{0xF0,0x2D0,0x2D02,13},{0x130,0x1AC,0x5701,17}};
static const Push push_blk2[4] ={{0x90,0x924,0x9249,7},{0xB0,0x5B0,0x5B05,9},{0xD0,0x3E0,0xF83E,11},{0xF0,0x2D0,0x2D02,13}};
static void knock(Fighter *f, const Push *t, u8 n, u16 w, u8 chain) {
    u32 a; s32 v;
    t+=n&3; f->state_arg=t->time;
    if (n&4) { f->vx=f->ax=f->fx=0; return; }
    v=f->fx;
    if (chain && v>=0) { v+=0x1FFFFL; v>>=1; w=(u16)(w+(u16)(v>>16)); v>>=1; w=(u16)(w+(u16)(v>>16)); }
    a=MUL(t->hi,w)+((MUL(t->lo,w)+0x8000UL)>>16);
    v=(s32)(MUL(a,t->len)+(MUL(a>>16,t->len)<<16));
    if (f->side&0x80) { f->vx=v; f->ax=-(s32)a; } else { f->vx=-v; f->ax=(s32)a; }
    f->fx=(s32)w<<16;
}
static void slide(Fighter *f) {
    s32 d;
    if (!f->vx) return;
    d=SCALE(f,f->vx); f->x+=d; if (d<0) d=-d;
    f->fx-=d; f->vx+=SCALE(f,f->ax);
    if (f->ax<0 ? f->vx<=0 : f->vx>=0) f->vx=f->ax=0;
}
/* side to look at when hit: opposite of the attacker, or by position */
static void face(Fighter *f, u8 by_pos) {
    f->side&=0x7F;
    if (by_pos) { if (PX(f->x)>PX(f->foe->x)) f->side|=0x80; }
    else if (!(f->foe->side&0x80)) f->side|=0x80;
}
#define BYPOS(f) ((u8)(((f)->cls_in>>14)&1))
static void pose(Fighter *f, u16 n) { fight_anim(f,n); f->posture=(u8)((f->posture&0xE3)|HURT); }
static void launch(Fighter *f, s32 vx, s32 vy, s32 ay) { f->vx=(f->side&0x80)?vx:-vx; f->vy=vy; f->ay=ay; }
static void juggle(Fighter *f, u8 stunned) { /* bit 4: can be hit again in the air */
    f->fl179&=0xEF; if (stunned || !(f->cls_in&0x8000)) f->fl179|=0x10;
}
static void hurt_state(Fighter *f, u8 st) { f->state=st; f->stage=0x1D; }

void fight_react_block(Fight *g, Fighter *f) {
    u8 k=(u8)(f->side&3), b=(u8)(f->guard_in>>8), brk=(u8)(f->wear>=0x4000), again=(u8)(f->state==23);
    f->dt=g->dt;
    f->side&=0xD7; f->fl179&=0x6F; fight_clear_move(f);
    if (brk) f->wear=f->wear_t=0;
    if (k==3) {
        if (brk) pose(f,0x6E);
        else { fight_anim(f,0x1D); f->stage=0x1C; f->posture=(u8)((f->posture&0xE3)|BLOCK); }
        face(f,BYPOS(f)); launch(f,((s32)(b&3)<<14)+0x20000L,0,0x8000L);
        if (brk) hurt_state(f,26); else { f->fx=(s32)((u16)((b&3)+1)<<6); f->air_used=0; f->state=24; }
        return;
    }
    if (brk) { fight_anim(f,0x6D); f->posture=(u8)((f->posture&0xE0)|HURT); }
    else { f->stage=f->stage2=k==1?0x1A:0x1B; fight_anim(f,k==1?0x17:0x1A); f->posture=(u8)((f->posture&0xE3)|BLOCK); }
    f->y=GROUND; face(f,BYPOS(f));
    if (!(b&8)) f->side|=8;
    if (brk) {
        if (b&0x10) knock(f,push_hit2,b,10,again); else knock(f,push_hit,b,(u16)((b&7)*5+10),again);
        hurt_state(f,25);
    } else {
        knock(f,(b&0x10)?push_blk2:push_blk,b,(u16)((b&7)*5+10),again);
        f->state=23; f->cancel_t=0x40; f->guard_cancel=0;
    }
}
void fight_to_bounce(Fighter *f) {
    s32 v;
    fight_anim(f,0x84); f->posture=(u8)((f->posture&0xE0)|HURT|DOWN); f->fl179&=0x7F;
    v=(-f->vy)>>2; if (v>-0x18000L) v=-0x18000L;
    f->vy=v; hurt_state(f,32); f->a38=0;
}
void fight_to_lie(Fighter *f, u16 t) {
    f->state_arg=t; f->y=GROUND; f->fl179&=0x7F; fight_anim(f,0x86);
    f->posture=(u8)((f->posture&0xE0)|HURT|DOWN); hurt_state(f,33);
}
static void dizzy(Fight *g, Fighter *f) {                 /* too many blows: will get up dizzy */
    static const u16 tm[10]={960,960,1440,1920,1920,1440,2400,2880,3360,3840}; u8 k;
    if (f->stun_t==-1 || f->stun<0x4000) return;
    f->stun_t=-1; k=(u8)(f->recv?(f->foe->ch->moves[f->recv-1].cls&0x1E0)>>5:0); if (k>9) k=9;
    f->stun=(s16)(tm[k]+((fight_rand(g)&0xFF)*30>>4)); f->stun_ph=0x8000;
}
void fight_drop(Fighter *f, s32 vx, s32 vy, s32 ay) {  /* a thrower lets go: falls on its back ; also the end of a victim that dies in a throw */
    f->fl179&=1; fight_clear_move(f); f->side&=0xD7; pose(f,0x6F); f->fl179|=0x80; face(f,0);
    f->a36=0x71; f->a38=0; f->vx=vx; f->vy=vy; f->ay=ay; hurt_state(f,30);
}
void fight_settle(Fight *g, Fighter *f) { u8 r; do r=fight_state(g,f); while (r==AGAIN); }    /* new states run in the same tick */
void fight_react_hit(Fight *g, Fighter *f) {
    u8 r=(u8)f->react_in, b=(u8)(f->react_in>>8), n=(u8)(b&3), q=(u8)(r&3), k, old=(u8)f->state, dz; s32 v; s16 w;
    f->dt=g->dt; if (f->status==ST_HELD || f->status==ST_HELD2) f->status=0;
    if (f->form) fight_form(g,f,f->own);
    f->side&=0xD7; f->fl179&=1; fight_clear_move(f); f->refill=0xFF;
    dizzy(g,f);
    dz=(u8)(f->stun_t==-1);
    if ((r&0xE0)==0xE0) {                        /* the blow grabs: the attacker's script moves me */
        f->state_arg=(u16)(r&31); f->state=40; f->variant=0; f->a36=0; f->a38=0; f->a40=f->a42=0; f->a44=f->a48=0; f->grab_list=f->hit_list_in;
        if (fight_script_grabbed(g,f)==AGAIN) fight_settle(g,f);     /* starts at once, and runs again below */
        return;
    }
    if (STANCE(f)==DOWN) {                       /* hit again on the floor */
        f->posture=(u8)((f->posture&0xE0)|HURT|DOWN); fight_anim(f,0x89); f->fl179&=0x7F; juggle(f,dz);
        face(f,0); launch(f,((s32)n<<14)+0x20000L,-((s32)(n*2+4)<<15),0x8000L);
        hurt_state(f,32); f->a38=-1; return;
    }
    k=(u8)(r>>5);
    if (dz || f->energy<0) k=(u8)(k==3?3:2);
    if (k==0 && STANCE(f)==AIR) {
        if (b&0x20) k=2;
        else {
            pose(f,0x6F); juggle(f,0); face(f,BYPOS(f)); f->a38=(s16)((b&4)?16:0);
            launch(f,((s32)n<<14)+0x20000L,-((s32)(n*2+4)<<15),0x8000L); hurt_state(f,28); return;
        }
    }
    switch (k) {
    case 0:                                      /* knocked back on the ground */
        f->y=GROUND;
        k=(u8)(q==0?((b&7)?0x65:0x64):q==1?((b&7)?0x67:0x66):0x6A);
        pose(f,k); face(f,BYPOS(f));
        if (!(b&8)) f->side|=8;
        k=(u8)(old==23||old==25||old==27);
        if (f->status==ST_ROCK) f->state_arg=0x40; else if (b&0x10) knock(f,push_hit2,b,10,k); else knock(f,push_hit,b,10,k);
        hurt_state(f,27); return;
    case 1:                                      /* small launch */
        pose(f,0x80); juggle(f,0); face(f,BYPOS(f)); f->a38=(s16)((b&4)?16:0);
        launch(f,0x18000L,-0x40000L,0x8000L); hurt_state(f,29); return;
    case 2:                                      /* knocked down */
        k=(u8)((r&0xE0)==0x40?q:0); pose(f,(u16)(k?0x73:0x6F)); juggle(f,dz); face(f,0);
        f->a36=(u16)(k?0x75:0x71); f->a38=(s16)((b&4)?16:0);
        if (k==0) { v=((s32)n<<14)+0x20000L; w=(s16)(n*2+4); }
        else if (k==1) { v=((s32)n<<14)+0x8000L; w=(s16)(n*4+8); }
        else { v=((s32)n<<15)+0x30000L; w=(s16)(n*2+2); }
        launch(f,v,-((s32)w<<15),0x8000L); hurt_state(f,30); return;
    default:                                     /* thrown to a wall, the ceiling or the floor */
        if (q>2) q=2;
        pose(f,(u16)(q==0?0x77:q==1?0x7B:0x6F)); juggle(f,dz); face(f,0);
        f->a36=q; f->a40=0; f->a38=(s16)((b&4)?16:0);
        if (q==0) launch(f,0xC0000L,0,0);
        else if (q==1) launch(f,((s32)n<<15)+0x8000L,-0xC0000L,0);
        else if (f->y>=GROUND) launch(f,0,0,0);
        else { f->a40=1; launch(f,0x10000L,0xC0000L,0); }
        hurt_state(f,31);
    }
}
static u8 block_timer(Fighter *f) {
    f->state_arg=(u16)(f->state_arg-f->dt);
    if ((s16)f->state_arg<=0) {
        f->posture|=0x40; recover(f); f->state=21; f->posture&=0xE3; f->stage=f->stage2=0x17; f->side=(u8)((f->side&0xFC)|1);
        if (f->side==1) { f->stage=f->stage2=0x18; f->side=2; }
        f->vx=f->ax=0; return DONE;
    }
    f->side&=0xFC;
    if (!(f->held&2)) { f->side|=1; f->stage=f->stage2=0x1A; need_anim(f,0x17); }
    else { f->posture|=1; f->side|=2; f->stage=f->stage2=0x1B; need_anim(f,0x1A); }
    return DONE;
}
#define tech_roll fight_tech
u8 fight_tech(Fighter *f) {
    s16 v=PX(f->vx);
    f->side&=0xF7; f->fl179|=0xA0; f->y=GROUND; combo_end(f);
    if (!(f->side&0x80)) v=(s16)-v;
    if (v<0) fight_flip(f);
    fight_anim(f,0x25); f->posture=(u8)((f->posture&0xE0)|HURT|AIR); hurt_state(f,37);
    if ((v=f->ch->roll_hop)!=0) {                /* vanishes and comes back further */
        f->a36=1; f->a38=0; f->x+=(s32)(PX(f->vx)<0?-v:v)<<16; f->vx=0;
        { s32 m=fight_edge(); if (f->x>=m) f->x=m; }
        if (f->x<=-0x3C0000L) f->x=-0x3C0000L;
        return AGAIN;
    }
    f->a36=0; f->vx=PX(f->vx)>=0?0x30000L:-0x30000L; return AGAIN;
}
static u8 wait38(Fighter *f) {
    if (!f->a38) return 0;
    f->a38=(s16)(f->a38-f->dt); if (f->a38<0) f->a38=0;
    return 1;
}
static u8 own_edges(Fight *g, Fighter *f) { return (u8)(ME(g,f)?g->edges<<2:g->edges); } /* 4 right, 8 left */
#define POSE(p) { f->posture=(u8)((f->posture&0xE0)|(p)); f->side&=0xFC; }
#define TIMER() f->state_arg=(u16)(f->state_arg-f->dt); if ((s16)f->state_arg>0) return DONE

void fight_rise(Fighter *f) { /* from the floor */
    fight_anim(f,0x28); f->stage=0x1D; f->posture=(u8)((f->posture&0xE0)|HURT|DOWN); f->y=GROUND; f->fl179|=0x80; f->state=34;
}
/* ---- transformation: 6000 ticks, or until a blow ---- */
void fight_form(Fight *g, Fighter *f, const FightChar *ch) {
    u8 *p=(u8 *)f->det; u16 n;
    f->ch=ch; f->form=(u8)(ch!=f->own); f->form_t=0; for (n=sizeof(f->det);n;n--) *p++=0;
    f->fl179&=1; fight_turn(g,f); if (ch==f->own) fight_anim(f,0);
}
static u8 turn_back(Fight *g, Fighter *f) {
    Shot *s=fight_shot_new(g,f,0); if (!s) return DONE;
    s->x=f->x; s->y=f->y; fight_shot_script(s,f->own->form_fx);
    f->state=17; f->stage=f->stage2=0x13; halt(f); f->a36=0; f->a38=0; f->a40=f->a42=0; f->a44=f->a48=0; f->form=2; return AGAIN;
}
#define FORM_OVER(f) if ((f)->form && ((u16)(f)->form_t>=0x1770 || g->phase!=PH_FIGHT)) return turn_back(g,f);

/* ---- throws: both ways out ---- */
u8 fight_to_stand(Fighter *f, u8 crouch) { return crouch?TO_CROUCH(f):TO_STAND(f); }
void fight_escape(Fight *g, Fighter *f) {                /* the victim got out */
    Fighter *o=f->foe;
    fight_clear_move(f); g->stop[f->me?0:2]=4; fight_anim(f,0x2A); f->posture=(u8)((f->posture&0xE0)|HURT); f->side&=0xD7; f->fl179&=0x7F;
    f->y=GROUND; halt(f); hurt_state(f,38); f->side&=0x7F; if (!(o->side&0x80)) f->side|=0x80;
    f->x=o->x+((o->side&0x80)?-0x180000L:0x180000L); g->walls&=0xF0;
}
void fight_pushed(Fighter *f) {                          /* the thrower, then */
    f->side=(u8)((f->side&0x7F)|((f->grab&0x1000)?0x80:0)); fight_clear_move(f); fight_anim(f,0x29); f->posture=(u8)((f->posture&0xE0)|HURT);
    f->side=(u8)((f->side|8)&0xDF); f->fl179&=0x7F; f->y=GROUND; f->combo=0; f->combo_pts=0; { s32 k=f->fx; u16 t=f->state_arg; knock(f,push_hit,1,16,0); f->fx=k; f->state_arg=t; }
    hurt_state(f,39);
}
u8 fight_wants_out(Fighter *f) {               /* does the victim press a button soon enough? */
    u16 t=(u16)(f->a38+f->dt); Fighter *o=f->foe;
    f->a38=(s16)t; if (t==f->dt || (s16)t>0x50 || f->energy<0 || (o->posture&0x80)) return 0;
    return (u8)((o->held&15) && (o->pressed&0x30));
}
/* ---- two runs meet: the fastest fingers win ---- */
u8 fight_grab_start(Fight *g, Fighter *f) {
    fight_clear_move(f); f->posture=(u8)((f->posture&0xE0)|SAFE); f->state=19; f->stage=f->stage2=0x16;
    fight_anim(f,0x96); f->step=(u8)(fight_rand(g)&3); fight_rand(g);
    f->y=GROUND; halt(f); f->a36=0; f->a38=0; f->a40=f->a42=0; f->a48&=0xFFFF0000UL; return AGAIN;
}
static u8 wrestle_lost(Fight *g, Fighter *f) {
    g->stop[f->me?2:0]=0x18; f->side&=0xD7; f->fl179&=0x6F; fight_clear_move(f); fight_anim(f,0x6D); f->posture=(u8)((f->posture&0xE0)|HURT);
    f->y=GROUND; halt(f); f->side|=8; knock(f,push_hit,3,16,0); f->state_arg=0x140; hurt_state(f,20); return AGAIN;
}
#define FORCE(f) ((s32)(((u32)(u16)(f)->a38<<16)|(f)->a36))  /* > 0: I push the other */
static void push(Fighter *f, s32 v) { f->a36=(u16)v; f->a38=(s16)(v>>16); }
static u8 wrestle(Fight *g, Fighter *f) {
    Fighter *o=f->foe; s32 v=FORCE(f), d;
    f->posture=(u8)((f->posture&0xE0)|SAFE);
    if (!(f->anim_fl&0x20)) fight_rand(g);
    if (g->first!=f->me && o->state!=19) { if (v>=0x10000L) return TO_STAND(f); return wrestle_lost(g,f); }
    if (g->first==f->me) { d=v>>5; if (!d) d=v; v-=d; }
    if (f->pressed&0x30) { d=(0x40000L-v)>>2; if (!d) d=0x40000L-v; v+=d; f->a40++; }
    push(f,v); push(o,-v); if (v>0) g->edges=(u8)((g->edges&0x7F)|(f->me?0x80:0));
    v=((v+0x40000L)>>1)+0x10000L; f->vx=(f->side&0x80)?-v:v; move_x(f);
    if (g->first!=f->me) return DONE;
    f->a42++; v=FORCE(f); d=v<0?-v:v; if (g->phase==PH_FIGHT && f->a42<(u16)((u16)((d+0x40000L)>>11)+0x40)) return DONE;
    return (u8)(v<0x10000L?wrestle_lost(g,f):TO_STAND(f));
}

u8 fight_state(Fight *g, Fighter *f) {
    const FightChar *c=f->ch; u8 e, l; s16 v; u16 n;
    f->dt=(u8)(f->state<=22||f->state>=41?f->own_dt:g->dt);      /* a status changes the pace of free states and moves */
    l=(u8)(f->side&0x80);
    switch (f->state) {
    case 0:                                              /* stand */
        FORM_OVER(f)
        f->posture&=0xE0; need_anim(f,0);
        TRY(7);
        if (fight_must_turn(g,f)) return to_turn(f,12);
        if (f->held&2) return TO_DUCK(f);
        return (u8)((f->held&12)?to_ground(f,4,0):DONE);
    case 1:                                              /* crouch */
        FORM_OVER(f)
        f->posture=(u8)((f->posture&0xE0)|CROUCH); need_anim(f,0x13);
        TRY(4);
        if (fight_must_turn(g,f)) return to_turn(f,13);
        return (u8)(((f->buf&8)||(f->cmd_ok&2)||!(f->held&2))?TO_RISE(f):DONE);
    case 2:                                              /* going down */
        FORM_OVER(f)
        f->posture=(u8)((f->posture&0xE0)|CROUCH); need_anim(f,0x11);
        TRY(4);
        if (ENDED(f)) return TO_CROUCH(f);
        return (u8)(((f->buf&8)||(f->cmd_ok&2)||!(f->held&2))?TO_RISE(f):DONE);
    case 3:                                              /* standing up */
        FORM_OVER(f)
        f->posture&=0xE0; need_anim(f,0x12);
        TRY(4);
        if (ENDED(f)) return TO_STAND(f);
        if ((f->buf&8)||(f->cmd_ok&2)) return DONE;
        return (u8)((f->held&2)?TO_DUCK(f):DONE);
    case 4:                                              /* walk */
        FORM_OVER(f)
        f->posture&=0xE0;
        TRY(7);
        if (fight_must_turn(g,f)) return to_turn(f,12);
        if (f->held&4) { if (l) { n=1; v=(s16)-c->walk_f; } else { n=2; v=(s16)-c->walk_b; } }
        else if (f->held&8) { if (l) { n=2; v=c->walk_b; } else { n=1; v=c->walk_f; } }
        else return TO_STAND(f);
        f->vx=(s32)v<<8; need_anim(f,n); move_x(f);
        return (u8)((f->held&2)?TO_DUCK(f):DONE);
    case 5:                                              /* leaving the ground */
        POSE(0);
        TRY(0);
        if (f->z22!=2 && (f->held&1)) f->z20=(s16)((f->held&4)?1:(f->held&8)?2:0);
        need_anim(f,3); if (!ENDED(f)) return DONE;
        {   u8 fw=(u8)((f->z20==1)==(l!=0)), big=1, st; s16 vx;
            if (f->z22==2) { big=0; vx=(s16)(l?-c->jump_f:c->jump_f); st=9; }
            else {
                if (f->z22!=1 && !(f->held&1)) big=0;
                if (f->z20==0) { vx=0; st=(u8)(big?3:8); }
                else {
                    if (f->z22==1) { vx=fw?c->rjump_f:c->rjump_b; st=(u8)(fw?6:7); }
                    else { vx=fw?c->jump_f:c->jump_b; st=(u8)(fw?(big?4:9):(big?5:10)); }
                    if (f->z20==1) vx=(s16)-vx;
                }
            }
            e=(u8)(st==3?5:(st==4||st==6)?7:(st==5||st==7)?9:st==8?11:st==9?13:15);
            f->z20=(s16)(e+1); f->vx=(s32)vx<<8; f->stage=f->stage2=st;
            f->vy=(s32)(big?c->jump_vy:c->hop_vy)<<8; f->ay=(s32)(big?c->jump_g:c->hop_g)<<8;
            fight_anim(f,e); f->air_used=0;
        }
        f->state=6; return AGAIN;
    case 6:                                              /* in the air */
        f->posture=(u8)((f->posture&0xE0)|AIR);
        if (f->stage>=8 && f->stage<=10) f->side&=0xFC; else if (test_guard(g,f)) return to_block(g,f);
        e=fly(f);
        if (f->vy>=0) {
            if (f->z20>0) { fight_anim(f,(u16)f->z20); f->z20=0; }
            if (e) { f->side&=0xFC; return land(f); }
        }
        if (f->y>=0x740000L || !c->wall_jump) return DONE;
        e=own_edges(g,f);
        if (e&4) { if (PX(f->vx)<0 || (f->held&5)!=5) return DONE; l=0x80; }
        else if (e&8) { if (PX(f->vx)>0 || (f->held&9)!=9) return DONE; l=0; }
        else return DONE;
        f->posture=(u8)((f->posture&0xE0)|AIR|SAFE); f->side=(u8)((f->side&0x7F)|l); fight_anim(f,0x4F); f->state=7; return DONE;
    case 7:                                              /* on the wall */
        POSE(AIR|SAFE); f->vx=f->vy=f->ay=0;
        if (!ENDED(f)) return DONE;
        f->stage=f->stage2=4; f->vx=(s32)(l?-c->jump_f:c->jump_f)<<8; f->vy=(s32)c->jump_vy<<8; f->ay=(s32)c->jump_g<<8; f->air_used++;
        fight_clear_move(f); fight_anim(f,7); f->z20=8; f->state=6; return AGAIN;
    case 8:                                              /* landing */
        f->posture&=0xE0; need_anim(f,4);
        TRY(4);
        if (f->held&2) return TO_DUCK(f);
        if (f->cmd_ok&1) return to_run(g,f);
        return (u8)(ENDED(f)?TO_STAND(f):DONE);
    case 9:                                              /* start of a run or a back step ; z20 = pad direction */
        POSE(0);
        if ((f->z20==8)==(l==0)) { n=0x1F; v=c->dash; f->z26=f->z28=0; f->stage=f->stage2=12; }
        else {
            n=0x22; v=c->back_vx; f->vy=(s32)c->back_vy<<8; f->ay=(s32)c->back_g<<8;
            f->stage=f->stage2=13; f->z26=(s16)(f->ay?1:2);
        }
        f->vx=(s32)(f->z20==8?v:-v)<<8;
        f->z22=(s16)(n+1); f->z24=(s16)(n+2); need_anim(f,n);
        if (!ENDED(f)) return DONE;
        fight_anim(f,(u16)f->z22); f->state=10; f->stage=f->stage2=(u16)(f->stage==12?14:15); f->z30=0; return AGAIN;
    case 10:                                             /* running */
        POSE(0); move_x(f);
        if (f->stage==14) {
            f->z28=(s16)(f->z28+f->dt);
            TRY(1);
            if (!(f->held&2) && (f->held&fight_fwd(g,f))) { f->z30=0; return DONE; }
            if (f->z28<0x80) return TO_STAND(f);
        } else if (f->z26==0) { f->z28=(s16)(f->z28-f->dt); if (f->z28>0) return DONE; }
        else if (f->z26==1) {
            f->posture|=AIR; f->y+=SCALE(f,f->vy); f->vy+=SCALE(f,f->ay);
            if (f->vy<0 || f->y<GROUND) return DONE;
            f->posture&=0xE0; f->y=GROUND;
        } else if (!ENDED(f)) return DONE;
        fight_anim(f,(u16)f->z24); f->state=11; f->stage=f->stage2=0x11; return DONE;
    case 11:                                             /* braking */
        POSE(0); move_x(f); f->vx-=SCALE(f,f->vx)>>2; need_anim(f,(u16)f->z24);
        return (u8)(ENDED(f)?TO_STAND(f):DONE);
    case 12:                                             /* turning round */
        FORM_OVER(f)
        f->posture&=0xE0; need_anim(f,0x14);
        TRY(5);
        if (!ENDED(f)) return DONE;
        fight_flip(f); return TO_STAND(f);
    case 13:
        FORM_OVER(f)
        f->posture=(u8)((f->posture&0xE0)|CROUCH); need_anim(f,0x15);
        TRY(4);
        if (!ENDED(f)) return DONE;
        fight_flip(f); return TO_CROUCH(f);
    case 14: {                                           /* dodge and rolls */
        static const u8 an[5]={0x2C,0x2C,0x51,0x54,0x2F}; static const s8 sp[5]={4,6,6,-6,-4};
        POSE(SAFE); if (!ENDED(f)) return DONE;
        f->state=15; f->vx=(s32)sp[f->a36]<<16; if (l) f->vx=-f->vx;
        fight_anim(f,an[f->a36]); return DONE; }
    case 15: {
        static const u8 an[5]={0x2D,0x2D,0x52,0x55,0x30};
        POSE(SAFE); move_x(f); if (!ENDED(f)) return DONE;
        fight_anim(f,an[f->a36]); f->side&=0xDF; f->vx=0; f->state=16; return DONE; }
    case 16:
        POSE(SAFE); if (!ENDED(f)) return DONE;
        f->fl179&=0x5F; fight_clear_move(f); return TO_STAND(f);
    case 21:                                             /* guard stance */
        f->posture&=0xE0;
        TRY(3);
        if (!test_guard(g,f)) {
            if (f->stage==0x17) { need_anim(f,0x18); return (u8)(ENDED(f)?TO_STAND(f):DONE); }
            f->posture|=CROUCH; need_anim(f,0x1B); return (u8)(ENDED(f)?TO_CROUCH(f):DONE);
        }
        e=(u8)((f->held&2)?3:0); if (e) f->posture|=CROUCH;
        f->stage=f->stage2=(u16)(e?0x18:0x17);
        if (f->anim==0x17+e) return DONE;
        if (f->anim==0x1A-e) fight_anim(f,(u16)(0x17+e));
        else if (f->anim!=0x16+e) fight_anim(f,(u16)(0x16+e));
        else if (ENDED(f)) fight_anim(f,(u16)(0x17+e));
        return DONE;
    case 22:                                             /* guard stance in the air */
        f->posture=(u8)((f->posture&0xE0)|AIR);
        if (fly(f)) { f->stage=(u16)f->z20; f->posture&=0xE0; test_guard(g,f); return land(f); }
        if (!test_guard(g,f)) { f->state=6; f->z20=0; fight_anim(f,0x1E); return DONE; }
        if (f->anim==0x1D) return DONE;
        if (f->anim!=0x1C) fight_anim(f,0x1C); else if (ENDED(f)) fight_anim(f,0x1D);
        return DONE;
    case 23:                                             /* blow guarded */
        if (f->guard_cancel&0x80) return guard_counter(g,f);
        f->posture=(u8)((f->posture&0xE0)|BLOCK); slide(f); return block_timer(f);
    case 24:
        f->posture=(u8)((f->posture&0xE0)|BLOCK|AIR); f->side|=3;
        if (fly(f)) { f->posture=(u8)((f->posture&0xE0)|0x40); recover(f); f->posture&=0xE0; f->stage=f->stage2; test_guard(g,f); return land(f); }
        need_anim(f,0x1D); f->fx-=f->dt; if (f->fx>0) return DONE;
        f->fx=0; f->posture=(u8)((f->posture&0xE3)|0x40); recover(f); test_guard(g,f); f->state=22; f->stage=f->stage2; return DONE;
    case 25:                                             /* guard broken */
        POSE(HURT);
        if (!f->vx) return block_timer(f);
        slide(f); TIMER();
        f->posture=(u8)((f->posture&0xE0)|0x40); recover(f); f->vx=f->ax=0; return TO_STAND(f);
    case 26:
        POSE(HURT|AIR); if (!fly(f)) return DONE;
        f->posture=(u8)((f->posture&0xE0)|0x40); recover(f); f->stage=f->stage2; test_guard(g,f); return land(f);
    case 27:                                             /* hurt on the ground */
        f->posture=(u8)((f->posture&0xE3)|HURT); f->side&=0xFC; slide(f); TIMER();
        f->posture|=0x40; f->fl179=0; recover(f); combo_end(f);
        return (u8)(STANCE(f)==CROUCH?TO_STAND(f):TO_CROUCH(f));  /* yes, reversed, as in the model */
    case 28:                                             /* hurt in the air, lands on the feet */
        POSE(HURT|AIR); if (wait38(f)) return DONE;
        e=fly(f); if (f->vy<0) return DONE;
        need_anim(f,0x81); if (!e) return DONE;
        f->posture=(u8)((f->posture&0xE0)|0x40); recover(f); f->fl179=0; f->stage=f->stage2=3; combo_end(f); test_guard(g,f); return land(f);
    case 29: case 30:                                    /* falling */
        POSE(HURT|AIR); if (wait38(f)) return DONE;
        e=fly(f); if (f->vy<0) return DONE;
        if (f->state==30) need_anim(f,f->a36);
        if (!e) return DONE;
        f->y=GROUND;
        if (f->energy>=0 && f->stun_t!=-1 && f->tech) return tech_roll(f);
        g->shake=16; if (f->state==29) to_lie(f,0x50); else to_bounce(f);
        return DONE;
    case 31:                                             /* thrown: 0 wall, 1 ceiling, 2 floor */
        POSE(HURT|AIR); if (wait38(f)) return DONE;
        if (f->a36==0) {
            if (!f->a40) {
                if (!(own_edges(g,f)&(f->vx>=0?4:8))) { move_x(f); return DONE; }
                fight_anim(f,0x79); f->a40=1; f->vx=PX(f->vx)<0?0x20000L:-0x20000L; f->vy=-0x50000L; f->ay=0x8000L;
            }
            e=fly(f); if (f->vy<0) return DONE;
            need_anim(f,0x7A); if (!e) return DONE;
        } else if (f->a36==1) {
            move_x(f); f->y+=SCALE(f,f->vy);
            if (!f->a40) { if (f->y>0x200000L) return DONE; fight_anim(f,0x7D); f->a40=1; f->vy=-f->vy; return DONE; }
            if (f->y<GROUND) return DONE;
        } else if (!f->a40) {
            if (!ENDED(f)) return DONE;
            if (f->anim==0x6F) { fight_anim(f,0x71); return DONE; }
        } else {
            if (ENDED(f) && f->anim==0x6F) fight_anim(f,0x71);
            move_x(f); f->y+=SCALE(f,f->vy); if (f->y<GROUND) return DONE;
        }
        f->y=GROUND; f->ay=0x8000L; g->shake=16; to_bounce(f); return DONE;
    case 32:                                             /* bounce */
        POSE(HURT|DOWN); if (!fly(f)) return DONE;
        g->shake=16; to_lie(f,(u16)(f->a38==-1?0x50:0x140)); return DONE;
    case 33:                                             /* lying down */
        POSE(HURT|DOWN);
        if (f->energy<0) { f->fl179|=0xF0; combo_end(f); return DONE; }
        TIMER();
        combo_end(f); fight_rise(f);
        if (f->stun_t==-1) { f->fl179=(u8)((f->fl179|0xA0)&0xEF); f->state=35; }
        return DONE;
    case 34:
        POSE(HURT|DOWN); if (!ENDED(f)) return DONE;
        f->posture|=0x40; f->fl179=0; recover(f); combo_end(f); return TO_STAND(f);
    case 35:
        POSE(HURT|DOWN); if (!ENDED(f)) return DONE;
        f->posture=(u8)((f->posture&0xE0)|SAFE); f->fl179=0; f->side&=0xF7; fight_anim(f,0x27); f->state=36; f->stun_ph=0xC000; f->z20=0; return DONE;
    case 36:                                             /* dizzy: every key shortens it */
        POSE(SAFE); f->stun=(s16)(f->stun-f->dt);
        for (e=1;e<0x40;e<<=1) if (((u16)f->z20^f->held)&e) { f->stun=(s16)(f->stun-f->dt); if (f->held&e) f->stun=(s16)(f->stun-f->dt); }
        if (f->stun>0) return DONE;
        f->posture|=0x40; f->stun_ph=0; f->stun=0; f->stun_t=0; f->stun_lock=0x3C0; f->throw_safe=0x50; f->refill=0x2D; return TO_STAND(f);
    case 37:                                             /* quick recovery roll */
        POSE(HURT|AIR);
        if (f->a36) { if (f->step<5) { f->a38++; return DONE; } }           /* hidden when a38 is even */
        else { const FightAnim *a=&c->anims[f->anim]; if (a->loop || f->step+1<a->count) { move_x(f); return DONE; } }
        f->vx=0; if (!ENDED(f)) return DONE;
        f->fl179=0; f->refill=0x2D; return TO_STAND(f);
    case 41: case 42:                                    /* ground attacks */
        e=(u8)(f->state==42); f->posture=(u8)((f->posture&0xFC)|e); f->side&=0xFC; f->age++;
        if (!ENDED(f)) return DONE;
        fight_clear_move(f); return (u8)(e?TO_CROUCH(f):TO_STAND(f));
    case 43:                                             /* air attack */
        f->posture=(u8)((f->posture&0xFC)|AIR); f->side&=0xFC; f->age++;
        if (!fly(f)) return DONE;
        f->y=GROUND; fight_clear_move(f); f->z20=4; e=f->anim_dt; fight_anim(f,4); f->anim_dt=e; f->state=8; f->stage=11; f->posture&=0xE0; return DONE;   /* keeps the pace of the move */
    case 17:                                             /* back to oneself, when the smoke says so */
        POSE(SAFE); need_anim(f,0); if (!f->a38) return DONE;
        fight_form(g,f,f->own); return TO_STAND(f);
    case 18: return fight_script(g,f);                   /* taunt, guard counter, entrance, victory: scripts of the character */
    case 19: return wrestle(g,f);
    case 20:                                             /* lost the wrestling */
        POSE(HURT); slide(f); TIMER();
        f->posture|=0x40; recover(f); f->fl179=0; f->vx=f->ax=0; f->posture&=0xE0; return TO_STAND(f);
    case 38:                                             /* got out of a throw */
        POSE(HURT); if (!ENDED(f)) return DONE;
        f->posture&=0xE0; f->fl179=0; f->refill=0x2D; return TO_STAND(f);
    case 39:                                             /* its thrower, pushed back */
        POSE(HURT); move_x(f); f->vx+=SCALE(f,f->ax); if (f->ax<0?f->vx>=0:f->vx<0) return DONE;
        f->side&=0xF7; f->vx=f->ax=0; f->posture&=0xE0; f->fl179=0; f->refill=0x2D; return TO_STAND(f);
    case 40: return fight_script_grabbed(g,f);
    case 44:
        e=fight_script(g,f); if (e!=ENDS) return e;
        if (f->move) return DONE;
        return (u8)(STANCE(f)?TO_CROUCH(f):TO_STAND(f));
    default: return unsupported(f,(u8)f->state);
    }
}
