/* script.c - plays the moves of a character: lists of words, see FS_* in fight.h.
 * f->a36 = word number, a40 = time of the running wait, a42 = counter of FS_LOOP, a44 = flags below. */
#include "fight.h"
#include "fight_int.h"
#define K_BEGUN  1           /* the first tick is done */
#define K_OUT    2           /* the victim may get out */
#define K_CARRY  4           /* the victim stays at z24, z26 from me */
#define K_GRAB   8           /* looks for a throw ; its move is in bits 8-15 */
#define K_POSE   0x80        /* bits 4-6 = posture to take at the next tick */
#define LEFT(f) ((f)->side&0x80)
#define WAY(f,v) (LEFT(f)?-(v):(v))
#define SPEED(v) ((s32)(v)<<8)
#define CARRYING(f) ((u16)(f)->a44&K_CARRY)
static const u8 size[]={1,4,2,2,3,3,1,1,3,2,1,2,2,2,2,2,1,1,2,2,3,3,2,2,2,2,2,3,3,4,2,2,2,2,2,2,2, 2,3,2,1,1,1,4,2};   /* words of each order */

/* ---- throws ---- */
static u8 holds(const Fighter *f) {                              /* is the other one in my hands? */
    const Fighter *v=f->foe;
    return (u8)(v->state==40 || ((v->r7&0x80) && (v->react_in&0xE0)==0xE0));
}
static void carry(Fighter *f) {
    Fighter *v=f->foe;
    v->x=f->x+((s32)WAY(f,f->z24)<<16); v->y=f->y+((s32)f->z26<<16); if (v->y>GROUND) v->y=GROUND;
}
static void let_go(Fighter *f) { f->a44&=~(u32)(K_CARRY|K_OUT); f->side&=0xDF; }
u8 fight_script_grabbed(Fight *g, Fighter *f) {                  /* the victim: all is done by its thrower */
    Fighter *o=&g->f[1-f->me];
    f->posture=(u8)((f->posture&0xE3)|HURT);
    if (o->state==44 && o->move) return DONE;
    fight_drop(f,(f->x>=o->x)?0x28000L:-0x28000L,-0x48000L,0x8000L);   /* nobody holds me any more */
    return DONE;
}

