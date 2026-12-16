/* detect.c - command recognition: patterns are read backwards in the pad history. */
#include "fight.h"
#include "fight_int.h"
/* a pattern byte: op(2) mask(2) value(3) ; a separate table gives the tolerance */
#define SEEK 0x00            /* go back until (h & mask) == value */
#define WAIT 0x40            /* go back until it differs, same time budget */
#define OPX  0x80            /* special: half circle passing by a diagonal */
#define OPY  0xC0            /* special: diagonal left for anything but forward */
#define MF 0x00              /* mask 0xF */
#define MC 0x10              /* mask 0xC */
#define M3 0x20              /* mask 3 */
#define MB 0x30              /* mask = value */
#define D2 0                 /* down */
#define U1 1
#define FW 2
#define BK 3
#define DF 4
#define DB 5
#define N0 6
#define S(t,m,v) (t),(SEEK|(m)|(v))
#define W(m,v) 0,(WAIT|(m)|(v))
#define Z(t,v) (t),(OPY|(v))
#define X(t,v) (t),(OPX|(v))
#define END 0xFF
static const u8 p1[]={S(18,MF,FW),W(MF,FW),S(24,MF,D2),END};
static const u8 p2[]={S(18,MF,BK),W(MF,BK),S(24,MF,D2),END};
static const u8 p3[]={S(18,MF,FW),W(MF,FW),S(24,MF,D2),W(MF,D2),X(24,BK),END};
static const u8 p4[]={S(18,MF,FW),W(MF,FW),S(24,MF,D2),W(MF,D2),S(24,MF,BK),W(MF,BK),S(24,MF,D2),END};
static const u8 p5[]={S(18,MF,DF),Z(24,FW),S(18,MF,FW),END};
static const u8 p6[]={S(18,MC,FW),W(MC,FW),S(24,MF,D2),W(MF,D2),S(18,MF,FW),W(MF,FW),S(24,MF,D2),END};
static const u8 p7[]={S(18,MF,FW),W(MF,FW),S(12,MF,BK),W(MF,BK),S(24,MF,D2),W(MF,D2),S(24,MF,FW),END};
static const u8 p8[]={S(18,MF,D2),W(MF,D2),S(24,MF,BK),END};
static const u8 p9[]={S(18,MF,FW),W(MF,FW),S(12,MF,BK),W(MF,BK),S(12,MF,FW),END};
static const u8 p10[]={S(18,MF,D2),W(MF,D2),S(24,MF,FW),W(MF,FW),S(12,MF,BK),END};
static const u8 p11[]={S(18,MC,BK),W(MC,BK),S(24,MF,D2),W(MF,D2),S(24,MF,FW),S(24,MF,D2),END};
static const u8 p12[]={S(18,MC,FW),W(MC,FW),S(24,MF,D2),W(MF,D2),S(24,MF,BK),S(12,MF,FW),END};
static const u8 p13[]={S(18,MF,DB),W(MF,DB),Z(24,BK),W(MB,D2),S(18,MF,BK),END};
static const u8 p14[]={S(18,MB,BK),W(MB,BK),S(24,MF,D2),W(MF,D2),S(18,MF,BK),W(MF,BK),S(24,MF,D2),END};
static const u8 p15[]={S(18,M3,U1),W(M3,U1),S(12,M3,D2),END};
static const u8 p16[]={S(18,MF,BK),W(MF,BK),S(24,MF,D2),W(MF,D2),S(24,MF,FW),END};
static const u8 p17[]={S(18,MF,FW),W(MF,FW),S(18,MF,DB),W(MF,DB),S(12,MF,BK),W(MF,BK),S(24,MF,D2),END};
static const u8 p18[]={S(18,MF,BK),S(24,MF,D2),S(24,MF,FW),S(12,MF,BK),S(24,MF,D2),S(24,MF,FW),END};
static const u8 p19[]={S(18,MC,FW),W(MC,FW),S(24,MF,D2),W(MF,D2),S(24,MF,BK),S(12,MF,FW),W(MF,FW),S(24,MF,D2),W(MF,D2),S(24,MF,BK),END};
static const u8 p20[]={S(18,MF,D2),S(0,MF,N0),S(18,MF,D2),S(0,MF,N0),END};
/* trigger: how the button part is checked */
enum { T_NONE,T_A,T_B,T_4,T_AB,T_PA,T_PB,T_4B,T_RUN,T_HOP,T_CHD,T_CHA,T_CHB,T_MASH,T_37 };
typedef struct { const u8 *pat; u8 trig; } DetDef;
static const DetDef defs[43]={
 {0,T_RUN},{0,T_HOP},{p20,T_AB},{p1,T_A},{p2,T_B},{p3,T_B},{p2,T_A},{0,T_CHD},{p4,T_B},{p5,T_A},
 {p6,T_A},{p1,T_B},{p5,T_B},{p6,T_B},{p7,T_A},{p8,T_A},{p8,T_B},{p9,T_A},{p10,T_B},{p11,T_B},
 {p7,T_B},{p12,T_A},{p13,T_A},{p3,T_A},{p14,T_A},{p15,T_PB},{p15,T_PA},{p5,T_4},{p16,T_A},{p16,T_B},
 {p17,T_A},{p14,T_B},{0,T_MASH},{0,T_CHA},{0,T_CHB},{p11,T_A},{p12,T_B},{p7,T_37},{p4,T_A},{p9,T_B},
 {p19,T_A},{p10,T_A},{p9,T_4}};
