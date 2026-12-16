/* fight.c - one game tick: pads, timers, choice of moves. */
#include "fight.h"
#include "fight_int.h"

/* ---- choice of moves ---- */
/* how: 0 from a free state, 1 early change to a stronger class, 2 after the active part, 3 after a touch */
static u8 can_do(Fight *g, Fighter *f, u8 fl, u8 cancel, u8 height, u8 move, u8 gauge, u8 normal, u8 *how) {
    const FightMove *m; u16 a, b; s32 h, q; u8 bit, c;
    if ((fl&0x20) && (f->side&4)) return 0;
    if ((fl&3)!=AIR) { if (f->posture&2) return 0; }
    else {
        if (STANCE(f)!=AIR) return 0;
        if (height!=0xFF) {                     /* part of the jump where the move is allowed */
            h=(s32)((f->stage2>=8&&f->stage2<=10)?f->ch->hop_vy:f->ch->jump_vy)<<8;
            if (f->vy<0) { q=h>>2; bit=(u8)(f->vy>=q?4:f->vy>=h-q?2:1); }
            else { h=-h; q=h>>2; bit=(u8)(f->vy<q?4:f->vy<h-q?8:16); }
            if (!(height&bit)) return 0;
        }
    }
    if (gauge && (!f->level || f->form)) return 0;
    *how=0; c=COND(f); if (c==FREE) return 1;
    if (c!=ATTACK || FROZEN(g,f)) return 0;
    m=f->ch->moves; a=(u16)(m[f->move-1].cls&0x1E0); b=(u16)(m[move-1].cls&0x1E0);
    if (f->move!=0x1B) {
        if (a==0xA0||a==0xE0||a==0x120) return 0;
        if (a<0x80 && b==0xA0) return 0;
        if (a<0x100 && b>=(u16)(a<0x80?0x80:a<0xC0?0xC0:0x100) && !(f->hitfl&8) && f->age<=4) { *how=1; return 1; }
    }
    c=(u8)(f->cancel&cancel); if (!c) return 0;
    if (c&3) { *how=2; return (u8)((f->hitfl&0x10)!=0); }
    *how=3; if (!(f->hitfl&4)) return 0;
    return (u8)(!(normal && (c&4)) || (f->hitfl&0x10)!=0);
}
void fight_set_move(Fighter *f, u8 move) {       /* the values of a move ; does not say which one is running */
    const FightMove *m=&f->ch->moves[move-1];
    f->has_move=move; f->cls=m->cls; f->react=m->react; f->damage=m->damage; f->decay=m->decay; f->stun_v=m->stun; f->wear_v=m->wear;
    f->max_hits=m->max_hits; f->rehit=(s16)((u16)m->rehit<<4); f->cancel=m->cancel; f->gauge_use=m->gauge_use; f->gauge_hit=m->gauge_hit;
    f->stop_hit=m->stop_hit; f->stop_guard=m->stop_guard; f->flags25=m->flags25; f->nhits=0; f->rehit_t=0; f->hit_list=0;
}
static void start_move(Fight *g, Fighter *f, u8 fl, u8 move, u8 state, u16 anim, u16 variant, u8 how) {
    const FightMove *m=&f->ch->moves[move-1];
    f->hitfl=(u8)((COND(f)==ATTACK && how!=1)?0x80:0);
    f->posture=(u8)((f->posture&0xE0)|ATTACK|(fl&3)); if (fl&0x10) fight_turn(g,f);
    f->variant=variant; f->age=0; f->pend_move=0; f->pend_cmd=0; f->nhits=0; f->rehit_t=0;
    f->a36=0; f->a38=0; f->a40=0; f->a42=0; f->a44=0; f->a48=0; f->fl179&=0xBF; f->move=move;
    f->state=state; f->state_arg=0;
    if (state>=0x2C) { f->state_arg=(u16)(state-0x2C); f->state=0x2C; EVENT(g,f,EV_SPECIAL); }
    f->stage=0x1E; f->dt=f->own_dt; fight_anim(f,anim);
    fight_set_move(f,move); f->hits_no++;
    f->linked=(u8)((f->hitfl&0x80)?((m->cls&0x1E0)>=0x100?2:1):0);
    if (f->state==0x2C && fight_script(g,f)==AGAIN) fight_settle(g,f);     /* starts at once */
}
static void ask_grab(Fighter *f, u8 move, u8 state, u16 anim) {
    if (f->grab&0x8000) return;
    f->grab=(u16)((f->held&12)|0x8000); f->grab_move=move; f->grab_state=state; f->grab_anim=anim;
}
static u8 keys_ok(Fight *g, Fighter *f, const FightNormal *e) {
    u16 d=e->dirs; u8 k, a;
    if (e->buttons && !(f->pressed&e->buttons)) return 0;
    if (!(d&0xFFF)) return 1;
    k=(u8)(f->held&15); a=k;
    if (fight_fwd(g,f)&a) k|=0x10;
    if (fight_back(g,f)&a) k|=0x20;
    if (((d&0xFC0)>>6)&k) return 0;
    if (d&0x1000) return (u8)((d&0x3F&k)!=0);
    if ((d&3)!=(k&3)) return 0;
    a=(u8)(d&0x30); return (u8)(a ? a==(k&0x30) : (d&12)==(k&12));
}
static FightDetect *det_of(Fighter *f, u16 cmd) { FightDetect *d=f->det; while (!(cmd&1)) { cmd>>=1; d++; } return d; }
static void choose(Fight *g, Fighter *f) {
    const FightCmdTable *t; const FightSpecial *s; const FightNormal *e; FightDetect *d; u16 st=f->stage, w, v; u8 i, k, how, pre=0; u16 pr=f->pressed;
    if (st==0x1D||st==0x11) return;
    if (st==2) { pre=1; k=(u8)(f->z22==2?4:f->z20==0?2:((f->z20==1)==((f->side&0x80)!=0))?4:6); }
    else {
        if (!(st>=3&&st<=10) && !(st==12||st==14||st==16) && STANCE(f)==AIR) { st=f->stage2; if (!(st>=3&&st<=10)) st=99; }
        if (st==3||st==8) k=3; else if (st==4||st==6||st==9) k=5; else if (st==5||st==7||st==10) k=7;
        else if (st==12||st==14||st==16) k=8; else if (st==99) k=9; else k=(u8)((f->held&2)?1:0);
    }
    t=&f->ch->tab[k]; w=f->cmd_ok; if (!pre) w|=f->pend_cmd;
    w&=t->mask;
    if (w) for (i=t->nsp,s=t->sp;i;i--,s++) if (s->cmd&w) {
        if (!(s->max_air && f->air_used>=s->max_air) && can_do(g,f,s->flags,s->cancel,s->height,s->move,(u8)(s->flags&0x40),0,&how)) {
            if ((s->flags&12)!=4) {
                d=det_of(f,s->cmd); v=d->value;
                start_move(g,f,s->flags,s->move,s->state,s->anim,v,how);
                d->value=0; d->life=0; d->step=d->a=d->b=d->c=0; d->d=d->e=0; return;
            }
            ask_grab(f,s->move,s->state,s->anim);
        } else if (!f->pend_cmd) { f->pend_cmd=s->cmd; det_of(f,s->cmd)->life=2; }
    }
    if (!pr && !t->free && (pre || !f->pend_move)) return;       /* most ticks */
    for (i=t->nnm,e=t->nm;i;i--,e++) {
        if (pre || f->pend_move!=e->move) { if (e->buttons && !(pr&e->buttons)) continue; if (!keys_ok(g,f,e)) continue; }
        if (can_do(g,f,e->flags,e->cancel,e->height,e->move,(u8)(e->buttons&0x40),1,&how)) {
            if ((e->flags&12)==4) { ask_grab(f,e->move,e->state,e->anim); continue; }
            if (e->far_on) {                    /* same button, other move from far away */
                const s8 *q=f->foe->ch->grab_box[STANCE(f->foe)];
                if (f->distance>(s16)((s16)(u8)(q[0]+q[1])+e->height)) { start_move(g,f,e->flags,e->far_move,e->far_state,e->far_anim,0,how); return; }
            }
            start_move(g,f,e->flags,e->move,e->state,e->anim,0,how); return;
        }
        if (!f->pend_move) f->pend_move=e->move;
    }
}

