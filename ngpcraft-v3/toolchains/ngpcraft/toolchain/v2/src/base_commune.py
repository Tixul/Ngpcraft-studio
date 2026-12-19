import copy
import os as _os

def _genv(cle, defaut=None):
    return _os.environ.get(cle, defaut)

from cfg import build_cfg
from tac_parser import Call, LocalDecl, Operand, OperandKind, Quad, parse_operand

SEUIL = 2

def _dominateurs(cfg):
    n = len(cfg.blocks)
    dom = [set(range(n)) for _ in range(n)]
    if n:
        dom[0] = {0}
    change = True
    while change:
        change = False
        for b in cfg.blocks[1:]:
            preds = [dom[p] for p in b.pred]
            nv = (set.intersection(*preds) if preds else set()) | {b.bid}
            if nv != dom[b.bid]:
                dom[b.bid] = nv
                change = True
    return dom

def _nb_definitions(body):
    defs = {}
    for it in body:
        d = None
        if isinstance(it, Quad):
            d = it.a1 if it.op == "=" else it.re
        elif isinstance(it, Call):
            d = it.result
        if isinstance(d, Operand) and d.kind == OperandKind.TEMP:
            defs[d.raw] = defs.get(d.raw, 0) + 1
    return defs

def base_commune_fonction(fn):
    if _genv("V2_ELEMENT_COMMUN") and not _genv("V2_NO_ELEMENT_COMMUN"):
        from element_commun import element_commun_fonction
        fn = element_commun_fonction(fn)
    f2 = copy.copy(fn)
    body = list(fn.body)
    cfg = build_cfg(fn)
    bloc_de = {id(it): b.bid for b in cfg.blocks for it in b.items}
    dom = _dominateurs(cfg)
    defs = _nb_definitions(body)
    racines = {}
    dernier_appel = -1
    for j, it in enumerate(body):
        if isinstance(it, Call):
            dernier_appel = j
            continue
        if not (isinstance(it, Quad) and it.op == "ADDR" and it.a1 is not None
                and it.a1.kind == OperandKind.SYMBOL and it.re is not None
                and it.re.kind == OperandKind.TEMP and defs.get(it.re.raw) == 1):
            continue
        bj = bloc_de.get(id(it))
        if bj is None:
            continue
        cles = racines.setdefault(it.a1.raw, [])
        r = next((x for x in reversed(cles) if x[0] > dernier_appel and x[1] in dom[bj]), None)
        if r is None:
            cles.append((j, bj, it.re, []))
        else:
            r[3].append(j)
    retenues = [r for cles in racines.values() for r in cles if len(r[3]) >= SEUIL]
    if not retenues:
        f2.body = body
        return f2
    f2.locals = list(fn.locals)
    f2.temps = dict(fn.temps)
    n_local = max([l.index for l in f2.locals] + [0])
    n_temp = max(list(f2.temps) + [0])
    apres, remplace = {}, {}
    for (i, _b, t, domines) in retenues:
        typ = f2.temps.get(int(t.raw[1:]))
        n_local += 1
        f2.locals.append(LocalDecl(n_local, f"__bc{n_local}", typ, 1, 1))
        loc = f"I{n_local}"
        n_temp += 1
        f2.temps[n_temp] = typ
        apres[i] = Quad("=", parse_operand(loc), copy.copy(t), parse_operand(f"T{n_temp}"), body[i].line)
        for j in domines:
            q = body[j]
            remplace[j] = Quad("=", copy.copy(q.re), parse_operand(loc), copy.copy(q.re), q.line)
    usages = {}
    for k, it in enumerate(body):
        for o in _lus(it):
            usages.setdefault(o, []).append(k)
    supprime = set()
    for (i, _b, tr, _d) in retenues:
        u = usages.get(tr.raw, [])
        if len(u) == 1 and u[0] not in remplace:
            c = body[u[0]]
            if isinstance(c, Quad) and c.op == "=" and c.a2 is not None and c.a2.raw == tr.raw \
                    and c.a1 is not None and c.a1.kind == OperandKind.TEMP and defs.get(c.a1.raw) == 1:
                remplace[u[0]] = Quad("=", copy.copy(c.a1), apres[i].a1, copy.copy(c.a1), c.line)
    for j, q in list(remplace.items()):
        if not (q.op == "=" and q.a1 is not None and q.re is not None and q.a1.raw == q.re.raw):
            continue
        u = usages.get(q.re.raw, [])
        if len(u) == 1:
            c = remplace.get(u[0], body[u[0]])
            if isinstance(c, Quad) and c.op == "=" and c.a2 is not None and c.a2.raw == q.re.raw \
                    and c.a1 is not None and c.a1.kind == OperandKind.TEMP and defs.get(c.a1.raw) == 1:
                remplace[u[0]] = Quad("=", copy.copy(c.a1), q.a2, copy.copy(c.a1), c.line)
                supprime.add(j)
    for k, c in list(remplace.items()):
        if k in supprime or not (isinstance(c, Quad) and c.op == "=" and c.a2 is not None
                                 and c.a2.kind == OperandKind.LOCAL and c.a1.kind == OperandKind.TEMP
                                 and defs.get(c.a1.raw) == 1):
            continue
        tk = c.a1.raw
        sites = [m for m in usages.get(tk, [])]
        ok = bool(sites)
        for m in sites:
            it = remplace.get(m, body[m])
            if not isinstance(it, Quad) or it.op in ("=",) or m in supprime:
                ok = False
                break
            if any(o is not None and o.kind == OperandKind.DEREF and o.base is not None and o.base.raw == tk
                   for o in (it.a1, it.a2, it.re)):
                ok = False
                break
            if not any(o is not None and o.kind == OperandKind.TEMP and o.raw == tk for o in (it.a1, it.a2)):
                ok = False
                break
        if not ok:
            continue
        for m in sites:
            it = remplace.get(m, body[m])
            a1 = c.a2 if (it.a1 is not None and it.a1.kind == OperandKind.TEMP and it.a1.raw == tk) else it.a1
            a2 = c.a2 if (it.a2 is not None and it.a2.kind == OperandKind.TEMP and it.a2.raw == tk) else it.a2
            remplace[m] = Quad(it.op, a1, a2, it.re, it.line)
        supprime.add(k)
    tete = {}
    if not _genv("V2_NO_BASE_COMMUNE_TETE"):
        for (i, _b, _t, _d) in retenues:
            h = i
            while h > 0:
                pr = body[h - 1]
                if not isinstance(pr, Quad) or (h - 1) in remplace or (h - 1) in supprime:
                    break
                dst = pr.a1 if pr.op == "=" else pr.re
                if dst is None or dst.kind != OperandKind.TEMP:
                    break
                h -= 1
            if h < i:
                if _genv("V2_NO_BASE_COMMUNE_RACINE_COURTE"):
                    tete.setdefault(h, []).extend([body[i], apres.pop(i)])
                    supprime.add(i)
                    continue
                q, ap = body[i], apres.pop(i)
                tr = q.re.raw
                n_temp += 1
                f2.temps[n_temp] = f2.temps.get(int(tr[1:]))
                tn = parse_operand(f"T{n_temp}")
                tete.setdefault(h, []).extend([Quad(q.op, q.a1, q.a2, tn, q.line),
                                               Quad("=", ap.a1, copy.copy(tn), ap.re, ap.line)])
                lect = [m for m in usages.get(tr, []) if m != i and m not in supprime]
                subst = {}
                for m in lect:
                    it = remplace.get(m, body[m])
                    if not isinstance(it, Quad) or it.op == "=" or any(
                            o is not None and o.kind == OperandKind.DEREF and o.base is not None
                            and o.base.raw == tr for o in (it.a1, it.a2, it.re)) or not any(
                            o is not None and o.kind == OperandKind.TEMP and o.raw == tr for o in (it.a1, it.a2)):
                        subst = None
                        break
                    a1 = ap.a1 if (it.a1 is not None and it.a1.kind == OperandKind.TEMP and it.a1.raw == tr) \
                        else it.a1
                    a2 = ap.a1 if (it.a2 is not None and it.a2.kind == OperandKind.TEMP and it.a2.raw == tr) \
                        else it.a2
                    subst[m] = Quad(it.op, a1, a2, it.re, it.line)
                if subst is None:
                    remplace[i] = Quad("=", copy.copy(q.re), ap.a1, copy.copy(q.re), q.line)
                else:
                    remplace.update(subst)
                    supprime.add(i)
    neuf = []
    for k, it in enumerate(body):
        neuf.extend(tete.get(k, ()))
        if k not in supprime:
            neuf.append(remplace.get(k, it))
        if k in apres:
            neuf.append(apres[k])
    f2.body = neuf
    return f2

def _lus(it):
    ops = []
    if isinstance(it, Quad):
        ops = [it.a2] if it.op == "=" and it.a1 is not None and it.a1.kind == OperandKind.TEMP else [it.a1, it.a2]
        if it.op == "=" and it.a1 is not None and it.a1.kind == OperandKind.DEREF:
            ops.append(it.a1)
        if it.re is not None and it.re.kind == OperandKind.DEREF:
            ops.append(it.re)
    else:
        for att in ("cond", "arg", "target_op", "func"):
            o = getattr(it, att, None)
            if isinstance(o, Operand):
                ops.append(o)
    noms = []
    for o in ops:
        if o is None:
            continue
        if o.kind == OperandKind.TEMP:
            noms.append(o.raw)
        b = getattr(o, "base", None)
        if b is not None and b.kind == OperandKind.TEMP:
            noms.append(b.raw)
    return noms
