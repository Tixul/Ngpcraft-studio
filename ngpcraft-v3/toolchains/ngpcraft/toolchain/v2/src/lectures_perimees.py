import functools
import re

from tac_parser import OperandKind

BANCS = {}
for _x, _s in (("XWA", "WA A W QWA QA QW"), ("XBC", "BC B C QBC QB QC"), ("XDE", "DE D E QDE QD QE"),
               ("XHL", "HL H L QHL QH QL"), ("XIX", "IX IXL IXH QIX QIXL QIXH"), ("XIY", "IY IYL IYH QIY QIYL QIYH"),
               ("XIZ", "IZ IZL IZH QIZ QIZL QIZH")):
    for _r in (_x + " " + _s).split():
        BANCS[_r] = _x
_REG = re.compile(r"\b(" + "|".join(sorted(BANCS, key=len, reverse=True)) + r")\b")
_ECRIT = {"ld", "lda", "add", "sub", "and", "or", "xor", "inc", "dec", "sll", "sla", "srl", "sra", "rl", "rr", "rlc", "rrc", "mul",
          "muls", "div", "divs", "extz", "exts", "neg", "cpl", "adc", "sbc", "set", "res", "scc", "ex", "pop", "mirr",
          "paa", "chg", "ldc", "mula", "minc1", "mdec1"}
_COMPTE = {"sll", "sla", "srl", "sra", "rl", "rr", "rlc", "rrc", "inc", "dec", "set", "res", "chg", "scc", "bit"}

@functools.lru_cache(maxsize=65536)
def analyse(l):
    t = l.split(";")[0].strip().split(None, 1)
    if not t:
        return frozenset(), None
    mn, ops = t[0], []
    if len(t) > 1:
        prof, cur = 0, ""
        for ch in t[1]:
            prof += ch in "(["
            prof -= ch in ")]"
            if ch == "," and prof == 0:
                ops.append(cur.strip())
                cur = ""
            else:
                cur += ch
        ops.append(cur.strip())
    lus, ecrit = set(), None
    d = (1 if mn in _COMPTE and len(ops) > 1 else 0)
    for i, o in enumerate(ops):
        m = BANCS.get(o)
        if i == d and m and mn in _ECRIT:
            ecrit = m
            if mn not in ("ld", "lda", "scc", "pop"):
                lus.add(m)
        else:
            lus |= {BANCS[r] for r in _REG.findall(re.sub(r"_\w+", "", o))}
    return frozenset(lus), ecrit

class Suivi:
    def __init__(self, s):
        self.n, self.bloc, self.ecr, self.pose, self.pile, self.fautes, self.cases = 0, None, {}, {}, [], [], {}
        self.defs = {}
        self.ecrits = {}
        self.notes = None
        self.vrai = {}
        self.dern = {}
        self.idx = {}
        self.bases_perdues = []
        self.index_perdus = set()

    def lignes(self, s, pos):
        lus, faits, apres_appel = set(), set(), False
        self.n = min(self.n, len(s.out))
        for l in s.out[self.n:]:
            if not l.startswith("\t"):
                continue
            t = l.split(";")[0].split()
            if not t:
                continue
            if t[0] in ("push", "pushw") and len(t) > 1:
                x = BANCS.get(t[1])
                self.pile.append((x, self.ecr.get(x), 4 if t[1] in BANCS.values() else 2))
                continue
            m = re.match(r"(?:lda XSP,XSP\+0x(\w+)|inc 0x(\w+),XSP)$", " ".join(t))
            if m:
                n = int(m.group(1) or m.group(2), 16)
                while n > 0 and self.pile:
                    n -= self.pile.pop()[2]
                continue
            if t[0] == "pop" and len(t) > 1:
                x = BANCS.get(t[1])
                if self.pile and self.pile[-1][0] == x:
                    self.ecr[x] = self.pile.pop()[1]
                elif x:
                    self.ecr[x] = pos
                continue
            m = re.match(r"ld \((XSP(?:\+0x\w+)?)\),(X\w\w)$", " ".join(t))
            if m:
                self.cases[m.group(1)] = (m.group(2), self.ecr.get(m.group(2)))
            m = re.match(r"ld (X\w\w),\((XSP(?:\+0x\w+)?)\)$", " ".join(t))
            if m and self.cases.get(m.group(2), (0,))[0] == m.group(1):
                self.ecr[m.group(1)] = self.cases[m.group(2)][1]
                faits.add(m.group(1))
                continue
            r, w = analyse(l)
            lus |= r - faits
            if t[0] in ("cal", "call", "calr"):
                for x in ("XWA", "XBC", "XDE"):
                    self.ecr[x] = pos
                apres_appel = True
                self.ecr.pop("XHL", None)
                self.vrai["XHL"] = pos
            if w and apres_appel:
                self.ecr.pop(w, None)
                self.vrai[w] = pos
                faits.add(w)
            elif w:
                if t[0] not in ("ld", "lda") or self.dern.get(w) != l or r & {w}:
                    self.ecr[w] = pos
                faits.add(w)
            if w:
                self.dern[w] = l
        self.n = len(s.out)
        return lus

