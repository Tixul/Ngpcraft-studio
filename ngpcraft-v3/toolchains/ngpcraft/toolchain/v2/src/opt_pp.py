import re
import opt_asm as O
REG, BANCS = O.REG, O._BANCS
CTX = lambda: dict(vivant_ret=REG["XIZ"] | REG["XHL"], abi_ixiy=True, asm_publics=set())
LIT = re.compile(r"\s*;@lit (\S+)")
XS = re.compile(r"XSP(?:\s*\+\s*(0x[0-9a-f]+|\d+))?", re.I)

def affiner(M):
    F = {}
    for n, ls in M:
        if n: F.setdefault(n, []).append(ls)
    for _ in range(4):
        sites = {}
        for n, ls in M:
            for k, l in enumerate(ls):
                m = re.match(r"\s+calr?\s+(_\w+)\s*;@lit (\S+)", l)
                if m: sites.setdefault(m.group(1), []).append((ls, k, m.group(2)))
        change = False
        for n, S in sites.items():
            if len(F.get(n, ())) != 1: continue
            try: fo = O._Fonction(list(F[n][0]), CTX())
            except O._Inconnu: continue
            vie = fo.lin[0]
            for ls, k, lits in S:
                N = []
                for x in lits.split(","):
                    q = vie & REG[x]
                    if not q: continue
                    b = next(i for i in range(7) if REG["X" + BANCS[i]] & REG[x]); nom = BANCS[b]; lo, hi = O._OCTETS[b]
                    N.append(next(y for y in (lo, hi, nom, "X" + nom) if not q & ~REG[y] and not REG[y] & ~REG[x]))
                t = LIT.sub("", ls[k]).rstrip() + ("\t;@lit " + ",".join(N) if N else "")
                if t != ls[k]: ls[k] = t; change = True
        if not change: break
    return M

def passe_pp(ls, nom=None):
    ls = list(ls); STAT = passe_pp.stat
    for _ in range(300):
        try: fo = O._Fonction(ls, CTX())
        except O._Inconnu: return ls
        r = None
        for k, i in enumerate(fo.ins):
            if i.kind == "op" and i.mn in ("push", "pushw") and i.ops and O._reg_de(i.ops[0]) is not None and i.ops[0].upper() != "A":
                r = _paire(fo, ls, k)
                if r: break
        if not r: return ls
        STAT[r[0]] = STAT.get(r[0], 0) + 1; ls = r[1]
    return ls
passe_pp.stat = {}

def _paire(fo, ls, k):
    R = fo.ins[k].ops[0].upper(); rm = REG[R]; z = O._bits(rm); prof = 0; n = len(ls); ecrit = {}
    j = k + 1
    while j < n:
        x = fo.ins[j]
        if x.kind == "vide": j += 1; continue
        if x.kind != "op" or x.barriere or x.mn in ("cal", "calr", "call"): return None
        if x.mn == "pop" and prof == 0:
            if x.ops[0].upper() != R: return None
            break
        t = x.txt.split(";")[0]
        if x.mn in ("push", "pushw", "pushb", "pop", "popw"):
            q = O._reg_de(x.ops[0]); taille = O._bits(q) if q is not None else 2 if x.mn[-1] == "w" else None
            if taille is None or q is not None and taille == 1: return None
            if "XSP" in t.upper(): return None
            prof += taille if x.mn.startswith("push") else -taille
            if prof < 0: return None
        elif "XSP" in t.upper():
            if any(o.upper() == "XSP" for o in x.ops[:1]) or x.mn in ("inc", "dec") and x.ops[-1].upper() == "XSP": return None
            c, p, s = ls[j].partition(";"); ko = []
            def g(m, e=prof):
                d = int(m.group(1) or "0", 0)
                if d < e: return m.group(0)
                if d < e + z: ko.append(1); return m.group(0)
                return "XSP+0x%x" % (d - z) if d > z else "XSP"
            c = XS.sub(g, c)
            if ko: return None
            ecrit[j] = c + p + s
        j += 1
    else: return None
    if not fo.lout[j] & rm:
        return "mort", [ecrit.get(q, l) for q, l in enumerate(ls) if q not in (k, j)]
    bs = next(b for b in range(4) if REG["X" + BANCS[b]] & rm) if any(REG["X" + BANCS[b]] & rm for b in range(4)) else None
    if bs is None: return None
    plein = REG["X" + BANCS[bs]]; mil = [q for q in range(k + 1, j) if fo.ins[q].kind == "op"]; fait = 0; touche = 0
    for q in mil:
        x = fo.ins[q]; t = O._touche(x, plein)
        if not t: continue
        if x.classe != "ok" or x.reads & plein & ~fait or t & ~sum_mask(x, plein): return None
        if x.wmay & plein: return None
        fait |= x.wmust & plein; touche |= t
    if touche & ~rm & fo.lout[j]: return None
    for bd in (1, 2, 3, 0):
        if bd == bs: continue
        T = REG["X" + BANCS[bd]]; vus = 0
        for b in range(28):
            if touche >> b & 1: vus |= 1 << (b + 4 * (bd - bs)) if b + 4 * (bd - bs) >= 0 else 0
        if fo.lout[j] & vus or any(O._touche(fo.ins[q], T) for q in mil): continue
        N = {}; ok = True
        for q in mil:
            if not O._touche(fo.ins[q], plein): continue
            t = O._renommer_banc(fo.ins[q], bs, bd); s = ecrit.get(q)
            if t is None or s is not None: ok = False; break
            if (O._taille(t) or 99) > (O._taille(ls[q]) or 0): ok = False; break
            N[q] = t
        if ok: return "renomme", [N.get(q, ecrit.get(q, l)) for q, l in enumerate(ls) if q not in (k, j)]
    return None

