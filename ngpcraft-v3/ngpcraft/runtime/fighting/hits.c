/* hits.c - meeting of the two fighters (push, walls, camera), throws range, collisions, damage. */
#include "fight.h"
#include "fight_int.h"
#define X_MIN (-0x3C0000L)
#define X_MAX fight_edge()
s16 fight_stage;                                                 /* how far the camera goes, in pixels: width of the background - 160 ; 0 = 144, the usual 304 */
static s32 stage_end(void) { u16 w=(u16)(fight_stage?fight_stage:144); if (fight_stage<0) w=0; return (s32)w<<16; }
s32 fight_edge(void) { return stage_end()+0x4C0000L; }          /* right edge for the fighters */
#define X_GAP 0x880000L
static s32 labs32(s32 v) { return v<0?-v:v; }
static s16 iabs(s16 v) { return (s16)(v<0?-v:v); }

/* ---- meeting ---- */
static const u8 mid[4]={16,12,28,8}, half[4]={16,12,12,8};      /* body for the push, by stance */
static u8 rushing(Fighter *f) { return (u8)(f->stage==12||f->stage==14||f->stage==16); }
static void push_apart(Fight *g, Fighter *a, Fighter *b) {
    s32 d; u8 to_a_left, s=STANCE(a), t=STANCE(b);
    if ((a->side&0x20) || (b->side&0x20)) return;                /* a dodge goes through */
    d=labs32((a->y-((s32)mid[s]<<16))-(b->y-((s32)mid[t]<<16)));
    if (d-((s32)(half[s]+half[t])<<16)>=0) return;
    d=labs32(a->x-b->x)-0x180000L; if (d>=0) return;
    d>>=1;                                                       /* negative */
    if (a->x>b->x) to_a_left=(u8)((g->walls&9)!=0); else to_a_left=(u8)((g->walls&6)==0);
    if (to_a_left) { a->x+=d; b->x-=d; } else { a->x-=d; b->x+=d; }
    a->side|=0x10; b->side|=0x10;
    if (rushing(a) && rushing(b)) { a->posture|=0x20; b->posture|=0x20; }
}
static void wall(Fight *g, Fighter *a, Fighter *b, u8 left, u8 right) { /* knock-back on a wall goes to the attacker */
    u8 pass=(u8)((a->side&8) && STANCE(b)!=AIR);
    if (a->x<=X_MIN) {
        if (!(g->loose&(1<<a->me))) {
        if (pass) { b->x+=X_MIN-a->x; if (b->x>=X_MAX) b->x=X_MAX; }
        a->x=X_MIN; }
        if (!(g->walls&0xA)) g->walls|=left;
    } else g->walls&=(u8)~left;
    if (a->x>=X_MAX) {
        if (!(g->loose&(1<<a->me))) {
        if (pass) { b->x-=a->x-X_MAX; if (b->x<=X_MIN) b->x=X_MIN; }
        a->x=X_MAX; }
        if (!(g->walls&5)) g->walls|=right;
    } else g->walls&=(u8)~right;
}
static void limit_gap(Fighter *a, Fighter *b) { /* never further apart than the screen can show */
    s32 w=labs32(a->x-b->x)-X_GAP, d; u8 oa, ob, ma, mb, right;
    if (w<=0) return;
    ma=(u8)(a->x!=a->px); mb=(u8)(b->x!=b->px); right=(u8)(a->x>b->x);
    d=right?w:-w;                                                /* a->x-=d or b->x+=d brings them back */
    if (ma && !mb) { a->x-=d; return; }
    if (mb && !ma) { b->x+=d; return; }
    if (ma) {                                                    /* both moved: outwards or not? */
        if (right) { oa=(u8)(a->px<a->x); ob=(u8)(b->px>b->x); if (!ob && !oa) { a->x-=d; return; } if (ob && !oa) { b->x+=d; return; } }
        else { oa=(u8)(a->px>a->x); ob=(u8)(b->px<b->x); if (!oa && !ob) { b->x+=d; return; } if (oa && !ob) { a->x-=d; return; } }
        if (oa && ob && labs32(a->px-b->px)-X_GAP>=0) { a->x=a->px; b->x=b->px; return; }
    }
    w>>=1; d=right?w:-w; a->x-=d; b->x+=d;
}
static void camera(Fight *g, Fighter *a, Fighter *b) {
    s32 x=g->cam_x, lo=a->x<=b->x?a->x:b->x, hi=a->x<=b->x?b->x:a->x, o=x-0x480000L, y, d;
    lo-=o; hi-=o;
    if (lo<=0x200000L) {
        lo-=0x200000L; hi-=lo; x+=lo; lo=0x200000L; if (hi>=0x800000L) x=((a->x+b->x)>>1)-0x80000L;
    } else if (hi>=0x800000L) {
        hi-=0x800000L; lo-=hi; x+=hi; if (lo<=0x200000L) x=((a->x+b->x)>>1)-0x80000L;
    }
    if (x<=0) x=0; else { s32 m=stage_end(); if (x>=m) x=m; }
    y=a->y<b->y?a->y:b->y; y=(y>>3)-0xF8000L; if (y<=-0x80000L) y=-0x80000L; y-=0x100000L;
    if ((g->loose&3)==3) { x=g->cam_x; y=-0x100000L; }            /* nobody to follow */
    d=x-g->cam_x; if (labs32(d>>1)>0x1000) d>>=1; g->cam_x+=d;
    d=y-g->cam_y; if (labs32(d>>1)>0x1000) d>>=1; g->cam_y+=d; y=g->cam_y;
    if (g->shake) {                                              /* the stage trembles, less and less */
        d=g->shake<=2?0x8000L:g->shake<=4?0x10000L:g->shake<=6?0x20000L:0x40000L;
        if (g->shake&1) y+=d; else y-=d;
        if (y>-0x100000L) y=-0x100000L; else if (y<-0x180000L) y=-0x180000L;
    }
    g->cam_y=y;
}
/* collision record of the tick: position, box step, flags ; also says when the active part is over */
/* 0 = no box can touch any more ; 1 = some are still to come */
static u8 shot_left(const Shot *s, const FightAnim *a) {
    if (!s->alive || !s->cls) return 0;
    if (s->fl86&0x20) return 1;
    if (a->last_box!=0xFF && s->step<=a->last_box) return 1;
    return (u8)(a->loop && !(s->flags&2));
}
static void started(Fight *g, Fighter *f, u8 fl) { f->hitfl|=fl; EVENT(g,f,EV_ATTACK); fight_gauge(g,f,f->gauge_use); }
static void record(Fight *g, Fighter *f) {
    const FightAnim *a=&f->ch->anims[f->anim], *q; const Shot *s=&g->sh[(f->me<<1)+1]; u8 atk, k, box, left;
    f->px=f->x; f->py=f->y;
    f->n_flags=(u8)(((f->fl179&0xC0)>>1)|(f->side&0x83)|((f->fl179&0x10)>>2));
    f->r6=f->r7=0; f->n_x=PX(f->x); f->n_y=PX(f->y); f->n_step=&a->steps[f->step];
    if ((f->hitfl&0x10) || COND(f)!=ATTACK || !f->has_move) return;
    k=(u8)(f->ch->moves[f->has_move-1].cls>>8); if (k&0x30) return;
    k&=12; atk=(u8)(f->n_step->flags&STEP_ATK); left=(u8)(a->last_atk!=0xFF && f->step<=a->last_atk);
    if (!k) {                                    /* the body strikes */
        if (atk && !(f->hitfl&8)) started(g,f,8);
        if ((f->hitfl&0x20) || left || (a->loop && (f->hitfl&8))) return;
        f->hitfl|=0x10; return;
    }
    q=s->alive?SHOT_ANIM(s):a; box=(u8)(s->alive && q->steps[s->step].flags);
    if (k==4) { if (!(f->side&4) && box) started(g,f,0x18); return; }
    if (k==8) {                                  /* the projectile strikes */
        if (!(f->hitfl&8)) { if (!s->alive || !s->cls) return; if (box) started(g,f,8); }
        if (shot_left(s,q)) return;
    } else {                                     /* both */
        if (!(f->hitfl&8)) { if (atk || (box && s->cls)) started(g,f,8); return; }
        if ((f->hitfl&0x20) || left || a->loop || shot_left(s,q)) return;
    }
    f->hitfl|=0x10;
}
void fight_meet(Fight *g) {
    Fighter *a=&g->f[0], *b=&g->f[1]; s16 d; u8 e=0;
    if ((g->loose&4) && FROZEN(g,a)) g->loose|=1;
    if ((g->loose&8) && FROZEN(g,b)) g->loose|=2;
    a->side&=0xEF; b->side&=0xEF; a->posture&=0xDF; b->posture&=0xDF;
    push_apart(g,a,b);
    wall(g,a,b,8,4); wall(g,b,a,2,1);
    if (!(g->loose&3)) limit_gap(a,b);
    camera(g,(g->loose&1)?b:a,(g->loose&2)?a:b);                 /* a loose fighter is not followed */
    g->loose=(u8)((g->loose&3)<<2);
    a->side&=0xFB; b->side&=0xFB;
    d=(s16)(PX(a->x)-PX(b->x));
    if (d==0) { a->side=(u8)((a->side&0xBF)|((a->side&0x80)>>1)); b->side=(u8)((b->side&0xBF)|((b->side&0x80)>>1)); }
    else if (d>0) { a->side|=0x40; b->side&=0xBF; }
    else { a->side&=0xBF; b->side|=0x40; d=(s16)-d; }
    a->distance=b->distance=d;
    if (a->x<=X_MIN) e|=8;
    if (a->x>=X_MAX) e|=4;
    if (b->x<=X_MIN) e|=2;
    if (b->x>=X_MAX) e|=1;
    if (labs32(a->x-b->x)>=X_GAP) e|=(u8)(a->x>=b->x?6:9);
    g->edges=(u8)((g->edges&0x80)|e);
    record(g,a); record(g,b);
}