def _bases(o):
    while o is not None:
        yield o
        o = getattr(o, "base", None)

def ou(s, v):
    r = s._ptr_reg.get(v) or s.alloc.mapping.get(v)
    return BANCS.get(r) if isinstance(r, str) else None

def emettre(s, q):
    p = s._pos_of_item.get(id(q))
    S = s.__dict__.get("_suivi")
    if S is None:
        S = s._suivi = Suivi(s)
        S.bloc_de = {id(it): b.bid for b in s.cfg.blocks for it in b.items}
    if p is None:
        return s._emit_quad_corps(q)
    S.lignes(s, p)
    b = S.bloc_de.get(id(q))
    if b != S.bloc:
        S.vrai = {}
        S.bloc, S.ecr, S.pose, S.dern, S.defs, S.ecrits = b, {}, {}, {}, {}, {}
    reg0, base0, tenu0 = S.notes or (dict(s._ptr_reg), dict(s._loaded_base), dict(s._x_tenu))
    for t, x in s._ptr_reg.items():
        if reg0.get(t) != x and x in BANCS and S.ecr.get(x) == p:
            S.pose[t, x] = p
    avant = {}
    for o0 in (q.a1, q.a2, getattr(q, "re", None)):
        for i, o in enumerate(_bases(o0)):
            if o.kind in (OperandKind.TEMP, OperandKind.LOCAL) and not (i == 0 and (
                    (o0 is q.a1 and q.op == "=") or o0 is getattr(q, "re", None))):
                x = ou(s, o.raw)
                if x:
                    avant[o.raw] = x
    perimes = {v: (x, S.ecr[x]) for v, x in avant.items()
               if x in S.ecr and S.ecr[x] is not None and S.ecr[x] > S.pose.get((v, x), -1)
               and v not in s._temp_override and v not in getattr(s, "_const_addr", {}) and v not in getattr(s, "_spill_off", {})
               and v not in s.__dict__.get("_a_refaire", {})}
    alloc = {}
    for v, x in avant.items():
        r = s.alloc.mapping.get(v)
        xa = BANCS.get(r) if isinstance(r, str) else None
        d = S.defs.get(v)
        if xa and xa != x and d is not None and (S.ecr.get(xa) or -1) > d and S.pose.get((v, xa), -1) < S.ecr[xa]:
            alloc[f"ld {x[1:]},{r}"] = (v, xa, S.ecr[xa])
        elif xa and xa != x and d is not None and x in S.ecrits.get(v, ()) and xa not in S.ecrits[v] \
                and S.pose.get((v, xa)) == d and not any(ou(s, w) == xa or BANCS.get(s.alloc.mapping.get(w)) == xa for w in avant if w != v):
            for g in set(BANCS.values()):
                if g != xa:
                    alloc[f"ld {g},{xa}"] = alloc[f"ld {g[1:]},{xa[1:]}"] = (v, xa, -1)
    attente = {}
    for o0 in (q.a1, q.a2, getattr(q, "re", None)):
        for o in _bases(o0):
            ia = s._indexed_addr.get(o.raw) if o.raw else None
            if ia and S.idx.get(o.raw, (None,))[0] == ia:
                xb = BANCS.get(ia[0])
                eb = S.ecr.get(xb) if S.ecr.get(xb) is not None else -1
                if eb > S.idx[o.raw][1] and (s._loaded_base.get(ia[0]) != o.raw or S.pose.get((o.raw, xb), -1) < eb):
                    S.bases_perdues.append((p, o.raw))
                if not ia[1]:
                    continue
                x = BANCS.get(ia[1])
                attente[o.raw] = (ia, x, max(S.ecr.get(x) if S.ecr.get(x) is not None else -1, S.vrai.get(x, -1)) > S.idx[o.raw][1])
    n0 = S.n
    r = s._emit_quad_corps(q)
    lus = S.lignes(s, p)
    for t, ((bx, ix), x, perdu) in attente.items():
        for l in s.out[n0:S.n]:
            if not l.startswith("\t"):
                continue
            if re.search(rf"\b{bx}\+{ix}\b", l.split(";")[0]):
                if perdu:
                    S.index_perdus.add(t)
                    break
            if analyse(l)[1] == x:
                perdu = True
    fus = _FUSION.get(s.fn.name) if _FUSION else None
    for t, ia in list(s._indexed_addr.items()):
        iv = s.fl.intervals.get(t)
        if iv is None or iv.start != p or not ia or s._indexed_addr.get(t) != ia:
            continue
        if fus and t in fus and ia[1] and not any(b2 and b2[0] == ia[0] and b2[1] and b2[1] != ia[1] and (iw := s.fl.intervals.get(t2)) is not None
                                        and iw.start <= p < iw.end for t2, b2 in s._indexed_addr.items()):
            s._emit(f"lda\t{ia[0]},{ia[0]}+{ia[1]}")
            for t2, b2 in list(s._indexed_addr.items()):
                if b2 == ia and (iw := s.fl.intervals.get(t2)) is not None and iw.start <= iv.end and iw.end >= p:
                    s._indexed_addr[t2] = (ia[0], None)
            s._loaded_base[ia[0]] = t
            S.lignes(s, p)
            S.idx[t] = ((ia[0], None), p)
        else:
            S.idx[t] = (ia, p)
    for v, (x, w) in perimes.items():
        if x in lus and s._ptr_reg.get(v, x) == x:
            S.fautes.append((p, v, x, w, str(q), [l.strip().replace("\t", " ") for l in s.out[n0:S.n]][:4]))
    for l in (s.out[n0:S.n] if alloc else ()):
        l = l.split(";")[0].strip().replace("\t", " ")
        if l in alloc:
            S.fautes.append((p, *alloc[l], str(q), [l]))
    for t, x in s._ptr_reg.items():
        if reg0.get(t) != x and x in BANCS:
            S.pose[t, BANCS[x]] = p
    for o in (getattr(q, "re", None), q.a1 if q.op == "=" or q.op.endswith("=") else None):
        if o is not None and o.kind in (OperandKind.TEMP, OperandKind.LOCAL):
            S.defs[o.raw] = p
            S.ecrits[o.raw] = {x for x, w in S.ecr.items() if w == p}
            for x in set(BANCS.values()):
                S.pose[o.raw, x] = p
    nommes = {o.raw for o0 in (q.a1, q.a2, getattr(q, "re", None)) for o in _bases(o0) if o.kind in (OperandKind.TEMP, OperandKind.LOCAL)}
    for x, tk in s._x_tenu.items():
        if S.ecr.get(x) == p and (tenu0.get(x) != tk or tk[0] in nommes):
            S.pose[tk[0], x] = p
    for x, t in s._loaded_base.items():
        if t and S.ecr.get(x) == p and (base0.get(x) != t or t in nommes):
            S.pose[t, x] = p
    S.notes = dict(s._ptr_reg), dict(s._loaded_base), dict(s._x_tenu)
    return r