def sum_mask(x, plein):
    c = 0
    for _, _, m, _mem in x.toks: c |= m & plein
    return c

def passe_cadre(ls, nom=None):
    from opt_module import profondeurs
    for R in ("XIZ", "IZ"):
        try: fo = O._Fonction(list(ls), CTX())
        except O._Inconnu: return ls
        P = [k for k, i in enumerate(fo.ins) if i.kind == "op" and i.mn == "push" and i.ops[0].upper() == R]
        if len(P) != 1 or any(i.kind in ("ext", "cext") or i.barriere for i in fo.ins): continue
        D = profondeurs(fo)
        if D is None: continue
        p = P[0]; z = O._bits(REG[R]); q = {k for k, i in enumerate(fo.ins) if i.kind == "op" and i.mn == "pop" and i.ops[0].upper() == R}
        if not q or D[p] is None or any(D[k] != D[p] + z for k in q): continue
        if any(O._touche(i, REG["XIZ"]) for k, i in enumerate(fo.ins) if i.kind not in ("ret", "cret", "vide", "label") and k != p and k not in q): continue
        dans = {p + 1}; W = [p + 1]
        while W:
            k = W.pop()
            if k in q: continue
            for s in fo.succ[k]:
                if s not in dans: dans.add(s); W.append(s)
        if any(fo.ins[k].kind in ("ret", "cret") and k in dans - q for k in range(len(ls))) and any(fo.ins[k].kind in ("ret", "cret") and D[k] != 0 for k in range(len(ls))): continue
        if p in dans or any(fo.pred[k] and not all(x == p or x in dans and x not in q for x in fo.pred[k]) for k in dans): continue
        N = list(ls); ko = False
        for k in dans:
            t = ls[k].split(";")[0]
            if fo.ins[k].kind != "op" or "XSP" not in t.upper() or D[k] is None:
                if fo.ins[k].kind == "op" and "XSP" in t.upper(): ko = True
                continue
            if re.match(r"\s*(?:(?:inc|dec)\s+\w+,XSP|lda\s+XSP,XSP[+-]\w+)\s*$", t, re.I): continue
            if re.search(r"XSP\s*-", t, re.I): ko = True; break
            c, s, r = ls[k].partition(";")
            def g(m, d0=D[k] - D[p] - z):
                nonlocal ko
                d = int(m.group(1) or "0", 0)
                if d < d0: return m.group(0)
                if d < d0 + z: ko = True; return m.group(0)
                return "XSP+0x%x" % (d - z) if d > z else "XSP"
            N[k] = XS.sub(g, c) + s + r
        if ko: continue
        passe_pp.stat["cadre"] = passe_pp.stat.get("cadre", 0) + 1
        ls = [l for k, l in enumerate(N) if k != p and k not in q]
    return ls

def _imm(o):
    return int(o, 0) if re.fullmatch(r"0x[0-9a-f]+|\d+", o, re.I) else None