/* ---- damage ---- */
static const u16 combo_tab[31]={256,256,240,225,211,198,185,174,163,153,143,134,126,118,111,104,97,91,85,80,75,70,66,62,58,54,51,48,45,42,39};
static u8 decay(u8 v, u8 how) {
    u8 b=(u8)(v&0x7F);
    if (how==1) b=(u8)((b+1)>>1); else if (how==2) b=(u8)(((u16)b*3+2)>>2); else return v;
    if (!b) b=1;
    return (u8)(b|(v&0x80));
}
static void touch(Fighter *a) { a->nhits++; if (a->rehit) { a->rehit_t=a->rehit; a->fl179|=0x40; } }
static s16 by_energy(u32 w, Fighter *v, u16 def) {
    s16 e=(s16)(v->energy>>8);
    u16 n=(u16)w;
    n=(u16)(MUL(n,def)>>8); e=(s16)(e+(e>>2)+0xB0); def=(u16)e;
    n=(u16)(MUL(n,def)>>8); return (s16)n<0x80?0x80:(s16)n;
}
static u8 chip(Fight *g, Fighter *a, Fighter *v, Blow *b) { /* damage through the guard ; 1 = it would kill: counts as a hit */
    s16 w=0; u8 d=(u8)(b->damage&0x7F);
    if ((b->flags&0x2000) && d && v->status!=ST_ROCK) { u16 k=d, c=a->atk_coef; w=(s16)(MUL(c,k)>>3); if (a->status==ST_STRONG) w=(s16)(w+((w+4)>>3)); w=by_energy((u16)w,v,v->ch->defense); }
    if (g->phase!=PH_FIGHT) w=0;
    if (v->energy-w<0) return 1;
    if (!(b->decay&0x80)) b->damage=decay(b->damage,b->decay);
    v->energy=(s16)(v->energy-w); return 0;
}
static s16 level_up(s16 w, Fighter *v) { u16 k=(u16)((v->energy>>7)+0x80), n=(u16)w; w=(s16)(MUL(n,k)>>8); return (s16)(w<0x80?0x80:w); }
void fight_hurt(Fight *g, Fighter *a, Fighter *v, Blow *b, u8 kind) {
    u8 d, q=COND(v), counter; u16 w, k; s16 r;
    EVENT(g,a,EV_HIT);
    counter=(u8)(kind!=B_THROW && q==ATTACK && !(v->hitfl&0x10));
    if (v->stun_t==-1) {
        if (v->stun_ph==0xC000) { v->stun_ph=0; v->stun=0; v->stun_t=0; v->stun_lock=0x3C0; }
    } else if (g->phase==PH_FIGHT && !v->stun_lock && b->stun_v && !(b->decay&0x80) && !(b->damage&0x80)) {
        r=(s16)((u16)b->stun_v<<(kind==B_SHOT?8:7)); if (counter) r=(s16)(r+((u16)r>>2));
        v->stun=(s16)(v->stun+level_up(r,v)); v->stun_t=0x3C0;
    }
    if (kind!=B_THROW) { b->stun_v>>=1; if (!b->stun_v) b->stun_v=1; }
    d=(u8)(b->damage&0x7F);
    if (g->phase==PH_FIGHT && d && !(b->decay&0x80)) {
        w=d; if (kind!=B_THROW && (v->side&3)==3) w>>=1;
        k=a->atk_coef; w=(u16)(MUL(k,w)>>1); if (a->status==ST_STRONG) w=(u16)(w+((w+4)>>3));
        if (kind!=B_THROW && STANCE(v)==CROUCH) w=(u16)(w+(w>>3));
        if (counter) { w=(u16)(w+(w>>2)); w=(u16)(w+((u16)(v->damage&0x7F)<<5)); }
        k=combo_tab[a->combo_pts>30?30:a->combo_pts]; w=(u16)(MUL(w,k)>>8);
        v->energy=(s16)(v->energy-by_energy(w,v,v->ch->defense));
        fight_gauge(g,v,d);
    }
    if (!(b->decay&0x80)) b->damage=decay(b->damage,b->decay);
    if (v->energy<0) {
        if ((g->training&4) || ((b->damage&0x80) && g->phase==PH_FIGHT)) v->energy=0;       /* some blows cannot kill */
        else if (g->phase!=PH_KO) { g->freeze=0x3C; if ((b->cls&0x1E0)>=0x100) { g->slow=0; g->slow4=0xF0; g->effect=KO_EFFECT; } else g->slow=0xB4; }
    }
}
static void take(Fighter *a, Blow *b) { b->cls=a->cls; b->flags=a->react; b->damage=a->damage; b->decay=a->decay; b->stun_v=a->stun_v; b->wear_v=a->wear_v; }
static void give(Fighter *a, const Blow *b) { a->damage=b->damage; a->stun_v=b->stun_v; a->wear_v=b->wear_v; }
void fight_throw_hurt(Fight *g, Fighter *a, Fighter *v) { Blow b; take(a,&b); a->nhits++; fight_hurt(g,a,v,&b,B_THROW); give(a,&b); }
static void guarded(Fight *g, Fighter *v, Blow *b) {
    u16 w=b->wear_v; u8 air=(u8)((v->side&3)==3);
    EVENT(g,v->foe,EV_GUARD);
    if (g->phase!=PH_FIGHT) return;
    if (w) {
        w<<=7; if (air) w<<=1;
        w=(u16)level_up((s16)w,v); v->wear=(s16)(v->wear+w); v->wear_t=(s16)(air?0x780:0x3C0);
    }
    b->wear_v>>=1; if (!b->wear_v) b->wear_v=1;
    if (b->damage&0x7F) fight_gauge(g,v,(u16)((b->damage&0x7F)>>1));
}