#define H(f,i) ((f)->hist[(u8)(i)&(FIGHT_HISTORY-1)])

/* goes back by directions held, not by ticks: r ticks of the current one are left, all alike for the pattern */
static u8 match(Fighter *f, const u8 *p, u8 fw, u8 bk) {
    static const u8 fix[7]={2,1,0,0,2,2,0}; const u8 *dir=f->run_dir, *len=f->run_len; u8 i=f->run_i, r=len[i], h=dir[i], n=0, op, v, m, k, diag;
    if (!r) r=255;
    while (p[0]!=END) {
        if (p[0]) n=p[0];
        op=p[1]; p+=2; k=(u8)(op&7);
        v=(u8)(fix[k]|((k==FW||k==DF)?fw:(k==BK||k==DB)?bk:0));
        m=(u8)(op&0x30); m=(u8)(m==MF?15:m==MC?12:m==M3?3:v); diag=0; op&=0xC0;
        for (;;) {
            if (op==SEEK) { if ((u8)(h&m)==v) break; }
            else if (op==WAIT) { if ((u8)(h&m)!=v) break; }
            else if (op==OPX) {
                if (h==v) break;
                if (diag) { if (!(h&12)) break; }
                else if ((u8)(h&12)==v) diag=1;
            } else if ((h&2) && (u8)(h&12)!=v && (k==FW || !(h&v))) break;   /* OPY: forward = left for not-forward, back = left for not-back */
            if (n<=r) return 0;
            n=(u8)(n-r); i=(u8)((i-1)&(FIGHT_RUNS-1)); h=dir[i]; r=len[i]; if (!r) r=255;
        }
    }
    return 1;
}
static void charge(Fight *g, Fighter *f, FightDetect *d, u8 k, u8 fw, u8 bk) {
    u8 r=(u8)(f->pressed>>8), on;
    on = k==T_CHD ? (u8)(f->held&2) : (u8)(f->held&bk&12);
    if (on) { d->c+=g->dt; if (d->c>=0x780) d->c=0x780; }
    else { s16 t=d->c; d->c=0; if (t>=0x1E0) { d->a=12; d->d=d->e=0; } }
    if (!d->a) return;
    if (--d->a==0) { d->d=d->e=0; return; }
    if (!d->d && (k==T_CHD ? (f->held&1) : (f->held&fw&12))) d->d=1;
    if (!d->e) {
        if (k==T_CHD) { if (f->pressed&0x10) d->e=1; }
        else if (k==T_CHA) d->e=(u8)((r&0x20)?1:(r&4)?2:0);
        else d->e=(u8)((r&0x40)?1:(r&8)?2:0);
    }
    if (d->d && d->e) { d->value=k==T_CHD?1:d->e; d->life=1; }
}
/* step: 0 wait, 1, 2 ; a: direction ; c: time left */
static void dash_detect(Fighter *f, FightDetect *d) {
    u8 h=(u8)(H(f,f->hist_i)&15);
    if (d->step==1) {
        if (!h) { d->step=2; d->c=12; return; }
        if (h==(u8)d->a) { if (--d->c==0) d->step=0; return; }
        d->step=0;
    } else if (d->step==2) {
        if (h==(u8)d->a) { d->value=(u16)d->a; d->life=4; d->step=0; return; }
        if (!h) { if (--d->c==0) d->step=0; return; }
        d->step=0;
    }
    if ((h==4||h==8) && !(H(f,f->hist_i-1)&15)) { d->step=1; d->a=h; d->c=12; }
}
static void hop_detect(Fighter *f, FightDetect *d) {
    u8 h=H(f,f->hist_i);
    if (!d->step) { if ((h&2) && !(H(f,f->hist_i-1)&15)) { d->step=1; d->a=12; } return; }
    if (h&1) { d->value=0x8000; d->life=4; d->step=0; return; }
    if (--d->a==0) d->step=0;
}
void fight_detect(Fight *g, Fighter *f, u8 was_frozen, u8 frozen) {
    static u8 val[15]; u16 w; u8 k, r, fw, bk, t, v, still, n=f->ch->ndetect; u16 bit=1, ok=0; FightDetect *d=f->det; const DetDef *q; const u8 *p, *list=f->ch->detect;
    if (f->det_of!=(u8)(f->ch->id+1)) {
        f->det_of=(u8)(f->ch->id+1); f->det_slow=0; f->det_on=0xFFFF; for (k=0;k<5;k++) f->det_key[k]=0;
        for (k=0;k<n;k++,bit<<=1) {
            t=defs[list[k]].trig;
            if (t==T_RUN || t==T_HOP || t==T_CHD || t==T_CHA || t==T_CHB) f->det_slow|=bit;
            if (t==T_A || t==T_37 || t==T_4) f->det_key[0]|=bit;
            if (t==T_B || t==T_4) f->det_key[1]|=bit;
            if (t==T_AB) f->det_key[2]|=bit;
            if (t==T_PA || t==T_MASH) f->det_key[3]|=bit;
            if (t==T_PB) f->det_key[4]|=bit;
        }
        bit=1;
    }
    w=f->det_slow; r=(u8)(f->pressed>>8);
    if (f->pressed) {                                            /* most ticks: no key went down, nothing to look for in the history */
        if (r&0x24) w|=f->det_key[0];
        if (r&0x48) w|=f->det_key[1];
        if (r&0x10) w|=f->det_key[2];
        if (f->pressed&0x10) w|=f->det_key[3];
        if (f->pressed&0x20) w|=f->det_key[4];
    }
    w|=f->det_on;                                                /* and those still remembered, to forget them in time */
    if (!w) { f->cmd_ok=0; return; }
    fw=fight_fwd(g,f); bk=fight_back(g,f); still=(u8)(was_frozen||frozen);
    if (w!=f->det_slow) {                                        /* what each kind of trigger says this tick: 0 = not asked */
        val[T_A]=val[T_37]=(u8)((r&0x20)?1:(r&4)?2:0); val[T_B]=(u8)((r&0x40)?1:(r&8)?2:0); val[T_4]=(u8)((r&0x20)?1:(r&0x40)?2:(r&4)?3:(r&8)?4:0);
        val[T_PA]=val[T_MASH]=(u8)((f->pressed&0x10)?1:0); val[T_PB]=(u8)((f->pressed&0x20)?1:0); val[T_AB]=(u8)((r&0x10)?1:0); val[T_NONE]=0;
    }
    val[T_RUN]=val[T_HOP]=val[T_CHD]=val[T_CHA]=val[T_CHB]=1;
    for (k=0;k<n && w;k++,d++,bit<<=1,w>>=1) if (w&1) {
        if (d->value && !still && --d->life<=0) { d->value=0; d->life=0; }
        q=&defs[list[k]]; t=q->trig; v=val[t];
        if (v) {
            p=q->pat;
            if (t==T_37 && v==2) p=p18;
            if (t==T_RUN) dash_detect(f,d); else if (t==T_HOP) hop_detect(f,d);
            else if (t==T_AB) { if (match(f,p,fw,bk)) { d->value=0x8000; d->life=1; } }
            else if (p) { d->step=v; if (match(f,p,fw,bk)) { d->value=v; d->life=1; } }
            else if (t==T_MASH) {
                u8 m=54,c=1,i=f->hist_i,on=1;
                for (;;) {
                    if ((((H(f,i)&0x30)==0x10)?1:0)!=on) { on^=1; if (on) c++; continue; }
                    i--; if (--m==0) break;
                }
                if (c>=4) { d->value=(u16)(c>=6?2:1); d->life=1; }
            } else charge(g,f,d,t,fw,bk);
        }
        if (d->value) ok|=bit;
    }
    f->cmd_ok=ok; f->det_on=ok;
}
