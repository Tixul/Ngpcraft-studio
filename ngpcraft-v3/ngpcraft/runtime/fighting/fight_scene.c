/* fight_scene.c - a FIGHTING scene on the NGPC: rounds, bars, and the pictures drawn on the front plane.
 * Original V3 code ; raster chain adapted from NgpCraft_base_template ngpc_raster_chain.c (MIT, NOTICE.txt).
 * The front plane (SCR1) is cut in three: upper bars (lines 0-23), pictures (24-135), lower bars (136-151). */
#include "fight_scene.h"
#include "fight_int.h"
#define MAP1 ((volatile u16 *)0x9000)
#define CUT1 24
#define CUT2 136
#define LOW_ROW 25                   /* the two lower rows wait here, below the pictures */
typedef void __interrupt FightInterrupt(void);
/* The fight's RAM, given by fight_data.c (fighting.fight_ram): the map of the texts when the game has one, since a
 * fight shows no text ; wipe: then it is left blank for the scene after, as at power on. */
extern unsigned short ngc_fight_ram[];
extern const unsigned char ngc_fight_wipe;
#define ngc_fight (*(Fight *)ngc_fight_ram)
short ngc_fight_sx[2], ngc_fight_sy[2], ngc_fight_cx, ngc_fight_cy;
unsigned short ngc_fight_im[2];
unsigned char ngc_fight_left[2], ngc_fight_front, ngc_fight_on;
unsigned char ngc_fight_wins[2], ngc_fight_over;      /* over: 1 = match won by player 1, 2 = by player 2 */
unsigned char ngc_fight_who[2], ngc_fight_hold;       /* the two entries of the list ; hold: a script waits for the end of the match, nothing starts again alone */
unsigned short ngc_fight_news;                      /* bits EV_*: what happened in this tick */
/* settings, written by the scripts (engine fields) */
unsigned short fight_player1, fight_player2, fight_level1, fight_level2, fight_time, fight_rounds, fight_refill, fight_super, fight_no_ko;
/* what the scripts can read ; energy, gauge and clock: they can write them too, see orders() */
unsigned short fight_round_no, fight_wins1, fight_wins2, fight_winner, fight_energy1, fight_energy2, fight_gauge1, fight_gauge2, fight_clock, fight_who, fight_move, fight_voice;
/* a script ends the round: 1, 2 = this player wins, 3 = draw, 4 = the one with more energy */
unsigned short fight_end;
#define ORDERS 5
#define NONE 0x7FFF
static u16 *const info[ORDERS]={&fight_energy1,&fight_energy2,&fight_gauge1,&fight_gauge2,&fight_clock};
static u16 seen[ORDERS], kept[ORDERS]; static u8 timed, ended, doomed;    /* what was published ; timed: the clock of this round comes from a script ; ended: fight_end, until the round is over ; doomed: bits of those whose energy was put at 0 during the announcement */
static u16 asked[2]; static u8 fresh;
unsigned char ngc_fight_again;       /* the scene loads the fight a second time, for other fighters ; 0 when it starts */
static const FightScene *sc; static const FightEntry *who[2];
static volatile u8 cut_i; static u8 cut_x, cut_y;
static u8 setup, intro, round_n, msg, msg_t, turn, spark_t; static s16 spark_x, spark_y, old_hx, old_hy;
static u8 counted;
/* wanted, then shown */
static const FightPic *want, *shown; static s16 want_x, want_y; static u16 want_pal, shown_pal; static u8 want_f, shown_f, shown_c, shown_r, shown_on;
static u16 bar_v[4], bar_s[4]; static u8 num_v[4], num_s[4], win_s[2];
static u16 nothing;                                              /* the empty cell */
static u8 box_x0, box_x1, box_y0, box_y1;                        /* cells in use: x1, y1 excluded */
static u32 cp_src; static u16 cp_dst, cp_n;

