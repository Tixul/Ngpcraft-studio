import re, collections
import opt_asm as O
import opt_module as A
complete = A.complete
R = O.REG; F = O.F; STAT = collections.Counter()
CTX = lambda: dict(vivant_ret=R["XIZ"] | R["XHL"], abi_ixiy=True, asm_publics=set())
def octs(m): return [k for k in range(28) if m >> k & 1]
OC = {n: octs(m) for n, m in R.items()}
NOMS = {4: ["XWA", "XBC", "XDE", "XHL", "XIX", "XIY", "XIZ"], 2: ["WA", "BC", "DE", "HL", "IX", "IY", "IZ"],
        1: ["A", "W", "C", "B", "E", "D", "L", "H", "IXL", "IYL", "IZL"]}
CASE = re.compile(r"\(\s*XSP\s*(?:\+\s*(0x[0-9a-f]+|\d+))?\s*\)$", re.I)
INT = re.compile(r"-?(0x[0-9a-f]+|\d+)$", re.I)
import os
BORNES = not os.environ.get("V2_NO_VN_BORNES")
class Table:
    def __init__(s): s.ids = {}; s.dep = []
    def id(s, cle, dep=frozenset()):
        k = s.ids.get(cle)
        if k is None: k = s.ids[cle] = len(s.dep); s.dep.append(dep)
        return k
    def deps(s, vs):
        d = frozenset()
        for v in vs:
            if isinstance(v, tuple): d |= s.dep[v[0]]
        return d
    def neuf(s, *cle): return s.id(cle, frozenset([cle[:2]]))
    def lin(s, v):
        w = len(v)
        if all(isinstance(x, int) for x in v): return {}, int.from_bytes(bytes(v), "little")
        if w == 4 and v[2:] == (0, 0) and BORNES:
            t, c = s.lin(v[:2])
            if t != {v[:2]: 1} and s.borne(t, c) < 65536: return {tuple(k) + (0, 0): n for k, n in t.items()}, c
        x = v[0]
        if isinstance(x, tuple) and all(isinstance(y, tuple) and y[0] == x[0] and y[1] == j for j, y in enumerate(v)):
            c = s.cle(x[0])
            if c[0] == "L" and c[1] == w: return dict(c[2]), c[3]
        return {tuple(v): 1}, 0
    def cle(s, i):
        if len(getattr(s, "inv", ())) != len(s.dep): s.inv = list(s.ids)
        return s.inv[i]
    def borne(s, t, c):
        return c + sum(n * sum((x if isinstance(x, int) else 255) << 8 * j for j, x in enumerate(k)) for k, n in t.items())
    def delin(s, w, t, c):
        M = (1 << 8 * w) - 1; c &= M; t = {k: n & M for k, n in t.items() if n & M}
        if not t: return tuple(c.to_bytes(w, "little"))
        if len(t) == 1 and not c and next(iter(t.values())) == 1: return next(iter(t))
        if w == 4 and BORNES and all(k[2:] == (0, 0) for k in t) and s.borne(t, c) < 65536:
            return tuple(s.delin(2, {k[:2]: n for k, n in t.items()}, c)) + (0, 0)
        i = s.id(("L", w, tuple(sorted(t.items(), key=repr)), c), s.deps(x for k in t for x in k)); return tuple((i, j) for j in range(w))
    def somme(s, a, b, sg=1):
        (t, c), (u, d) = s.lin(a), s.lin(b); t = dict(t)
        for k, n in u.items(): t[k] = t.get(k, 0) + sg * n
        return s.delin(len(a), t, c + sg * d)
    def fois(s, a, n):
        t, c = s.lin(a); return s.delin(len(a), {k: m * n for k, m in t.items()}, c * n)
    def signe(s, v, w):
        if BORNES and len(v) == 2 and w == 4 and s.borne(*s.lin(tuple(v))) < 32768: return tuple(v) + (0, 0)
        if isinstance(v[-1], int): return tuple(v) + ((255 if v[-1] & 128 else 0),) * (w - len(v))
        i = s.id(("S", v[-1]), s.deps(v[-1:])); return tuple(v) + ((i, 0),) * (w - len(v))
    def op(s, n, w, *a):
        i = s.id((n, w) + a, s.deps(x for v in a if isinstance(v, tuple) for x in v if isinstance(x, tuple))); return tuple((i, j) for j in range(w))
    def bit(s, n, a, b):
        r = []
        for x, y in zip(a, b):
            if isinstance(x, int) and isinstance(y, int): r.append(x & y if n == "and" else x | y if n == "or" else x ^ y); continue
            if isinstance(x, int): x, y = y, x
            if y == 0 and n == "and": r.append(0); continue
            if y == 0 or (y == 255 and n == "and") or (x == y and n != "xor"): r.append(x); continue
            if x == y: r.append(0); continue
            if isinstance(y, tuple) and repr(y) < repr(x): x, y = y, x
            i = s.id(("B", n, x, y), s.deps((x, y))); r.append((i, 0))
        return tuple(r)