/* ---- throws: is the victim in range and in a stance this throw accepts? ---- */
static u8 grab_hits(Fight *g, Fighter *a, Fighter *v) {
    const FightMove *m; const s8 *q; s16 c, e, d; u8 k=COND(a), bit;
    if (k==BLOCK || k==HURT || !(a->grab&0x8000) || (a->grab&0x4000)) return 0;
    m=&a->ch->moves[(u8)(a->grab_move-1)]; q=v->ch->grab_box[STANCE(v)];
    c=q[0]; if (v->side&0x80) c=(s16)-c;
    e=m->grab_x; if (a->side&0x80) e=(s16)-e;
    d=iabs((s16)((s8)(c-e)+PX(v->x)-PX(a->x)));
    if (a->grab&fight_back(g,a)) d=(s16)(d-((a->ch->walk_b+0x80)>>8));
    if (COND(v)==ATTACK) d=(s16)(d-4);
    if (d-(u8)(q[1]+m->grab_w)>0) return 0;
    d=iabs((s16)((s8)(q[2]-m->grab_y)+PX(v->y)-PX(a->y)));
    if (d-(u8)(q[3]+m->grab_h)>0) return 0;
    if ((v->fl179&0x20) || v->throw_safe) return 0;
    k=COND(v); if (k==BLOCK) return 0;
    bit=STANCE(v); if (k==HURT) bit+=4; else if (v->stage==2||v->stage==13) bit=2;
    return (u8)((m->grab_who>>bit)&1);
}

