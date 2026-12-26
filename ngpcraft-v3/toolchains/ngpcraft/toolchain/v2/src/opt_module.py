import collections
import os
import re

import opt_asm as O

REG_ = O.REG
STAT = collections.Counter()
_T = {}

def decouper(asm):
    out = [(None, [])]
    code = False
    dehors = None
    for l in asm.split("\n"):
        t = l.split(";")[0]
        if re.search(r"\bsection\b", t):
            code = bool(re.search(r"\bsection\s+code\b", t))
            if dehors is None and out[-1][0] and not code:
                dehors = [l]
            elif dehors is not None:
                dehors.append(l)
                if code:
                    out.insert(len(out) - 1, (None, dehors))
                    dehors = None
            else:
                out.append((None, [l]))
            continue
        if dehors is not None:
            dehors.append(l)
            continue
        m = re.match(r"(_\w+):", l)
        if m and code:
            out.append((m.group(1), [l]))
            continue
        if re.match(r"\s*(end|public|extern)\b", t) and code and out[-1][0]:
            out.append((None, [l]))
            continue
        out[-1][1].append(l)
    if dehors is not None:
        out.append((None, dehors))
    for k, (nom, ls) in enumerate(out):
        if nom:
            ls[:] = annoncer(ls, out[:k])
    return out

def annoncer(ls, avant):
    for k, l in enumerate(ls):
        m = re.match(r"\s+j\s+(X\w\w)\+(WA|BC|DE|HL|IX|IY|IZ)\s*$", l)
        if not m:
            continue
        b = None
        for j in range(k - 1, max(-1, k - 6), -1):
            n = re.match(r"\s+lda?\s+" + m.group(1) + r",(L\d+)\s*$", ls[j])
            if n:
                b = n.group(1)
                break
        if not b or sum(x.startswith(b + ":") for x in ls) != 1:
            continue
        c = []
        for _, d in reversed(avant):
            if _ is not None:
                break
            c += [x for y in d for x in re.findall(r"\s+dw\s+(L\d+)\s*-\s*" + b + r"\s*$", y)]
        c = sorted(set(c))
        if c and all(any(x.startswith(y + ":") for x in ls) for y in c):
            ls[k] = l.rstrip() + "\t;@cibles " + ",".join(c)
    return ls

def complete(ls):
    for l in reversed(ls):
        t = l.split(";")[0].strip()
        if t and not t.endswith(":") and not t.startswith("align"):
            return bool(re.match(r"(ret|reti|retd\s.*)$", t) or re.match(r"(j|jp|jr|jrl)\s+[^,]+$", t))
    return False

