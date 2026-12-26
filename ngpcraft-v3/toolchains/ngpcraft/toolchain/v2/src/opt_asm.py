import os
import re

_BANCS = ("WA", "BC", "DE", "HL", "IX", "IY", "IZ")
_OCTETS = (("A", "W"), ("C", "B"), ("E", "D"), ("L", "H"),
           ("IXL", "IXH"), ("IYL", "IYH"), ("IZL", "IZH"))
REG = {}
for _b, (_lo, _hi) in enumerate(_OCTETS):
    _n = _BANCS[_b]
    _base = _b * 4
    REG[_lo] = 1 << _base
    REG[_hi] = 1 << (_base + 1)
    REG["Q" + _lo] = 1 << (_base + 2)
    REG["Q" + _hi] = 1 << (_base + 3)
    REG[_n] = 3 << _base
    REG["Q" + _n] = 3 << (_base + 2)
    REG["X" + _n] = 15 << _base
F = 1 << 28
TOUS_REGS = (1 << 28) - 1
TOUT = TOUS_REGS | F
_IGNORES = {"XSP", "SP", "QSP"}
_CC = {"t", "f", "eq", "ne", "z", "nz", "c", "nc", "ult", "uge", "ugt", "ule", "lt", "ge",
       "gt", "le", "mi", "pl", "m", "p", "ov", "nov", "v", "nv", "pe", "po"}
_DONNEES = {"db", "dw", "dl", "dd", "dp", "ds", "dfb", "dfw", "dfl", "align", "section",
            "public", "extern", "end", "module", "equ", "$maximum", "org"}
_ALU = {"add", "adc", "sub", "sbc", "and", "or", "xor"}
_DECAL = {"sll", "srl", "sla", "sra", "rl", "rr", "rlc", "rrc"}
_SUFFIXABLES = _ALU | _DECAL | {"ld", "cp", "inc", "dec", "push", "pop", "neg", "cpl"}
_BLOC = {"ldi", "ldir", "ldd", "lddr", "ldiw", "ldirw", "lddw", "lddrw",
         "cpi", "cpir", "cpd", "cpdr", "cpiw", "cpirw", "cpdw", "cpdrw"}

def _genv(n):
    return os.environ.get(n)

def _bits(m):
    return bin(m).count("1")

def _ops(txt):
    out, prof, cur = [], 0, ""
    for ch in txt:
        if ch == "(":
            prof += 1
        elif ch == ")":
            prof -= 1
        if ch == "," and prof == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out

class _Inconnu(Exception):
    pass

def _reg_de(o):
    u = o.upper()
    if u in REG:
        return REG[u]
    return None

def _regs_memoire(o):
    inner = o[1:-1].strip()
    ecrit = False
    m = re.fullmatch(r"(-)?\s*(\w+)\s*(\+)?\s*(:\s*\d+)?", inner)
    if m and (m.group(1) or m.group(3)):
        ecrit = True
        inner = m.group(2)
    noms = []
    for p in re.split(r"[+\-]", inner):
        p = p.strip()
        if not p:
            continue
        u = p.split(":")[0].upper()
        if u in REG:
            noms.append((u, REG[u]))
        elif u in _IGNORES:
            continue
        elif re.fullmatch(r"(X?[A-Z]{1,2}[0-3]|R[A-Z]{1,2}[0-3]|Q?[A-Z][A-Z]?[0-3])", u):
            raise _Inconnu(o)
    return noms, ecrit

class Ins:
    __slots__ = ("txt", "mn", "ops", "kind", "cible", "reads", "wmust", "wmay", "toks",
                 "classe", "label", "barriere", "_mem")

    def __init__(self, txt):
        self.txt = txt
        self.mn = ""
        self.ops = []
        self.kind = "op"
        self.cible = None
        self.reads = 0
        self.wmust = 0
        self.wmay = 0
        self.toks = []
        self.classe = ""
        self.label = None
        self.barriere = False
        self._mem = 0

