"""Compile and link an export with the NgpCraft toolchain (run as a program).

Started by ngpcraft/toolchain_ngpcraft.py with PYTHONHASHSEED=0 (the NgpCraft
compiler is deterministic only with a fixed hash seed) and V2_CACHE set (compiled
modules are cached: the first build is the slow one). Standard library only, no
import of the V3 package: this file is also the __main__ of the compile workers.

    _ngpcraft_build.py TOOLCHAIN EXPORT OUT LCF [LIBRARY ...]

Writes OUT/objects/<stem>.t9obj, OUT/game.bin, OUT/game.map and
OUT/ngpcraft-build.json ({"modules": [{"source", "ok", "cached", "error",
"initialised_data"}], ...}). initialised_data: the f_data lines of the module's assembly
that store something else than zeroes (the V3 bootstrap copies no f_data to RAM).
Exit code 0 = linked, 3 = a module failed to compile, 2 = link failed.
"""
import json
import os
import re
import sys
import time

SECTION_LINE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s+section\b", re.I)
DATA_LINE = re.compile(r"^\s*(db|dw|dd|dl)\s+(.*)$", re.I)
ZERO = re.compile(r"^(0+|0x0+|0+h)$", re.I)


def initialised_data(asm_text):
    """f_data lines that do not store zeroes. The compiler puts there the uninitialised
    statics declared inside a function (cc900: f_area), as zeroes; the image of f_data
    is never copied to RAM, so any other value would be lost. Labels and comments are
    ignored; an unknown line in f_data counts as initialised (refused, never guessed)."""
    found, section = [], None
    for line in asm_text.splitlines():
        code = line.split(";", 1)[0].strip()
        if not code:
            continue
        match = SECTION_LINE.match(code)
        if match:
            section = match[1].lower()
            continue
        if section != "f_data" or re.fullmatch(r"[A-Za-z_.$][A-Za-z0-9_.$]*:", code):
            continue
        data = DATA_LINE.match(code)
        if data and all(ZERO.match(value.strip()) for value in data[2].split(",")):
            continue
        found.append(code)
    return found


def main(argv):
    toolchain, export, out, lcf = (os.path.abspath(a) for a in argv[:4])
    libraries = [os.path.abspath(a) for a in argv[4:]]
    v2 = os.path.join(toolchain, "toolchain", "v2")
    tools = os.path.join(toolchain, "toolchain", "tools")
    for path in (tools, os.path.join(v2, "scripts"), os.path.join(v2, "src", "asm900"),
                 os.path.join(v2, "src"), v2):
        if path not in sys.path:
            sys.path.insert(0, path)
    from _compile_cache import compiler_modules, assembler
    import t900ld

    manifest = json.load(open(os.path.join(export, "export.json"), encoding="utf-8"))
    src = os.path.join(export, "src")
    defines = {"NGP_FAR": "__far", "NGP_NEAR": "__near", "__TLCS900__": "1"}
    tasks = []
    for relative in manifest["sources"]:
        stem = os.path.splitext(os.path.basename(relative))[0]
        tasks.append((os.path.join(export, relative), (src,), dict(defines), stem + "_c"))
    objects_dir = os.path.join(out, "objects")
    os.makedirs(objects_dir, exist_ok=True)
    report = {"modules": [], "libraries": [os.path.basename(l) for l in libraries]}
    start = time.monotonic()
    objects, failed = [], False
    for task, (asm_text, info) in zip(tasks, compiler_modules(tasks, tolerant=True)):
        stem = os.path.splitext(os.path.basename(task[0]))[0]
        entry = {"source": os.path.basename(task[0]), "ok": False, "cached": info is True, "error": None,
                 "initialised_data": []}
        try:
            if asm_text is None:
                raise RuntimeError(info)
            entry["initialised_data"] = initialised_data(asm_text)[:8]
            text = assembler(asm_text, stem + ".asm")
        except Exception as exc:  # reported per module, the build stops below
            entry["error"] = f"{type(exc).__name__}: {exc}"[:600]
            failed = True
        else:
            path = os.path.join(objects_dir, stem + ".t9obj")
            with open(path, "w", newline="") as handle:
                handle.write(text)
            objects.append(path)
            entry["ok"] = True
        report["modules"].append(entry)
    report["compile_seconds"] = round(time.monotonic() - start, 1)

    def write_report():
        with open(os.path.join(out, "ngpcraft-build.json"), "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
    if failed:
        write_report()
        return 3
    binary, link_map = os.path.join(out, "game.bin"), os.path.join(out, "game.map")
    linked = t900ld.link(libraries + objects, lcf, binary, link_map)
    report["linked"] = bool(linked and os.path.exists(binary))
    write_report()
    return 0 if report["linked"] else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