static void __interrupt cut_irq(void) {
    *(volatile u8 *)0x0020&=0xFE;
    if (!cut_i) {
        *(volatile u8 *)0x8032=cut_x; *(volatile u8 *)0x8033=cut_y; cut_i=1;
        *(volatile u8 *)0x0022=CUT2-CUT1; *(volatile u8 *)0x0020|=1;
    } else { *(volatile u8 *)0x8032=0; *(volatile u8 *)0x8033=(LOW_ROW<<3)-CUT2; }
}
static FightInterrupt *before;       /* Timer0's owner in the other scenes (a text window) */
static void cut_install(void) {
    *(volatile u8 *)0x0020&=0xFE;
    if (*(FightInterrupt **)0x6FD4!=cut_irq) before=*(FightInterrupt **)0x6FD4;
    *(FightInterrupt **)0x6FD4=cut_irq;
    __asm("ldb rb3, 4");
    __asm("ldb rc3, 2");
    __asm("ldb rw3, 4");
    __asm("swi 1");
}
void ngc_fight_vblank(void) {        /* startup.c, every vertical blank */
    if (ngc_fight_on!=1) return;
    *(volatile u8 *)0x0020&=0xFE; cut_i=0;
    *(volatile u8 *)0x8032=0; *(volatile u8 *)0x8033=0;
    *(volatile u8 *)0x0024&=0x3C;
    *(volatile u8 *)0x0022=CUT1+1; *(volatile u8 *)0x0020|=1;    /* N edges: row N-1 */
}
static void copy_words(void) {
    __asm("ld xhl, (_cp_src)");
    __asm("ld xde, 0");
    __asm("ld de, (_cp_dst)");
    __asm("ld bc, (_cp_n)");
    __asm("ldirw");
}
static void tiles_to(u16 tile, const u16 *src, u16 n) { if (!n) return; cp_src=(u32)src; cp_dst=(u16)(0xA000+(tile<<4)); cp_n=(u16)(n<<3); copy_words(); }