_MAISON = {}
_FUSION = {}

def bases_perdues(sel):
    s = sel.__dict__.get("_suivi")
    return list(s.bases_perdues) if s else []

def index_perdus(sel):
    s = sel.__dict__.get("_suivi")
    return set(s.index_perdus) if s else set()

def tenue(sel, x, q):
    s, pos = sel.__dict__.get("_suivi"), sel._pos_of_item.get(id(q))
    if s is None or pos is None:
        return False
    lies = {o.raw for o in (q.a1, q.a2, getattr(q, "re", None)) if o is not None}
    for t, xr in sel._ptr_reg.items():
        iv = sel.fl.intervals.get(t)
        if xr == x and t not in lies and iv is not None and iv.start < pos < iv.end \
                and s.pose.get((t, x), -1) >= s.ecr.get(x, pos) >= 0:
            return True
    return False

def ecrit_par_definition(sel, x, raw):
    s, iv = sel.__dict__.get("_suivi"), sel.fl.intervals.get(raw)
    return s is not None and iv is not None and s.ecr.get(x) == iv.start

def defini_entier(sel, x, raw):
    s = sel.__dict__.get("_suivi")
    l = (s.dern.get(x) or "").split(None, 1) if s is not None else []
    return ecrit_par_definition(sel, x, raw) and len(l) > 1 \
        and re.match(rf"(?:0x\w+,)?{x}\b(?!\+)", l[1]) is not None and l[0] in _ECRIT and l[0] not in ("mul", "muls", "div", "divs")

def rendu_entier(sel, x, raw, q):
    s = sel.__dict__.get("_suivi")
    if x != "XHL" or s is None or s.ecr.get("XHL") is not None:
        return False
    for b in sel.cfg.blocks:
        k = next((i for i, it in enumerate(b.items) if it is q), None)
        if k is not None:
            for it in reversed(b.items[:k]):
                if hasattr(it, "arg_bytes"):
                    return getattr(it, "result", None) is not None and it.result.raw == raw
            return False
    return False

def reecrit_depuis_definition(sel, r, raw):
    s, iv = sel.__dict__.get("_suivi"), sel.fl.intervals.get(raw)
    x = BANCS.get(r)
    return s is not None and iv is not None and x is not None and s.defs.get(raw) == iv.start \
        and (s.ecr.get(x) or -1) > iv.start

def fautes(sel):
    s = sel.__dict__.get("_suivi")
    return s.fautes if s else []