def _analyser(l, ctx):
    ins = Ins(l)
    s = l.split(";")[0]
    if not s.strip():
        ins.kind = "vide"
        return ins
    m = re.match(r"^(\w+):", l)
    if m:
        if s[m.end():].strip():
            raise _Inconnu(l)
        ins.kind = "label"
        ins.label = m.group(1)
        return ins
    if not l.startswith("\t") and not l.startswith(" "):
        raise _Inconnu(l)
    s = s.strip()
    mn, _, reste = s.partition("\t")
    if not reste and " " in mn:
        mn, _, reste = mn.partition(" ")
    mn = mn.strip().lower()
    ops = _ops(reste.strip())
    ins.mn, ins.ops = mn, ops
    if mn in _DONNEES or mn.startswith("$"):
        raise _Inconnu(l)
    base = mn
    if mn not in _SUFFIXABLES and mn not in _BLOC and mn[-1:] in ("b", "w") \
            and mn[:-1] in _SUFFIXABLES:
        base = mn[:-1]

    def lit_op(k, o, ecrit=False, lu=True):
        r = _reg_de(o)
        if r is not None:
            ins.toks.append((k, o.upper(), r, False))
            if lu:
                ins.reads |= r
            if ecrit:
                ins.wmust |= r
            return r
        u = o.upper()
        if u in _IGNORES:
            return 0
        if o.startswith("("):
            noms, ecr = _regs_memoire(o)
            for n, msk in noms:
                ins.toks.append((k, n, msk, True))
                ins.reads |= msk
                if ecr:
                    ins.wmust |= msk
                    ins.classe = "non"
            return 0
        if re.fullmatch(r"S\d+", u):
            return 0
        if re.fullmatch(r"(X?[A-Z]{1,2}[0-3]|R[A-Z]{1,2}[0-3])", u) or u in ("F", "F'", "SR", "PC"):
            raise _Inconnu(l)
        noms, _ecr = _regs_memoire("(" + o + ")")
        for n, msk in noms:
            ins.toks.append((k, n, msk, True))
            ins.reads |= msk
        return 0

    ins.classe = "ok"
    if base in ("j", "jr", "jrl", "jp"):
        cc = ops[0].lower() if len(ops) == 2 and ops[0].lower() in _CC else None
        cible = ops[-1] if ops else ""
        if not re.fullmatch(r"\w+", cible):
            m = re.search(r";@cibles (\S+)", l)
            if m and not cc and all(x in ctx["labels"] for x in m.group(1).split(",")):
                lit_op(0, cible)
                ins.kind, ins.cible, ins.classe = "jump", tuple(m.group(1).split(",")), ""
                return ins
            raise _Inconnu(l)
        if cc:
            ins.reads |= F
        if cible in ctx["labels"]:
            ins.kind = "cjump" if cc else "jump"
            ins.cible = cible
        elif cible.startswith("_"):
            ins.kind = "cext" if cc else "ext"
            ins.reads |= TOUT
        else:
            raise _Inconnu(l)
        ins.classe = ""
        return ins
    if base == "djnz":
        r = "B" if len(ops) == 1 else ops[0]
        msk = _reg_de(r)
        if msk is None or ops[-1] not in ctx["labels"]:
            raise _Inconnu(l)
        ins.toks.append((0, r.upper(), msk, False))
        ins.reads |= msk
        ins.wmust |= msk
        ins.kind = "cjump"
        ins.cible = ops[-1]
        ins.classe = ""
        return ins
    if base in ("ret", "reti", "retd"):
        if mn != "ret":
            raise _Inconnu(l)
        if ops:
            if len(ops) != 1 or ops[0].lower() not in _CC:
                raise _Inconnu(l)
            ins.reads |= F
            ins.kind = "cret"
        else:
            ins.kind = "ret"
        ins.reads |= ctx["vivant_ret"]
        m = re.search(r";@ret (\S+)", l)
        if m:
            ins.reads &= ~REG["XHL"]
            ins.reads |= REG.get(m.group(1), 0)
        ins.classe = ""
        return ins
    if base in ("cal", "calr"):
        cc = len(ops) == 2 and ops[0].lower() in _CC
        cible = ops[-1] if ops else ""
        ins.classe = ""
        if cc:
            ins.reads |= F
        if re.fullmatch(r"_\w+", cible) and cible not in ctx["asm_publics"]:
            tue = REG["XWA"] | REG["XBC"] | REG["XDE"] | REG["XHL"]
            if cc:
                ins.wmay |= tue
            else:
                ins.wmust |= tue
            if ctx["abi_ixiy"]:
                ins.wmay |= REG["XIX"] | REG["XIY"]
            ins.wmay |= F
            m = re.search(r";@lit (\S+)", l)
            if m:
                for x in m.group(1).split(","):
                    ins.reads |= REG[x]
            return ins
        ins.reads |= TOUT
        ins.wmay |= TOUT
        return ins
    if base in ("nop", "ei", "di"):
        ins.classe = ""
        return ins
    if base in ("ld", "lda"):
        if len(ops) != 2:
            raise _Inconnu(l)
        d = _reg_de(ops[0])
        if d is not None:
            ins.toks.append((0, ops[0].upper(), d, False))
            ins.wmust |= d
        else:
            lit_op(0, ops[0], lu=False)
            if ops[0].upper() in _IGNORES:
                ins.classe = ""
        lit_op(1, ops[1])
        return ins
    if base in _ALU or base == "cp":
        if len(ops) != 2:
            raise _Inconnu(l)
        lit_op(0, ops[0], ecrit=(base != "cp"))
        lit_op(1, ops[1])
        if base in ("adc", "sbc"):
            ins.reads |= F
        ins.wmust |= F
        if ops[0].upper() in _IGNORES:
            ins.classe = ""
        return ins
    if base in ("inc", "dec"):
        if len(ops) == 1:
            lit_op(0, ops[0], ecrit=True)
        elif len(ops) == 2:
            lit_op(1, ops[1], ecrit=True)
        else:
            raise _Inconnu(l)
        if any(o.upper() in _IGNORES for o in ops):
            ins.classe = ""
        ins.wmay |= F
        return ins
    if base in ("neg", "cpl"):
        if len(ops) != 1:
            raise _Inconnu(l)
        lit_op(0, ops[0], ecrit=True)
        ins.wmay |= F
        return ins
    if base in ("extz", "exts"):
        if len(ops) != 1:
            raise _Inconnu(l)
        r = _reg_de(ops[0])
        if r is None or _bits(r) < 2:
            raise _Inconnu(l)
        moitie = _bits(r) // 2
        lo = 0
        lsb = r & -r
        for k in range(moitie):
            lo |= lsb << k
        hi = r & ~lo
        ins.toks.append((0, ops[0].upper(), r, False))
        ins.wmust |= hi
        if base == "exts":
            ins.reads |= lo
        return ins
    if base in _DECAL:
        if len(ops) == 2:
            if ops[0].upper() == "A":
                ins.toks.append((0, "A", REG["A"], False))
                ins.reads |= REG["A"]
                ins.classe = "non"
            elif _reg_de(ops[0]) is not None:
                raise _Inconnu(l)
            lit_op(1, ops[1], ecrit=True)
        elif len(ops) == 1:
            lit_op(0, ops[0], ecrit=True)
        else:
            raise _Inconnu(l)
        if base in ("rl", "rr"):
            ins.reads |= F
        ins.wmay |= F
        return ins
    if base in ("mul", "muls", "div", "divs"):
        if len(ops) != 2:
            raise _Inconnu(l)
        d = _reg_de(ops[0])
        if d is None:
            raise _Inconnu(l)
        ins.toks.append((0, ops[0].upper(), d, False))
        ins.reads |= d
        ins.wmust |= d
        lit_op(1, ops[1])
        if base.startswith("div"):
            ins.wmay |= F
        ins.classe = "non"
        return ins
    if base in ("push", "pop"):
        if len(ops) != 1:
            raise _Inconnu(l)
        u = ops[0].upper()
        if u in ("F", "SR"):
            if base == "push":
                ins.reads |= F
            else:
                ins.wmust |= F
            ins.classe = ""
            return ins
        if base == "push":
            lit_op(0, ops[0])
            if _reg_de(ops[0]) is not None:
                return ins
        else:
            r = _reg_de(ops[0])
            if r is None:
                lit_op(0, ops[0], lu=False)
            else:
                ins.toks.append((0, u, r, False))
                ins.wmust |= r
        ins.classe = "non"
        return ins
    if base == "scc":
        if len(ops) != 2 or ops[0].lower() not in _CC:
            raise _Inconnu(l)
        ins.reads |= F
        r = _reg_de(ops[1])
        if r is None:
            raise _Inconnu(l)
        ins.toks.append((1, ops[1].upper(), r, False))
        ins.wmust |= r
        return ins
    if base in ("bit",):
        if len(ops) != 2:
            raise _Inconnu(l)
        lit_op(1, ops[1])
        ins.wmay |= F
        return ins
    if base in ("set", "res", "chg"):
        if len(ops) != 2:
            raise _Inconnu(l)
        lit_op(1, ops[1], ecrit=True)
        return ins
    if base in ("scf", "rcf", "zcf", "ccf"):
        ins.reads |= F
        ins.wmay |= F
        ins.classe = ""
        return ins
    if base == "ex" and len(ops) == 2 and _reg_de(ops[0]) is not None \
            and _reg_de(ops[1]) is not None:
        lit_op(0, ops[0], ecrit=True)
        lit_op(1, ops[1], ecrit=True)
        ins.classe = "non"
        return ins
    ins.barriere = True
    ins.reads |= TOUT
    ins.wmay |= TOUT
    ins.classe = "non"
    for k, o in enumerate(ops):
        r = _reg_de(o)
        if r is not None:
            ins.toks.append((k, o.upper(), r, False))
    return ins

