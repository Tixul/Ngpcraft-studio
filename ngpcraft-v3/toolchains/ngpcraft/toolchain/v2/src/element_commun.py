import copy
import os as _os

from cfg import build_cfg
from tac_parser import Call, InlineAsm, LocalDecl, OperandKind, Quad, parse_operand

_COMPARAISONS = {"==", "!=", "<", "<=", ">", ">="}

def _genv(cle, defaut=None):
    return _os.environ.get(cle, defaut)

def _ecrit(it):
    if isinstance(it, Quad):
        if it.op == "=" or (it.op.endswith("=") and it.op not in _COMPARAISONS):
            return it.a1.raw if it.a1 is not None else None
        return it.re.raw if it.re is not None else None
    if isinstance(it, Call) and it.result is not None:
        return it.result.raw
    return None

def _ecrits(it):
    n = set()
    if isinstance(it, Quad):
        for o in (it.a1 if (it.op == "=" or (it.op.endswith("=") and it.op not in _COMPARAISONS)) else None,
                  it.re):
            if o is not None and o.kind in (OperandKind.LOCAL, OperandKind.PARAM, OperandKind.TEMP):
                n.add(o.raw)
    elif isinstance(it, Call) and it.result is not None:
        n.add(it.result.raw)
    return n

def _lus_noms(it):
    noms = []
    ops = []
    if isinstance(it, Quad):
        if it.op == "=":
            ops = [it.a2] + [o for o in (it.a1, it.re) if o is not None and o.kind == OperandKind.DEREF]
        else:
            ops = [it.a1, it.a2] + ([it.re] if it.re is not None and it.re.kind == OperandKind.DEREF else [])
    else:
        for att in ("cond", "arg", "callee"):
            o = getattr(it, att, None)
            if o is not None:
                ops.append(o)
    for o in ops:
        if o is None:
            continue
        if o.kind == OperandKind.TEMP:
            noms.append(o.raw)
        b = getattr(o, "base", None)
        if b is not None:
            noms.append(b.raw)
    return noms

