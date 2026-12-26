import re

XR = ("XWA", "XBC", "XDE", "XHL", "XIX", "XIY", "XIZ")
CLASSE = {"XWA": "g", "XBC": "g", "XDE": "g", "XHL": "g", "XIX": "i", "XIY": "i", "XIZ": "i"}
REG = {}
NOM = {}
SEP_OPS = re.compile(r",(?![^(]*\))")

def init(voies_x):
    if REG:
        return
    for X in XR:
        for nom, v in voies_x(X).items():
            v = frozenset(v)
            REG[nom] = (X, v)
            NOM[(X, v)] = nom

def normal(l):
    l = l.split(";")[0].strip()
    p = l.split(None, 1)
    if len(p) == 1:
        return p[0]
    return p[0] + " " + ",".join(o.strip() for o in SEP_OPS.split(p[1]))

class Liaison:
    def __init__(self):
        self.fam = []
        self.dep = []

    def f(self, X):
        if X not in self.fam:
            self.fam.append(X)
        return self.fam.index(X)

    def d(self, s):
        if s not in self.dep:
            self.dep.append(s)
        return self.dep.index(s)

def _reg_abs(nom, li):
    X, v = REG[nom]
    return "F%d.%s" % (li.f(X), "".join(str(k) for k in sorted(v)))

def _mem_abs(op, li):
    inner = op[1:-1]
    m = re.fullmatch(r"(X\w\w)([+-])(0x[0-9a-fA-F]+|\d+)", inner)
    if m and (m.group(1) in REG or m.group(1) == "XSP"):
        r = "XSP" if m.group(1) == "XSP" else _reg_abs(m.group(1), li)
        return "(%s%sD%d)" % (r, m.group(2), li.d(m.group(3)))
    m = re.fullmatch(r"(X\w\w)\+(\w+)", inner)
    if m and m.group(1) in REG and m.group(2) in REG:
        return "(%s+%s)" % (_reg_abs(m.group(1), li), _reg_abs(m.group(2), li))
    if inner in REG:
        return "(%s)" % _reg_abs(inner, li)
    if inner == "XSP":
        return "(XSP)"
    if any(c in inner for c in "+-:") and re.search(r"\bX\w\w\b", inner):
        return None
    return "(D%d)" % li.d(inner)

def abstraire(lignes, li=None):
    li = li or Liaison()
    out = []
    for l in lignes:
        l = normal(l)
        p = l.split(None, 1)
        if len(p) == 1:
            out.append(p[0])
            continue
        ops = []
        for o in SEP_OPS.split(p[1]):
            if o.startswith("("):
                a = _mem_abs(o, li)
                if a is None:
                    return None
                ops.append(a)
            elif o in REG:
                ops.append(_reg_abs(o, li))
            elif "XSP" in o:
                return None
            elif re.fullmatch(r"0x[0-9a-fA-F]+|\d+", o):
                ops.append(o)
            elif re.fullmatch(r"(X\w\w)\+(0x[0-9a-fA-F]+|\d+)", o) and o.split("+")[0] in REG:
                r, k = o.split("+")
                ops.append("%s+%s" % (_reg_abs(r, li), k))
            else:
                return None
        out.append(p[0] + " " + ",".join(ops))
    return (tuple(out), tuple(CLASSE[X] for X in li.fam)), li

def instancier(gabarit, fam, dep):
    def rf(m):
        return NOM.get((fam[int(m.group(1))], frozenset(int(c) for c in m.group(2))), "??")
    out = []
    for l in gabarit:
        l = re.sub(r"F(\d+)\.(\d+)", rf, l)
        l = re.sub(r"\bD(\d+)\b", lambda m: dep[int(m.group(1))], l)
        if "??" in l:
            return None
        out.append(l)
    return out

