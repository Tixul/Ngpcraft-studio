import os, re, zlib
SAUT = re.compile(r"(\s*)j\s+(?:(\w+),)?(L\w+|_\w+)\s*(;.*)?$")
VARIABLE = re.compile(r"\s*j\s+X\w\w\+\w\w\s*;@cibles (\S+)")
FIN = re.compile(r"\s*(?:reti|ret|jp\s+\w+|j\s+(?:X\w\w\+\w\w|L\w+|_\w+))\s*(?:;.*)?$")
CTRL = re.compile(r"\s*(?:reti?|jp?)\b")
REFUS = re.compile(r"\s*(?:djnz|jr|jrl|calr|swi|halt|dw|dl|db|dfb|org)\b|.*\$")
COL0 = re.compile(r"(?!\w+:|f_\w+\s+section|public|extern|end\b)[a-z]\w*\b")
instr = lambda l: bool(re.match(r"\s+\w", l)) and not re.match(r"\s*align\b", l)

def blocs(ls):
    B, plein = [[]], False
    for l in ls:
        if re.match(r"\w+:", l) and plein or plein == 2 and instr(l): B.append([]); plein = False
        B[-1].append(l)
        if instr(l): plein = 2 if CTRL.match(l) else 1
    return B

def secable(ls, B):
    ins = [l.split(";")[0] for l in ls if instr(l)]
    if not ins or any(REFUS.match(l) for l in ins) or not FIN.match(ins[-1]): return False
    return all(VARIABLE.match(l) or not re.match(r"\s*jp?\s+(?:\w+,)?[(X]", l) for l in ls)

def lire(f):
    L = {}
    for x in open(f).read().split("\n"):
        n, _, b = x.strip().partition(":")
        if n: L[n] = None if not b else {i for p in b.split(",") for i in range(int(p.split("-")[0]), int(p.split("-")[-1]) + 1)}
    return L

def couper(ls, chauds):
    B = blocs(ls); sec = [k in chauds for k in range(len(B))]
    etq = {m.group(1): k for k, b in enumerate(B) for l in b for m in [re.match(r"(\w+):", l)] if m}
    fige = [{}, {}]
    for k, b in enumerate(B):
        for i, l in enumerate(b):
            m = VARIABLE.match(l)
            if not m: continue
            base = next(n.group(1) for x in reversed(b[:i]) for n in [re.match(r"\s*lda?\s+X\w\w,(L\w+)\s*(?:;.*)?$", x)] if n)
            for e in m.group(1).split(",") + [base]:
                if e in fige[1 - sec[k]]: raise ValueError("table partagee entre deux sections")
                fige[sec[k]][e] = 1
    vrai = {e: e + "r" if e in fige[1 - sec[k]] else e for e, k in etq.items()}
    out, relais, neuf = [[], []], [{}, {}], [0]
    def vers(e, s):
        if e not in etq or sec[etq[e]] == s: return vrai.get(e, e)
        if e in fige[s]: return e
        return relais[s].setdefault(e, e + "s")
    def nom_de(k):
        for e, j in etq.items():
            if j == k: return vrai[e]
        e = "L8%s%d" % (ls_nom, k); etq[e] = k; vrai[e] = e; return e
    ls_nom = next(m.group(1) for l in ls for m in [re.match(r"(\w+):", l)] if m).strip("_")
    for k in range(len(B) - 1):
        if sec[k] != sec[k + 1] and not FIN.match([l for l in B[k] if instr(l)][-1].split(";")[0]): nom_de(k + 1)
    for k, b in enumerate(B):
        s, o = sec[k], out[sec[k]]; tete = {re.match(r"(\w+):", l).group(1) for l in b if re.match(r"\w+:", l)}
        o += [vrai[e] + ":" for e, j in etq.items() if j == k and e not in tete]
        for l in b:
            m = re.match(r"(\w+):(.*)", l); n = SAUT.match(l)
            if m: o.append(vrai[m.group(1)] + ":" + m.group(2))
            elif n and n.group(3)[0] == "L" and n.group(3) in etq:
                e = n.group(3)
                if not n.group(2) and sec[etq[e]] != s: o.append("\tjp\t" + vrai[e])
                else: o.append("\tj\t" + (n.group(2) + "," if n.group(2) else "") + vers(e, s))
            else: o.append(l)
        if k + 1 < len(B) and sec[k + 1] != s and not FIN.match([l for l in b if instr(l)][-1].split(";")[0]): o.append("\tjp\t" + nom_de(k + 1))
    for s in (0, 1):
        for e, r in relais[s].items(): out[s] += [r + ":", "\tjp\t" + vrai[e]]
        for e in fige[s]:
            if sec[etq[e]] != s: out[s] += [e + ":", "\tjp\t" + vrai[e]]
    return out[1], out[0]