static void grab(Fight *g, Fighter *f, Fighter *v) {         /* the throw starts */
    const FightMove *m=&f->ch->moves[(u8)(f->grab_move-1)]; u16 st=f->grab_state, sg=v->stage; u8 k, u, h;
    EVENT(g,f,EV_THROW); g->first=f->me; g->edges=(u8)((g->edges&0x7F)|(f->me?0x80:0));
    if (st>=0x2C ? (f->state==0x2C && f->state_arg==(u16)(st-0x2C)) : f->state==st) f->hitfl|=4;
    else {
        f->move=(u8)f->grab_move; f->state_arg=0; if (st>=0x2C) { f->state_arg=(u16)(st-0x2C); st=0x2C; }
        f->state=st; f->stage=0x1E; f->variant=0; f->hitfl=0; f->age=0; f->pend_move=0; f->pend_cmd=0;
        u=f->gauge_use; h=f->gauge_hit; k=f->has_move; fight_set_move(f,(u8)f->grab_move); f->gauge_use=u; f->gauge_hit=h; f->has_move=k; f->rehit=0;
        f->hits_no++; f->a36=0; f->a38=0; f->a40=f->a42=0; f->a44=f->a48=0;
        f->grab&=0xEFFF; k=(u8)(f->side&0x80); if (fight_must_turn(g,f)) k^=0x80;
        if (k) f->grab|=0x1000;
        f->fl179=(u8)((f->fl179&0xB1)|0x80); f->linked=0;
    }
    if (v->form) fight_form(g,v,v->own);
    v->side&=0xF7; v->posture=(u8)((v->posture&0xE3)|HURT); fight_clear_move(v);
    v->state_arg=(u16)(m->react&0x1F); v->a36=0; v->a38=0; v->a40=v->a42=0; v->a44=v->a48=0; v->grab_list=0;
    if (sg==0x1E||sg==0x12||sg==0x14) v->a38=0x20;
    v->state=40; v->stage=0x1D; v->fl179=(u8)((v->fl179&0xB1)|0x80); v->refill=0xFF;
}
static void no_grab(Fighter *f) { if (!(f->grab&0x4000)) { f->grab=0; f->grab_move=0; f->grab_state=0; f->grab_anim=0; } }