class _Fonction:
    def __init__(self, lines, ctx):
        self.lines = lines
        self.ctx = ctx
        labels = {}
        for k, l in enumerate(lines):
            m = re.match(r"^(\w+):", l)
            if m:
                labels[m.group(1)] = k
        ctx["labels"] = labels
        self.labels = labels
        self.ins = [_analyser(l, ctx) for l in lines]
        n = len(lines)
        self.succ = [[] for _ in range(n)]
        self.pred = [[] for _ in range(n)]
        for k, i in enumerate(self.ins):
            if i.kind in ("jump",):
                s = [labels[c] for c in i.cible] if isinstance(i.cible, tuple) else [labels[i.cible]]
            elif i.kind == "cjump":
                s = [labels[i.cible]] + ([k + 1] if k + 1 < n else [])
            elif i.kind in ("ret", "ext"):
                s = []
            else:
                s = [k + 1] if k + 1 < n else []
            self.succ[k] = s
            for t in s:
                self.pred[t].append(k)
        self._vie()

    def _vie(self):
        n = len(self.ins)
        lin = [0] * n
        lout = [0] * n
        fin = TOUT
        travail = list(range(n))
        dedans = set(travail)
        while travail:
            k = travail.pop()
            dedans.discard(k)
            i = self.ins[k]
            if self.succ[k]:
                o = 0
                for t in self.succ[k]:
                    o |= lin[t]
            elif i.kind in ("ret", "ext"):
                o = 0
            else:
                o = fin
            lout[k] = o
            v = i.reads | (o & ~i.wmust)
            if v != lin[k]:
                lin[k] = v
                for p in self.pred[k]:
                    if p not in dedans:
                        dedans.add(p)
                        travail.append(p)
        self.lin, self.lout = lin, lout

