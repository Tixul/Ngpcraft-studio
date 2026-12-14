"""NgpCraft toolchain (free, MIT): compiler, assembler and linker written in Python,
bundled in toolchains/ngpcraft (copied from the public NgpCraft_Toolchain by
tools/sync_ngpcraft_toolchain.py). No Toshiba program and no Wine.

Same export, same checks as the Toshiba path (toolchain.py): the objects are the
export's, in its order; the link map gives the same audit (objects, sections,
exact public symbols, stack reserve). Differences, by construction:
- the code is NgpCraft's compiler's, not cc900's: the ROM is not byte-identical
  (the compiler is in alpha, docs/TOOLCHAIN_NGPCRAFT.md);
- an uninitialised static declared inside a function goes to f_data (zeroes)
  where cc900 puts it in f_area: the bootstrap copies no f_data, so it is the same
  uninitialised RAM; f_data is accepted only when its assembly stores only zeroes
  (checked by the driver, module by module: the image holds alignment padding);
- compiled modules are cached (per user, per toolchain version): the first build
  of a project is the slow one.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from .compiler import CompileError

HOME = Path(__file__).resolve().parent.parent / "toolchains" / "ngpcraft"
DRIVER = Path(__file__).resolve().parent / "_ngpcraft_build.py"
# Every program of the export at once: the first build of a large project compiles
# for minutes (later builds come from the cache).
TIMEOUT = 3600
RAM_START, RAM_END, ROM_START, ROM_END = 0x4000, 0x6C00, 0x200000, 0x3F0000

# The export's ngpc.lcf (tulink syntax: emit.py) in t900ld's syntax: f_area in RAM,
# then f_const and f_code from 0x200000, cart first (its f_const is the header).
LCF = """memory {
    ram : org=0x004000, len=0x2C00
    rom : org=0x200000, len=0x1F0000
}
sections {
    far_area  > ram { *(f_area) }
    far_const > rom { *(f_const) }
    far_code  > rom { *(f_code) }
    far_data  > rom addr=far_area_end { *(f_data) }
}
"""


def locate(root=None):
    """The NgpCraft toolchain folder: `root`, else NGPCRAFT_TOOLCHAIN_HOME, else the bundled copy."""
    root = Path(root or os.environ.get("NGPCRAFT_TOOLCHAIN_HOME") or HOME).resolve()
    needed = {"compiler": root / "toolchain" / "v2" / "scripts" / "_compile_cache.py",
              "linker": root / "toolchain" / "tools" / "t900ld.py",
              "library": root / "toolchain" / "lib" / "ngpcraft.t9lib"}
    missing = [name for name, path in needed.items() if not path.is_file()]
    version = None
    source = root / "SOURCE.json"
    if source.is_file():
        try:
            version = json.loads(source.read_text(encoding="utf-8")).get("version")
        except ValueError:
            missing.append("SOURCE.json")
    return {"kind": "ngpcraft", "root": str(root), "version": version, "missing": missing,
            "ready": not missing, "library": str(needed["library"])}


def cache_folder(info):
    """Compiled-module cache: NGPCRAFT_TOOLCHAIN_CACHE, else the user's cache folder."""
    configured = os.environ.get("NGPCRAFT_TOOLCHAIN_CACHE")
    if configured:
        return Path(configured)
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / "NgpCraft" / "toolchain-cache" / (info["version"] or "dev")


def libraries(info, choice):
    """Files linked last for the library `choice` (toolchain.LIB_CHOICES, normalised)."""
    if choice == "none":
        return []
    if choice == "official":
        raise CompileError("the original kit's libraries (c900ml.lib, system.lib) come with the Toshiba "
                           "toolchain: choose it, or the NgpCraft library (--lib ngpcraft)")
    return [Path(info["library"])]


# Appended to every failure of the toolchain itself (not of the project).
ALPHA_HINT = (" -- the NgpCraft toolchain is in alpha: this project can be built with the official "
              "Toshiba toolchain (NgpCraft Studio: Preferences > NgpCraft > Toolchain; command line: "
              "--toolchain-kind toshiba); please report this message.")


