from __future__ import annotations
import os
import re

from tac_parser import parse_tac as parse_tac_text, type_size
from isel import select_function, SelectError

class ModuleAsmError(Exception):
    pass

_SYM_RE = re.compile(r'@(_\w+),"([^"]*)",(\d+),(\d+),(\d+),(\d+),(\d+)')

def _struct_sizes(mod) -> dict:
    cache = getattr(mod, "_struct_size_cache", None)
    if cache is None:
        cache = {s.sid: s.size for s in getattr(mod, "structs", ())}
        try:
            mod._struct_size_cache = cache
        except Exception:
            pass
    return cache

def _size_of(mod, tid: int) -> int:
    if tid in mod.array_types:
        elem, count = mod.array_types[tid]
        return (_size_of(mod, elem) if elem not in (0,) else 1) * max(count, 0)
    if tid in mod.ptr_types:
        return 4
    if 17 <= tid <= 25 and not os.environ.get("V2_NO_DSB_PTR_INTEGRE"):
        return 4
    if tid in mod.typedefs:
        return _size_of(mod, mod.typedefs[tid])
    if tid in mod.qualified_types:
        return _size_of(mod, mod.qualified_types[tid])
    ssz = _struct_sizes(mod).get(tid)
    if ssz:
        return ssz
    s = type_size(tid)
    return s if s else 1

def _emit_data_line(kind: str, vals: str) -> str:
    directive = {'c': 'db', 's': 'dw', 'l': 'dl'}[kind]
    return f"\t{directive} {vals}"

CARTE_SLOTS_TEMPS: dict = {}

def _slots_temps_seuls(sel) -> list:
    spill = getattr(sel, "_spill_off", None) or {}
    autres = {o for v, o in spill.items() if not str(v).startswith("T")}
    return sorted({o for v, o in spill.items()
                   if str(v).startswith("T") and o not in autres})

_BASES = (("_synth_label_n", 50000), ("_saut_booleen_n", 7000000))
_SEUIL_PARALLELE = 60
_MOD_OUVRIER = None

_COUT_APPEL = 4

def _cout(lignes, corps):
    from isel import _taille_octets
    ou = {l.split(":")[0]: i for i, l in enumerate(lignes) if l[:1] == "L" and ":" in l}
    prof = [0] * (len(lignes) + 1)
    for j, l in enumerate(lignes):
        m = re.match(r"\t(?:j|jr|jrl|jp|djnz)\t(?:[\w]+,)?(L\d+)\b", l)
        if m and ou.get(m.group(1), j) < j:
            prof[ou[m.group(1)]] += 1
            prof[j + 1] -= 1
    c, p = 0, 0
    for l, d in zip(lignes, prof):
        p += d
        if l[:1] != "\t":
            continue
        mn = l.split("\t")[1]
        x = _taille_octets([l]) + (2 if "(" in l or mn.startswith(("push", "pop")) else 0)
        x += 4 if mn.startswith("mul") else 8 if mn.startswith("div") else 0
        if mn == "cal":
            x += corps.get(l.split("\t")[2].split(";")[0].strip().lstrip("_"), 0)
        c += x * 8 ** min(p, 4)
    return c

_LARGEUR_REG = {**dict.fromkeys(("XWA", "XBC", "XDE", "XHL", "XIX", "XIY", "XIZ", "XSP"), 4),
                **dict.fromkeys(("WA", "BC", "DE", "HL", "IX", "IY", "IZ"), 2),
                **dict.fromkeys(("W", "A", "B", "C", "D", "E", "H", "L", "IXL", "IXH", "IYL", "IYH", "IZL", "IZH"), 1)}

def _largeurs_melangees(lignes):
    for l in lignes:
        m = re.match(r"\t(?:ld|ex|add|adc|sub|sbc|and|or|xor|cp)\t(\w+),(\w+)\s*(?:;.*)?$", l)
        if m and _LARGEUR_REG.get(m[1], 0) != _LARGEUR_REG.get(m[2], _LARGEUR_REG.get(m[1], 0)) and m[1] in _LARGEUR_REG:
            return l
    return None