def _remplacer(ins, ancien, nouveau, k_ops=None):
    ops = list(ins.ops)
    motif = re.compile(r"(?<![\w'])" + re.escape(ancien) + r"(?![\w'])", re.I)
    for k, o in enumerate(ops):
        ops[k] = motif.sub(nouveau, o)
    return "\t" + ins.mn + ("\t" + ",".join(ops) if ops else "")

def _taille(l, cache={}):
    if l in cache:
        return cache[l]
    from asm900.encoder import encode_line
    corps = l.split(";")[0].strip()
    try:
        t = len(encode_line(corps).data)
    except Exception:
        t = None
    cache[l] = t
    return t

def _touche(ins, msk):
    return (ins.reads | ins.wmust | ins.wmay) & msk

def _renommable(ins, nom, msk):
    if not _touche(ins, msk):
        return True
    if ins.classe != "ok":
        return False
    couvert = 0
    for _, n, m, _mem in ins.toks:
        if m & msk:
            if n != nom:
                return False
            couvert |= m
    return not (_touche(ins, msk) & ~couvert & msk)

def _valeurs(fo):
    n = len(fo.ins)
    entree = [None] * n
    if not n:
        return entree
    entree[0] = {}
    travail = [0]
    dedans = {0}
    while travail:
        k = travail.pop()
        dedans.discard(k)
        sortie = _transfert(fo.ins[k], k, entree[k])
        for t in fo.succ[k]:
            if entree[t] is None:
                entree[t] = dict(sortie)
            else:
                ancien = entree[t]
                nouveau = {u: v for u, v in ancien.items() if sortie.get(u) == v}
                if len(nouveau) == len(ancien):
                    continue
                entree[t] = nouveau
            if t not in dedans:
                dedans.add(t)
                travail.append(t)
    return entree

def _unites(msk):
    out = []
    u = 0
    while msk:
        if msk & 1:
            out.append(u)
        msk >>= 1
        u += 1
    return out

def _valeur_source(ins, faits, k):
    d_nom = ins.toks[0][1] if ins.toks and ins.toks[0][0] == 0 and not ins.toks[0][3] else None
    if d_nom is None:
        return None
    d_unites = _unites(REG[d_nom])
    s = ins.ops[1]
    rs = _reg_de(s)
    if ins.mn == "ld" and rs is not None:
        su = _unites(rs)
        if len(su) != len(d_unites):
            return None
        return [faits.get(u, ("v", k, u, 0)) for u in su]
    dp = _case_pile(s) if ins.mn == "ld" else None
    if dp is not None:
        return [faits.get(("m", dp + j)) or ("v", k, u, 0) for j, u in enumerate(d_unites)]
    if ins.mn == "ld" and re.fullmatch(r"-?(0x[0-9a-fA-F]+|\d+)", s):
        v = int(s, 0) & ((1 << (8 * len(d_unites))) - 1)
        return [("c", (v >> (8 * j)) & 0xFF) for j in range(len(d_unites))]
    if ins.mn in ("ld", "lda") and re.fullmatch(r"_\w+(\s*[+\-]\s*(0x[0-9a-fA-F]+|\d+))?", s):
        if ins.mn == "ld" and len(d_unites) != 4:
            return None
        return [("a", s.replace(" ", ""), j) for j in range(len(d_unites))]
    return None