def imm(o, w):
    m = INT.match(o.strip())
    return tuple((int(o, 0) & ((1 << 8 * w) - 1)).to_bytes(w, "little")) if m else None
class Passe:
    def __init__(s, fo, D):
        s.fo, s.D, s.T = fo, D, Table(); s.pile = not any(s.prise(i) for i in fo.ins)
    def prise(s, i):
        t = i.txt.split(";")[0]
        if "XSP" not in t.upper(): return False
        if re.match(r"\s*(inc|dec)\s+\w+,XSP\s*$|\s*lda\s+XSP,XSP[+-]\w+\s*$", t, re.I): return False
        return bool(re.search(r"XSP", re.sub(r"\(\s*XSP\s*(\+\s*\w+)?\s*\)", "", t), re.I))
    def case(s, o, k):
        m = CASE.match(o.strip()); return s.D[k] - int(m.group(1) or "0", 0) if m and s.pile and s.D[k] is not None else None
    def lire(s, o, w, k, st):
        u = o.upper()
        if u in R: return tuple(st[x] for x in OC[u]) if len(OC[u]) == w else None
        if o.startswith("("):
            a = s.case(o, k)
            if a is None: return None
            return tuple(st[("p", a - j)] if ("p", a - j) in st else ((s.T.id(("arg", a - j)), 0) if a - j <= -4 else None) for j in range(w)) if True else None
        c = imm(o, w)
        if c is not None: return c
        if "XSP" in u or any(x in R for x in re.findall(r"[A-Z]+", u)): return None
        m = re.match(r"(_\w+|S\d+)\s*\+\s*(0x[0-9a-f]+|\d+)$", o)
        if m and w == 4: return s.T.somme(s.T.op("K", 4, m.group(1)), imm(m.group(2), 4))
        return s.T.op("K", w, o)
    def adresse(s, o, k, st):
        t, plus, r = o.partition("+"); m = None
        if not plus: t, plus, r = o.partition("-")
        t = t.strip().upper()
        if t not in R:
            return s.lire(o, 4, k, st) if "X" not in t or t.startswith("_") else None
        if not t.startswith("X"): return None
        a = tuple(st[x] for x in OC[t])
        if not plus: return a
        r = r.strip(); u = r.upper()
        if u in R and len(OC[u]) == 2: b = s.T.signe(tuple(st[x] for x in OC[u]), 4)
        elif INT.match(r): b = imm(r, 4)
        elif u in R: return None
        else:
            if re.search(r"\bX?(WA|BC|DE|HL|IX|IY|IZ|SP)\b", u): return None
            b = s.T.op("K", 4, r.replace(":16", "").strip("()"))
        return s.T.somme(a, b, 1 if plus == "+" else -1)
    def calcul(s, k, i, st):
        if i.kind != "op" or i.barriere or not i.ops: return None
        T = s.T; b = i.mn; ops = i.ops
        if b not in O._SUFFIXABLES and b[-1:] in "bw" and b[:-1] in O._SUFFIXABLES: b = b[:-1]
        d = ops[1] if b in ("inc", "dec", "sll", "srl", "sla", "sra") and len(ops) == 2 else ops[0]; d = d.upper()
        if d not in R: return None
        w = len(OC[d]); v = tuple(st[x] for x in OC[d])
        if b == "ld" and len(ops) == 2: r = s.lire(ops[1], w, k, st)
        elif b == "lda" and len(ops) == 2 and w == 4:
            o = ops[1].strip(); r = s.adresse(o[1:-1] if o.startswith("(") and o.endswith(")") and o.count("(") == 1 else o, k, st)
        elif b in ("add", "sub") and len(ops) == 2:
            y = s.lire(ops[1], w, k, st); r = None if y is None or None in y else T.somme(v, y, 1 if b == "add" else -1)
        elif b in ("and", "or", "xor") and len(ops) == 2:
            y = s.lire(ops[1], w, k, st); r = None if y is None or None in y else T.bit(b, v, y)
        elif b == "extz": r = v[:w // 2] + (0,) * (w // 2)
        elif b == "exts": r = T.signe(v[:w // 2], w)
        elif b in ("inc", "dec"):
            n = imm(ops[0], w) if len(ops) == 2 else imm("1", w)
            if n is not None and not any(n): n = imm("8", w)
            r = None if n is None else T.somme(v, n, 1 if b == "inc" else -1)
        elif b in ("sll", "sla") and len(ops) == 2 and INT.match(ops[0]): r = T.fois(v, 1 << (int(ops[0], 0) or 16))
        elif b in ("srl", "sra") and len(ops) == 2 and INT.match(ops[0]): r = T.op(b, w, int(ops[0], 0) or 16, v)
        elif b in ("neg", "cpl"): r = T.op(b, w, v) if b == "cpl" else T.fois(v, -1)
        elif b in ("mul", "muls", "div", "divs") and len(ops) == 2:
            u = ops[1].upper(); y = tuple(st[x] for x in OC[u]) if u in R else (ops[1],) if INT.match(ops[1]) else None
            r = None if y is None else T.op(b, w, ("d",) + (v if b[0] == "d" else v[:w // 2]), ("s", len(y)) + y)
        else: return None
        if r is None or None in r or len(r) != w: return None
        return d, r
    def avance(s, k, i, st):
        if i.kind in ("vide", "label"): return st
        T = s.T; c = s.calcul(k, i, st); st = dict(st); D = s.D[k]
        ecrit = i.wmust | i.wmay
        vieux = ("n", k)
        for x, v in list(st.items()):
            if isinstance(v, tuple) and vieux in T.dep[v[0]]: st[x] = (T.neuf("n", k, "vieux", x), 0)
        if c:
            for x, v in zip(OC[c[0]], c[1]):
                st[x] = v
            for x in octs(ecrit & O.TOUS_REGS & ~R[c[0]]): st[x] = (T.neuf("n", k, x), 0)
        else:
            avant = {x: st[x] for x in range(28)}
            for x in octs(ecrit & O.TOUS_REGS): st[x] = (T.neuf("n", k, x), 0)
        if not s.pile or D is None: return st
        def met(a, v): st[("p", a)] = v
        if i.mn in ("cal", "calr") or i.barriere:
            for x in [x for x in st if isinstance(x, tuple) and (x[1] > s.base or i.barriere)]: del st[x]
            if i.barriere:
                for a in range(-4, -80, -1): met(a, (T.neuf("n", k, "p", a), 0))
        elif i.mn in ("push", "pushw") and i.ops:
            u = i.ops[0].upper(); n = len(OC[u]) if u in R else 2
            if u in ("F", "A", "SR"): n = {"F": 1, "A": 1, "SR": 2}[u]
            v = s.lire(i.ops[0], n, k, st) or (None,) * n
            for j in range(n): met(D + n - j, v[j] if v[j] is not None else (T.neuf("n", k, "e", j), 0))
        else:
            for n, o in enumerate(i.ops):
                a = s.case(o, k)
                if a is None: continue
                if i.mn in ("ld", "ldb", "ldw") and n == 0:
                    z = A.taille_acces(i, o) or 4; v = s.lire(i.ops[1], z, k, avant) or (None,) * z
                    for j in range(z): met(a - j, v[j] if v[j] is not None else (T.neuf("n", k, "e", j), 0))
                elif i.mn.rstrip("bw") in ("cp", "bit") or i.mn == "cp" or n == 1 and i.mn.rstrip("bw") in ("ld", "add", "sub", "and", "or", "xor", "adc", "sbc", "mul", "muls", "div", "divs", "lda"): pass
                else:
                    for j in range(4): met(a - j, (T.neuf("n", k, "e", j), 0))
        n = s.D[k + 1] if k + 1 < len(s.D) else None
        if n is not None and n < D:
            for x in [x for x in st if isinstance(x, tuple) and x[1] > n]: del st[x]
        return st
    def lancer(s):
        fo, D = s.fo, s.D; n = len(fo.ins)
        c = [D[k] for k, i in enumerate(fo.ins) if i.kind == "op" and i.mn in ("cal", "calr") and D[k] is not None]
        s.base = 0; cadre = 0
        for k, i in enumerate(fo.ins):
            if i.kind == "vide": continue
            if i.kind != "op": break
            if i.mn == "push" and cadre == 0: s.base = max(s.base, 0);
            m = re.match(r"\s*(?:dec\s+(\w+),XSP|lda\s+XSP,XSP-(\w+))\s*$", i.txt.split(";")[0], re.I)
            if m: s.base = D[k + 1]; break
            if i.mn != "push": break
        tete = {0} | {t for k in range(n) for t in fo.succ[k] if len(fo.pred[t]) != 1 or t != k + 1}
        s.ent = {0: dict({x: (s.T.id(("init", x)), 0) for x in range(28)})}; sortie = {}
        ordre = sorted(tete); fin = {}
        for h in ordre:
            k = h
            while k + 1 < n and (k + 1) not in tete and fo.succ[k] == [k + 1] or (k + 1 < n and (k + 1) not in tete and k + 1 in fo.succ[k]): k += 1
            fin[h] = k
        for tour in range(40):
            chg = False
            for h in ordre:
                preds = [sortie[p] for p in fo.pred[h] if p in sortie]
                if h == 0 and not fo.pred[0]: e = s.ent[0]
                elif not preds: continue
                else:
                    if h == 0: preds.append({x: (s.T.id(("init", x)), 0) for x in range(28)})
                    e = {}
                    for x in set().union(*preds) if len(preds) > 1 else preds[0]:
                        if isinstance(x, tuple) and any(x not in p for p in preds):
                            if x[1] <= -4: vs = {p.get(x, (s.T.id(("arg", x[1])), 0)) for p in preds}
                            else: continue
                        else: vs = {p[x] for p in preds}
                        v = vs.pop() if len(vs) == 1 else None
                        if v is None or isinstance(v, tuple) and any(z[0] == "phi" and z[1] == h for z in s.T.dep[v[0]]): v = (s.T.neuf("phi", h, x), 0)
                        e[x] = v
                if h in s.ent and tour and s.ent[h] == e and fin[h] in sortie: continue
                s.ent[h] = e; st = e; chg = True
                for k in range(h, fin[h] + 1):
                    st = s.avance(k, fo.ins[k], st)
                    if any(t != k + 1 or t in tete for t in fo.succ[k]): sortie[k] = st
                sortie[fin[h]] = st
            if not chg: break
        else: return None
        if len(s.T.dep) > 60000: return None
        return tete, fin
def cout(l, i=None):
    t = O._taille(l)
    if t is None: return None
    return 4 * t + (6 if "(" in l.split(";")[0] else 0)
def passe(lines, ctx=None):
    L = list(lines)
    if not complete(L): return L
    for _ in range(16):
        try: fo = O._Fonction(list(L), CTX())
        except O._Inconnu: STAT["inconnue"] += 1; return L
        if any(i.kind in ("ext", "cext") for i in fo.ins): return L
        D = A.profondeurs(fo)
        if D is None: STAT["profondeur inconnue"] += 1; D = [None] * len(fo.ins)
        p = Passe(fo, D); r = p.lancer()
        if r is None: STAT["abandon"] += 1; return L
        N = reecrire(L, fo, p, r)
        if N == L: N = suites(L, fo, p, r)
        if N == L: return L
        L = N
    return L
def suites(L, fo, p, r):
    if os.environ.get("V2_NO_VN_SUITES"): return L
    tete, fin = r; ote = set(); pris = set()
    for h in sorted(tete):
        if h not in p.ent: continue
        E = [p.ent[h]]
        for k in range(h, fin[h] + 1): E.append(p.avance(k, fo.ins[k], E[-1]))
        fait = False
        for X in NOMS[4]:
            if X in pris: continue
            m = R[X]; k = h
            while k <= fin[h] and not fait:
                own = []; j = k; bon = None
                while j <= fin[h]:
                    i = fo.ins[j]
                    if i.kind == "vide": j += 1; continue
                    if own and i.kind != "op" and any(t != j + 1 and fo.lin[t] & m for t in fo.succ[j]): break
                    if own and i.kind in ("cret", "ret", "ext", "cext") and i.reads & m: break
                    if (i.reads | i.wmust | i.wmay) & m or i.barriere or i.mn in ("cal", "calr"):
                        c = p.calcul(j, i, E[j - h])
                        if not c or R[c[0]] & ~m or (i.wmust | i.wmay) & ~(m | F) or fo.lout[j] & F and (i.wmust | i.wmay) & F: break
                        own.append(j); v = fo.lout[j] & m
                        if v and all(E[j + 1 - h][x] == E[k - h][x] for x in octs(v)): bon = list(own)
                    elif not own: break
                    j += 1
                if bon and own and bon[0] == k: ote |= set(bon); pris.add(X); STAT["suite ôtée"] += 1; STAT["instructions de suites"] += len(bon); fait = True
                k += 1
            if fait: break
    return [l for k, l in enumerate(L) if k not in ote] if ote else L
LIMITE = [None, 0, None]
def reecrire(L, fo, p, r):
    tete, fin = r; N = list(L)
    for h in sorted(tete):
        if h not in p.ent: continue
        st = p.ent[h]
        for k in range(h, fin[h] + 1):
            i = fo.ins[k]; c = p.calcul(k, i, st)
            if c and not fo.lout[k] & F or c and i.mn in ("ld", "lda", "extz", "exts"):
                d, v = c; w = len(v)
                if tuple(st[x] for x in OC[d]) == v: N[k] = None; STAT["ôtée"] += 1
                else:
                    best = (cout(L[k]) or 0, None)
                    if not (i.mn == "ld" and i.ops[1].upper() in R):
                        for s in NOMS[w]:
                            if s != d and tuple(st[x] for x in OC[s]) == v:
                                l = "\tld\t%s,%s" % (d, s); q = cout(l)
                                if q is not None and q < best[0]: best = (q, l)
                        if all(isinstance(x, int) for x in v):
                            l = "\tld\t%s,0x%x" % (d, int.from_bytes(bytes(v), "little")); q = cout(l)
                            if q is not None and q < best[0]: best = (q, l)
                    if best[1]: N[k] = best[1]; STAT["copie"] += 1
            if N[k] is L[k] and i.kind == "op" and p.pile:
                for n, o in enumerate(i.ops):
                    a = p.case(o, k)
                    if a is None: continue
                    b = i.mn[:-1] if i.mn not in O._SUFFIXABLES and i.mn[-1:] in "bw" else i.mn
                    if not (b in ("add", "sub", "and", "or", "xor", "adc", "sbc", "mul", "muls") and n == 1 or b == "cp" or b == "push"): continue
                    z = A.taille_acces(i, o)
                    if z not in (1, 2, 4): continue
                    v = p.lire(o, z, k, st)
                    if v is None or None in v: continue
                    for s in NOMS[z]:
                        if tuple(st[x] for x in OC[s]) == v:
                            if b == "push" and z == 1: continue
                            l = "\t" + b + "\t" + ",".join(s if m == n else q for m, q in enumerate(i.ops)); q = cout(l)
                            if q is not None and q < (cout(L[k]) or 0): N[k] = l; STAT["case en registre"] += 1; break
            if N[k] is not L[k]:
                if LIMITE[0] is not None and LIMITE[1] >= LIMITE[0]: N[k] = L[k]
                else: LIMITE[1] += 1; LIMITE[2] = (list(L), k, N[k])
            st = p.avance(k, i, st)
    return [l for l in N if l is not None]