/* ---- one tick of a move ---- */
static void safe(Fighter *f, u8 how) { f->fl179&=0x5F; if (how==1) f->fl179|=0x80; else if (how==2) f->fl179|=0x20; }
static void begin(Fighter *f) {
    u8 thrower=(u8)(f->state==44 && (f->grab&0x8000) && f->foe->state==40);
    f->a44=(f->a44&0xFFFF0000UL)|K_BEGUN; f->a42=0;
    if (thrower) { f->grab|=0x4000; f->side=(u8)((f->side&0x5F)|0x20|((f->grab&0x1000)?0x80:0)); f->posture=(u8)((f->posture&0xE0)|ATTACK); f->has_move=f->move; }
    else { f->fl179&=0x51; f->side&=0xDF; }
}
static void motion(Fighter *f, u8 m) {
    s32 v;
    if (m&FM_X) f->x+=SCALE(f,f->vx);
    if (m&FM_SLOW) { v=f->vx; f->vx-=SCALE(f,f->ax); if ((v^f->vx)<0) f->vx=f->ax=0; }
    else if (m&FM_ACC) f->vx+=SCALE(f,f->ax);
    if (m&FM_Y) { f->y+=SCALE(f,f->vy); f->vy+=SCALE(f,f->ay); }
    if ((m&FM_GROUND) && f->y>GROUND) f->y=GROUND;
}
static u8 wait(Fight *g, Fighter *f, const s16 *p) {                       /* 1 = go on */
    u8 c=(u8)p[1], ok=0; s16 t;
    switch (c) {                                                 /* these stop the motion of this tick */
    case FW_ANIM: ok=(u8)((f->anim_fl&0x40)!=0); break;
    case FW_STEP: ok=(u8)(f->step>=(u8)p[2] || (f->anim_fl&0x40)); break;
    case FW_TIME:
        t=(s16)f->a40; if (!t) t=(s16)(p[2]*10);
        t=(s16)(t-f->dt); if (t<=0) { ok=1; t=0; }
        f->a40=(u16)t; break;
    case FW_FLASH: ok=(u8)(!g->flash[f->me]); break;
    case FW_BLOCKFLOOR: ok=(u8)((f->hitfl&2)!=0); break;
    case FW_HIT: case FW_HITHALT: ok=(u8)((f->hitfl&6)!=0); break;
    }
    if (ok) return 1;
    motion(f,(u8)p[3]);
    switch (c) {                                                 /* these are its consequence */
    case FW_FLOOR: case FW_BLOCKFLOOR: return (u8)(f->vy>=0 && f->y>=GROUND);
    case FW_HALT: case FW_HITHALT: return (u8)(f->vx==0);
    case FW_FALL: return (u8)(f->vy>=0);
    }
    return 0;
}
static void shoot(Fight *g, Fighter *f, u8 n);
static void new_pose(Fighter *f) {
    u8 k=(u8)((u16)f->a44>>4); if (!(k&8)) return;
    k&=7; f->a44&=~(u32)0xF0; f->posture=(u8)((f->posture&0xE0)|(f->move && !(k&4)?ATTACK:0)|k);
}
static void stop(Fighter *f) { f->vx=f->ax=f->fx=f->vy=f->ay=0; }   /* apart: the free compiler runs out of registers in fight_script */
static void over(Fighter *f) { let_go(f); f->fl179&=0x51; f->y=(STANCE(f)==AIR)?f->y:GROUND; }
u8 fight_script(Fight *g, Fighter *f) {
    const s16 *p, *s; Fighter *v=f->foe; u8 n, op, in, k, ran, go=0;
    s=f->state==18?f->ch->poses[f->state_arg]:f->ch->scripts[f->state_arg];
    ran=(u8)!((u16)f->a44&K_BEGUN); if (ran) begin(f);
    f->age++; new_pose(f);
    if ((u16)f->a44&K_OUT) {
        if (!holds(f)) f->a44&=~(u32)K_OUT;
        else if (fight_wants_out(f)) { let_go(f); fight_escape(g,v); fight_pushed(f); return AGAIN; }
    }
    for (n=0;n<64;n++) {                                         /* a script that never waits must not block the game */
        p=s+f->a36; op=(u8)p[0]; in=holds(f);
        if (op==FS_WAIT) {
            k=(u8)(ran?0:wait(g,f,p));
            if (CARRYING(f)) { if (in) carry(f); else let_go(f); }
            if (!k) {
                if (((u16)f->a44&K_GRAB) && !(f->hitfl&4) && !(f->grab&0x8000)) {
                    f->grab=0x8000; f->grab_move=(u16)((u16)f->a44>>8); f->grab_state=(u16)(0x2C+f->state_arg); f->grab_anim=f->anim;
                }
                return (u8)(f->state==18?NOPICK:DONE);
            }
            f->a40=0; f->a36+=4; ran=(u8)!(p[3]&FM_GO); go=(u8)!ran; continue;
        }
        f->a36=(u16)(f->a36+size[op]); if (!go) ran=1;
        switch (op) {
        default:                                                 /* FS_END */
            if (f->state==18 && f->state_arg<5) { f->a36=(u16)(p-s); return NOPICK; }     /* the winner keeps its pose */
            new_pose(f); k=STANCE(f); over(f); fight_clear_move(f);
            if (k==AIR && f->y<GROUND) { f->state=6; f->z20=0; f->vx=f->ax=0; f->ay=(s32)f->ch->jump_g<<8; f->stage=f->stage2=3; return DONE; }   /* still in the air: falls */
            if (f->state==18) return fight_to_stand(f,(u8)(k==CROUCH));
            return ENDS;
        case FS_ANIM: fight_anim(f,(u16)p[1]); f->hitfl&=0xDF; break;
        case FS_POSE: f->a44=(f->a44&~(u32)0xF0)|K_POSE|((u16)(p[1]&7)<<4); if (p[1]&8) new_pose(f); break;
        case FS_VEL: f->vx=WAY(f,SPEED(p[1])); f->vy=SPEED(p[2]); break;
        case FS_ACC: f->ax=WAY(f,SPEED(p[1])); f->ay=SPEED(p[2]); break;
        case FS_STOP: stop(f); break;
        case FS_FLOOR: f->y=GROUND; f->vy=f->ay=0; break;
        case FS_STEP: f->x+=(s32)WAY(f,p[1])<<16; f->y+=(s32)p[2]<<16; break;
        case FS_MOVE: f->move=(u8)p[1]; fight_set_move(f,(u8)p[1]); f->hits_no++; f->hitfl&=0xE1; f->fl179&=0xBF; f->age=0; break;
        case FS_AGAIN: f->fl179&=0xBF; f->hitfl&=0xE9; f->hits_no++; break;
        case FS_MORE: if (p[1]) f->hitfl|=0x20; else f->hitfl&=0xDF; break;
        case FS_SAFE: safe(f,(u8)p[1]); break;
        case FS_THRU: if (p[1]) f->side|=0x20; else f->side&=0xDF; break;
        case FS_SHOT: shoot(g,f,(u8)p[1]); break;
        case FS_FLASH: g->flash[f->me]=(u16)p[1]; EVENT(g,f,EV_SUPER); break;
        case FS_PAY: if (f->status!=ST_FREE && f->level) f->level--; break;
        case FS_TURN: fight_turn(g,f); break;
        case FS_ROOM: {                                          /* the stage goes from -60 to 220 */
            u8 l=(u8)(LEFT(f)!=0); s16 n_=p[1]; s32 e; if (n_<0) { n_=(s16)-n_; l^=1; }
            e=l?((s32)(n_-60)<<16):((s32)(220-n_)<<16); if (l?f->x<e:f->x>e) f->x=e;
            } break;
        case FS_SHAKE: g->shake=(u16)p[1]; break;
        case FS_STATUS: f->status=(u8)p[1]; f->status_t=(s16)(p[2]*10); f->own_dt=g->dt; break;
        case FS_CURSE: v->status=(u8)p[1]; v->status_t=(s16)(p[2]*10); v->own_dt=g->dt; break;
        case FS_PARRY: f->fl179=(u8)((f->fl179&0xF1)|(u8)p[1]); break;
        case FS_GOTO: f->a36=(u16)p[1]; break;
        case FS_IFHIT: if (f->hitfl&4) f->a36=(u16)p[1]; break;
        case FS_IFGUARD: if (f->hitfl&2) f->a36=(u16)p[1]; break;
        case FS_IFLINK: if (f->hitfl&0x80) f->a36=(u16)p[1]; break;
        case FS_IFVAR: if (f->variant==(u16)p[1]) f->a36=(u16)p[2]; break;
        case FS_IFKEYS: if (f->held&(u16)p[1]) f->a36=(u16)p[2]; break;
        case FS_WEAK: f->decay&=0x7F; f->damage=(u8)p[1]; f->stun_v=(u8)p[2]; f->wear_v=(u8)p[3]; break;
        case FS_CLS: f->cls|=(u16)p[1]; break;
        case FS_REACT: f->react=(u16)p[1]; break;
        case FS_REHIT: f->rehit=p[1]; break;
        case FS_GRAB: f->a44=(f->a44&0xFFFF00FFUL)|((u32)(u8)p[1]<<8)|K_GRAB; break;
        case FS_COUNT: f->a42=(u16)p[1]; break;
        case FS_LOOP: if (f->a42) { f->a42--; f->a36=(u16)p[1]; } break;
        case FS_SOUND: f->sound=(u8)p[1]; EVENT(g,f,EV_VOICE); break;
        case FV_ANIM: if (in) { fight_anim(v,(u16)p[1]); v->anim_t=(s16)-(s16)v->anim_dt; } break;       /* the victim runs after me: starts with me */
        case FV_AT: if (in) { f->z24=p[1]; f->z26=p[2]; f->a44|=K_CARRY; f->side|=0x20; carry(f); } break;
        case FV_TURN: if (in) { v->side&=0x7F; if ((LEFT(f)!=0)==(p[1]!=0)) v->side|=0x80; } break;
        case FV_HURT: if (in) fight_throw_hurt(g,f,v); break;
        case FV_OUT: if (in) { f->a38=f->dt; f->a44|=K_OUT; } break;
        case FV_HOLD: f->a44&=~(u32)K_OUT; break;
        case FV_DROP: if (in) { let_go(f); v->r7=0; fight_drop(v,WAY(f,SPEED(p[1])),SPEED(p[2]),SPEED(p[3])); v->a38=1; v->anim_t=(s16)-(s16)v->anim_dt; }     /* leaves at the next tick */ break;
        case FV_LIE: if (in) { let_go(f); v->r7=0; v->fl179&=1; fight_clear_move(v); v->side&=0xD7; v->vx=v->vy=v->ax=v->ay=0; fight_to_lie(v,(u16)(p[1]*10)); } break;
        }
    }
    return DONE;
}