def _selectionner(fn, mod):
    integ = getattr(mod, "_integration", None)
    if integ is None:
        from integration import integrer_module
        integ = mod._integration = integrer_module(mod)
    avant = {att: getattr(mod, att, None) for att, _b in _BASES}
    res = select_function(fn, mod)
    if fn.name not in integ:
        return res
    from isel import _taille_octets
    apres = {att: getattr(mod, att, None) for att, _b in _BASES}

    def remettre(etat):
        for att, v in etat.items():
            if v is None:
                mod.__dict__.pop(att, None)
            else:
                setattr(mod, att, v)
    t1 = _taille_octets(res[0])
    connus = mod.__dict__.setdefault("_cout_appelees", {})
    for nom in {s[0] for _f, sites, _b in integ[fn.name] for s in sites} - set(connus):
        remettre(avant)
        connus[nom] = _COUT_APPEL + _cout(select_function(next(g for g in mod.functions if g.name == nom), mod)[0], {})
    c1 = _cout(res[0], connus)
    journal = os.environ.get("V2_JOURNAL_INTEGRATION")
    for f2, sites, budget in integ[fn.name]:
        remettre(avant)
        try:
            res2 = select_function(f2, mod)
            if (faux := _largeurs_melangees(res2[0])) is not None:
                raise SelectError(f"version intégrée non assemblable : {faux.strip()}")
            t2, c2 = _taille_octets(res2[0]), _cout(res2[0], connus)
        except SelectError as e:
            res2, t2, c2 = None, str(e), None
        garde = res2 is not None and ((t2 <= t1 + budget and c2 < c1)
                                      or bool(os.environ.get("V2_INTEGRATION_FORCEE")))
        if journal:
            with open(journal, "a", encoding="utf-8") as fh:
                fh.write(repr((getattr(mod, "file", ""), fn.name, sites, t1, t2, garde, c1, c2)) + "\n")
        if garde:
            return res2
    remettre(apres)
    return res

def _compiler_une(mod, fn):
    for att, base in _BASES:
        setattr(mod, att, base)
    try:
        body, sel = _selectionner(fn, mod)
    except SelectError as e:
        raise ModuleAsmError(f"isel {fn.name}: {e}")
    conso = tuple(getattr(mod, att, base) - base for att, base in _BASES)
    return body, _slots_temps_seuls(sel), list(getattr(sel, "externs", [])), conso

def _ouvrier_init(tac_text):
    global _MOD_OUVRIER
    _MOD_OUVRIER = parse_tac_text(tac_text)

def _ouvrier_lot(indices):
    fns = _MOD_OUVRIER.functions
    return [(i, _compiler_une(_MOD_OUVRIER, fns[i])) for i in indices]

_ETIQ_RE = re.compile(r"\bL(\d+)\b")

def _decaler(body, decalages):
    if not any(d for d, _b, _c in decalages):
        return body

    def rep(m):
        n = int(m.group(1))
        for d, base, conso in decalages:
            if base <= n < base + conso:
                return f"L{n + d}"
        return m.group(0)
    return [_ETIQ_RE.sub(rep, l) if "L" in l else l for l in body]

