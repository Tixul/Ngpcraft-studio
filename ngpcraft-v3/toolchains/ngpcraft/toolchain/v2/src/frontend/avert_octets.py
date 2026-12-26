from __future__ import annotations

import os

_TAILLE_BASE = {1: 0, 2: 1, 3: 1, 4: 2, 5: 2, 6: 2, 7: 2, 8: 4, 9: 4}
_SIGNE_BASE = {2: True, 3: False, 4: True, 5: False, 6: True, 7: False, 8: True, 9: False}
_OPS = {"+": "+", "-": "-", "*": "*", "<<": "<<"}

def _immediat(o: str):
    if not o.startswith("#"):
        return None
    v = o.lstrip("#").lstrip("LU").lstrip("U").lstrip("L")
    try:
        return int(v, 0)
    except ValueError:
        return None

def analyser(tac: str, fichier: str = "?") -> list[str]:
    if os.environ.get("V2_NO_AVERT_OCTETS", "") == "1":
        return []
    typedefs: dict[int, int] = {}
    noms_glob: dict[str, tuple[str, int]] = {}
    sortie: list[str] = []
    vus: set = set()
    fn = None
    locaux: dict[str, tuple[str, int]] = {}
    params: list[tuple[str, int]] = []
    temps: dict[str, int] = {}
    risque: dict[str, str] = {}
    elargi: dict[str, str] = {}
    produit_ok: set = set()

    def base(tid: int) -> int:
        vu = set()
        while tid in typedefs and tid not in vu:
            vu.add(tid)
            tid = typedefs[tid]
        return tid

    def taille(tid) -> int:
        return _TAILLE_BASE.get(base(tid), 2 if tid is not None and base(tid) > 9 else 0) if tid is not None else 0

    def info(o: str):
        if o.startswith("T"):
            return "une valeur intermédiaire", temps.get(o)
        if o.startswith("I"):
            return locaux.get(o, (o, None))
        if o.startswith("P"):
            try:
                return params[int(o[1:]) - 1]
            except (ValueError, IndexError):
                return o, None
        if o.startswith("@_"):
            return noms_glob.get(o, (o[2:], None))
        if o == "A":
            return "la valeur de retour", None
        return o, None

    for l in tac.replace("\r", "").splitlines():
        if l.startswith("\t"):
            p = l[1:].split(",")
            if len(p) >= 4 and p[1] == "t" and p[0].isdigit():
                try:
                    typedefs[int(p[0])] = int(p[3])
                except ValueError:
                    pass
            elif p[0].startswith("@_") and len(p) >= 3:
                try:
                    noms_glob[p[0]] = (p[1].strip('"'), int(p[2]))
                except ValueError:
                    pass
            elif p[0].startswith("I") and len(p) >= 3:
                try:
                    locaux[p[0]] = (p[1].strip('"'), int(p[2]))
                except ValueError:
                    pass
            elif p[0] == "" and len(p) >= 3 and fn is not None:
                try:
                    params.append((p[1].strip('"'), int(p[2])))
                except ValueError:
                    pass
            elif p[0].startswith("T") and len(p) == 2:
                try:
                    temps[p[0]] = int(p[1])
                except ValueError:
                    pass
            continue
        p = l.split(",")
        if p[0] == "BEGIN":
            fn, locaux, params, temps, risque, produit_ok, elargi = p[1], {}, [], {}, {}, set(), {}
            continue
        if p[0] == "END":
            continue
        if len(p) < 4 or fn is None:
            continue
        op, a1, a2, re_ = p[0], p[1], p[2], p[3]
        if op in _OPS and re_.startswith("T") and taille(temps.get(re_)) == 1:
            if op == "<<" and _immediat(a2) == 0:
                continue
            risque[re_] = op
            if op == "*":
                k1, k2 = _immediat(a1), _immediat(a2)
                k = k1 if k1 is not None else k2
                if (k1 is None and k2 is None) or (k is not None and 2 < k <= 255 and k & (k - 1)):
                    produit_ok.add(re_)
            continue
        if op in ("=", "+=", "-=") and a2.startswith("T") and a2 in risque:
            dnom, dtid = info(a1)
            if taille(temps.get(a1) if a1.startswith("T") else dtid) >= 2:
                if a2 in produit_ok and _SIGNE_BASE.get(base(dtid if not a1.startswith("T") else temps.get(a1)), True) \
                        == _SIGNE_BASE.get(base(temps.get(a2)), False):
                    continue
                if a1.startswith("T") and op == "=":
                    elargi[a1] = risque[a2]
                    if os.environ.get("V2_AVERT_OCTETS", "") != "tout":
                        continue
                    cle = (fn, "expr", risque[a2])
                    msg = (f"{fichier}: avertissement: dans `{fn}` : un `{risque[a2]}` entre octets est calculé "
                           f"sur 8 bits (comportement Toshiba) puis élargi pour un calcul 16 bits ; caster un "
                           f"opérande en (int)/(u16) si la valeur pleine est voulue")
                else:
                    cle = (fn, dnom, risque[a2])
                    msg = (f"{fichier}: avertissement: dans `{fn}` : `{dnom}` (16 bits) reçoit un `{risque[a2]}` "
                           f"entre octets calculé sur 8 bits (comportement Toshiba) ; caster un opérande en "
                           f"(int)/(u16) si la valeur pleine est voulue")
                if cle not in vus:
                    vus.add(cle)
                    sortie.append(msg)
            continue
        if op in ("=", "+=", "-=") and a2.startswith("T") and a2 in elargi and not a1.startswith("T"):
            dnom, dtid = info(a1)
            cle = (fn, dnom, elargi[a2])
            if cle not in vus:
                vus.add(cle)
                sortie.append(f"{fichier}: avertissement: dans `{fn}` : `{dnom}` (16 bits) reçoit un `{elargi[a2]}` "
                              f"entre octets calculé sur 8 bits puis élargi (comportement Toshiba : le cast du "
                              f"RÉSULTAT ne rend pas les bits perdus) ; caster un opérande en (int)/(u16) si la "
                              f"valeur pleine est voulue")
            continue
        if op == "=" and a1.startswith("T") and a2.startswith("T") and a2 in risque \
                and taille(temps.get(a1)) == 1:
            risque[a1] = risque[a2]
            if a2 in produit_ok:
                produit_ok.add(a1)
    return sortie