def run_driver(info, export_root, dest, libs):
    """Compile the export's sources and link them (_ngpcraft_build.py); its report."""
    lcf = dest / "ngpc_t900ld.lcf"
    lcf.write_text(LCF, encoding="utf-8")
    cache = cache_folder(info)
    cache.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONHASHSEED="0", V2_CACHE=str(cache),
               V2_WORKERS=str(min(4, os.cpu_count() or 2)), PYTHONIOENCODING="utf-8")
    command = [sys.executable, "-B", str(DRIVER), info["root"], str(export_root), str(dest), str(lcf),
               *(str(l) for l in libs)]
    try:
        completed = subprocess.run(command, cwd=dest, env=env, capture_output=True, text=True,
                                   errors="replace", timeout=TIMEOUT, check=False)
    except subprocess.TimeoutExpired:
        raise CompileError(f"NgpCraft toolchain: no result after {TIMEOUT} s")
    output = completed.stdout + completed.stderr
    (dest / "tool-output.json").write_text(json.dumps([{"tool": "ngpcraft", "returncode": completed.returncode,
                                                         "output": output}], indent=2), encoding="utf-8")
    report_path = dest / "ngpcraft-build.json"
    if not report_path.is_file():
        raise CompileError(f"NgpCraft toolchain failed: {output[-1500:]}")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    failed = [m for m in report["modules"] if not m["ok"]]
    if failed:
        raise CompileError("NgpCraft compiler failed for " + "; ".join(f"{m['source']}: {m['error']}"
                                                                      for m in failed) + ALPHA_HINT)
    initialised = [m for m in report["modules"] if m.get("initialised_data")]
    if initialised:
        raise CompileError("initialised static data (f_data) is not supported by the bootstrap (no copy "
                           "to RAM at start): " + "; ".join(f"{m['source']}: {', '.join(m['initialised_data'])}"
                                                            for m in initialised) + ALPHA_HINT)
    if completed.returncode or not report.get("linked"):
        raise CompileError(f"NgpCraft linker failed: {output[-1500:]}{ALPHA_HINT}")
    return report, output


SECTION = re.compile(r"^\s*(\w+)\s+ROM 0x([0-9A-Fa-f]+)\s+(\d+) bytes\s+\[([^\]]*)\](?:\s+\(RAM 0x([0-9A-Fa-f]+)\))?",
                     re.M)
SYMBOL = re.compile(r"^\s*(_[A-Za-z0-9_]+)\s+0x([0-9A-Fa-f]+)\s*$", re.M)


def read_map(text, objects):
    """t900ld's map -> (sections, public symbols) as toolchain.audit_link_map reads tulink's:
    sections {region, section, address, bytes, object}; symbols {name: {address, section}}.
    `objects`: the export's object names (<stem>.rel); a section of another source is a
    library module's (object = its source). f_data is RAM (its content: run_driver)."""
    if "=== Placed sections ===" not in text or "=== Public symbols ===" not in text:
        raise CompileError("NgpCraft link map: sections or public symbols missing")
    stems = {Path(o).stem.lower(): o for o in objects}
    sections = []
    for match in SECTION.finditer(text.split("=== Placed sections ===", 1)[1]):
        name, address, size, source, ram = match[1], int(match[2], 16), int(match[3]), match[4], match[5]
        stem = Path(source.replace("\\", "/")).stem.lower()
        owner = stems.get(stem, source)
        if name == "f_data":
            if size:
                sections.append({"region": "ram", "section": name, "address": int(ram, 16), "bytes": size,
                                 "object": owner, "rom_image": address})
            continue
        region = "ram" if address < ROM_START else "rom"
        sections.append({"region": region, "section": name, "address": address, "bytes": size,
                         "object": owner})
    if not sections:
        raise CompileError("NgpCraft link map contains no recognized sections")
    publics = text.split("=== Public symbols ===", 1)[1].split("===", 1)[0]
    symbols = {}
    for match in SYMBOL.finditer(publics):
        address = int(match[2], 16)
        holder = next((s for s in sections if s["address"] <= address < s["address"] + max(s["bytes"], 1)), None)
        symbols[match[1]] = {"address": address, "section": holder["section"] if holder else None}
    return sections, symbols


def compiler_digest(info):
    """Identity of the compiler that produced the objects (its sources)."""
    digest = hashlib.sha256()
    v2 = Path(info["root"]) / "toolchain" / "v2"
    for path in sorted(v2.rglob("*.py")):
        digest.update(path.relative_to(v2).as_posix().encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()