def passe_bornes(ls, nom=None):
    try: fo = O._Fonction(list(ls), CTX())
    except O._Inconnu: return ls
    N = list(ls); B = {}; L = {}; S = passe_pp.stat
    H = {BANCS[b]: b for b in range(7)}
    for k, i in enumerate(fo.ins):
        if i.kind == "vide": continue
        if i.kind == "label": B, L = {}, {}; continue
        if i.kind != "op": continue
        o = [x.strip().upper() for x in i.ops]; mn = i.mn; d = o[0] if o else ""; nb = nl = None; cible = None; F = O.F
        r32 = d[0] == "X" and d[1:] in H if d else False; r16 = d in H; b = H.get(d[1:] if r32 else d)
        v = _imm(i.ops[1]) if len(o) == 2 else None
        if mn == "add" and r32 and v is not None and v < 0x10000 and L.get(b) is not None and L[b] + v < 0x10000 and not fo.lout[k] & F:
            t = "\tadd\t%s,%s" % (BANCS[b], i.ops[1])
            if (O._taille(t) or 99) < (O._taille(ls[k]) or 0): N[k] = t; S["add court"] = S.get("add court", 0) + 1
        if mn in ("mul", "muls") and r32 and b < 4 and v is not None and v < 0x100 and B.get(b, 65535) < 0x100 and not fo.lout[k] & REG["Q" + BANCS[b]] and not fo.lout[k] & F:
            j = k - 1
            while j >= 0 and fo.ins[j].kind == "vide": j -= 1
            if N[j] == ls[j] and fo.ins[j].kind == "op" and fo.ins[j].mn == "extz" and fo.ins[j].ops[0].upper() == BANCS[b] and len(fo.pred[k]) == 1:
                N[k] = "\tmul\t%s,%s" % (BANCS[b], i.ops[1]); N[j] = None; S["mul court"] = S.get("mul court", 0) + 1
        if mn in ("extz", "exts") and b is not None:
            if r16: nb = 255 if mn == "extz" else None
            else: nb = B.get(b); nl = B.get(b, 65535) if mn == "extz" or B.get(b, 65535) < 0x8000 else None
            cible = b
        elif mn == "ld" and b is not None:
            cible = b
            if v is not None: nb = v if v < 65536 else None; nl = v if r32 else None
            else:
                s = o[1]; e = H.get(s[1:] if s[0] == "X" else s)
                if e is not None: nb = B.get(e); nl = L.get(e) if r32 else None
        elif mn == "ld" and d in REG and O._bits(REG[d]) == 1:
            b = next(x for x in range(7) if REG["X" + BANCS[x]] & REG[d]); cible = b
            if d == O._OCTETS[b][0]:
                if B.get(b, 65535) < 256: nb = 255
                if L.get(b) is not None and L[b] < 256: nl = 255
        elif mn in ("add", "and", "mul", "muls") and b is not None:
            cible = b; s = o[1]; e = H.get(s[1:] if s[0] == "X" else s); T = L if r32 and mn in ("add", "and") else B
            x = T.get(b); y = v if v is not None else T.get(e) if e is not None and not s.startswith("(") else None
            if mn == "and" and v is not None: q = min(v, x if x is not None else v)
            elif x is None or y is None: q = None
            elif mn == "add": q = x + y
            elif mn == "and": q = min(x, y)
            else: q = x * y if x < 0x8000 and y < 0x8000 else None
            if q is not None and q >= (1 << 32 if r32 else 65536): q = None
            if r32: nl = q; nb = q if q is not None and q < 65536 else None
            else: nb = q
        elif mn in ("sll", "sla", "srl") and len(o) == 2:
            s = o[1]; r32 = s[:1] == "X" and s[1:] in H; b = H.get(s[1:] if r32 else s); n = _imm(i.ops[0])
            if b is not None:
                cible = b; x = (L if r32 else B).get(b); n = 16 if n == 0 else n
                if n is not None and (x is not None or mn == "srl"):
                    x = (1 << (32 if r32 else 16)) - 1 if x is None else x; q = x >> n if mn == "srl" else x << n
                    if q >= (1 << (32 if r32 else 16)): q = None
                    if r32: nl = q; nb = q if q is not None and q < 65536 else None
                    else: nb = q
        elif mn == "inc" and len(o) == 2:
            s = o[1]; r32 = s[:1] == "X" and s[1:] in H; b = H.get(s[1:] if r32 else s); n = _imm(i.ops[0])
            if b is not None and n is not None:
                cible = b; x = (L if r32 else B).get(b); n = n or 8
                if x is not None and x + n < 65536: nb = x + n; nl = x + n if r32 else None
        t = i.wmust | i.wmay
        for x in range(7):
            if t & REG["X" + BANCS[x]]: B.pop(x, None); L.pop(x, None)
        if cible is not None:
            if nb is not None and nb < 65536: B[cible] = nb
            if nl is not None: L[cible] = nl
    return [l for l in N if l is not None]
