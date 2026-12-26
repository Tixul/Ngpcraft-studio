import copy

from cfg import build_cfg
from element_commun import _ecrits, _genv, _lus_noms
from tac_parser import Call, InlineAsm, LocalDecl, OperandKind, Quad, parse_operand

_IMM = (OperandKind.IMM_RAW, OperandKind.IMM_U, OperandKind.IMM_LU, OperandKind.IMM_L)

def indice_commun_fonction(fn, taille_type, max_cles=None):
    body = list(fn.body)
    if any(isinstance(it, InlineAsm) for it in body):
        return fn
    coupe_appel = not _genv("V2_INDICE_COMMUN_TRAVERSE_APPEL")
    adresse_prise = {it.a1.raw for it in body if isinstance(it, Quad) and it.op == "ADDR" and it.a1 is not None
                     and it.a1.kind in (OperandKind.LOCAL, OperandKind.PARAM)}
    defs, usages = {}, {}
    for k, it in enumerate(body):
        for nm in _ecrits(it):
            defs.setdefault(nm, []).append(k)
        for nm in _lus_noms(it):
            usages.setdefault(nm, []).append(k)
    cands = {}
    for p, it in enumerate(body):
        if not isinstance(it, Quad) or it.re is None or it.re.kind != OperandKind.TEMP \
                or len(defs.get(it.re.raw, [])) != 1 or taille_type(fn.temps.get(it.re.index)) != 4:
            continue
        if not (it.op in ("*", "<<") and it.a2 is not None and it.a2.kind in _IMM and it.a1 is not None
                and it.a1.kind == OperandKind.TEMP):
            continue
        d, u = defs.get(it.a1.raw, []), usages.get(it.a1.raw, [])
        if len(d) != 1 or len(u) != 1 or d[0] > p:
            continue
        c = body[d[0]]
        if not (isinstance(c, Quad) and c.op == "=" and c.a1 is not None and c.a1.kind == OperandKind.TEMP
                and c.a2 is not None and c.a2.kind in (OperandKind.LOCAL, OperandKind.PARAM)
                and c.a2.raw not in adresse_prise and taille_type(fn.temps.get(c.a1.index)) == 4):
            continue
        ind = c.a2.raw
        if any(ind in _ecrits(body[m]) or not isinstance(body[m], Quad) for m in range(d[0], p)):
            continue
        us = usages.get(it.re.raw, [])
        if len(us) != 1 or us[0] < p:
            continue
        w = body[us[0]]
        if not (isinstance(w, Quad) and w.op == "+" and w.re is not None and w.re.kind == OperandKind.TEMP
                and sum(1 for o in (w.a1, w.a2) if o is not None and o.kind == OperandKind.TEMP
                        and o.raw == it.re.raw) == 1):
            continue
        if any(ind in _ecrits(body[m]) or not isinstance(body[m], Quad) for m in range(p, us[0])):
            continue
        cle = (ind, fn.temps.get(c.a1.index), fn.temps.get(it.re.index), it.op, it.a2.raw)
        cands.setdefault(cle, []).append((p, [d[0], p], us[0]))
    seuil = int(_genv("V2_INDICE_COMMUN_SEUIL", "2"))
    cles = [c for c, l in cands.items() if len(l) >= seuil]
    if not cles:
        return fn
    cfg = build_cfg(fn)
    pos_de = {id(it): k for k, it in enumerate(body)}
    blocs = [[pos_de[id(it)] for it in b.items if id(it) in pos_de] for b in cfg.blocks]
    n = len(blocs)
    retenues = {}
    for cle in cles:
        ind, gen_pos = cle[0], {c[0] for c in cands[cle]}
        HAUT = "haut"
        out, entree = [HAUT] * n, [None] * n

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
    if max_cles is not None and len(retenues) > max_cles:
        retenues = dict(sorted(retenues.items(), key=lambda kv: -len(kv[1]))[:max_cles])
    if not retenues:
        return fn
    f2 = copy.copy(fn)
    f2._n_indices_communs = len(retenues)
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
        parent = {}

        def _racine(x):
            while parent.get(x, x) != x:
                x = parent[x]
            return x
        for gens in dispo.values():
            gs = sorted(gens)
            for g in gs[1:]:
                parent[_racine(g)] = _racine(gs[0])
        actifs = {g for gens in dispo.values() for g in gens}
        toile = {}
        for (p, chaine, pu) in cands[cle]:
            if p not in dispo and p not in actifs:
                continue
            r = _racine(next(iter(dispo[p])) if p in dispo else p)
            if r not in toile:
                n_local += 1
                f2.locals.append(LocalDecl(n_local, f"__ie{n_local}", cle[2], 1, 1))
                toile[r] = parse_operand(f"I{n_local}")
            loc = toile[r]
            ts = body[p].re.raw
            w = remplace.get(pu, body[pu])
            a1 = loc if w.a1 is not None and w.a1.kind == OperandKind.TEMP and w.a1.raw == ts else w.a1
            a2 = loc if w.a2 is not None and w.a2.kind == OperandKind.TEMP and w.a2.raw == ts else w.a2
            remplace[pu] = Quad(w.op, a1, a2, w.re, w.line)
            supprime.update(chaine)
            if p in dispo:
                continue
            h = chaine[0]
            while h > 0:
                pr = body[h - 1]
                if not isinstance(pr, Quad):
                    break
                ecr = _ecrits(pr)
                if not ecr or any(not nm.startswith("T") for nm in ecr) \
                        or (pr.re is not None and pr.re.kind == OperandKind.DEREF) \
                        or (pr.op == "=" and pr.a1 is not None and pr.a1.kind == OperandKind.DEREF):
                    break
                h -= 1
            c, q = body[chaine[0]], body[p]
            t1, t2 = _neuf_temp(cle[1]), _neuf_temp(cle[2])
            tete.setdefault(h, []).extend([
                Quad("=", t1, c.a2, copy.copy(t1), c.line),
                Quad(q.op, copy.copy(t1), q.a2, t2, q.line),
                Quad("=", loc, copy.copy(t2), _neuf_temp(cle[2]), q.line)])
    neuf = []
    for k, it in enumerate(body):
        neuf.extend(tete.get(k, ()))
        if k not in supprime:
            neuf.append(remplace.get(k, it))
    f2.body = neuf
    return f2