/* ---- the match ---- */
static void say(u8 m, u8 t) { msg=m; msg_t=t; }
static void new_round(void) {
    fight_start(&ngc_fight,who[0]->ch,who[1]->ch); ngc_fight.time=fight_time?(s16)fight_time:(s16)-1;
    intro=110; counted=0; timed=ended=doomed=0; fight_round_no=(u16)(round_n+1); old_hx=old_hy=0; spark_t=0; say((u8)(round_n<2?round_n:2),70);
}
static void new_match(void) { ngc_fight_wins[0]=ngc_fight_wins[1]=0; round_n=0; new_round(); }
static u8 rounds(void) { return (u8)(fight_rounds<1?1:fight_rounds>3?3:fight_rounds); }
static void place(u8 j) {            /* where and what the sprite engine draws */
    Fighter *f=&ngc_fight.f[j]; const FightStep *s=&f->ch->anims[f->anim].steps[f->step]; s16 x=s->ox; u8 l=(u8)(f->side>>7); u16 im=s->image;     /* im: read first, the free compiler loses s in "im[j]=s->image" */
    if (l) x=(s16)-x;
    ngc_fight_sx[j]=(s16)(PX(f->x)-PX(ngc_fight.cam_x)+0x48+x-8); ngc_fight_sy[j]=(s16)(PX(f->y)-PX(ngc_fight.cam_y)-16+s->oy);
    ngc_fight_im[j]=im; ngc_fight_left[j]=(u8)(l^((s->pad>>1)&1));
}
static void show_shot(const Shot *s) {
    const FightStep *p=&s->by->anims[s->anim].steps[s->step]; const FightPic *q; u8 l=(u8)(s->side>>7), j=(u8)(s->by==who[s->owner]->ch?s->owner:1-s->owner);
    if (s->list || !who[j]->pics) return;
    q=who[j]->pics+p->image; want_f=(u8)(l^((p->pad>>1)&1));
    want_x=(s16)(PX(s->x)-PX(ngc_fight.cam_x)+0x48+(l?-p->ox:p->ox)); if (want_f) want_x=(s16)(want_x-((s16)q->w<<3));
    want_y=(s16)(PX(s->y)-PX(ngc_fight.cam_y)-16+p->oy); want=q; want_pal=sc->pic_pal[j];
}
static void pictures(void) {
    Fight *g=&ngc_fight; const FightPic *q; u8 n=g->nsh, i;
    want=0; turn++;
    if (g->hit_x!=old_hx || g->hit_y!=old_hy) { old_hx=spark_x=g->hit_x; old_hy=spark_y=g->hit_y; spark_t=8; }
    if (spark_t) spark_t--;
    if (msg_t && sc->msgs) {
        q=sc->msgs+msg; msg_t--; if (!q->w) return;
        want=q; want_f=0; want_x=(s16)(80-((s16)q->w<<2)); want_y=(s16)(64-((s16)q->h<<2)); want_pal=sc->msg_pal; return;
    }
    if (n) {                         /* several at once: one after the other */
        for (i=0;i<n;i++) { const Shot *s=&g->sh[g->order[(turn+i)%n]]; if (s->alive) { show_shot(s); if (want && want->w) return; } }
        want=0;
    }
    if (spark_t && sc->msgs) {
        q=sc->msgs+MSG_SPARK+(spark_t>=5?0:1); if (!q->w) return;
        want=q; want_f=0; want_x=(s16)(spark_x-PX(g->cam_x)+0x48-((s16)q->w<<2)); want_y=(s16)(spark_y-PX(g->cam_y)-16-((s16)q->h<<2)); want_pal=sc->msg_pal;
    }
}
static u16 slide(u16 v, u16 to) { if (v>to) return (u16)(v-1); if (v<to) return (u16)(v+2>to?to:v+2); return v; }
static u16 percent(s16 e) { u16 v; if (e<=0) return 0; v=(u16)((u16)e>>6); v=(u16)(v*100); v>>=8; return v?v:(u16)1; }
static void numbers(void) {
    Fight *g=&ngc_fight; u8 j; u16 v; s16 e; s16 t=g->time;
    for (j=0;j<2;j++) {
        e=g->f[j].energy; if (e<0) e=0; v=(u16)sc->bar[j].w; v=(u16)(v<<3); v=(u16)((v*(u16)(e>>6))>>8); if (!v && e) v=1;
        bar_v[j]=slide(bar_v[j],v);
        e=g->f[j].gauge; if (g->f[j].level>=3) e=0x1000; v=(u16)sc->bar[2+j].w; v=(u16)(v<<3); bar_v[2+j]=(u16)((v*(u16)(e>>4))>>8);
        num_v[2+j]=(u8)g->f[j].level;
    }
    if (t<0) t=0; num_v[0]=(u8)(t/10); num_v[1]=(u8)(t%10);
    fight_clock=(u16)t; fight_gauge1=(u16)g->f[0].level; fight_gauge2=(u16)g->f[1].level; fight_energy1=percent(g->f[0].energy); fight_energy2=percent(g->f[1].energy);
    for (j=0;j<ORDERS;j++) seen[j]=*info[j];
}
/* ---- what the scripts ask for ---- */
static void knock_out(Fight *g, Fighter *f) {   /* as by a blow ; already falling, on the floor or held in a throw: it ends there by itself */
    u16 s=f->state;
    f->energy=-1; g->freeze=0x3C; g->slow=0xB4;
    if ((s>=29 && s<=33) || s==40) return;
    if (f->form) fight_form(g,f,f->own);
    f->dt=g->dt; f->status=0; fight_drop(f,f->x>=f->foe->x?0x28000L:-0x28000L,-0x48000L,0x8000L);
}
static void orders(void) {           /* a value that is no longer the published one was written by a script */
    Fight *g=&ngc_fight; Fighter *f; u8 k, live=(u8)(g->phase==PH_FIGHT && !intro); s16 v; u16 n;
    for (k=0;k<ORDERS;k++) {
        n=*info[k]; if (n==seen[k] || g->phase!=PH_FIGHT) continue;
        v=(s16)n; if (v<0) v=0;
        if (k==4) {
            if (!fight_time) continue;
            if (v>99) v=99; if (!v && !live) v=1;
            g->time=v; g->time_t=(u8)(v?0x40:0); timed=1;
        } else {
            f=&g->f[k&1];
            if (k>=2) { if (f->gauge!=-1) { f->level=(s16)(v>3?3:v); if (f->level==3) f->gauge=0; } }
            else if (f->energy>=0) {
                if (v>100) v=100;
                doomed&=(u8)(k?1:2);
                if (v) { n=(u16)v; n=(u16)(n*256+99); n/=100; f->energy=(s16)(n<<6); }
                else if (g->training&4) f->energy=0;
                else if (live) knock_out(g,f);
                else { f->energy=0x40; doomed|=(u8)(k?2:1); }
            }
        }
    }
    if (doomed && live) { for (k=0;k<2;k++) if (doomed&(k?2:1)) knock_out(g,&g->f[k]); doomed=0; }
    if (fight_end && !intro) {
        if (live && g->f[0].energy>=0 && g->f[1].energy>=0) { ended=(u8)fight_end; g->phase=PH_TIME; g->stepn=0; g->wait=0; }
        fight_end=0;
    }
}
static u8 chosen(u16 v) {            /* 255: anyone, but not the first one when there is a choice */
    u8 n=sc->nwho, k;
    if (v!=255) return (u8)(v<n?v:0);
    k=(u8)((*(volatile u8 *)0x8009+*(volatile u8 *)0x0096+*(volatile u8 *)0x0095)%n); if (k==ngc_fight_who[0] && n>1) k=(u8)(k+1<n?k+1:0);
    return k;
}
void ngc_fight_load(unsigned char k) {
    u8 i; u16 n; u8 *p=(u8 *)&ngc_fight;
    sc=fight_scenes[k]; fight_stage=sc->stage; asked[0]=fight_player1; asked[1]=fight_player2; ngc_fight_who[0]=255; ngc_fight_who[0]=chosen(asked[0]); ngc_fight_who[1]=chosen(asked[1]);
    who[0]=sc->who+ngc_fight_who[0]; who[1]=sc->who+ngc_fight_who[1]; fresh=1; fight_end=0; ngc_fight_news=0; fight_winner=0; fight_who=fight_move=fight_voice=0; fight_wins1=fight_wins2=0; for (n=sizeof(Fight);n;n--) *p++=0;
    ngc_fight.seed[0]=0x1234; ngc_fight.seed[1]=0x9E37+(u32)*(volatile u8 *)0x0096;   /* clock: seconds */
    nothing=sc->blank; setup=1; ngc_fight_on=2; shown=want=0; shown_on=0; box_x0=box_x1=box_y0=box_y1=0; cut_x=cut_y=0; turn=0; ngc_fight_over=0; msg_t=0;
    for (i=0;i<4;i++) { bar_v[i]=0; bar_s[i]=0xFFFF; num_v[i]=0; num_s[i]=0xFF; } win_s[0]=win_s[1]=0xFF;
    new_match(); for (i=0;i<2;i++) { bar_v[i]=(u16)((u16)sc->bar[i].w<<3); place(i); } numbers();
    ngc_fight_cx=PX(ngc_fight.cam_x); ngc_fight_cy=(s16)(PX(ngc_fight.cam_y)+24+sc->floor);
}
unsigned char ngc_fight_changed(void) { /* first tick: a script of this scene has chosen other fighters */
    u8 k, c;
    if (!fresh) return 0;
    c=(u8)(asked[0]!=fight_player1 || asked[1]!=fight_player2);
    for (k=0;k<ORDERS;k++) {         /* what it wrote in the fight stays */
        if (c) kept[k]=*info[k]!=seen[k]?*info[k]:(u16)NONE; else if (ngc_fight_again && kept[k]!=NONE) *info[k]=kept[k];
    }
    fresh=0; ngc_fight_again=c; return c;
}
void ngc_fight_colors(unsigned short *p) {  /* p: the palettes, sprites first, SCR1 64 words further */
    u8 j, same=(u8)(ngc_fight_who[0]==ngc_fight_who[1]); u16 n, i; const u16 *s; volatile u16 *d;
    for (j=0;j<2;j++) {
        s=who[j]->pal[j&same]; n=(u16)((u16)sc->npal<<2); d=p+(j?n:(u16)0); for (i=n;i;i--) *d++=*s++;
        if (who[j]->pics) { d=p+64+((u16)sc->pic_slot[j]<<2); for (i=4;i;i--) *d++=*s++; }
        if (sc->face_x[j]!=255 && who[j]->face) { s=who[j]->face+32; d=p+64+((u16)sc->face_slot[j]<<2); for (i=4;i;i--) *d++=*s++; }
    }
}
void ngc_fight_tick(void) {
    Fight *g=&ngc_fight; u8 pad=*(volatile u8 *)0x6F82, i, a, b; u16 e;
    ngc_fight_news=0; if (intro==110) ngc_fight_news=1<<EV_ROUND;
    g->training=(u8)((fight_refill?1:0)|(fight_super?2:0)|(fight_no_ko?4:0)); orders();
    g->ai[0].level=(u8)(fight_level1>8?8:fight_level1); g->ai[1].level=(u8)(fight_level2>8?8:fight_level2);
    if (intro) {
        intro--; g->locked=1; if (!timed) g->time=fight_time?(s16)fight_time:(s16)-1; g->time_t=0x40; if (intro==39) { say(MSG_FIGHT,38); ngc_fight_news|=1<<EV_FIGHT; }
    }
    g->seed[0]+=pad; i=g->phase; fight_tick(g,pad,0);
    e=g->events; if (e) { g->events=0; ngc_fight_news|=e; fight_who=(u16)(g->ev_who+1); fight_move=g->ev_move; if (e&(1<<EV_VOICE)) { fight_voice=g->f[g->ev_who].sound; g->f[g->ev_who].sound=0; } }
    if (i==PH_FIGHT && g->phase==PH_KO) { say(MSG_KO,90); ngc_fight_news|=1<<EV_KO; } else if (i==PH_FIGHT && g->phase==PH_TIME) { say(MSG_TIME,90); ngc_fight_news|=1<<EV_TIME; }
    if (ended && g->phase==PH_WIN) {
        if (ended<3) { g->result[0]=(u8)(ended==1?R_TIME_WIN:R_TIME_LOSE); g->result[1]=(u8)(ended==2?R_TIME_WIN:R_TIME_LOSE); }
        else if (ended==3) g->result[0]=g->result[1]=R_TIME_EVEN;
        ended=0;
    }
    if (g->phase==PH_WIN) {
        a=(u8)(g->result[0]<2); b=(u8)(g->result[1]<2);
        if (!counted && g->wait>=30) {
            counted=1; if (a) ngc_fight_wins[0]++; if (b) ngc_fight_wins[1]++;
            fight_wins1=ngc_fight_wins[0]; fight_wins2=ngc_fight_wins[1]; fight_winner=(u16)(a==b?0:a?1:2); ngc_fight_news|=1<<EV_ROUND_END;
            say((u8)(a==b?MSG_DRAW:a?MSG_WIN:MSG_LOSE),120);
        }
        if (g->wait>=200 && !ngc_fight_over) {
            round_n++;
            if (ngc_fight_wins[0]>=rounds() || ngc_fight_wins[1]>=rounds()) {
                a=(u8)(ngc_fight_wins[0]>=rounds()); b=(u8)(ngc_fight_wins[1]>=rounds()); fight_winner=(u16)(a==b?0:a?1:2); ngc_fight_news|=1<<EV_MATCH_END;
                if (ngc_fight_hold) ngc_fight_over=(u8)(a==b?3:a?1:2); else new_match();
            }
            else new_round();
        }
    }
    place(0); place(1); ngc_fight_front=(u8)((g->edges&0x80)?1:0);
    ngc_fight_cx=PX(g->cam_x); ngc_fight_cy=(s16)(PX(g->cam_y)+24+sc->floor); pictures(); numbers();
}