def finir(M, asm):
    nommer, liste = os.environ.get("V2_NOMMER"), os.environ.get("V2_CHAUD")
    if not nommer and not liste: return "\n".join(l for _, ls in M for l in ls)
    M = [(n, ["\t" + l if COL0.match(l) else l for l in ls]) for n, ls in M]
    pub = set(re.findall(r"^\s*public\s+(\w+)", asm, re.M)); noms = sorted(n for n, _ in M if n)
    h = "%05x" % (zlib.crc32(" ".join(noms).encode()) & 0xFFFFF); L = lire(liste) if liste and liste[:5] != "alea:" else {}; out = []
    nom = lambda n: n if n in pub else "_st%s_%s" % (n, h)
    if liste and liste[:5] == "alea:":
        import random
        for n, ls in M:
            if n and any(instr(l) for l in ls):
                r = random.Random(liste + n); B = blocs(([nom(n) + ":"] if nom(n) != n else []) + ls); p = r.choice([.2, .5, .8])
                if secable(ls, B): L[nom(n)] = {k for k in range(len(B)) if r.random() < p}
    ent = {}
    for n, ls in M:
        if n: c = L.get(nom(n), 0); ent[n] = c is None or bool(c) and 0 in c
    RAM, ROM = "\tf_ramc section code large align=1,1", "\tf_code section code large align=1,1"
    for n, ls in M:
        if not n: out += ls; continue
        s = nom(n); c = L.get(s, 0); f_code = any(re.match(r"\s+ret", l) for l in ls) or c != 0
        if s != n and f_code: out.append("\tpublic\t" + s); ls = [s + ":"] + ls
        if nommer == "2" and f_code:
            B = blocs(ls)
            if secable(ls, B):
                for k, b in enumerate(B):
                    if k: b.insert(0, "_bb%s_%d:" % (s, k)); out.append("\tpublic\t_bb%s_%d" % (s, k))
                ls = [l for b in B for l in b]
        if c != 0 and not FIN.match([l for l in ls if instr(l)][-1].split(";")[0]): raise ValueError("fonction sans fin : " + n)
        if c:
            B = blocs(ls); assert secable(ls, B) and max(c) < len(B), ("blocs", n)
            if len(c) < len(B):
                r, o = couper(ls, c)
                out += [RAM] + sauts(r, ent, True) + [ROM] + sauts(o, ent, False); continue
            c = None
        if liste: ls = sauts(ls, ent, ent[n])
        out += [RAM] + ls + [ROM] if c is None else ls
    return "\n".join(out)

def sauts(ls, ou, ici):
    r, fin = [], []
    for l in ls:
        m = re.match(r"(\s*)j\s+(?:(\w+),)?(_\w+)\s*(;.*)?$", l)
        if not m or m.group(3) not in ou or ou[m.group(3)] == ici: r.append(l); continue
        if not m.group(2): r.append("\tjp\t" + m.group(3)); continue
        e = "L7%s%d%d" % (m.group(3).strip("_"), len(r), ici); r.append("\tj\t%s,%s" % (m.group(2), e)); fin += [e + ":", "\tjp\t" + m.group(3)]
    return r + fin