REGLES = {
    (('add F0.0,(XSP+D0)', 'ld (XSP+D0),F0.0'), ('g',)): [(('add (XSP+D0),F0.0',), (0,), False)],
    (('add F0.01,(XSP+D0)', 'ld (XSP+D0),F0.01'), ('g',)): [(('add (XSP+D0),F0.01',), (0,), False)],
    (('add F0.01,F1.01', 'ld F1.01,F0.01'), ('g', 'g')): [(('add F1.01,F0.01',), (0, 15), False), (('add F1.01,F0.01',), (12, 7), False), (('add F1.01,F0.01',), (12, 3), False), (('add F1.01,F0.01',), (0, 3), False)],
    (('add F0.01,F1.01', 'ld F1.01,F0.01'), ('i', 'g')): [(('add F1.01,F0.01',), (0, 15), False)],
    (('add F0.01,F1.01', 'ld F1.01,F0.01'), ('i', 'i')): [(('add F1.01,F0.01',), (12, 15), False)],
    (('add F0.0123,F1.0123', 'ld F1.0123,F0.0123'), ('g', 'g')): [(('add F1.0123,F0.0123',), (0, 15), False)],
    (('exts F0.0123', 'add F0.0123,F0.0123'), ('i',)): [(('add F0.01,F0.01',), (3,), False)],
    (('extz F0.01', 'add F0.01,F1.01'), ('g', 'g')): [(('add F0.01,F1.01',), (1, 0), False)],
    (('extz F0.01', 'cpl F0.01'), ('g',)): [(('cpl F0.0',), (13,), False)],
    (('extz F0.01', 'ld F1.01,F0.01'), ('g', 'i')): [(('ld F1.01,F0.01',), (0, 13), False), (('ld F1.01,F0.01',), (0, 1), False)],
    (('extz F0.01', 'ld F1.01,F0.01', 'ld F0.0,F1.0'), ('g', 'i')): [((), (1, 0), False)],
    (('extz F0.01', 'or F0.01,F1.01'), ('g', 'g')): [(('or F0.0,F1.0',), (1, 12), False)],
    (('extz F0.01', 'or F1.01,F0.01'), ('i', 'g')): [(('or F1.0,F0.0',), (0, 15), False), (('or F1.01,F0.01',), (0, 13), False)],
    (('extz F0.0123', 'add F0.0123,F0.0123'), ('g',)): [(('add F0.01,F0.01',), (3,), False)],
    (('ld (XSP),F0.01', 'ld F0.0,(XSP)'), ('g',)): [(('ld (XSP),F0.01',), (1,), False), (('ld (XSP),F0.01',), (15,), False)],
    (('ld (XSP+D0),F0.01', 'ld F0.0,(XSP+D0)'), ('g',)): [(('ld (XSP+D0),F0.01',), (1,), False)],
    (('ld F0.0,(D0)', 'add F0.0,F1.0', 'ld (D0),F0.0'), ('g', 'g')): [(('add (D0),F1.0',), (0, 3), False), (('add (D0),F1.0',), (0, 2), False)],
    (('ld F0.0,(D0)', 'and F0.0,F1.0'), ('g', 'g')): [(('and F1.0,(D0)',), (0, 0), True)],
    (('ld F0.0,(D0)', 'cp F0.0,F1.0'), ('g', 'g')): [(('cp (D0),F1.0',), (2, 0), True), (('cp (D0),F1.0',), (2, 3), True)],
    (('ld F0.0,(D0)', 'ld F1.0,F0.0'), ('g', 'g')): [(('ld F1.0,(D0)',), (0, 1), False)],
    (('ld F0.0,(D0)', 'sub F0.0,F1.0', 'ld (D0),F0.0'), ('g', 'g')): [(('sub (D0),F1.0',), (0, 3), False), (('sub (D0),F1.0',), (0, 2), False)],
    (('ld F0.0,(F0.0123+D0)', 'cp F0.0,F1.0'), ('g', 'g')): [(('cp (F0.0123+D0),F1.0',), (0, 0), True)],
    (('ld F0.0,(F1.0123)', 'ld F1.0,F0.0'), ('g', 'g')): [(('ld F1.0,(F1.0123)',), (0, 1), False)],
    (('ld F0.0,(F1.0123+D0)', 'cp F0.0,F2.0'), ('g', 'i', 'g')): [(('cp (F1.0123+D0),F2.0',), (0, 15, 3), True), (('cp (F1.0123+D0),F2.0',), (12, 15, 15), True), (('cp (F1.0123+D0),F2.0',), (0, 15, 0), True)],
    (('ld F0.0,(F1.0123+D0)', 'or F2.0,F0.0'), ('g', 'i', 'g')): [(('or F2.0,(F1.0123+D0)',), (0, 15, 13), False)],
    (('ld F0.0,(F1.0123+F2.01)', 'ld F2.0,F0.0'), ('g', 'g', 'g')): [(('ld F2.0,(F1.0123+F2.01)',), (0, 0, 1), False)],
    (('ld F0.0,(XSP+D0)', 'ld F1.0,F0.0'), ('g', 'g')): [(('ld F1.01,(XSP+D0)',), (0, 1), False), (('ld F1.01,(XSP+D0)',), (12, 13), False)],
    (('ld F0.0,(XSP+D0)', 'ld F1.0,F0.0'), ('g', 'i')): [(('ld F1.01,(XSP+D0)',), (0, 13), False), (('ld F1.01,(XSP+D0)',), (0, 1), False), (('ld F1.01,(XSP+D0)',), (12, 13), False), (('ld F1.01,(XSP+D0)',), (12, 13), True), (('ld F1.01,(XSP+D0)',), (0, 5), False)],
    (('ld F0.0,F0.1', 'add F0.0,(XSP+D0)', 'ld (XSP+D0),F0.0'), ('g',)): [(('add (XSP+D0),F0.1',), (0,), False)],
    (('ld F0.0,F0.1', 'ld (D0),F0.0'), ('g',)): [(('ld (D0),F0.1',), (0,), False)],
    (('ld F0.0,F1.0', 'and F0.0,F2.0'), ('g', 'g', 'g')): [(('and F2.0,F1.0',), (0, 1, 0), True)],
    (('ld F0.0,F1.0', 'extz F0.01'), ('g', 'g')): [(('ld F0.1,0x0',), (14, 1), False)],
    (('ld F0.0,F1.0', 'extz F0.01', 'ld F1.01,F0.01'), ('g', 'g')): [(('ld F1.1,0x0',), (0, 3), False)],
    (('ld F0.0,F1.0', 'extz F0.01', 'or F2.01,F0.01'), ('i', 'g', 'g')): [(('or F2.0,F1.0',), (0, 0, 15), False), (('or F2.01,F1.01',), (0, 0, 13), False)],
    (('ld F0.0,F1.0', 'ld (F2.0123),F0.0'), ('g', 'g', 'i')): [(('ld (F2.0123),F1.0',), (0, 15, 0), False)],
    (('ld F0.0,F1.0', 'ld (F2.0123+D0),F0.0'), ('g', 'g', 'g')): [(('ld (F2.0123+D0),F1.0',), (0, 15, 15), False)],
    (('ld F0.0,F1.0', 'ld (F2.0123+D0),F0.0'), ('g', 'g', 'i')): [(('ld (F2.0123+D0),F1.0',), (0, 0, 0), False), (('ld (F2.0123+D0),F1.0',), (0, 0, 15), False)],
    (('ld F0.0,F1.0', 'ld F1.0,(F2.0123+D0)', 'cp F1.0,F0.0'), ('i', 'g', 'i')): [(('cp (F2.0123+D0),F1.0',), (0, 0, 15), True)],
    (('ld F0.0,F1.0', 'ld F1.01,F0.01'), ('i', 'g')): [((), (0, 1), False)],
    (('ld F0.0,F1.0', 'ld F1.01,F0.01', 'ld (F2.0123+D0),F1.0'), ('i', 'g', 'g')): [(('ld (F2.0123+D0),F1.0',), (0, 0, 0), False)],
    (('ld F0.0,F1.0', 'ld F2.0,F0.0'), ('g', 'g', 'g')): [(('ld F2.01,F1.01',), (0, 1, 1), False)],
    (('ld F0.0,F1.0', 'ld F2.0,F0.0'), ('g', 'i', 'g')): [(('ld F2.01,F1.01',), (12, 15, 1), False), (('ld F2.01,F1.01',), (0, 15, 1), False)],
    (('ld F0.0,F1.0', 'ld F2.0,F0.0'), ('g', 'i', 'i')): [(('ld F2.01,F1.01',), (0, 15, 13), False), (('ld F2.01,F1.01',), (0, 12, 1), False), (('ld F2.01,F1.01',), (0, 15, 1), False), (('ld F2.01,F1.01',), (0, 13, 1), False)],
    (('ld F0.0,F1.0', 'ld F2.0,F0.0'), ('i', 'g', 'g')): [(('ld F2.0,F1.0',), (14, 15, 13), False)],
    (('ld F0.0,F1.0', 'ld F2.0123,(XSP+D0)', 'ld F1.0,F0.0'), ('i', 'g', 'g')): [(('ld F2.0123,(XSP+D0)',), (12, 1, 15), False)],
    (('ld F0.0,F1.0', 'ld F2.2,F0.0'), ('g', 'g', 'g')): [(('ld F2.2,F1.0',), (0, 12, 15), False)],
    (('ld F0.0,F1.0', 'ld F2.2,F0.0'), ('g', 'g', 'i')): [(('ld F2.2,F1.0',), (0, 15, 15), False), (('ld F2.23,F1.01',), (0, 0, 5), False), (('ld F2.23,F1.01',), (0, 14, 7), False)],
    (('ld F0.0,F1.0', 'ld F2.2,F0.0'), ('g', 'i', 'g')): [(('ld F2.23,F1.01',), (0, 12, 4), False)],
    (('ld F0.0,F1.0', 'ld F2.3,F0.0'), ('g', 'g', 'g')): [(('ld F2.3,F1.0',), (0, 15, 15), False)],
    (('ld F0.0,F1.0', 'or F0.0,F2.0', 'ld F1.0,F0.0'), ('g', 'i', 'g')): [(('or F1.01,F2.01',), (0, 13, 0), False)],
    (('ld F0.0,F1.1', 'ld F1.0,F0.0'), ('g', 'g')): [(('ld F1.0,F1.1',), (0, 1), False)],
    (('ld F0.0,F1.1', 'ld F1.0,F0.0', 'extz F1.01'), ('g', 'g')): [(('srl 0x8,F1.01',), (0, 3), False)],
    (('ld F0.0,F1.2', 'extz F0.01', 'ld F1.01,F0.01'), ('g', 'i')): [(('ld F1.01,F1.23',), (0, 13), False)],
    (('ld F0.0,F1.2', 'ld F2.0,F0.0'), ('g', 'g', 'i')): [(('ld F2.01,F1.23',), (2, 15, 1), False)],
    (('ld F0.0,F1.2', 'ld F2.0,F0.0'), ('g', 'i', 'i')): [(('ld F2.01,F1.23',), (0, 12, 1), False), (('ld F2.01,F1.23',), (0, 15, 13), False), (('ld F2.01,F1.23',), (0, 11, 1), False)],
    (('ld F0.01,(F0.0123)', 'cp F0.01,F1.01'), ('g', 'g')): [(('cp (F0.0123),F1.01',), (0, 15), True)],
    (('ld F0.01,(F0.0123)', 'cp F0.01,F1.01'), ('g', 'i')): [(('cp (F0.0123),F1.01',), (0, 3), True)],
    (('ld F0.01,(F1.0123)', 'cp F0.01,F2.01'), ('g', 'g', 'i')): [(('cp (F1.0123),F2.01',), (12, 15, 15), True)],
    (('ld F0.01,(F1.0123)', 'cp F0.01,F2.01'), ('g', 'i', 'g')): [(('cp (F1.0123),F2.01',), (0, 15, 0), True)],
    (('ld F0.01,(F1.0123)', 'ld F2.01,F0.01'), ('g', 'i', 'g')): [(('ld F2.01,(F1.0123)',), (0, 15, 3), False)],
    (('ld F0.01,(F1.0123)', 'ld F2.01,F0.01'), ('i', 'g', 'g')): [(('ld F2.01,(F1.0123)',), (0, 15, 3), False), (('ld F2.01,(F1.0123)',), (0, 0, 1), False)],
    (('ld F0.01,(F1.0123+D0)', 'cp F0.01,F2.01'), ('g', 'i', 'g')): [(('cp (F1.0123+D0),F2.01',), (0, 0, 0), True)],
    (('ld F0.01,(F1.0123+F0.01)', 'cp F0.01,F2.01'), ('g', 'i', 'g')): [(('cp (F1.0123+F0.01),F2.01',), (0, 0, 0), True)],
    (('ld F0.01,(XSP)', 'cp F0.01,F1.01'), ('g', 'g')): [(('cp (XSP),F1.01',), (0, 14), True), (('cp (XSP),F1.01',), (0, 0), True), (('cp (XSP),F1.01',), (0, 12), True)],
    (('ld F0.01,(XSP)', 'cp F0.01,F1.01'), ('g', 'i')): [(('cp (XSP),F1.01',), (0, 0), True)],
    (('ld F0.01,(XSP+D0)', 'add F1.01,F0.01'), ('g', 'g')): [(('add F1.01,(XSP+D0)',), (12, 3), False), (('add F1.01,(XSP+D0)',), (0, 15), False)],
    (('ld F0.01,(XSP+D0)', 'cp F0.01,F1.01'), ('g', 'g')): [(('cp (XSP+D0),F1.01',), (0, 14), True), (('cp (XSP+D0),F1.01',), (0, 0), True), (('cp (XSP+D0),F1.01',), (0, 12), True), (('cp (XSP+D0),F1.01',), (0, 3), True)],
    (('ld F0.01,(XSP+D0)', 'ld F1.01,F0.01'), ('g', 'g')): [(('ld F1.01,(XSP+D0)',), (12, 15), False)],
    (('ld F0.01,(XSP+D0)', 'sub F0.01,F1.01', 'ld (XSP+D0),F0.01'), ('g', 'g')): [(('sub (XSP+D0),F1.01',), (0, 15), False)],
    (('ld F0.01,(XSP+D0)', 'sub F1.01,F0.01'), ('g', 'g')): [(('sub F1.01,(XSP+D0)',), (0, 3), False)],
    (('ld F0.01,F0.23', 'neg F0.01', 'ld F0.23,F0.01'), ('g',)): [(('neg F0.23',), (12,), True)],
    (('ld F0.01,F1.01', 'add F0.01,(XSP+D0)', 'ld (XSP+D0),F0.01'), ('g', 'g')): [(('add (XSP+D0),F1.01',), (0, 15), False)],
    (('ld F0.01,F1.01', 'add F0.01,F2.01', 'ld F2.01,F0.01'), ('g', 'g', 'g')): [(('add F2.01,F1.01',), (0, 0, 15), False)],
    (('ld F0.01,F1.01', 'add F2.01,F0.01'), ('g', 'g', 'g')): [(('add F2.01,F1.01',), (12, 0, 3), False)],
    (('ld F0.01,F1.01', 'cp F0.01,(F2.0123)'), ('g', 'g', 'g')): [(('cp F1.01,(F2.0123)',), (0, 15, 0), True), (('cp F1.01,(F2.0123)',), (0, 3, 15), True)],
    (('ld F0.01,F1.01', 'cp F0.01,(XSP+D0)'), ('g', 'g')): [(('cp F1.01,(XSP+D0)',), (12, 15), True)],
    (('ld F0.01,F1.01', 'extz F0.0123', 'ld F1.0123,F0.0123'), ('g', 'g')): [(('extz F1.0123',), (0, 15), False)],
    (('ld F0.01,F1.01', 'extz F2.01', 'ld F1.01,F0.01'), ('g', 'g', 'g')): [(('ld F2.1,0x0',), (4, 1, 15), False)],
    (('ld F0.01,F1.01', 'extz F2.01', 'ld F1.01,F0.01'), ('g', 'g', 'i')): [(('extz F2.01',), (0, 1, 3), False)],
    (('ld F0.01,F1.01', 'ld (D0),F0.0'), ('g', 'g')): [(('ld (D0),F1.0',), (0, 14), False)],
    (('ld F0.01,F1.01', 'ld (F2.0123),F0.0'), ('g', 'g', 'g')): [(('ld (F2.0123),F1.0',), (0, 12, 15), False), (('ld (F2.0123),F1.0',), (0, 0, 0), False), (('ld (F2.0123),F1.0',), (0, 14, 0), False), (('ld (F2.0123),F1.0',), (0, 12, 2), False), (('ld (F2.0123),F1.0',), (0, 3, 15), False)],
    (('ld F0.01,F1.01', 'ld (F2.0123),F0.0'), ('g', 'g', 'i')): [(('ld (F2.0123),F1.0',), (0, 15, 15), False), (('ld (F2.0123),F1.0',), (0, 3, 15), False), (('ld (F2.0123),F1.0',), (0, 14, 0), False)],
    (('ld F0.01,F1.01', 'ld (F2.0123+D0),F0.0'), ('g', 'g', 'i')): [(('ld (F2.0123+D0),F1.0',), (0, 14, 15), False), (('ld (F2.0123+D0),F1.0',), (0, 12, 15), False)],
    (('ld F0.01,F1.01', 'ld (XSP+D0),F0.01'), ('g', 'g')): [(('ld (XSP+D0),F1.01',), (0, 0), False)],
    (('ld F0.01,F1.01', 'ld F0.0,F1.0'), ('g', 'g')): [(('ld F0.01,F1.01',), (15, 0), False)],
    (('ld F0.01,F1.01', 'ld F1.0,(D0)', 'and F1.0,F0.0'), ('g', 'g')): [(('and F1.0,(D0)',), (0, 0), True)],
    (('ld F0.01,F1.01', 'ld F1.0,F0.0'), ('g', 'g')): [((), (0, 15), False), (('ld F0.0,F1.0',), (1, 13), False), (('ld F0.0,F1.0',), (1, 15), False), (('ld F0.0,F1.0',), (1, 1), False), ((), (12, 1), False), ((), (0, 13), False)],
    (('ld F0.01,F1.01', 'ld F1.0,F0.0'), ('i', 'g')): [((), (0, 1), False)],
    (('ld F0.01,F1.01', 'ld F1.0,F0.0', 'extz F1.01'), ('g', 'g')): [(('ld F1.1,0x0',), (0, 15), False)],
    (('ld F0.01,F1.01', 'ld F1.0,F0.0', 'extz F1.01'), ('i', 'g')): [(('ld F1.1,0x0',), (0, 3), False)],
    (('ld F0.01,F1.01', 'ld F1.0,F0.0', 'ld (F2.0123),F0.0'), ('g', 'g', 'g')): [(('ld (F2.0123),F1.0',), (0, 15, 0), False)],
    (('ld F0.01,F1.01', 'ld F1.0,F0.0', 'ld (F2.0123),F0.0'), ('g', 'g', 'i')): [(('ld (F2.0123),F1.0',), (0, 15, 0), False)],
    (('ld F0.01,F1.01', 'ld F1.0,F0.0', 'ld F2.2,F1.0'), ('g', 'g', 'g')): [(('ld F2.2,F1.0',), (12, 0, 15), False)],
    (('ld F0.01,F1.01', 'ld F1.0,F2.0', 'and F1.0,F0.0'), ('g', 'g', 'g')): [(('and F1.0,F2.0',), (0, 0, 1), True)],
    (('ld F0.01,F1.01', 'ld F1.01,(D0)', 'add F1.01,F0.01'), ('g', 'g')): [(('add F1.01,(D0)',), (0, 3), False)],
    (('ld F0.01,F1.01', 'ld F1.01,(XSP+D0)', 'add F1.01,F0.01'), ('i', 'g')): [(('add F1.01,(XSP+D0)',), (0, 3), False)],
    (('ld F0.01,F1.01', 'ld F1.01,F2.01', 'add F1.01,F0.01'), ('g', 'g', 'i')): [(('add F1.01,F2.01',), (0, 3, 15), False)],
    (('ld F0.01,F1.01', 'ld F1.23,F0.01'), ('g', 'g')): [(('ld F1.23,F1.01',), (0, 15), False)],
    (('ld F0.01,F1.01', 'ld F2.0,(F3.0123+D0)', 'cp F2.0,F0.0'), ('i', 'g', 'g', 'i')): [(('cp (F3.0123+D0),F1.0',), (0, 15, 0, 15), True)],
    (('ld F0.01,F1.01', 'ld F2.0,F0.0'), ('g', 'g', 'g')): [(('ld F2.01,F1.01',), (0, 15, 1), True), (('ld F2.01,F1.01',), (0, 0, 13), False)],
    (('ld F0.01,F1.01', 'ld F2.0,F0.0'), ('g', 'g', 'i')): [(('ld F2.01,F1.01',), (0, 15, 1), False), (('ld F2.0,F1.0',), (0, 15, 15), False)],
    (('ld F0.01,F1.01', 'ld F2.0,F0.0'), ('g', 'i', 'g')): [(('ld F2.01,F1.01',), (0, 15, 1), False), (('ld F2.01,F1.01',), (0, 0, 1), False), (('ld F2.0,F1.0',), (0, 15, 15), False)],
    (('ld F0.01,F1.01', 'ld F2.0,F0.0'), ('g', 'i', 'i')): [(('ld F2.01,F1.01',), (0, 15, 13), False)],
    (('ld F0.01,F1.01', 'ld F2.01,(XSP+D0)', 'ld F1.01,F0.01'), ('g', 'g', 'g')): [(('ld F2.01,(XSP+D0)',), (12, 3, 3), False)],
    (('ld F0.01,F1.01', 'ld F2.23,F0.01'), ('g', 'g', 'g')): [(('ld F2.23,F1.01',), (0, 1, 15), False), (('ld F2.23,F1.01',), (0, 0, 15), False)],
    (('ld F0.01,F1.01', 'ld F2.23,F0.01'), ('g', 'i', 'g')): [(('ld F2.23,F1.01',), (0, 0, 12), False)],
    (('ld F0.01,F1.01', 'or F0.01,F2.01', 'ld F1.01,F0.01'), ('g', 'g', 'i')): [(('or F1.01,F2.01',), (12, 15, 15), False)],
    (('ld F0.01,F1.23', 'add F0.01,F2.01', 'ld F2.01,F0.01'), ('g', 'g', 'g')): [(('add F2.01,F1.23',), (12, 12, 7), False)],
    (('ld F0.01,F1.23', 'ld F1.01,F0.01'), ('g', 'g')): [(('ld F1.01,F1.23',), (12, 3), True), (('ld F1.01,F1.23',), (0, 15), False)],
    (('ld F0.01,F1.23', 'ld F2.01,F0.01'), ('g', 'g', 'g')): [(('ld F2.01,F1.23',), (0, 0, 15), False)],
    (('ld F0.0123,(XSP+D0)', 'cp F0.0123,F1.0123'), ('g', 'g')): [(('cp (XSP+D0),F1.0123',), (0, 15), True)],
    (('ld F0.0123,(XSP+D0)', 'ld F1.01,F0.01'), ('g', 'g')): [(('ld F1.01,(XSP+D0)',), (0, 3), False)],
    (('ld F0.0123,F1.0123', 'add F0.0123,F2.0123', 'ld F1.0123,F0.0123'), ('g', 'g', 'g')): [(('add F1.0123,F2.0123',), (0, 15, 15), False)],
    (('ld F0.0123,F1.0123', 'cp F0.0123,(F2.0123+D0)'), ('g', 'i', 'i')): [(('cp F1.0123,(F2.0123+D0)',), (0, 15, 15), True), (('cp F1.0123,(F2.0123+D0)',), (0, 15, 0), True)],
    (('ld F0.0123,F1.0123', 'cp F0.0123,(XSP+D0)'), ('g', 'g')): [(('cp F1.0123,(XSP+D0)',), (0, 15), True)],
    (('ld F0.0123,F1.0123', 'cp F0.0123,(XSP+D0)'), ('i', 'g')): [(('cp F1.0123,(XSP+D0)',), (0, 15), True)],
    (('ld F0.0123,F1.0123', 'ld (F2.0123+D0),F0.0123'), ('g', 'g', 'g')): [(('ld (F2.0123+D0),F1.0123',), (0, 3, 15), False)],
    (('ld F0.0123,F1.0123', 'or F0.0123,F0.0123'), ('g', 'g')): [(('or F1.0123,F1.0123',), (0, 15), True)],
    (('ld F0.23,F1.01', 'ld F1.01,(XSP+D0)', 'add F1.01,F0.23'), ('g', 'i')): [(('add F1.01,(XSP+D0)',), (3, 3), False)],
    (('ld F0.23,F1.01', 'ld F1.01,F0.23'), ('i', 'g')): [(('ld F0.23,F1.01',), (15, 3), False)],
    (('ld F0.23,F1.01', 'ld F1.01,F2.01', 'add F1.01,F0.23'), ('g', 'g', 'i')): [(('add F1.01,F2.01',), (1, 3, 15), False)],
    (('neg F0.01', 'ld F1.01,F0.01', 'ld F0.0,F1.0'), ('g', 'g')): [(('neg F0.01',), (15, 0), False)],
    (('or F0.0,F1.0', 'ld F2.0,F0.0', 'ld F0.01,F2.01'), ('g', 'g', 'i')): [(('or F0.0,F1.0',), (1, 0, 0), False)],
    (('or F0.01,F1.01', 'ld F1.01,F0.01'), ('g', 'g')): [(('or F1.01,F0.01',), (0, 15), False)],
}