/* ---- vertical blank ---- */
static volatile u16 *cell(u8 x, u8 y) { u16 r=y>=17?(u16)(y-17+LOW_ROW):(u16)y; return MAP1+(r<<5)+x; }
static void first_time(void) {       /* after the scene's maps and tiles are loaded */
    volatile u16 *d=MAP1; const u16 *h=sc->hud; u16 n; u8 r, c, k;
    for (n=1024;n;n--) *d++=sc->blank;
    for (r=0;r<5;r++) { k=(u8)(r<3?r:LOW_ROW-3+r); d=MAP1+((u16)k<<5); for (c=0;c<20;c++) *d++=*h++; }
    tiles_to(sc->tile,sc->tiles,sc->ntiles);
    for (r=0;r<2;r++) if (sc->name_w) {
        n=(u16)(sc->name_tile+(r?sc->name_w:0)); tiles_to(n,who[r]->name,sc->name_w); c=who[r]->name_n; d=cell((u8)(sc->name_x[r]+(r?sc->name_w-c:0)),sc->name_y[r]);
        for (;c;c--,n++) *d++=(u16)(n|sc->name_pal);
    }
    for (r=0;r<2;r++) if (sc->face_x[r]!=255) {
        if (!who[r]->face) continue;
        n=(u16)(sc->face_tile+(r?4:0)); tiles_to(n,who[r]->face,4); n|=(u16)((u16)sc->face_slot[r]<<9); if (r) n=(u16)((n+1)|0x8000);
        for (c=0;c<2;c++) { d=cell(sc->face_x[r],(u8)(sc->face_y[r]+c)); d[0]=n; d[1]=(u16)(r?n-1:n+1); n=(u16)(n+2); }
    }
    cut_install(); ngc_fight_on=1; setup=0;
}
static void draw_bar(const FightBar *b, u16 v) {
    u8 i, c, k, f=(u8)(v>>3), q=(u8)(v&7); volatile u16 *d; const u16 *s; volatile u16 *t; u16 w;
    for (i=0;i<b->w;i++) {
        c=b->right?(u8)(b->w-1-i):i; k=b->kind[c]; d=cell((u8)(b->x+c),b->y);
        if (i<f) *d=b->full[c]; else if (i>f || !q) *d=b->empty[k];
        else {
            w=(u16)k*7; w=(u16)(w+q-1); s=b->part+(w<<3); t=(volatile u16 *)(0xA000+(b->tile<<4));
            for (w=8;w;w--) *t++=*s++;
            *d=(u16)(b->tile|b->pal);
        }
    }
}
static void row_left(volatile u16 *q, const u16 *t, u16 n, u16 add) { u16 e; for (;n;n--) { e=*t++; if (e) e+=add; else e=nothing; *q++=e; } }
static void row_right(volatile u16 *q, const u16 *t, u16 n, u16 add) { u16 e; add^=0x8000; for (;n;n--) { e=*t--; if (e) e+=add; else e=nothing; *q++=e; } }
static void wipe(u8 x0, u8 x1, u8 y0, u8 y1) {                   /* x1, y1 excluded */
    volatile u16 *d=MAP1+((u16)y0<<5)+x0; u16 blank=sc->blank, i, n; u8 y;
    if (x0>=x1) return;
    n=(u16)(u8)(x1-x0);
    for (y=y0;y<y1;y++,d+=32) { volatile u16 *q=d; for (i=n;i;i--) *q++=blank; }
}
static void cells(const FightPic *p, u8 col, u8 row, u8 f, u16 pal) {   /* col, row: + 64 ; only what is on screen, then what is left of the last one */
    const u16 *s=p->cells; volatile u16 *d; u16 add; s16 x0=(s16)((s16)col-64), y0=(s16)((s16)row-64), w=p->w, x1=(s16)(x0+w), y1=(s16)(y0+(s16)p->h); u8 a, b, c, e, y, m0, m1;
    if (f) s+=w-1;
    if (x0<0) { if (f) s+=x0; else s-=x0; x0=0; }
    if (x1>21) x1=21;
    if (y0<3) { s+=(u16)((u16)(3-y0)*(u16)w); y0=3; }
    if (y1>18) y1=18;
    if (x0>=x1 || y0>=y1) { wipe(box_x0,box_x1,box_y0,box_y1); box_x0=box_x1=0; return; }
    a=(u8)x0; b=(u8)x1; c=(u8)y0; e=(u8)y1; d=MAP1+((u16)c<<5)+a; add=(u16)(pal+sc->pic_tile-1);
    for (y=c;y<e;y++,d+=32,s+=w) if (f) row_right(d,s,(u16)(u8)(b-a),add); else row_left(d,s,(u16)(u8)(b-a),add);
    if (box_x0<box_x1) {
        if (box_y0<c) wipe(box_x0,box_x1,box_y0,box_y1<c?box_y1:c);
        if (box_y1>e) wipe(box_x0,box_x1,box_y0>e?box_y0:e,box_y1);
        m0=box_y0>c?box_y0:c; m1=box_y1<e?box_y1:e;
        if (m0<m1) { wipe(box_x0,box_x1<a?box_x1:a,m0,m1); wipe(box_x0>b?box_x0:b,box_x1,m0,m1); }
    }
    box_x0=a; box_x1=b; box_y0=c; box_y1=e;
}
static void commit_picture(void) {
    u8 c=0, r=0, line; const FightPic *p=want;
    if (p) {
        if (want_x<-200 || want_x>168 || want_y<-120 || want_y>144) p=0;
        else { c=(u8)((want_x+512+7)>>3); r=(u8)((want_y+512+7)>>3); }
    }
    if (p && p!=shown) {             /* new tiles: only if the blank is long enough */
        line=*(volatile u8 *)0x8009; if (line<152 || line>197 || (u16)(197-line)*3<(u16)p->n) return;
    }
    if (shown_on && (!p || p!=shown || c!=shown_c || r!=shown_r || want_f!=shown_f || want_pal!=shown_pal)) { if (!p) { wipe(box_x0,box_x1,box_y0,box_y1); box_x0=box_x1=0; } shown_on=0; }
    if (!p) return;
    if (p!=shown) { tiles_to(sc->pic_tile,p->tiles,p->n); shown=p; }
    if (!shown_on) { cells(p,c,r,want_f,want_pal); shown_c=c; shown_r=r; shown_f=want_f; shown_pal=want_pal; shown_on=1; }
    cut_x=(u8)((u16)(-want_x)&7); cut_y=(u8)((u16)(-want_y)&7);
}
void ngc_fight_commit(void) {
    u8 i; u16 e;
    if (!ngc_fight_on) return;
    if (setup) first_time();
    commit_picture();
    for (i=0;i<4;i++) if (bar_s[i]!=bar_v[i] && sc->bar[i].w) { bar_s[i]=bar_v[i]; draw_bar(&sc->bar[i],bar_v[i]); }
    if (sc->time_x!=255 && fight_time) for (i=0;i<2;i++) if (num_s[i]!=num_v[i]) { num_s[i]=num_v[i]; *cell((u8)(sc->time_x+i),sc->time_y)=(u16)((sc->digit+num_v[i])|sc->time_pal); }
    for (i=0;i<2;i++) {
        if (sc->level_x[i]!=255 && num_s[2+i]!=num_v[2+i]) { num_s[2+i]=num_v[2+i]; *cell(sc->level_x[i],sc->level_y[i])=(u16)((sc->digit+num_v[2+i])|sc->level_pal); }
        if (sc->mark_x[i]!=255 && win_s[i]!=ngc_fight_wins[i]) {
            win_s[i]=ngc_fight_wins[i];
            for (e=0;e<rounds();e++) *cell((u8)(sc->mark_x[i]+(i?-(s16)e:(s16)e)),sc->mark_y[i])=e<win_s[i]?(u16)(sc->mark|sc->mark_pal):sc->hud[(u16)sc->mark_y[i]*20+sc->mark_x[i]+(i?-(s16)e:(s16)e)];
        }
    }
}
void ngc_fight_stop(void) {          /* another scene comes: no more cuts, the front plane back at rest */
    if (!ngc_fight_on) return;
    if (ngc_fight_on==1) *(FightInterrupt **)0x6FD4=before;
    ngc_fight_on=0; *(volatile u8 *)0x0020&=0xFE; *(volatile u8 *)0x8032=0; *(volatile u8 *)0x8033=0;
    if (ngc_fight_wipe) { u16 n; u8 *p=(u8 *)&ngc_fight; for (n=sizeof(Fight);n;n--) *p++=0; }
}
