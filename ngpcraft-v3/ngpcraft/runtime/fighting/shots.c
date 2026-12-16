/* shots.c - projectiles and effects tied to a move. Each one runs its own script. */
#include "fight.h"
#include "fight_int.h"
Shot *fight_shot_new(Fight *g, Fighter *f, u8 body) {           /* 0 = the place is taken */
    Shot *s=&g->sh[(f->me<<1)+body]; u8 *p=(u8 *)s; u16 n;
    if (s->alive) return 0;
    for (n=sizeof(Shot);n;n--) *p++=0;
    s->alive=1; s->owner=f->me; s->by=f->ch; s->dt=s->anim_dt=f->dt; s->has_box=body; s->fl86=(u8)(f->hitfl&0x80); s->n_flags=0x60;
    g->order[g->nsh++]=(u8)((f->me<<1)+body); return s;
}
void fight_shot_move(Shot *s, Fighter *f, u8 move) {
    const FightMove *m=&f->ch->moves[move-1];
    s->move=move; s->cls=m->cls; s->react=m->react; s->damage=m->damage; s->stun_v=m->stun; s->wear_v=m->wear; s->max_hits=m->max_hits;
    s->decay=m->decay; s->rehit=(s16)((u16)m->rehit<<4); s->gauge_use=m->gauge_use; s->gauge_hit=m->gauge_hit; s->stop_hit=m->stop_hit;
    s->stop_guard=m->stop_guard; s->flags25=m->flags25; s->nhits=0; s->rehit_t=0; s->no=++f->shot_no; s->hits_no=f->hits_no; s->hit_list=0;
}
void fight_shot_anim(Shot *s, u16 n) { s->anim=n; s->step=0; s->anim_t=0; s->anim_fl=0x80; s->anim_dt=s->dt; }
void fight_shot_anim_run(Shot *s) {
    const FightAnim *a=SHOT_ANIM(s); s16 c, d;
    s->anim_fl&=0xDF; if (!(s->anim_fl&0x80) || (s->anim_fl&0x40)) return;
    c=(s16)(s->anim_t+s->anim_dt); s->anim_t=c; d=(s16)((u16)a->steps[s->step].dur<<4);
    if (c+8<d) return;
    if (s->step+1>=a->count) { if (!a->loop) { s->anim_fl|=0x60; return; } s->step=0; } else s->step++;
    s->anim_t=(s16)(c-d); s->anim_fl|=0x20;
}
void fight_shot_record(Shot *s) {
    u8 k; if (!s->has_box) return;
    k=(u8)(s->flags<<3); k&=0x60; if (s->side&0x80) k|=0x80;        /* in steps: in one expression the free compiler fails */
    s->n_flags=k; s->r6=s->r7=0; s->n_x=PX(s->x); s->n_y=PX(s->y); s->n_step=&SHOT_ANIM(s)->steps[s->step];
}
void fight_shot_rehit(Fight *g, Shot *s) {
    if (!s->rehit_t) return;
    if (s->rehit_t==0xFF0) { if (!(s->anim_fl&0x20)) return; }
    else { s->rehit_t=(s16)(s->rehit_t-g->dt); if (s->rehit_t>0) return; s->rehit_t=0; }
    if (s->nhits<s->max_hits) s->flags&=0xFB;
}
#ifdef FIGHT_BENCH
void fight_shots(Fight *g) { fight_bench(g,0,2); }
#else
void fight_shots(Fight *g) {
    u8 i, j, n=g->nsh; Shot *s;
    for (i=0;i<n;i++) { s=&g->sh[g->order[i]]; fight_script_shot(g,s); }
    for (i=j=0;i<g->nsh;i++) if (g->sh[g->order[i]].alive) g->order[j++]=g->order[i];
    g->nsh=j;
}
#endif
/* is the projectile of the foe a danger? looks one step ahead in its animation */
static void threat(Fight *g, Fighter *v) {
    const Shot *s=&g->sh[((1-v->me)<<1)+1]; const FightAnim *a; const FightStep *p, *q; s16 c, w, x, z, d; u8 n;
    if ((v->threat&12)==12 && g->odd) return;                    /* known danger: looked at every other tick */
    v->threat=0; if (!s->alive || (s->flags&1)) return;
    a=SHOT_ANIM(s); n=s->step; p=&a->steps[n];
    if (n+1<a->count || a->loop) if ((s16)((u16)p->dur<<4)<=s->anim_t+s->anim_dt+8) p=n+1<a->count?p+1:a->steps;
    if (!p->flags) { if (s->power>=0x11) v->threat=8; return; }
    q=&v->ch->anims[v->anim].steps[v->step];
    c=(s16)(((v->side&0x80)?-q->bx:q->bx)+PX(v->x)); w=q->bw;
    x=(s16)(SHOT_X(s->side,p)+PX(s->x)); z=(s16)((s16)p->aw*2+(p->pad&1));
    if (s->power>0x11 || (s->vx<0?x+z-c-w:c+w-x-z)>=0) v->threat=8;
    d=(s16)(PX(v->vx)<0?-PX(v->vx):PX(v->vx)); d=(s16)(d+(PX(s->vx)<0?-PX(s->vx):PX(s->vx))); d=(s16)(d+(d>>1)+w+z);
    c=(s16)(c-x); if ((c<0?-c:c)<=d) v->threat|=4;
}
void fight_threats(Fight *g) { threat(g,&g->f[0]); threat(g,&g->f[1]); }
u8 fight_shot_near(Fight *g, Fighter *f) {
    const Shot *s=&g->sh[((1-f->me)<<1)+1]; s16 d=(s16)(PX(s->x)-PX(f->x)); if (d<0) d=(s16)-d;
    return (u8)(d<0x68 && (s->cls&0x1C));
}
/* two projectiles meet: the weaker one, or both, must vanish (r6 bit 7 and r7 tell their scripts) */
static s16 gap(s16 d) { return (s16)(d<0?-d:d); }
static void send_back(Fight *g, u8 me) {                         /* my mirror takes the projectile of the other */
    Shot *m=&g->sh[me<<1], *s=m+1, *o=&g->sh[((1-me)<<1)+1]; u8 i, j, k;
    *m=*s; m->has_box=0; m->r7|=0xA0; *s=*o; o->alive=o->has_box=0; s->owner=me; s->side^=0x80; s->vx=-s->vx; s->ax=-s->ax; s->no=++g->f[me].shot_no;
    for (i=j=0;i<g->nsh;i++) { k=g->order[i]; if (k==(me<<1)) continue; g->order[j++]=(u8)(k==(me<<1)+1?me<<1:k==((1-me)<<1)+1?(me<<1)+1:k); }
    g->nsh=j;
}
void fight_shot_clash(Fight *g) {
    Shot *a=&g->sh[1], *b=&g->sh[3]; const FightStep *p, *q; u16 w=a->power, z=b->power;
    if (!a->has_box || !b->has_box || w==0xFFFF || z==0xFFFF || (w==0x10 && z==0xFFFE) || (z==0x10 && w==0xFFFE)) return;
    if ((a->n_flags&0x50) || (b->n_flags&0x50) || ((a->r6|a->r7)&0x80) || ((b->r6|b->r7)&0x80)) return;
    p=a->n_step; q=b->n_step; if (!(p->flags&STEP_BODY) || !(q->flags&STEP_BODY)) return;
    if (gap((s16)(SHOT_X(a->n_flags,p)+a->n_x-SHOT_X(b->n_flags,q)-b->n_x))-p->aw-q->aw>0) return;
    if (gap((s16)(p->ay+a->n_y-q->ay-b->n_y))-p->ah-q->ah>0) return;
    if ((a->fl86&0x80) && !(b->fl86&0x80) && z!=0xFFFE) send_back(g,0);
    else if ((b->fl86&0x80) && !(a->fl86&0x80) && w!=0xFFFE) send_back(g,1);
    else { a->r7|=0xA0; b->r7|=0xA0; }
}
