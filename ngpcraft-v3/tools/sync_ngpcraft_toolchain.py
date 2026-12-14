"""Copy the NgpCraft toolchain (free, MIT) into toolchains/ngpcraft: only what a V3
build runs (ngpcraft/toolchain_ngpcraft.py, ngpcraft/_ngpcraft_build.py).

    python tools/sync_ngpcraft_toolchain.py --source <public NgpCraft_Toolchain folder>
            [--forbidden words.txt] [--check]

The source must be the PUBLIC, cleaned copy of the toolchain, never a working tree:
this folder is distributed with the editor. Copied: LICENSE, the compiler
(toolchain/v2/src, toolchain/v2/scripts), the linker (toolchain/tools/t900ld.py,
rel_input.py) and the library (toolchain/lib/ngpcraft.t9lib, its README). Not
copied: tests, templates, library sources, notes.

Every copied text file is scanned; the copy is refused (nothing written) when one
holds a personal path, an e-mail address or a word of --forbidden (one per line).
SOURCE.json records the version and the SHA-256 of every file; --check compares
the folder with the source without writing.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "toolchains" / "ngpcraft"
PICK = (("LICENSE", None), ("toolchain/v2/src", "*.py"), ("toolchain/v2/scripts", "*.py"),
        ("toolchain/tools/t900ld.py", None), ("toolchain/tools/rel_input.py", None),
        ("toolchain/lib/ngpcraft.t9lib", None), ("toolchain/lib/README.md", None))
PERSONAL = (re.compile(r"[A-Za-z]:[\\/]+Users[\\/]", re.I), re.compile(r"/home/\w+|/Users/\w+"),
            re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"))


def files(source):
    out = []
    for relative, pattern in PICK:
        path = source / relative
        if pattern is None:
            if not path.is_file():
                raise SystemExit(f"missing in the source: {relative}")
            out.append(path)
        else:
            found = sorted(p for p in path.rglob(pattern) if "__pycache__" not in p.parts)
            if not found:
                raise SystemExit(f"missing in the source: {relative}/{pattern}")
            out += found
    return out


def version(source):
    text = (source / "ngpcraft.py").read_text(encoding="utf-8")
    match = re.search(r'^VERSION = "([^"]+)"', text, re.M)
    if not match:
        raise SystemExit("ngpcraft.py: no VERSION")
    changelog = source / "CHANGELOG.md"
    dated = re.search(r"^## .*?(\d{4}-\d{2}-\d{2})", changelog.read_text(encoding="utf-8"), re.M) \
        if changelog.is_file() else None
    return match[1] + (f"+{dated[1]}" if dated else "")


def scan(path, data, forbidden):
    if path.suffix == ".t9lib":
        text = data.decode("utf-8", "replace")
    else:
        text = data.decode("utf-8", "replace")
    problems = [f"{path}: personal path or e-mail {m[0]!r}" for rule in PERSONAL for m in rule.finditer(text)
                if not m[0].lower().startswith(("noreply@", "user@"))]
    lowered = text.lower()
    problems += [f"{path}: forbidden word {w!r}" for w in forbidden if w.lower() in lowered]
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--forbidden", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    source = args.source.resolve()
    forbidden = [w.strip() for w in args.forbidden.read_text(encoding="utf-8").splitlines()
                 if w.strip() and not w.startswith("#")] if args.forbidden else []
    picked = files(source)
    problems, entries = [], {}
    for path in picked:
        data = path.read_bytes()
        relative = path.relative_to(source).as_posix()
        problems += scan(Path(relative), data, forbidden)
        entries[relative] = hashlib.sha256(data).hexdigest()
    if problems:
        print("refused, nothing written:\n  " + "\n  ".join(problems[:40]))
        return 1
    record = {"what": "NgpCraft toolchain (compiler, assembler, linker, library), MIT",
              "version": version(source), "copied_by": "tools/sync_ngpcraft_toolchain.py", "files": entries}
    if args.check:
        current = json.loads((DEST / "SOURCE.json").read_text(encoding="utf-8")) if (DEST / "SOURCE.json").is_file() else {}
        here = {p.relative_to(DEST).as_posix() for p in DEST.rglob("*") if p.is_file()} - {"SOURCE.json"}
        same = current.get("files") == entries and here == set(entries) and all(
            hashlib.sha256((DEST / r).read_bytes()).hexdigest() == h for r, h in entries.items())
        print("up to date" if same else "differs from the source: run without --check")
        return 0 if same else 1
    staging = Path(tempfile.mkdtemp(prefix="ngpcraft-toolchain-", dir=DEST.parent))
    try:
        for path in picked:
            target = staging / path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(path.read_bytes())
        (staging / "SOURCE.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        old = DEST.with_name(DEST.name + ".old")
        if old.exists():
            shutil.rmtree(old)
        if DEST.exists():
            DEST.rename(old)
        staging.rename(DEST)
        if old.exists():
            shutil.rmtree(old)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    print(f"{len(entries)} files, version {record['version']} -> {DEST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