_CASE = re.compile(r"\(\s*XSP\s*(?:\+\s*(0x[0-9a-fA-F]+|\d+))?\s*\)$", re.I)

def _case_pile(o):
    m = _CASE.match(o.strip())
    return (int(m.group(1), 0) if m.group(1) else 0) if m else None

def _ecrit_xsp(ins):
    return any(o.upper() in _IGNORES for o in ins.ops[:1]) or ins.mn.startswith(("push", "pop")) \
        or (ins.mn in ("inc", "dec", "incw", "decw") and any(o.upper() in _IGNORES for o in ins.ops))

_DEST_MEM = {"ld": 0, "lda": None, "cp": None, "bit": None, "push": None}

def _effet_memoire(ins):
    if ins._mem != 0:
        return ins._mem
    r = None
    mn = ins.mn
    base = mn
    if mn not in _SUFFIXABLES and mn[-1:] in ("b", "w") and mn[:-1] in _SUFFIXABLES:
        base = mn[:-1]
    if ins.barriere or ins.kind != "op" and ins.kind not in ("label", "vide") \
            and mn not in ("j", "jr", "jrl", "jp", "ret", "djnz"):
        r = ("tout",)
    elif base in ("cal", "calr") or _ecrit_xsp(ins):
        r = ("tout",)
    else:
        dest = None
        if base == "ld" and ins.ops and ins.ops[0].startswith("("):
            dest = 0
        elif base in _ALU and ins.ops and ins.ops[0].startswith("("):
            dest = 0
        elif base in {"inc", "dec"} | _DECAL and ins.ops and ins.ops[-1].startswith("("):
            dest = len(ins.ops) - 1
        elif base in ("set", "res", "chg", "neg", "cpl", "pop") and ins.ops and ins.ops[-1].startswith("("):
            dest = len(ins.ops) - 1
        if dest is not None:
            o = ins.ops[dest]
            d = _case_pile(o)
            if d is None:
                inner = o[1:-1]
                if re.fullmatch(r"\s*_\w+(\s*[+\-]\s*(0x[0-9a-fA-F]+|\d+))?\s*(:\s*\d+)?\s*", inner):
                    r = None
                else:
                    r = ("tout",)
            else:
                w = {"b": 1, "w": 2}.get(mn[-1:]) if mn != base else None
                if w is None:
                    autres = [_reg_de(x) for i_, x in enumerate(ins.ops) if i_ != dest]
                    autres = [x for x in autres if x is not None]
                    w = _bits(autres[-1]) if autres and base in {"ld"} | _ALU else None
                r = ("case", d, w) if w else ("tout",)
    ins._mem = r
    return r

def _transfert(ins, k, faits):
    if ins.kind in ("label", "vide"):
        return faits
    sortie = dict(faits)
    eff = _effet_memoire(ins)
    if eff is not None:
        if eff[0] == "tout":
            for c in [c for c in sortie if type(c) is tuple]:
                del sortie[c]
        else:
            _, d, w = eff
            for c in [c for c in sortie if type(c) is tuple and d <= c[1] < d + w]:
                del sortie[c]
            if ins.mn in ("ld", "ldb", "ldw") and len(ins.ops) == 2:
                rs = _reg_de(ins.ops[1])
                s = ins.ops[1]
                if rs is not None and _bits(rs) == w:
                    us = _unites(rs)
                    if any(u not in sortie for u in us):
                        _oublier_pos(sortie, k)
                    for j, u in enumerate(us):
                        v = sortie.get(u) or ("v", k, u, 0)
                        sortie[u] = v
                        sortie[("m", d + j)] = v
                elif rs is None and re.fullmatch(r"-?(0x[0-9a-fA-F]+|\d+)", s):
                    v = int(s, 0)
                    for j in range(w):
                        sortie[("m", d + j)] = ("c", (v >> (8 * j)) & 0xFF)
    if ins.mn in ("ld", "lda") and ins.toks and ins.toks[0][0] == 0 and not ins.toks[0][3]:
        vals = _valeur_source(ins, faits, k)
        if vals is not None:
            d_unites = _unites(ins.toks[0][2])
            rs = _reg_de(ins.ops[1]) if ins.mn == "ld" else None
            if rs is not None:
                for u, v in zip(_unites(rs), vals):
                    if v[0] == "v" and v[1] == k:
                        _oublier_pos(sortie, k)
                        break
                for u, v in zip(_unites(rs), vals):
                    sortie[u] = v
            dp = _case_pile(ins.ops[1]) if ins.mn == "ld" else None
            if dp is not None:
                if any(v[0] == "v" and v[1] == k for v in vals):
                    _oublier_pos(sortie, k)
                for j, v in enumerate(vals):
                    sortie[("m", dp + j)] = v
            for u, v in zip(d_unites, vals):
                sortie[u] = v
            return sortie
    if ins.mn == "extz" and ins.toks:
        for u in _unites(ins.wmust):
            sortie[u] = ("c", 0)
        return sortie
    ecrit = ins.wmust | ins.wmay
    if ecrit & TOUS_REGS:
        _oublier_pos(sortie, k)
        for u in _unites(ecrit & TOUS_REGS):
            sortie.pop(u, None)
    return sortie