/* ---- one fighter, one tick ---- */
static void down(s16 *v, s16 n) { if (*v) { *v=(s16)(*v-n); if (*v<0) *v=0; } }
static void update(Fight *g, Fighter *f) {
    u8 c, a, dt=g->dt;
    f->posture&=0xBF;
    if (g->phase==PH_WIN && !f->form && f->state!=18) {
        f->state=18; f->stage=0x15; f->state_arg=g->result[f->me]; f->variant=0; f->a36=0; f->a38=0; f->a40=f->a42=0; f->a44=f->a48=0;
    }
    if (f->cancel_t && f->level && !f->form && (f->pressed&0x1000)) f->guard_cancel=(u8)((f->pressed&15)|0x80);
    if (f->energy>=0 && (f->held&0x1000)) f->tech=0x28;
    if ((f->held&1) || f->status==ST_HOP) {                            /* a jump needs up held two ticks */
        c=(u8)(((f->held&12)>>2)|4); a=(u8)(f->buf&7);
        if (a==c) c|=8;
        f->buf=(u8)((f->buf&0xF0)|c);
    } else f->buf&=0xF0;
    if ((f->cmd_ok&4) || (f->held&2) || (f->held&0x30)!=0x30) f->buf&=0x8F;
    else if (!(f->buf&0x40)) f->buf|=0x10;
    if (f->r7&0x80) {
        if (f->r7&0x10) fight_react_block(g,f); else fight_react_hit(g,f);
        if (f->unsupported) return;
    } else if (f->posture&0x20) fight_grab_start(g,f);            /* two runners meet: wrestling */
    f->anim_fl&=0xDF;
    if (FROZEN(g,f)) return;
    fight_anim_run(g,f);
    if (g->phase!=PH_FIGHT) { f->status=0; f->status_t=0; }
    if (f->status && f->status!=ST_HELD && f->status!=ST_LONG && f->status!=ST_HELD2) {
        f->status_t=(s16)(f->status_t-dt);
        if (f->status_t<=0 || (f->status==ST_OPEN && COND(f->foe)==HURT)) { f->status=0; f->status_t=0; f->own_dt=dt; }
        else if (f->status==ST_STRONG) f->own_dt=(u8)(((u16)dt*5+2)>>2);
        else if (f->status==ST_SLOW) f->own_dt=(u8)(((u16)dt*7+4)>>3);
        else if (f->status==ST_CHARGE) { dt=(u8)(f->gauge==-1||f->level>=3?1:192); fight_gauge(g,f,1); }   /* as in the model: it also drives the timers below */
    }
    down(&f->stun_lock,dt);
    if (f->stun && f->stun_t!=-1) { if (f->stun_t) down(&f->stun_t,dt); else down(&f->stun,(s16)((s16)dt*5)); }
    if (f->wear) { if (f->wear_t) down(&f->wear_t,dt); else down(&f->wear,(s16)((s16)dt<<4)); }
    if (f->cancel_t) { a=(u8)(f->cancel_t-dt); f->cancel_t=(u8)(a&0x80?0:a); }
    if (f->tech) { a=(u8)(f->tech-dt); f->tech=(u8)(a&0x80?0:a); }
    down(&f->throw_safe,dt);
    if (f->rehit_t) {
        if (f->rehit_t==0xFF0) a=(u8)(f->anim_fl&0x60);
        else { f->rehit_t=(s16)(f->rehit_t-f->own_dt); a=(u8)(f->rehit_t<=0); if (a) f->rehit_t=0; }
        if (a && f->nhits<f->max_hits) f->fl179&=0xBF;
    }
    if (f->form) f->form_t=(s16)(f->form_t+f->own_dt);
    if (f->refill && f->refill!=0xFF) f->refill--;
    if ((g->training&2) && f->level!=3) fight_gauge(g,f,1);
    if ((g->training&1) && !f->refill && f->energy<0x4000) f->energy=0x4000;
    while ((c=fight_state(g,f))==AGAIN) ;
    if (c==DONE && !f->unsupported && g->phase==PH_FIGHT) choose(g,f);
}
static u8 hold(u8 *h, u8 on, u8 strong, u8 weak) { /* 7 ticks = strong ; released before = weak */
    u8 r=0;
    if (on) { if (*h!=0xFF) (*h)++; if (*h>=7) r=strong; } else { if (*h && *h<7) r=weak; *h=0; }
    return r;
}
static void read_pad(Fighter *f, u8 p) {
    u8 r=(u8)((p&12)>>2); u16 n;
    if ((f->side&0x80) && r) r^=3;
    r|=hold(&f->hold_a,(u8)(p&0x10),4,0x20); r|=hold(&f->hold_b,(u8)(p&0x20),8,0x40);
    if ((p&0x30)==0x30) r|=0x10;
    n=(u16)(((u16)r<<8)|p); f->pressed=(u16)((f->held^n)&n); f->held=n;
    f->hist_i=(u8)((f->hist_i+1)&(FIGHT_HISTORY-1)); f->hist[f->hist_i]=p;
    p&=15; r=f->run_i;
    if (f->run_dir[r]!=p) { r=(u8)((r+1)&(FIGHT_RUNS-1)); f->run_i=r; f->run_dir[r]=p; f->run_len[r]=1; }
    else if (f->run_len[r]!=0xFF) f->run_len[r]++;
}
static void hit_stop(Fight *g) {                /* a blow stops both, a projectile only the victim */
    static const u8 who[4]={0xB0,0x90,0x70,0x60}; u8 k, z=0;
    g->was_frozen=(u8)(g->walls&0xF0); g->walls&=0x0F;
    for (k=0;k<2;k++) if (g->flash[k]) { g->walls|=(u8)(k?0xD0:0xE0); g->flash[k]--; return; }
    for (k=0;k<2;k++) if (g->stop2[k]) { g->stop2[k]--; z|=(u8)(0x10<<k); }
    for (k=0;k<4;k+=2) {
        if (g->stop[k]) { g->stop[k]--; z|=who[k]; } else if (g->stop[k+1]) { g->stop[k+1]--; z|=who[k+1]; }
    }
    if (g->shake) g->shake--;
    if (g->freeze) { g->freeze--; z|=0xF0; }
    if (g->slow) { g->slow--; if (g->slow&1) z|=0xF0; }
    if (g->slow4) { g->slow4--; if (g->slow4&3) z|=0xF0; }
    g->walls|=z;
}
u16 fight_rand(Fight *g) {
    u32 a=g->seed[0], b=g->seed[1];
    g->seed[1]=a; b=(b<<3)|(b>>29); a^=b; b=(b<<3)|(b>>29); a+=b+0x5B40E3F7UL; g->seed[0]=a; return (u16)a;
}
/* ---- course of a round ---- */
static void phase(Fight *g, u8 p) { g->phase=p; g->stepn=0; g->wait=0; }
static u8 settled(Fighter *f) { return (u8)(f->state==(f->energy<0?33:0)); }   /* on its feet, or on the floor for good */
void fight_round(Fight *g) {
    Fighter *a=&g->f[0], *b=&g->f[1]; s16 x, y; u8 p=g->phase;
    g->locked=(u8)(p!=PH_FIGHT);
    if (g->effect && p!=PH_FIGHT) g->effect--;
    if (p==PH_FIGHT) {
        if (a->energy<0 || b->energy<0) phase(g,PH_KO); else if (!g->time && !g->time_t) phase(g,PH_TIME);
        if (g->time<0 || (!g->time && !g->time_t)) return;
        if (g->time_t) g->time_t--; else if (g->time) { g->time--; g->time_t=0x40; }
    } else if (p==PH_KO || p==PH_TIME) {
        if (!g->stepn) { if (p==PH_KO && g->effect && (a->energy>=0 || b->energy>=0)) return; g->stepn=1; g->wait=0; return; }
        if (g->stepn==1) { if (++g->wait>=0x3C) g->stepn=2; return; }
        if (g->stop[0] || g->stop[2] || g->slow || !settled(a) || !settled(b)) return;
        if (p==PH_KO) { g->result[0]=(u8)(a->energy<0?R_LOSE:R_WIN); g->result[1]=(u8)(b->energy<0?R_LOSE:R_WIN); }
        else {
            x=(s16)(a->energy&0xFFC0); y=(s16)(b->energy&0xFFC0);
            g->result[0]=(u8)(x==y?R_TIME_EVEN:x>y?R_TIME_WIN:R_TIME_LOSE); g->result[1]=(u8)(x==y?R_TIME_EVEN:y>x?R_TIME_WIN:R_TIME_LOSE);
        }
        phase(g,PH_WIN);
    } else if (!g->stepn) g->stepn=1;
    else if (g->wait<0xF0) g->wait++;                            /* the pose of the winner lasts 240 ticks */
}
void fight_start(Fight *g, const FightChar *c0, const FightChar *c1) { /* start of a round; keeps training, the computer and the random seed */
    s32 mid=(s32)(fight_stage>0?fight_stage>>1:fight_stage<0?0:72)<<16; u8 i, keep=g->training, l0=g->ai[0].level, l1=g->ai[1].level; u16 n; u32 s0=g->seed[0], s1=g->seed[1]; u8 *p=(u8 *)g; Fighter *f;
    for (n=sizeof(Fight);n;n--) *p++=0;
    g->ai[0].level=l0; g->ai[1].level=l1; g->training=keep; g->seed[0]=s0; g->seed[1]=s1; g->dt=10; g->phase=PH_FIGHT; g->time=60; g->cam_x=mid; g->cam_y=-0x100000L;
    for (i=0,f=g->f;i<2;i++,f++) {
        f->me=i; f->ch=f->own=i?c1:c0; f->foe=&g->f[1-i]; f->x=mid+(i?0x300000L:-0x200000L); f->y=GROUND; f->side=(u8)(i?0xC0:0);
        f->energy=0x4000; f->atk_coef=0x100; f->dt=f->own_dt=g->dt; fight_anim(f,0); f->n_step=f->ch->anims[0].steps;
    }
}
void fight_tick(Fight *g, u8 pad0, u8 pad1) {
    u8 i; Fighter *f;
    if (g->ai[0].level) pad0=fight_ai(g,&g->f[0]);
    if (g->ai[1].level) pad1=fight_ai(g,&g->f[1]);
    g->odd^=1; hit_stop(g); read_pad(&g->f[0],pad0); read_pad(&g->f[1],pad1); fight_threats(g);
    for (i=0;i<2;i++) fight_detect(g,&g->f[i],(u8)(g->was_frozen&(0x10<<i)),(u8)(g->walls&(0x10<<i)));
    for (i=0;i<2;i++) if (g->ai[i].cmd) fight_ai_cmd(g,&g->f[i]);
    if (g->locked) for (i=0;i<2;i++) { f=&g->f[i]; f->held=0; f->pressed=0; f->cmd_ok=0; }
    update(g,&g->f[g->first]); update(g,&g->f[1-g->first]);
    fight_meet(g); fight_shots(g); fight_hits(g);
    fight_round(g);                                              /* ready for the next tick */
}