def element_commun_fonction(fn):
    body = list(fn.body)
    if any(isinstance(it, InlineAsm) for it in body):
        return fn
    coupe_appel = not _genv("V2_ELEMENT_COMMUN_TRAVERSE_APPEL")
    seuil = int(_genv("V2_ELEMENT_COMMUN_SEUIL", "2"))
    adresse_prise = set()
    for it in body:
        if isinstance(it, Quad) and it.op == "ADDR" and it.a1 is not None \
                and it.a1.kind in (OperandKind.LOCAL, OperandKind.PARAM):
            adresse_prise.add(it.a1.raw)
    defs, usages = {}, {}
    for k, it in enumerate(body):
        for nm in _ecrits(it):
            defs.setdefault(nm, []).append(k)
        for nm in _lus_noms(it):
            usages.setdefault(nm, []).append(k)

    def _def1(o):
        if o is None or o.kind != OperandKind.TEMP:
            return None
        d = defs.get(o.raw, [])
        u = usages.get(o.raw, [])
        if len(d) != 1 or len(u) != 1:
            return None
        return d[0]

    cands = {}
    for p, it in enumerate(body):
        if not (isinstance(it, Quad) and it.op == "+" and it.re is not None
                and it.re.kind == OperandKind.TEMP and len(defs.get(it.re.raw, [])) == 1):
            continue
        for oa, ox in ((it.a1, it.a2), (it.a2, it.a1)):
            pa, px = _def1(oa), _def1(ox)
            if pa is None or px is None or not (pa < p and px < p):
                continue
            qa, qx = body[pa], body[px]
            if not (isinstance(qa, Quad) and qa.op == "ADDR" and qa.a1 is not None
                    and qa.a1.kind == OperandKind.SYMBOL):
                continue
            chaine, ech = [px], None
            if isinstance(qx, Quad) and qx.op in ("*", "<<") and qx.a2 is not None \
                    and qx.a2.kind in (OperandKind.IMM_RAW, OperandKind.IMM_U) and qx.a1 is not None:
                ech = (qx.op, qx.a2.raw, fn.temps.get(qx.re.index))
                pc = _def1(qx.a1)
                if pc is None or pc > px:
                    continue
                chaine.append(pc)
                qx = body[pc]
            if not (isinstance(qx, Quad) and qx.op == "=" and qx.a2 is not None
                    and qx.a2.kind in (OperandKind.LOCAL, OperandKind.PARAM) and qx.a1 is not None
                    and qx.a1.kind == OperandKind.TEMP and qx.a2.raw not in adresse_prise):
                continue
            ind = qx.a2.raw
            debut = min(chaine + [pa])
            if any(ind in _ecrits(body[m]) for m in range(debut, p)):
                continue
            cle = (qa.a1.raw, ind, fn.temps.get(qx.a1.index), ech, fn.temps.get(qa.re.index),
                   fn.temps.get(it.re.index), oa is it.a1)
            cands.setdefault(cle, []).append((p, sorted(chaine + [pa])))
            break
    cles = [c for c, l in cands.items() if len(l) >= seuil]
    if not cles:
        return fn
    cfg = build_cfg(fn)
    pos_de = {id(it): k for k, it in enumerate(body)}
    blocs = [[pos_de[id(it)] for it in b.items if id(it) in pos_de] for b in cfg.blocks]
    retenues = {}
    for cle in cles:
        ind = cle[1]
        gen_pos = {p for (p, _c) in cands[cle]}
        n = len(blocs)
        HAUT = "haut"
        out = [HAUT] * n
        entree = [None] * n

        def _parcours(b, v, note=None):
            for k in blocs[b]:
                if k in gen_pos:
                    if note is not None:
                        note[k] = v
                    if not v:
                        v = frozenset((k,))
                it = body[k]
                if ind in _ecrits(it) or (coupe_appel and isinstance(it, Call)):
                    v = None
            return v

        change = True
        while change:
            change = False
            for b in range(n):
                preds = cfg.blocks[b].pred
                if b == 0 or not preds:
                    v_in = None
                else:
                    vs = [out[q] for q in preds if out[q] is not HAUT]
                    v_in = None if (not vs or any(v is None for v in vs)) else frozenset().union(*vs)
                entree[b] = v_in
                v = _parcours(b, v_in)
                if v != out[b]:
                    out[b] = v
                    change = True
        dispo = {}
        for b in range(n):
            _parcours(b, entree[b], dispo)
        dispo = {k: v for k, v in dispo.items() if v}
        if dispo:
            retenues[cle] = dispo
    if not retenues:
        return fn
    f2 = copy.copy(fn)
    f2.locals = list(fn.locals)
    f2.temps = dict(fn.temps)
    n_local = max([l.index for l in f2.locals] + [0])
    n_temp = max(list(f2.temps) + [0])

    def _neuf_temp(typ):
        nonlocal n_temp
        n_temp += 1
        f2.temps[n_temp] = typ
        return parse_operand(f"T{n_temp}")

    remplace, supprime, tete = {}, set(), {}
    for cle, dispo in retenues.items():
        typ_p = cle[5]
        parent = {}

        def _racine(x):
            while parent.get(x, x) != x:
                x = parent[x]
            return x
        for p, gens in dispo.items():
            gs = sorted(gens)
            for g in gs[1:]:
                parent[_racine(g)] = _racine(gs[0])
        lecteurs = set(dispo)
        toile_loc = {}
        actifs = {g for gens in dispo.values() for g in gens}
        for (p, chaine) in cands[cle]:
            if p not in lecteurs and p not in actifs:
                continue
            r = _racine(next(iter(dispo[p])) if p in lecteurs else p)
            if r not in toile_loc:
                n_local += 1
                f2.locals.append(LocalDecl(n_local, f"__ec{n_local}", typ_p, 1, 1))
                toile_loc[r] = parse_operand(f"I{n_local}")
            loc = toile_loc[r]
            q = body[p]
            remplace[p] = Quad("=", copy.copy(q.re), loc, copy.copy(q.re), q.line)
            supprime.update(chaine)
            if p in lecteurs:
                continue
            h = min(chaine)
            while h > 0:
                pr = body[h - 1]
                if not isinstance(pr, Quad) or (h - 1) in remplace or (h - 1) in supprime:
                    break
                ecr = _ecrits(pr)
                if not ecr or any(not nm.startswith("T") for nm in ecr) \
                        or (pr.op not in ("=",) and pr.re is not None and pr.re.kind == OperandKind.DEREF) \
                        or (pr.op == "=" and pr.a1 is not None and pr.a1.kind == OperandKind.DEREF):
                    break
                h -= 1
            neuf, ren = [], {}
            for m in chaine:
                it = body[m]
                tn = _neuf_temp(fn.temps.get(it.re.index))
                ren[it.re.raw] = tn
                a1 = ren.get(it.a1.raw, it.a1) if it.a1 is not None else None
                a2 = ren.get(it.a2.raw, it.a2) if it.a2 is not None else None
                re = tn
                if it.op == "=":
                    a1 = tn
                neuf.append(Quad(it.op, a1, a2, re, it.line))
            tp = _neuf_temp(typ_p)
            neuf.append(Quad("+", ren.get(q.a1.raw, q.a1), ren.get(q.a2.raw, q.a2), tp, q.line))
            neuf.append(Quad("=", loc, copy.copy(tp), _neuf_temp(typ_p), q.line))
            tete.setdefault(h, []).extend(neuf)
    out_body = []
    for k, it in enumerate(body):
        out_body.extend(tete.get(k, ()))
        if k in supprime:
            continue
        out_body.append(remplace.get(k, it))
    f2.body = out_body
    return f2