def _oublier_pos(faits, k):
    for u in [u for u, v in faits.items() if v[0] == "v" and v[1] == k]:
        del faits[u]

_PAR_LARGEUR = {}
for _n, _m in REG.items():
    _PAR_LARGEUR.setdefault(_bits(_m), []).append(_n)

def _redondantes(fo, remplacer=None):
    entree = _valeurs(fo)
    out = []
    for k, ins in enumerate(fo.ins):
        f = entree[k]
        if f is None or ins.kind != "op":
            continue
        if ins.mn in ("ld", "ldb", "ldw") and ins.ops and ins.ops[0].startswith("(") \
                and not _genv("V2_NO_OPT_ASM_PILE"):
            eff = _effet_memoire(ins)
            if eff and eff[0] == "case":
                _, d, w = eff
                avant = [f.get(("m", d + j)) for j in range(w)]
                rs = _reg_de(ins.ops[1])
                if rs is not None and None not in avant \
                        and [f.get(u) for u in _unites(rs)] == avant:
                    out.append(k)
            continue
        if ins.mn in ("ld", "lda") and ins.classe == "ok":
            vals = _valeur_source(ins, f, k)
            if vals is None:
                continue
            d_unites = _unites(ins.toks[0][2])
            if _case_pile(ins.ops[1]) is not None and _genv("V2_NO_OPT_ASM_PILE"):
                continue
            if all(f.get(u) == v for u, v in zip(d_unites, vals)):
                out.append(k)
            elif remplacer is not None and not any(v[0] == "v" and v[1] == k for v in vals):
                meilleur = None
                for n2 in _PAR_LARGEUR[len(d_unites)]:
                    m2 = REG[n2]
                    if m2 & ins.toks[0][2]:
                        continue
                    if [f.get(u) for u in _unites(m2)] == vals:
                        t2 = "\tld\t" + ins.ops[0] + "," + n2
                        a, b = _taille(fo.lines[k]), _taille(t2)
                        if a is not None and b is not None and b < a \
                                and (meilleur is None or b < meilleur[0]):
                            meilleur = (b, t2)
                if meilleur:
                    remplacer[k] = meilleur[1]
        elif ins.mn == "extz" and ins.toks:
            if all(f.get(u) == ("c", 0) for u in _unites(ins.wmust)):
                out.append(k)
    return out

_SANS_EFFET = {"ld", "lda", "extz", "exts"} | _ALU

def _mortes(fo):
    out = []
    for k, ins in enumerate(fo.ins):
        if ins.kind != "op" or ins.classe != "ok":
            continue
        base = ins.mn
        if base not in _SANS_EFFET:
            continue
        if not ins.toks or ins.toks[0][0] != 0 or ins.toks[0][3]:
            continue
        if any(o.startswith("(") for o in ins.ops):
            continue
        if (ins.wmust | ins.wmay) & fo.lout[k]:
            continue
        out.append(k)
    return out

def _retrecir(fo):
    out = {}
    for k, ins in enumerate(fo.ins):
        if ins.kind != "op" or ins.mn != "ld" or ins.classe != "ok" or len(ins.ops) != 2:
            continue
        d = _reg_de(ins.ops[0])
        if d is None or _bits(d) < 2 or not re.fullmatch(r"(0x[0-9a-fA-F]+|\d+)", ins.ops[1]):
            continue
        vivant = fo.lout[k] & d
        if not vivant:
            continue
        b = _banc(d)
        rel = vivant >> (4 * b)
        if rel & ~1 == 0:
            cible, masque = _NOM[(b, 1)], 0xFF
        elif rel & ~3 == 0 and _bits(d) == 4:
            cible, masque = _NOM[(b, 3)], 0xFFFF
        else:
            continue
        if (d >> (4 * b)) & 1 == 0:
            continue
        v = int(ins.ops[1], 0) & masque
        nouveau = "\t" + ins.mn + "\t" + cible + "," + hex(v)
        avant, apres = _taille(fo.lines[k]), _taille(nouveau)
        if avant is not None and apres is not None and apres < avant:
            out[k] = nouveau
    return out