def _selectionner_toutes(mod, tac_text):
    fns = mod.functions
    parallele = (len(fns) >= _SEUIL_PARALLELE
                 and os.environ.get("V2_FONCTIONS_PARALLELES") == "1"
                 and not os.environ.get("V2_NO_FONCTIONS_PARALLELES"))
    if not parallele:
        res = []
        for fn in fns:
            try:
                body, sel = _selectionner(fn, mod)
            except SelectError as e:
                raise ModuleAsmError(f"isel {fn.name}: {e}")
            res.append((body, _slots_temps_seuls(sel), list(getattr(sel, "externs", []))))
        return res
    from concurrent.futures import ProcessPoolExecutor
    ouvriers = min(int(os.environ.get("V2_WORKERS", "0") or 0) or (os.cpu_count() or 4),
                   max(1, len(fns) // 20))
    lots = [list(range(k, len(fns), ouvriers)) for k in range(ouvriers)]
    brut = {}
    import __main__
    fichier = __main__.__dict__.pop("__file__", None)
    try:
        with ProcessPoolExecutor(max_workers=ouvriers, initializer=_ouvrier_init,
                                 initargs=(tac_text,)) as ex:
            for r in ex.map(_ouvrier_lot, lots):
                for i, v in r:
                    brut[i] = v
    finally:
        if fichier is not None:
            __main__.__file__ = fichier
    res, cumul = [], [0] * len(_BASES)
    for i in range(len(fns)):
        body, slots, externs, conso = brut[i]
        dec = [(cumul[k], _BASES[k][1], conso[k]) for k in range(len(_BASES))]
        res.append((_decaler(body, dec), slots, externs))
        cumul = [cumul[k] + conso[k] for k in range(len(_BASES))]
    for k, (att, base) in enumerate(_BASES):
        setattr(mod, att, base + cumul[k])
    return res

def tac_to_asm(tac_text: str, module_name: str) -> str:
    CARTE_SLOTS_TEMPS.clear()
    mod = parse_tac_text(tac_text)
    lines = tac_text.replace('\r', '').split('\n')

    defs = []
    extern_names = []
    _extern_ram = []
    def_names = set()
    _claimed = {sc.label for fn in mod.functions for sc in fn.static_consts}
    _SREC_RE = re.compile(r'^\s*(S\d+),"",(\d+),(\d+),(\d+),(\d+),(\d+)\s*$')
    _N_RE = re.compile(r'^\s*N,([0-3]),(\w+),')
    _cur_sec = {0: "f_code", 1: "f_data", 2: "f_area", 3: "f_const"}
    _sec_of = {}
    _fn_sec = {}
    _pragma_ok = not os.environ.get("V2_NO_PRAGMA_SECTION")
    i = 0
    while i < len(lines):
        if _pragma_ok:
            _mn = _N_RE.match(lines[i])
            if _mn:
                _cur_sec[int(_mn.group(1))] = _mn.group(2)
                i += 1
                continue
            if lines[i].startswith("BEGIN,"):
                _fn_sec[lines[i][6:].strip()] = _cur_sec[0]
        m = _SYM_RE.search(lines[i])
        if not m:
            ms = _SREC_RE.match(lines[i])
            if ms and ms.group(1) not in _claimed:
                lbl, tid, sclass, seg = (ms.group(1), int(ms.group(2)),
                                         int(ms.group(3)), int(ms.group(6)))
                init = []
                j = i + 1
                while j < len(lines):
                    s = lines[j].strip()
                    if s.startswith(',') and re.match(
                            r',[csl]-?\d|,[csl]_|,lS|,Z"|,S"|,[ZS]\d|,r\d', s):
                        init.append(s)
                        j += 1
                    else:
                        break
                defs.append((lbl, sclass, seg, tid, init))
                def_names.add(lbl)
                if seg in (1, 2, 3):
                    _sec_of[lbl] = _cur_sec[seg]
                i = j
                continue
            i += 1
            continue
        name, _lbl, tid, sclass, _x, _align, seg = m.groups()
        tid, sclass, seg = int(tid), int(sclass), int(seg)
        if sclass == 6:
            extern_names.append(name)
            if seg == 2 and _type_ram_sur(mod, tid):
                _extern_ram.append(name)
            i += 1
            continue
        init = []
        j = i + 1
        while j < len(lines):
            s = lines[j].strip()
            if s.startswith(',') and re.match(r',[csl]-?\d|,[csl]_|,lS|,Z"|,S"|,[ZS]\d|,r\d', s):
                init.append(s)
                j += 1
            else:
                break
        defs.append((name, sclass, seg, tid, init))
        def_names.add(name)
        if seg in (1, 2, 3):
            _sec_of[name] = _cur_sec[seg]
        i = j

    fn_public = set()
    for ln in lines:
        m = _SYM_RE.search(ln)
        if m and int(m.group(4)) == 4 and int(m.group(7)) == 0:
            fn_public.add(m.group(1))

    out = ["\t$MAXIMUM", f"\tmodule {module_name}"]
    if os.environ.get("V2_DEBUG_LIGNES") == "1" and getattr(mod, "file", ""):
        out.append(f"\t;@fichier {mod.file}")

    _groupes = []
    for seg, defaut, genre in ((1, "f_data", "data"), (3, "f_const", "romdata")):
        _noms = list(dict.fromkeys(_sec_of.get(d[0], defaut) for d in defs if d[2] == seg))
        for _sn in _noms:
            _groupes.append((seg, f"{_sn} section {genre} large align=2,2",
                             [d for d in defs if d[2] == seg
                              and _sec_of.get(d[0], defaut) == _sn]))
    for seg, sect, seg_defs in _groupes:
        if not seg_defs:
            continue
        out.append(sect)
        for name, sclass, _seg, tid, init in seg_defs:
            if sclass == 4:
                out.append(f"\tpublic {name}")
            out.append(f"{name}:")
            for k, s in enumerate(init):
                if k and not os.environ.get("V2_NO_ALIGN1_ENTRE_LIGNES"):
                    out.append("\talign 1")
                out.append(_translate_init(s))
                if not os.environ.get("V2_NO_ALIGN1_ENTRE_LIGNES"):
                    continue
                out.append("\talign 1")
    data_end = len(out)

    _code_par_sec = {}
    helper_externs = []
    for fn, (body, slots, externs) in zip(mod.functions, _selectionner_toutes(mod, tac_text)):
        label = '_' + fn.name
        _sec_fn = _fn_sec.get(fn.name, "f_code")
        code = _code_par_sec.setdefault(_sec_fn, [])
        if label in fn_public:
            code.append(f"\tpublic {label}")
        code.append(f"{label}:")
        if _sec_fn != "f_code" and not os.environ.get("V2_NO_TABLE_SECTION_COURANTE"):
            body = [(l[:len(l) - len(l.lstrip())] + f"{_sec_fn} section code large align=1,1")
                    if l.strip() == "f_code section code large align=1,1" else l for l in body]
        code.extend(body)
        CARTE_SLOTS_TEMPS[label] = slots
        for h in externs:
            if h not in helper_externs:
                helper_externs.append(h)
    code = []
    for _sn, _l in (list(_code_par_sec.items()) or [("f_code", [])]):
        code.append(f"{_sn} section code large align=1,1")
        code.extend(_l)
    out[data_end:data_end] = code

    _bss_tous = [d for d in defs if d[2] == 2]
    if not os.environ.get("V2_NO_BSS_ORDRE_DECLARATION"):
        _prem = {}
        for _k, _l in enumerate(lines):
            _m1 = re.match(r'\s*@?(_\w+|S\d+),"\w*",\d+,\d+,', _l)
            if _m1:
                _prem.setdefault(_m1.group(1), _k)
        _bss_tous.sort(key=lambda d: _prem.get(d[0], 1 << 30))
    for _sn in dict.fromkeys(_sec_of.get(d[0], "f_area") for d in _bss_tous):
        bss = [d for d in _bss_tous if _sec_of.get(d[0], "f_area") == _sn]
        out.append(f"{_sn} section data large align=2,2")
        for name, sclass, _seg, tid, init in bss:
            if _size_of(mod, tid) > 1:
                out.append("\talign 2")
            if sclass == 4:
                out.append(f"\tpublic {name}")
            out.append(f"{name}:")
            out.append(f"\tdsb {_size_of(mod, tid)}")

    ext = [n for n in dict.fromkeys(extern_names) if n not in def_names]
    ext += [h for h in helper_externs if h not in ext]
    for k in range(0, len(ext), 8):
        out.append("\textern large " + ",".join(ext[k:k + 8]))

    out.append("\tend")
    _ram16 = [d[0] for d in _bss_tous if _sec_of.get(d[0], "f_area") == "f_area"]
    if not os.environ.get("V2_NO_GLOBALES_ABS16_EXTERN"):
        _ram16 += [n for n in dict.fromkeys(_extern_ram) if n not in def_names]
    out = _globales_abs16(out, _ram16)
    import opt_module
    return opt_module.appliquer("\n".join(out), tac_text) + "\n"

def _type_ram_sur(mod, tid):
    t, vus = tid, set()
    while t not in vus:
        vus.add(t)
        if t in getattr(mod, "const_types", ()):
            return False
        if t in mod.typedefs:
            t = mod.typedefs[t]
        elif t in mod.qualified_types:
            t = mod.qualified_types[t]
        elif t in mod.array_types:
            t = mod.array_types[t][0]
        else:
            return True
    return False

_OPERANDE_SYM = re.compile(r"\((_\w+|S\d+)(\s*[+-]\s*(?:0x[0-9a-fA-F]+|\d+))?\)")

def _globales_abs16(out, ram):
    if not ram or os.environ.get("V2_GLOBALES_ABS16", "") == "0" or os.environ.get("V2_NO_GLOBALES_ABS16"):
        return out
    ram = set(ram)

    def sub(m):
        if m.group(1) not in ram:
            return m.group(0)
        if m.group(2) and not os.environ.get("V2_NO_ABS16_PARENTHESE"):
            return "((" + m.group(1) + m.group(2) + "):16)"
        return "(" + m.group(1) + (m.group(2) or "") + ":16)"
    res = []
    for l in out:
        mn = l.split(None, 1)[0].lower() if l.strip() else ""
        if l.startswith("\t") and "(" in l and not mn.startswith("$") \
                and mn not in ("db", "dw", "dl", "dsb", "dsw", "dsl", "dd", "dp", "public", "extern"):
            code, sep, com = l.partition(";")
            l = _OPERANDE_SYM.sub(sub, code) + sep + com
        res.append(l)
    return res

def _translate_init(s: str) -> str:
    if s.startswith(',Z"') or re.match(r',Z\d', s):
        return f"\tdb {s[2:]},0"
    if s.startswith(',S"') or re.match(r',S\d', s):
        return f"\tdb {s[2:]}"
    m = re.match(r',r(\d+)$', s)
    if m:
        return f"\tdfb {m.group(1)},0"
    if s.startswith(',l'):
        elems = s[2:].split(',')
        if any(not re.match(r'-?\d+$', e) for e in elems):
            out = []
            for e in elems:
                m2 = re.match(r'(-?\d+)\+(_\w+)$', e)
                if m2:
                    k = int(m2.group(1))
                    out.append(f"{m2.group(2)}{'+' if k >= 0 else '-'}{abs(k)}")
                    continue
                if not re.match(r'(S\d+|_\w+|-?\d+)$', e):
                    raise ModuleAsmError(f"init non géré: {s!r}")
                out.append(e)
            return "\tdl " + ",".join(out)
    m = re.match(r',([csl])(-?\d.*)$', s)
    if m:
        return _emit_data_line(m.group(1), m.group(2))
    if s == ',l0':
        return "\tdl 0"
    raise ModuleAsmError(f"init non géré: {s!r}")