SP = re.compile(r"\(XSP(?:\s*\+\s*(0x[0-9a-f]+|\d+))?\)", re.I)
def taille_acces(i, o):
    m = i.mn
    if m == "lda": return None
    if m in ("ldb", "cpb", "incb", "decb") or m.endswith("b") and m not in ("sub",): return 1
    if m in ("ldw", "cpw", "pushw", "incw", "decw", "addw", "subw", "andw", "orw", "xorw", "popw", "mulw"): return 2
    for x in i.ops:
        r = O._reg_de(x) if not x.startswith("(") else None
        if r:
            n = O._bits(r)
            return max(1, n // 2) if m in ("mul", "muls", "div", "divs") else n
    return 4
def profondeurs(fo):
    n = len(fo.ins); D = [None] * n; W = [(0, 0)]
    while W:
        k, d = W.pop()
        if k >= n: continue
        if D[k] is not None:
            if D[k] != d: return None
            continue
        D[k] = d; i = fo.ins[k]; t = i.txt.split(";")[0].strip().replace("\t", " ")
        if i.kind == "op":
            if i.mn == "push": d += O._bits(O._reg_de(i.ops[0]) or 0) or (2 if i.ops[0].upper() in ("SR",) else 1 if i.ops[0].upper() in ("F", "A") else -999)
            elif i.mn == "pushw": d += 2
            elif i.mn == "pushb": d += 1
            elif i.mn == "pop": d -= O._bits(O._reg_de(i.ops[0]) or 0) or 999
            elif i.mn == "popw": d -= 2
            elif re.search(r"(^|,)\s*XSP$", t, re.I) and i.mn in ("inc", "dec"): d += int(i.ops[0], 0) * (1 if i.mn == "dec" else -1)
            elif i.ops and i.ops[0].upper() == "XSP":
                m = re.fullmatch(r"lda XSP,XSP([+-])(0x[0-9a-f]+|\d+)", t, re.I);
                if not m: return None
                d += int(m.group(2), 0) * (1 if m.group(1) == "-" else -1)
            if abs(d) > 30000: return None
        for s in fo.succ[k]: W.append((s, d))
    return D
def lus(ls):
    if not complete(ls): return None
    try: fo = O._Fonction(ls, dict(vivant_ret=O.REG["XIZ"] | O.REG["XHL"], abi_ixiy=True, asm_publics=set()))
    except O._Inconnu: return None
    D = profondeurs(fo)
    if D is None: return None
    S = set()
    for k, i in enumerate(fo.ins):
        if i.kind in ("ext", "cext"): return None
        if i.barriere: return None
        if D[k] is None or i.kind != "op": continue
        t = i.txt.split(";")[0]
        if "XSP" not in t.upper(): continue
        if re.search(r"XSP", re.sub(r"\(XSP[^)]*\)", "", t), re.I) and not (i.mn in ("inc", "dec") or re.match(r"\s*lda\s+XSP,XSP", t)):
            return None
        for m in SP.finditer(t):
            d = int(m.group(1) or "0", 0) - D[k] - 4; z = taille_acces(i, m.group(0))
            if z is None: return None
            if i.mn in ("ld", "ldb", "ldw") and i.ops[0].startswith("(XSP"): continue
            S |= {d + b for b in range(z) if d + b >= 0}
    return S
def suivre(fo, k, z, T):
    d = 0; j = k + 1
    while j < len(fo.ins):
        i = fo.ins[j]; t = i.txt.split(";")[0].strip()
        if i.kind == "vide": j += 1; continue
        if i.kind != "op" or i.barriere: return False
        if i.mn in ("cal", "calr"):
            if len(i.ops) != 1: return False
            s = T.get(i.ops[0])
            if s is None or d + 1 in s: return False
        elif i.mn == "push":
            m = O._reg_de(i.ops[0])
            if not m: return False
            d += O._bits(m)
        elif i.mn == "pushw":
            if "XSP" in t.upper():
                m = SP.search(t); a = int(m.group(1) or "0", 0) if m else None
                if a is None or a <= d + 1 < a + 2: return False
            d += 2
        elif i.mn == "pop":
            m = O._reg_de(i.ops[0])
            if not m or d < O._bits(m): return False
            d -= O._bits(m)
        elif "XSP" in t.upper():
            m = re.fullmatch(r"(?:inc\s+(0x[0-9a-f]+|\d+),XSP|lda\s+XSP,XSP\+(0x[0-9a-f]+|\d+))", t, re.I)
            if m:
                d -= int(m.group(1) or m.group(2), 0)
                if d <= -2: return True
                if d < 0: return False
            else:
                if re.search(r"XSP", re.sub(r"\(XSP[^)]*\)", "", t), re.I): return False
                for m in SP.finditer(t):
                    a = int(m.group(1) or "0", 0); w = taille_acces(i, m.group(0))
                    if w is None or a <= d + 1 < a + w: return False
        j += 1
    return False
def passe_arg8(lines, ctx):
    T = _T; L = list(lines)
    for _ in range(400):
        try: fo = O._Fonction(L, dict(vivant_ret=O.REG["XIZ"] | O.REG["XHL"], abi_ixiy=True, asm_publics=set()))
        except O._Inconnu: return L
        n = _un_arg8(L, fo, T)
        if n is None: return L
        L = n
    return L
def _un_arg8(L, fo, T):
    for k, i in enumerate(fo.ins):
        if i.kind != "op" or i.mn != "push": continue
        r = i.ops[0].upper()
        if r not in ("WA", "BC", "DE", "HL") or k == 0: continue
        h = O.REG[r[0]]; p = fo.ins[k - 1]
        if fo.lout[k] & h or p.kind != "op": continue
        if p.mn in ("extz", "exts") and p.ops[0].upper() == r:
            if suivre(fo, k, 2, T): STAT["extension ôtée"] += 1; return L[:k - 1] + (["\tld\t%s,0xa5" % r[0]] if os.environ.get("V2_ARG8_POISON") else []) + L[k:]
        elif not os.environ.get("V2_ARG8_POISON") and p.mn == "ld" and p.ops[0].upper() == r[1] and p.ops[1].upper() in ("A", "C", "E", "L") and not fo.lout[k] & O.REG[r]:
            if suivre(fo, k, 2, T):
                N = list(L); N[k] = "\tpush\t" + {"A": "WA", "C": "BC", "E": "DE", "L": "HL"}[p.ops[1].upper()]; del N[k - 1]; STAT["copie ôtée"] += 1; return N
        elif p.mn == "ld" and p.ops[0].upper() == r and p.ops[1].upper() in ("IX", "IY", "IZ") and False: pass
    return None

_ram = {}
def ram_de(asm):
    if asm not in _ram:
        s = set(re.findall(r"\(\(?(_\w+)[^():]*\)?:16\)", asm)); sec = ""
        for l in asm.split("\n"):
            m = re.search(r"\bsection\s+(\w+)", l)
            if m: sec = l
            m = re.match(r"(_\w+):", l)
            if m and "f_area" in sec: s.add(m.group(1))
        _ram.clear(); _ram[asm] = s
    return _ram[asm]
def nb(m): return O._bits(m)
def ajoute(sym, k):
    return "%s:16" % sym if not k else "(%s+0x%x):16" % (sym, k)
def _base(l):
    m = re.match(r"\s+(?:lda|ld)\s+(X[A-Z]{2}),(_\w+)(?:\s*\+\s*(0x[0-9a-f]+|\d+))?\s*(;.*)?$", l)
    return (m.group(1), m.group(2), int(m.group(3) or "0", 0)) if m and m.group(1) != "XSP" else None
CTX = {"vivant_ret": REG_["XIZ"] | REG_["XHL"], "abi_ixiy": True, "asm_publics": set()}
def passe_idx16(lines, ctx):
    ram = ram_de(ctx["asm"]); L = list(lines)
    if not any("_" in l for l in L): return L
    for _ in range(400):
        try: fo = O._Fonction(L, dict(CTX))
        except O._Inconnu: STAT["inconnue"] += 1; return L
        n = _un(L, fo, ram)
        if n is None: break
        L = n
    return L
def droite(fo, k, m=0):
    j = k + 1
    while j < len(fo.ins):
        i = fo.ins[j]
        if i.kind == "vide": j += 1; continue
        if m and i.kind == "cjump" and not i.reads & m and j + 1 in fo.succ[j] and all(t == j + 1 or not fo.lin[t] & m for t in fo.succ[j]): j += 1; continue
        if i.kind == "label": return
        yield j
        if i.kind != "op" or i.mn in ("cal", "calr") or i.barriere: return
        j += 1
def _un(L, fo, ram):
    for k, l in enumerate(L):
        b = _base(l)
        if b and b[1] in ram:
            XB, S, K = b; mb = REG_[XB]; uses = []; fin = False; ok = True
            for j in droite(fo, k, mb):
                i = fo.ins[j]
                if i.kind != "op" or i.mn in ("cal", "calr") or i.barriere:
                    ok = not ((i.reads | (0 if i.mn in ("cal", "calr") else i.wmay)) & mb) and not (fo.lout[j] & mb) and (i.kind in ("op",) or not fo.lin[j] & mb); break
                if i.reads & mb: uses.append(j)
                if (i.wmust | i.wmay) & mb:
                    fin = True
                    if i.reads & mb and not (i.mn == "add" and i.ops[0].upper() == XB):
                        ok = (i.wmust & mb) == mb and not any(o.upper() in REG_ and REG_[o.upper()] & mb for o in i.ops[1:])
                    elif (i.wmust & mb) != mb: ok = False
                    break
                if not fo.lout[j] & mb: fin = True; break
            else: ok = False
            if not ok or not uses: continue
            if len(uses) == 1 and fo.ins[uses[0]].mn == "add" and fo.ins[uses[0]].ops[0].upper() == XB:
                j = uses[0]; XI = fo.ins[j].ops[1].upper()
                if XI in O._BANCS or not XI.startswith("X") or XI not in REG_ or XI == XB or fo.lout[j] & O.F: continue
                N = list(L); N[j] = "\tlda\t%s,%s+%s" % (XB, XI, ajoute(S, K)); del N[k]; STAT["ld+add"] += 1; return N
            if not fin: continue
            rep = {}; ext = []; der = {}
            for j in uses:
                i = fo.ins[j]
                if j == uses[-1] and i.mn == "add" and i.ops[0].upper() == XB and len(uses) > 1:
                    XI = i.ops[1].upper()
                    if XI in REG_ and XI.startswith("X") and XI != XB and not fo.lout[j] & O.F and XI not in ("XSP",):
                        rep[j] = "\tlda\t%s,%s+%s" % (XB, XI, ajoute(S, K)); continue
                t = [o for o in i.ops if re.fullmatch(r"\(" + XB + r"\+(WA|BC|DE|HL|IX|IY|IZ)\)", o.strip(), re.I)]
                if len(t) != 1 or sum(o.upper().count(XB) for o in i.ops) != 1 + (i.ops[0].upper() == XB and i.ops[0] is not t[0]): break
                r = t[0].strip()[len(XB) + 2:-1].upper(); q = REG_["Q" + r]
                if r == XB[1:]: break
                d = der.get(r)
                if d is None or any((fo.ins[z].wmust | fo.ins[z].wmay) & REG_["X" + r] for z in range(d, j)):
                    if fo.lin[j] & q: break
                    ext.append((j, r))
                der[r] = j
                rep[j] = "\t" + i.mn + "\t" + ",".join("(X%s+%s)" % (r, ajoute(S, K)) if o is t[0] else o for o in i.ops)
            else:
                if 2 * len(ext) >= 5: continue
                try:
                    if any(O._taille(rep[j]) is None for j in rep): continue
                except Exception: continue
                N = []
                for z, x in enumerate(L):
                    if z == k: continue
                    for j, r in ext:
                        if j == z: N.append("\texts\tX" + r)
                    N.append(rep.get(z, x))
                STAT["(XB+r16)"] += 1; return N
        m = re.match(r"\s+lda\s+(X\w\w),(X\w\w)\+(?:\((_\w+)\+(0x[0-9a-f]+)\)|(_\w+)):16$", l)
        if m:
            XB, XI = m.group(1), m.group(2); S = m.group(3) or m.group(5); K = int(m.group(4) or "0", 0); mb = REG_[XB]; mi = REG_[XI]
            uses = []; ok = False; gain = 5; rep = {}
            for j in droite(fo, k, mb):
                i = fo.ins[j]
                if i.kind != "op" or i.mn in ("cal", "calr") or i.barriere: break
                m2 = re.fullmatch(r"\s+ld\s+(\w+),\(" + XB + r"(?:\+(0x[0-9a-f]+|\d+))?\)\s*(;.*)?", L[j], re.I)
                if m2 and REG_.get(m2.group(1).upper(), 0) & mb and not fo.lout[j] & mb & ~REG_[m2.group(1).upper()]:
                    rep[j] = "\tld\t%s,(%s+%s)" % (m2.group(1), XI, ajoute(S, K + int(m2.group(2) or "0", 0)))
                    a, b2 = O._taille(L[j]), O._taille(rep[j])
                    if a is None or b2 is None: break
                    gain -= b2 - a; ok = True; break
                if i.reads & mb:
                    t = [o for o in i.ops if re.fullmatch(r"\(" + XB + r"(\+(0x[0-9a-f]+|\d+))?\)", o.strip(), re.I)]
                    if len(t) != 1 or any(o is not t[0] and XB in o.upper() for o in i.ops) or any(o is not t[0] and o.upper() in REG_ and REG_[o.upper()] & mb and i.reads & REG_[o.upper()] & mb and i.mn != "ld" for o in i.ops): break
                    if i.mn in ("push", "pushw") and False: break
                    if any(o is not t[0] and o.upper() in REG_ and REG_[o.upper()] & mb and o is i.ops[-1] for o in i.ops): break
                    d = re.search(r"\+(\w+)\)", t[0]); d = int(d.group(1), 0) if d else 0
                    rep[j] = "\t" + i.mn + "\t" + ",".join("(%s+%s)" % (XI, ajoute(S, K + d)) if o is t[0] else o for o in i.ops)
                    a, b2 = O._taille(L[j]), O._taille(rep[j])
                    if a is None or b2 is None: break
                    gain -= b2 - a
                if not fo.lout[j] & mb or (i.wmust & mb) == mb: ok = True; break
                if (i.wmust | i.wmay) & (mb | mi): break
            if ok and rep and gain > 0:
                N = [rep.get(z, x) for z, x in enumerate(L) if z != k]; STAT["replié"] += 1; return N
        m = re.match(r"\s+exts\s+X(WA|BC|DE|HL)$", l)
        if m:
            r = m.group(1); a = k - 1; lo = r[1]
            while a >= 0 and fo.ins[a].kind == "op" and not (fo.ins[a].reads | fo.ins[a].wmust | fo.ins[a].wmay) & REG_["X" + r]: a -= 1
            if a < 1 or fo.ins[a].kind != "op": continue
            i = fo.ins[a]
            if i.mn == "extz" and i.ops[0].upper() == r:
                c = a - 1
                while c >= 0 and fo.ins[c].kind == "op" and fo.ins[c].mn not in ("cal", "calr") and not (fo.ins[c].reads | fo.ins[c].wmust | fo.ins[c].wmay) & REG_["X" + r]: c -= 1
                i2 = fo.ins[c] if c >= 0 else None
                if i2 and i2.kind == "op" and i2.mn == "ld" and i2.ops[0].upper() == lo and not i2.reads & REG_["X" + r] and not fo.lin[c] & REG_["X" + r]:
                    N = list(L); N[c] = "\tld\tX%s,0x0\n%s" % (r, L[c]); del N[k]; del N[a]
                    N = "\n".join(N).split("\n"); STAT["zéro d'abord"] += 1; return N
    return None

REFUS = collections.Counter()
CTX_RA = lambda: dict(vivant_ret=REG_["XIZ"] | REG_["XHL"], abi_ixiy=True, asm_publics=set())
XS = re.compile(r"XSP\s*\+\s*(0x[0-9a-f]+|\d+)|XSP(?!\w)", re.I)
LIT = re.compile(r";@lit (\S+)")
def nu(l): return l.split(";")[0]
def decale(l, f):
    c, p, r = l.partition(";"); ko = []
    def g(m):
        d = int(m.group(1) or "0", 0); n = f(d)
        if n is None: ko.append(1); return m.group(0)
        return m.group(0) if n == d else ("XSP+0x%x" % n if n else "XSP")
    s = XS.sub(g, c); return None if ko else s + p + r
class Fn:
    def __init__(s, nom, ls):
        s.nom, s.ls = nom, ls; s.fo = s.D = None
        if not complete(ls): return
        try: s.fo = O._Fonction(list(ls), CTX_RA())
        except O._Inconnu: return
        if any(i.kind in ("ext", "cext") for i in s.fo.ins): s.fo = None; return
        s.D = profondeurs(s.fo)
        if s.D is None: s.fo = None
def ajuste_xsp(i):
    m = re.fullmatch(r"\s*(?:inc\s+(0x[0-9a-f]+|\d+),XSP|lda\s+XSP,XSP\+(0x[0-9a-f]+|\d+))\s*", nu(i.txt), re.I)
    return int(m.group(1) or m.group(2), 0) if m else None
def pas(i):
    if i.mn == "push":
        r = O._reg_de(i.ops[0]) if i.ops else None
        return O._bits(r) if r else None
    if i.mn == "pushw": return 2
    if i.mn == "pop":
        r = O._reg_de(i.ops[0]) if i.ops else None
        return -O._bits(r) if r else None
    return 0
def empilages(F, c):
    fo, D = F.fo, F.D; out = []; k = c - 1; haut = D[c]
    while k >= 0:
        i = fo.ins[k]
        if i.kind == "vide": k -= 1; continue
        if i.kind != "op" or i.barriere or D[k] is None: break
        if i.mn in ("push", "pushw") and D[k] < haut:
            out.append((haut_a(D, c, k, i), D[k + 1] - D[k], k)); haut = D[k]
        elif D[k + 1] is not None and D[k] < D[k + 1] or D[k] < haut: break
        k -= 1
    return out
def haut_a(D, c, k, i): return D[c] - D[k + 1]
def lectures(F, s, z):
    L = {}
    for k, i in enumerate(F.fo.ins):
        if i.kind != "op" or F.D[k] is None:
            if i.kind == "op" and "XSP" in nu(i.txt).upper(): return None
            continue
        t = nu(i.txt)
        if "XSP" not in t.upper(): continue
        if ajuste_xsp(i) is not None or re.match(r"\s*(dec\s+\w+,XSP|lda\s+XSP,XSP-)", t, re.I): continue
        if re.search(r"XSP", re.sub(r"\(XSP[^)]*\)", "", t), re.I): return None
        for m in SP.finditer(t):
            d = int(m.group(1) or "0", 0) - F.D[k] - 4; w = taille_acces(i, m.group(0))
            if w is None: return None
            if d + w <= s or d >= s + z: continue
            if d < s or d + w > s + z: return None
            j = [n for n, o in enumerate(i.ops) if o.startswith("(XSP")]
            if len(j) != 1 or k in L: return None
            j = j[0]; b = i.mn[:-1] if i.mn not in O._SUFFIXABLES and i.mn[-1:] in "bw" else i.mn
            if not (b in ("ld", "add", "sub", "and", "or", "xor", "adc", "sbc") and j == 1 and O._reg_de(i.ops[0]) or b == "cp" or b == "push" or b in ("mul", "muls") and j == 1): return None
            L[k] = (d - s, w)
    return L
PAIRES = ("WA", "BC", "DE", "HL"); IDX = ("IX", "IY")
def sous(P, d, w):
    b = P[1:] if P.startswith("X") else P
    if w == 4: return P if P.startswith("X") else None
    if w == 2: return b if d == 0 else None
    if b in IDX or d > 1: return None
    return b[1] if d == 0 else b[0]
def vie_case(fo, lec):
    n = len(fo.ins); vo = [False] * n; vi = [k in lec for k in range(n)]; W = list(lec)
    while W:
        k = W.pop()
        for p in fo.pred[k]:
            if not vo[p]:
                vo[p] = True
                if not vi[p]: vi[p] = True; W.append(p)
    return vo
def remplace_lecture(i, r):
    b = i.mn[:-1] if i.mn not in O._SUFFIXABLES and i.mn[-1:] in "bw" else i.mn
    ops = [r if o.startswith("(XSP") else o for o in i.ops]
    if b == "ld" and ops[0].upper() == ops[1].upper(): return ""
    return "\t" + b + "\t" + ",".join(ops)
def essai(F, sites, s, z):
    lec = lectures(F, s, z)
    if lec is None: REFUS["case écrite ou adresse prise"] += 1; return None
    if not lec:
        REFUS["case jamais lue"] += 1; return None
    vo = vie_case(F.fo, lec); best = None
    for P in (PAIRES + IDX if z == 2 else tuple("X" + p for p in PAIRES + IDX)):
        pm = REG_[P]
        if any(sous(P, *a) is None for a in lec.values()): continue
        if any(vo[k] and (i.wmust | i.wmay) & pm for k, i in enumerate(F.fo.ins)): REFUS["P écrit dans l'appelé"] += 1; continue
        gain = 0; sup = {}; rep = {}; ko = False
        for k, i in enumerate(F.fo.ins):
            if k in lec:
                n = remplace_lecture(i, sous(P, *lec[k])); a = O._taille(F.ls[k]); b = O._taille(n) if n else 0
                if a is None or b is None: ko = True; break
                gain += (a - b) * 4 + lec[k][1] * 2; rep[k] = n or None
            elif i.kind == "op" and "XSP" in nu(i.txt).upper() and F.D[k] is not None and "(XSP" in nu(i.txt).upper():
                n = decale(F.ls[k], lambda d, k=k: d - z if d - F.D[k] - 4 >= s + z else d)
                rep[k] = n
        if ko: continue
        res = {F.nom: [rep.get(k, l) for k, l in enumerate(F.ls)]}
        for G, cs in sites.items():
            rg = {}; actifs = []; fo, D = G.fo, G.D
            for c, p in cs:
                i = fo.ins[p]; src = i.ops[0]; u = src.upper()
                if any((fo.ins[k].wmust | fo.ins[k].wmay) & pm for k in range(p + 1, c)): ko = "P écrit avant l'appel"; break
                lits = LIT.search(fo.ins[c].txt)
                if lits and any(REG_[x] & pm for x in lits.group(1).split(",")): ko = "P déjà pris"; break
                if u != P and fo.lout[p] & pm: ko = "P vivant chez l'appelant"; break
                n = None if u == P else "\tld\t%s,%s" % (P, src)
                a = O._taille(G.ls[p]); b = O._taille(n) if n else 0
                if a is None or b is None: ko = "forme"; break
                gain += (a - b) * 4 + z * 2; rg[p] = n
                k = p + 1; fin = False
                while k < len(fo.ins):
                    x = fo.ins[k]
                    if x.kind == "vide": k += 1; continue
                    if x.kind != "op" or x.barriere or D[k] is None: break
                    q = ajuste_xsp(x)
                    if q is not None:
                        if D[k] - q <= D[p]: fin = True; break
                        if D[k] - q < D[p] + z: break
                    else:
                        v = pas(x)
                        if v is None or D[k] + v < D[p] + z: break
                    k += 1
                if not fin: ko = "nettoyage"; break
                actifs.append((p, k))
                t = G.ls[c]; rg[c] = (t + "," + P) if LIT.search(t) else t.split(";")[0].rstrip() + "\t;@lit " + P
            if ko: break
            nett = collections.Counter(k for _, k in actifs)
            for k, m in nett.items():
                q = ajuste_xsp(fo.ins[k]); n = q - z * m
                if n < 0: ko = "nettoyage"; break
                l = "\tinc\t0x%x,XSP" % n if 0 < n <= 8 else "\tlda\tXSP,XSP+0x%x" % n if n else None
                gain += (O._taille(G.ls[k]) - (O._taille(l) if l else 0)) * 4; rg[k] = l
            if ko: break
            if actifs:
                for k in range(min(p for p, _ in actifs), max(f for _, f in actifs)):
                    t = rg.get(k, G.ls[k])
                    if k in nett or t is None or "XSP" not in nu(t).upper(): continue
                    if ajuste_xsp(fo.ins[k]) is not None or re.match(r"\s*(dec\s+\w+,XSP|lda\s+XSP,XSP-)", nu(t), re.I): continue
                    viv = [D[p] for p, f in actifs if p < k < f]
                    if not viv: continue
                    def g(d):
                        a = D[k] - d
                        return None if any(dp < a <= dp + z for dp in viv) else d - z * sum(dp >= a for dp in viv)
                    t = decale(t, g)
                    if t is None: ko = "case relue par l'appelant"; break
                    rg[k] = t
            if ko: break
            res[G.nom] = [rg.get(k, l) for k, l in enumerate(G.ls)]
        if ko: REFUS[ko] += 1; continue
        if gain > 0 and (best is None or gain > best[0]): best = (gain, res)
    return best
def passe_regarg(morceaux, asm):
    donnees = lambda ls: any(re.match(r"\s+(d[bwl]|dfb)\b", l) for l in ls)
    noms = collections.Counter(n for n, _ in morceaux if n)
    pub = set(re.findall(r"\bpublic\s+(_\w+)", asm)); mots = collections.Counter(re.findall(r"\b_\w+", re.sub(r";[^\n]*", "", asm)))
    F = {n: Fn(n, ls) for n, ls in morceaux if n and not donnees(ls)}; T = dict(morceaux)
    app = collections.defaultdict(list)
    for n, ls in morceaux:
        for k, l in enumerate(ls):
            m = re.match(r"\s+calr?\s+(_\w+)\s*(;.*)?$", l)
            if m: app[m.group(1)].append((n, k))
    cibles = [n for n in F if n not in pub and noms[n] == 1 and app[n] and mots[n] == len(app[n]) + 1 and F[n].fo and all(g and g != n and g in F and F[g].fo for g, _ in app[n])]
    STAT["static appelées"] += sum(1 for n in noms if n not in pub and app[n]); STAT["cibles"] += len(cibles)
    for n in cibles:
        s = 0
        for _ in range(12):
            sites = {}; tailles = set(); ok = True
            for g in {g for g, _ in app[n]}:
                G = F[g]; L = []
                for k, i in enumerate(G.fo.ins):
                    if i.kind == "op" and i.mn in ("cal", "calr") and i.ops[-1] == n:
                        e = [x for x in empilages(G, k) if x[0] == s]
                        if not e: ok = False; break
                        tailles.add(e[0][1]); L.append((k, e[0][2]))
                if not ok: break
                sites[G] = L
            if not ok or len(tailles) != 1:
                if s or not ok: REFUS["plus d'argument commun"] += 1
                break
            z = tailles.pop()
            r = essai(F[n], sites, s, z) if z in (2, 4) else None
            if r is None: s += z; STAT["refusés"] += 1; continue
            N = {g: Fn(g, [l for l in ls if l is not None]) for g, ls in r[1].items()}
            if any(x.fo is None for x in N.values()): REFUS["résultat incompris"] += 1; s += z; continue
            F.update(N); STAT["arguments en registre"] += 1; STAT["sites"] += sum(map(len, sites.values()))
    return [(n, F[n].ls if n in F else ls) for n, ls in morceaux]

PASSES = ("arg8", "regarg", "vn", "pp", "idx16", "opt_asm")

def _opt_asm(ls, nom):
    avant = os.environ.get("V2_OPT_ASM")
    os.environ["V2_OPT_ASM"] = "1"
    try:
        return O.optimiser(ls, nom)
    finally:
        if avant is None:
            del os.environ["V2_OPT_ASM"]
        else:
            os.environ["V2_OPT_ASM"] = avant

def _affiner(M):
    from opt_pp import affiner
    return affiner([(n, list(ls)) for n, ls in M])

_TAILLE_RET = {1: "-", 2: "L", 3: "L", 4: "HL", 5: "HL", 6: "HL", 7: "HL"}

def retours(tac):
    T, F, R = {}, {}, {}
    for l in tac.replace("\r", "").split("\n"):
        m = re.match(r"\s+(\d+),([a-z]),(.*)$", l)
        if m:
            T[int(m.group(1))] = (m.group(2), m.group(3))
            continue
        m = re.match(r'\s+@(_\w+),"[^"]*",(\d+),[45],', l)
        if m: F[m.group(1)] = int(m.group(2))
    for f, t in F.items():
        k, r = T.get(t, ("", ""))
        m = re.match(r'"[^"]*",c,(\d+),', r) if k == "x" else None
        if not m: continue
        t = int(m.group(1))
        for _ in range(20):
            k, r = T.get(t, ("", ""))
            m = re.match(r'"[^"]*",(\d+)$', r) if k == "t" else None
            if not m: break
            t = int(m.group(1))
        if t in _TAILLE_RET and t not in T: R[f] = _TAILLE_RET[t]
    return R

def _audit_retours(M, tac, f):
    R = retours(re.sub(r'(?m)^(\s+@_\w+,"[^"]*",\d+),6,', r"\1,4,", tac)); n = 0; ko = []
    for nom, ls in M:
        try: fo = O._Fonction(list(ls), CTX_RA()) if nom else None
        except O._Inconnu: continue
        for k, i in enumerate(fo.ins if fo else ()):
            m = re.match(r"\s+calr?\s+(_\w+)", ls[k])
            if m and m.group(1) in R:
                n += 1; v = fo.lout[k] & REG_["XHL"] & ~REG_.get(R[m.group(1)], 0)
                if v: ko.append(f"{nom} appelle {m.group(1)} ({R[m.group(1)]}) lu {v:#x}")
    open(f, "a", encoding="utf-8").write(f"{n} appels, {len(ko)} trop lus " + " | ".join(ko) + "\n")

def annoncer_retours(M, tac):
    R = retours(tac)
    M = [(n, [re.sub(r"^(\s+ret(?:\s+\w+)?)\s*$", r"\1\t;@ret " + R[n], l) for l in ls] if n in R else ls) for n, ls in M]
    if os.environ.get("V2_AUDIT_RETOURS"): _audit_retours(M, tac, os.environ["V2_AUDIT_RETOURS"])
    return M

def demandees():
    if os.environ.get("V2_NO_OPT_MODULE"):
        return []
    v = os.environ.get("V2_OPT_MODULE")
    return list(PASSES) if v is None else [p for p in v.split(",") if p]

def appliquer(asm, tac=None):
    passes = demandees()
    if not passes:
        return asm
    if [p for p in PASSES if p in passes] != passes:
        raise ValueError(f"V2_OPT_MODULE : passes inconnues ou en désordre {passes!r} (ordre : {PASSES})")
    M = decouper(asm)
    if tac and "pp" in passes and not os.environ.get("V2_NO_RETOURS"): M = annoncer_retours(M, tac)
    code = lambda n, ls: n and not any(re.match(r"\s+(d[bwl]|dfb)\b", l) for l in ls)
    for p in passes:
        if p == "regarg":
            M = passe_regarg(M, asm)
            if "pp" in passes: M = _affiner(M)
            continue
        if p == "pp":
            from opt_pp import passe_pp, passe_bornes
            M = _affiner(M)
            if "regarg" in passes and not os.environ.get("V2_NO_REGARG2"):
                M = _affiner(passe_regarg([(n, list(ls)) for n, ls in M], asm))
            M = [(n, passe_bornes(_opt_asm(passe_pp(ls, n), n), n) if code(n, ls) else ls) for n, ls in M]
            continue
        if p == "arg8":
            _T.clear()
            _T.update({n: lus(ls) for n, ls in M if n})
        if "vn" in passes:
            from opt_vn import passe as vn
            tous = {"vn": lambda ls, n: vn(_opt_asm(vn(ls), n)), "opt_asm": lambda ls, n: _opt_asm(vn(_opt_asm(ls, n)), n)}
        else:
            tous = {"opt_asm": _opt_asm}
        f = {"arg8": lambda ls, n: passe_arg8(ls, None), "idx16": lambda ls, n: passe_idx16(ls, {"asm": asm}), **tous}[p]
        M = [(n, f(ls, n) if code(n, ls) else ls) for n, ls in M]
    if "pp" in passes:
        from opt_pp import passe_cadre
        M = [(n, passe_cadre(ls, n) if code(n, ls) else ls) for n, ls in M]
    M = [(n, [l.split("\t;@ret ")[0] for l in ls]) for n, ls in M]
    if os.environ.get("V2_NOMMER") or os.environ.get("V2_CHAUD"):
        import opt_chaud
        return opt_chaud.finir(M, asm)
    return "\n".join(l for _, ls in M for l in ls)