def _copie(ins):
    if ins.kind != "op" or ins.mn != "ld" or ins.classe != "ok" or len(ins.ops) != 2:
        return None
    d, s = _reg_de(ins.ops[0]), _reg_de(ins.ops[1])
    if d is None or s is None or _bits(d) != _bits(s) or d & s:
        return None
    return ins.ops[0].upper(), d, ins.ops[1].upper(), s

def _essai_arriere(fo, i):
    c = _copie(fo.ins[i])
    if c is None:
        return None
    dn, dm, sn, sm = c
    if fo.lout[i] & sm:
        return None
    rename = []
    k = i - 1
    trouve = False
    while k >= 0:
        ins = fo.ins[k]
        if ins.kind == "vide":
            k -= 1
            continue
        if ins.kind != "op":
            return None
        if _touche(ins, dm):
            return None
        if _touche(ins, sm):
            if not _renommable(ins, sn, sm):
                return None
            rename.append(k)
            if (ins.wmust & sm) == sm and not (ins.reads & sm):
                trouve = True
                break
        k -= 1
    if not trouve:
        return None
    nouv = {j: _remplacer(fo.ins[j], sn, dn) for j in rename}
    return _bilan(fo, i, nouv, range(k, i + 1))

def _essai_avant(fo, i):
    c = _copie(fo.ins[i])
    if c is None:
        return None
    dn, dm, sn, sm = c
    region = set()
    a_voir = list(fo.succ[i])
    usages = []
    while a_voir:
        p = a_voir.pop()
        if p in region or p == i:
            continue
        if not (fo.lin[p] & dm):
            continue
        region.add(p)
        ins = fo.ins[p]
        if _touche(ins, dm):
            if (ins.wmust | ins.wmay) & dm or not _renommable(ins, dn, dm):
                return None
            usages.append(p)
        if (ins.wmust | ins.wmay) & sm and fo.lout[p] & dm:
            return None
        if ins.kind in ("ret", "cret", "ext", "cext") and fo.lin[p] & dm:
            return None
        a_voir.extend(fo.succ[p])
    for p in region:
        for q in fo.pred[p]:
            if q not in region and q != i:
                return None
    if not usages:
        return None
    nouv = {j: _remplacer(fo.ins[j], dn, sn) for j in usages}
    return _bilan(fo, i, nouv, region | {i})