/* ---- collisions ---- */
static u8 box_gap(s16 d, u8 a, u8 b) { if (d<0) d=(s16)-d; return (u8)(d-a-b>0); }
/* common to blows and projectiles: 1 = no effect on this victim */
static u8 immune(Fighter *a, Fighter *v, u16 cls, u16 no, u16 move) {
    u16 x, y;
    if ((v->stage==2||v->stage==13) && (cls&12)==8) return 1;         /* low attack under a jump */
    if (STANCE(v)==DOWN && !(cls&0x200)) return 1;
    if ((v->posture&0x1F)==(HURT|AIR) && v->recv_no!=no) {             /* juggle rules */
        if (v->recv==move || (v->n_flags&4)) return 1;
        if (v->recv!=0x1B && v->recv) {
            x=(u16)(a->ch->moves[v->recv-1].cls&0x1E0); y=(u16)(cls&0x1E0);
            if (x>=0xC0 ? y<0xC0 : y<=x) return 1;
        }
    }
    return 0;
}
static u8 parried(Fighter *v, u16 cls) {                         /* the victim's stance turns this blow back */
    u16 k=(u16)(cls&0x1E0);
    switch (v->fl179&14) {
    case 2: return (u8)((cls&4)!=0);
    case 4: return (u8)((cls&8)!=0);
    case 6: return (u8)(k>0x40?(k==0xC0||k==0xE0):(cls&3)==2);
    case 8: return (u8)(k==0x60||k==0x80||(k<=0x40&&(cls&3)!=2));
    }
    return 0;
}
static void turn_back(Fight *g, Fighter *a, Fighter *v) {
    u8 k, s;
    EVENT(g,v,EV_PARRY); a->recv=v->move; a->recv_no=v->hits_no;
    if (v->gauge_hit) { fight_gauge(g,v,v->gauge_hit); v->gauge_hit=1; }
    g->edges=(u8)((g->edges&0x7F)|(v->me?0x80:0));
    a->r7|=0xC0; v->r6|=0x80; k=(u8)(v->me<<1); s=v->stop_hit; g->stop[k]=s; v->hitfl|=4; v->a48=((s32)g->hit_y<<16)|(u16)g->hit_x; a->react_in=v->react; a->cls_in=v->cls;
}
static u8 guard_bit(Fighter *v) { u8 k=(u8)(v->n_flags&3); return (u8)(k==0?0:k==1?4:k==2?8:16); }
static s16 middle(s16 a, u8 w, s16 b, u8 z) { s16 lo=(s16)(a-w), hi=(s16)(a+w), l=(s16)(b-z), h=(s16)(b+z); if (l>lo) lo=l; if (h<hi) hi=h; return (s16)((lo+hi)>>1); }
static void contact(Fight *g, s16 x, s16 y, const FightStep *p, const Fighter *v) {
    const FightStep *q=v->n_step;
    g->hit_x=middle(x,p->aw,(s16)(((v->n_flags&0x80)?-q->bx:q->bx)+v->n_x),q->bw); g->hit_y=middle(y,p->ah,(s16)(q->by+v->n_y),q->bh);
}
static void strike(Fight *g, Fighter *a, Fighter *v) {
    const FightStep *p=a->n_step, *q=v->n_step; u8 who=(u8)(a->me<<1); Blow b;
    if ((a->n_flags&0x20) || !(p->flags&STEP_ATK) || (v->n_flags&0x40) || !(q->flags&STEP_BODY)) return;
    if (box_gap((s16)(((a->n_flags&0x80)?-p->ax:p->ax)+a->n_x-((v->n_flags&0x80)?-q->bx:q->bx)-v->n_x),p->aw,q->bw)) return;
    if (box_gap((s16)(p->ay+a->n_y-q->by-v->n_y),p->ah,q->bh)) return;
    if (immune(a,v,a->cls,a->hits_no,a->move)) return;
    contact(g,(s16)(((a->n_flags&0x80)?-p->ax:p->ax)+a->n_x),(s16)(p->ay+a->n_y),p,v);
    if (parried(v,a->cls)) { turn_back(g,a,v); return; }
    v->recv=a->move; v->recv_no=a->hits_no;
    if (a->gauge_hit) { fight_gauge(g,a,a->gauge_hit); a->gauge_hit=1; }
    g->edges=(u8)((g->edges&0x7F)|(a->me?0x80:0)); a->r6|=0x80; take(a,&b);
    if (a->cls&guard_bit(v)) {
        a->hitfl|=6;
        if (!chip(g,a,v,&b)) {
            touch(a); guarded(g,v,&b); give(a,&b); a->r6|=0x40; v->r7|=(a->flags25&2)?0xD0:0xD4;
            g->stop[who]=(u8)(v->wear>=0x4000?12:a->stop_guard); v->guard_in=a->react; v->cls_in=a->cls; return;
        }
        a->hitfl&=0xFD;
    }
    v->r7|=0xC0; g->stop[who]=a->stop_hit;
    if (!(a->decay&0x80)) { a->combo++; a->combo_pts=(s16)(a->combo_pts+a->linked+1); a->linked=0; }
    touch(a); a->hitfl|=4; fight_hurt(g,a,v,&b,B_STRIKE); give(a,&b); v->react_in=a->react; v->cls_in=a->cls;
    if ((a->react&0xC000) && a->hit_list) v->hit_list_in=a->hit_list;
}
static void shot_give(Shot *s, const Blow *b) {
    s->damage=b->damage; s->stun_v=b->stun_v; s->wear_v=b->wear_v;
}
static void shot_touch(Shot *s, Fighter *a) { s->nhits++; if (s->power>0x11) a->nhits++; if (s->rehit) { s->rehit_t=s->rehit; s->flags|=4; } }
static void shot_strike(Fight *g, Shot *s, Fighter *a, Fighter *v) {
    const FightStep *p=s->n_step, *q=v->n_step; u8 who=(u8)(a->me<<1), body=(u8)(s->power>=0xFFFE), mine; Blow b;
    if (!s->has_box || (s->n_flags&0x20) || !(p->flags&STEP_ATK) || (v->n_flags&0x40) || !(q->flags&STEP_BODY) || (v->r7&0x80)) return;
    if (box_gap((s16)(SHOT_X(s->n_flags,p)+s->n_x-((v->n_flags&0x80)?-q->bx:q->bx)-v->n_x),p->aw,q->bw)) return;
    if (box_gap((s16)(p->ay+s->n_y-q->by-v->n_y),p->ah,q->bh)) return;
    if (immune(a,v,s->cls,s->hits_no,s->move)) return;
    contact(g,(s16)(SHOT_X(s->n_flags,p)+s->n_x),(s16)(p->ay+s->n_y),p,v);
    if ((s->fl86&2) && parried(v,s->cls)) { turn_back(g,a,v); return; }
    v->recv=(u8)s->move; v->recv_no=s->hits_no;
    if (s->gauge_hit) { fight_gauge(g,a,s->gauge_hit); s->gauge_hit=1; }
    g->edges=(u8)((g->edges&0x7F)|(a->me?0x80:0)); s->r6|=0x80; mine=(u8)(a->has_move && s->hits_no==a->hits_no);
    b.cls=s->cls; b.flags=s->react; b.damage=s->damage; b.decay=s->decay; b.stun_v=s->stun_v; b.wear_v=s->wear_v;
    if (!body) who++;
    if ((s->cls&guard_bit(v)) && !chip(g,a,v,&b)) {
        shot_touch(s,a); guarded(g,v,&b); shot_give(s,&b); s->r6|=0x40; v->r7|=(u8)(body?0xD0:0xB0); if (!(s->flags25&2)) v->r7|=4;
        g->stop[who]=s->stop_guard; if (v->wear>=0x4000) g->stop[(a->me<<1)+1]=12;
        v->guard_in=s->react; v->cls_in=s->cls; if (mine) a->hitfl|=6;
        return;
    }
    v->r7|=(u8)(body?0xC0:0xA0); g->stop[who]=s->stop_hit;
    if (!(s->decay&0x80)) { a->combo++; a->combo_pts=(s16)(a->combo_pts+a->linked+1); a->linked=0; }
    shot_touch(s,a); fight_hurt(g,a,v,&b,B_SHOT); shot_give(s,&b); if (mine) a->hitfl|=4;
    v->react_in=s->react; v->cls_in=s->cls; if ((s->react&0xC000) && s->hit_list) v->hit_list_in=s->hit_list;
}
void fight_hits(Fight *g) {
    Fighter *a=&g->f[0], *b=&g->f[1]; u8 x, y;
    if (g->flash[0] || g->flash[1] || g->freeze || ((g->slow|g->slow4)&1)) return;
    a->r6=a->r7=b->r6=b->r7=0; a->react_in=a->guard_in=b->react_in=b->guard_in=0;
    for (x=1;x<4;x+=2) g->sh[x].r6=g->sh[x].r7=0;
    x=grab_hits(g,a,b); y=grab_hits(g,b,a);
    if (x || y) {
        if (x && y) x=(u8)(a->energy!=b->energy?a->energy>b->energy:!(((u16)a->x+(u16)PX(a->x)+(u16)b->x+(u16)PX(b->x))&1));
        if (x) grab(g,a,b); else grab(g,b,a);
        return;
    }
    no_grab(a); no_grab(b);
    fight_shot_clash(g);
    strike(g,a,b); strike(g,b,a); shot_strike(g,&g->sh[1],a,b); shot_strike(g,&g->sh[3],b,a);
    x=(u8)((a->react_in&0xE0)==0xE0); y=(u8)((b->react_in&0xE0)==0xE0); if (x!=y) g->first=y?0:1;   /* who grabs is updated first */
}