/* ---- projectiles: no script, a card (FightShotKind) ---- */
static void start_shot(Shot *s, const FightShotKind *k) {
    s->kind=k; s->list=(u8)(k->flags&SK_LIST2); s->power=k->power; s->life=k->life; s->ending=0;
    if (k->flags&SK_BODY) s->power=(u16)(k->power?0xFFFE:0xFFFF);
    if (k->flags&SK_MIRROR) s->fl86|=0x80;
    s->fl86|=2; fight_shot_anim(s,k->anim);
}
static void shoot(Fight *g, Fighter *f, u8 n) {
    const FightShotKind *k=&f->ch->shots[n]; Shot *s=fight_shot_new(g,f,(u8)(k->move?1:0));
    if (!s) return;                                              /* one at a time */
    if (k->move) EVENT(g,f,EV_SHOT);
    s->side=(u8)(f->side&0x80);
    s->x=f->x+((s32)WAY(f,k->x)<<16); s->y=f->y+((s32)k->y<<16);
    s->vx=WAY(f,SPEED(k->vx)); s->ax=WAY(f,SPEED(k->ax)); s->vy=SPEED(k->vy); s->ay=SPEED(k->ay);
    if (k->move) fight_shot_move(s,f,k->move);
    s->fl86=0; start_shot(s,k); if (k->move) fight_shot_record(s);
}
void fight_shot_script(Shot *s, u8 n) { start_shot(s,&s->by->shots[n]); }
static void fade(Shot *s) {                                      /* touched, beaten or too old */
    if (s->ending) return;
    s->ending=1; s->flags|=13; s->cls=0; s->vx=s->vy=s->ax=s->ay=0;
    if (s->kind->anim_end==0xFFFF) s->alive=0; else fight_shot_anim(s,s->kind->anim_end);
}
static void fly_shot(Fight *g, Shot *s, Fighter *f) {
    const FightShotKind *k=s->kind; s16 x;
    if (s->r7&0x80) fade(s);                                     /* met another projectile */
    else if ((s->r6&0x80) && !((k->flags&SK_PIERCE) && s->nhits<s->max_hits)) fade(s);
    if (!s->alive || (g->walls&(0x40<<s->owner))) return;
    fight_shot_anim_run(s);
    if (s->ending) { if ((s->anim_fl&0x40) || ((s->anim_fl&0x20) && !s->step)) s->alive=0; return; }     /* a loop is played once */
    fight_shot_rehit(g,s);
    if (k->flags&SK_BODY) {                                      /* tied to the fighter: lives as long as its move */
        if (f->state!=44 || (s->move && f->hits_no!=s->hits_no)) { s->alive=0; return; }
        s->x=f->x+((s32)WAY(f,k->x)<<16); s->y=f->y+((s32)k->y<<16);
    } else {
        s->x+=SCALE(s,s->vx); s->vx+=SCALE(s,s->ax); s->y+=SCALE(s,s->vy); s->vy+=SCALE(s,s->ay);
        x=(s16)(PX(s->x)-PX(g->cam_x)+0x48); if (x<-32 || x>192) { s->alive=0; return; }
        if ((k->flags&SK_FLOOR) && s->vy>=0 && s->y>=GROUND) { s->y=GROUND; fade(s); return; }
    }
    if (s->life) { if (--s->life==0) fade(s); }
    else if (!k->move && (s->anim_fl&0x40)) s->alive=0;          /* a mere picture: once */
}
void fight_script_shot(Fight *g, Shot *s) {
    Fighter *f=g->f; if (s->owner) f++;
    fly_shot(g,s,f);
    if (s->alive) { fight_shot_record(s); return; }
    s->has_box=0; s->cls=0;
    if (f->state==17) f->a38=1;          /* the smoke of a transformation is over */
}