_NOM = {}
for _n, _m in REG.items():
    _bq = (_m & -_m).bit_length() - 1
    _NOM[(_bq // 4, _m >> (4 * (_bq // 4)))] = _n
_BANC_MASQUE = [15 << (4 * b) for b in range(7)]

def _banc(msk):
    return ((msk & -msk).bit_length() - 1) // 4

def _noms_banc(b):
    return sorted((n for (bb, _r), n in _NOM.items() if bb == b), key=len, reverse=True)

def _renommer_banc(ins, bs, bd):
    noms = _noms_banc(bs)
    motif = re.compile(r"(?<![\w'])(" + "|".join(re.escape(n) for n in noms) + r")(?![\w'])", re.I)

    def sub(m):
        r = REG[m.group(1).upper()] >> (4 * bs)
        return _NOM[(bd, r)]
    ops = [motif.sub(sub, o) for o in ins.ops]
    return "\t" + ins.mn + ("\t" + ",".join(ops) if ops else "")

def _essai_banc_arriere(fo, i):
    c = _copie(fo.ins[i])
    if c is None:
        return None
    dn, dm, sn, sm = c
    bs, bd = _banc(sm), _banc(dm)
    if bs == bd or (sm >> (4 * bs)) != (dm >> (4 * bd)):
        return None
    bsm, bdm = _BANC_MASQUE[bs], _BANC_MASQUE[bd]
    if fo.lout[i] & sm:
        return None
    k = i - 1
    pas = 0
    while k >= 0 and pas < 40:
        ins = fo.ins[k]
        pas += 1
        if ins.kind == "vide":
            k -= 1
            continue
        if ins.kind != "op":
            return None
        if _touche(ins, bdm):
            return None
        if _touche(ins, bsm):
            if ins.classe != "ok":
                return None
            couvert = 0
            for _, _n, m, _mem in ins.toks:
                couvert |= m
            if _touche(ins, bsm) & ~couvert:
                return None
        if (ins.wmust & sm) == sm:
            r = _verifier_suite(fo, k, i, sm, bsm, bs, bd)
            if r is not None:
                return r
        k -= 1
    return None

def _verifier_suite(fo, k, i, sm, bsm, bs, bd):
    ecrit = 0
    for j in range(k, i):
        ins = fo.ins[j]
        if ins.kind == "vide":
            continue
        if (ins.reads | ins.wmay) & bsm & ~ecrit:
            return None
        ecrit |= ins.wmust & bsm
    if fo.lout[i] & ecrit:
        return None
    ecrit_d = (ecrit >> (4 * bs)) << (4 * bd)
    dm = (sm >> (4 * bs)) << (4 * bd)
    if fo.lout[i] & ecrit_d & ~dm:
        return None
    nouv = {j: _renommer_banc(fo.ins[j], bs, bd) for j in range(k, i)
            if fo.ins[j].kind == "op" and _touche(fo.ins[j], bsm)}
    return _bilan(fo, i, nouv, range(k, i + 1))

_COMMUTATIFS = {"add", "and", "or", "xor"}

def _essai_commute(fo, i):
    c = _copie(fo.ins[i])
    if c is None:
        return None
    dn, dm, sn, sm = c
    if fo.lout[i] & sm:
        return None
    j = i - 1
    while j >= 0:
        ins = fo.ins[j]
        if ins.kind == "vide":
            j -= 1
            continue
        if ins.kind != "op":
            return None
        if ins.mn in _COMMUTATIFS and len(ins.ops) == 2 and ins.ops[0].upper() == sn \
                and ins.ops[1].upper() == dn and ins.classe == "ok":
            break
        if _touche(ins, sm | dm | F):
            return None
        j -= 1
    else:
        return None
    nouv = {j: "\t" + fo.ins[j].mn + "\t" + dn + "," + sn}
    return _bilan(fo, i, nouv, range(j, i + 1))

def _bilan(fo, i, nouv, zone):
    gain = _taille(fo.lines[i]) or 0
    if not gain:
        return None
    for j, t in nouv.items():
        avant, apres = _taille(fo.lines[j]), _taille(t)
        if avant is None or apres is None:
            return None
        gain += avant - apres
    if gain <= 0:
        return None
    return gain, i, nouv, set(zone)

def optimiser(lines, nom="", rend_valeur=True, est_isr=False, abi_ixiy=True, asm_publics=()):
    if not _genv("V2_OPT_ASM") or est_isr:
        return lines
    liste = _genv("V2_OPT_ASM_FONCTIONS")
    if liste and nom.lstrip("_") not in {x.strip().lstrip("_") for x in liste.split(",")}:
        return lines
    if any("\n" in l for l in lines):
        return lines
    vivant_ret = REG["XIZ"]
    if rend_valeur:
        vivant_ret |= REG["XHL"]
    if not abi_ixiy:
        vivant_ret |= REG["XIX"] | REG["XIY"]
    ctx = {"vivant_ret": vivant_ret, "abi_ixiy": abi_ixiy, "asm_publics": set(asm_publics)}
    lignes = list(lines)
    for _tour in range(200):
        try:
            fo = _Fonction(lignes, ctx)
        except _Inconnu:
            return lines
        change = False
        if not _genv("V2_NO_OPT_ASM_VALEUR"):
            rempl = {}
            red = _redondantes(fo, rempl)
            if red or rempl:
                for k, l in rempl.items():
                    lignes[k] = l
                lignes = [l for k, l in enumerate(lignes) if k not in set(red)]
                continue
        if not _genv("V2_NO_OPT_ASM_MORT"):
            mortes = _mortes(fo)
            mortes += [k for k, x in enumerate(fo.ins) if x.kind == "op" and x.mn == "ld"
                       and len(x.ops) == 2 and x.ops[0].upper() == x.ops[1].upper()
                       and _reg_de(x.ops[0]) is not None]
            if mortes:
                lignes = [l for k, l in enumerate(lignes) if k not in set(mortes)]
                continue
            if not _genv("V2_NO_OPT_ASM_RETRECIR"):
                ret = _retrecir(fo)
                if ret:
                    for k, l in ret.items():
                        lignes[k] = l
                    continue
        occupe = set()
        retirer = set()
        for k in range(len(fo.ins)):
            if k in occupe:
                continue
            r = None
            if not _genv("V2_NO_OPT_ASM_ARRIERE"):
                r = _essai_arriere(fo, k)
            if r is None and not _genv("V2_NO_OPT_ASM_AVANT"):
                r = _essai_avant(fo, k)
            if r is None and not _genv("V2_NO_OPT_ASM_BANC"):
                r = _essai_banc_arriere(fo, k)
            if r is None and not _genv("V2_NO_OPT_ASM_COMMUTE"):
                r = _essai_commute(fo, k)
            if r is not None:
                _g, i, nouv, zone = r
                if zone & occupe:
                    continue
                occupe |= zone
                for j, t in nouv.items():
                    lignes[j] = t
                retirer.add(i)
                change = True
        if retirer:
            lignes = [l for k, l in enumerate(lignes) if k not in retirer]
        if not change:
            break
    return lignes
