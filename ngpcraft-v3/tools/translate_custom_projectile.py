"""Translated engine plugin: Custom Projectile (CustomProjectile, "4.1.2 and above").

The plugin replaces GB Studio 4.1.3's core/projectiles.c (engine.json 4.2.0-e1:
GB Studio 4.1.3) and adds fields to projectile_t (gbs_types.h) and globals to
projectiles.h: seven motion types, bounce, pause / hide / infinite lifetime, a
script or two variables at removal, "ignore player". Seven event plugins set its
engine fields (event plugins run as they are: plugins.py).

Its archive names no author and no licence: no file of it is copied. The
behaviour is written again on the V3 pool (ngpcraft/projectile_custom.py) and
proven against the plugin's own C (tools/lab_custom_projectile.py, wasm and
cc900 ROM replay). This tool records what identifies the plugin (its engine
files' SHA-256, CRLF read as LF), its engine fields (the interface its events
write) and the symbols the translation publishes.

  python -B -m tools.translate_custom_projectile write|check --plugin <plugin dir>
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ngpcraft.projectile_custom import FIELDS, PLUGIN_CAPACITY  # noqa: E402
from tools.extract_gbvm_model import write_json  # noqa: E402

OUT = ROOT / "ngpcraft" / "plugins_translated" / "custom_projectile"
UPSTREAM = {"repository": "CustomProjectile event/engine plugin (archive \"4.1.2 and above\", no author named)",
            "commit": "1.3.1",
            "path": "CustomProjectile 1.3.1, 2024-10-29 (changelog.txt)",
            "license": "not stated in the archive: no file copied, behaviour re-implemented",
            "copyright": "unknown author (event ids FO_EVENT_*)",
            "engine_of_origin": "GB Studio 4.1.3 (engine 4.2.0-e1)"}
CHANGE = ("core/projectiles.c replaced as a whole: projectile types arc, boomerang, sine, orbit, hookshot, "
          "anchor, custom (projectile_type), bounce on the collision map, gravity, pause (always / while a "
          "script locks the VM), hide, infinite lifetime, variables or a script at removal "
          "(VM_CALL_NATIVE set_removal_script), ignore player; projectile_t (gbs_types.h) gains the per "
          "projectile copies of those fields; projectiles.h: MAX_PROJECTILES 6, the engine field globals. "
          "Translated in ngpcraft/projectile_custom.py (4.1.3 units, 1/16 px).")


def norm_sha(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def engine_files(plugin):
    base = Path(plugin)
    return {p.relative_to(base).as_posix(): norm_sha(p.read_bytes())
            for p in sorted((base / "engine").rglob("*")) if p.is_file()}


def plugin_fields(plugin):
    engine = json.loads((Path(plugin) / "engine/engine.json").read_text(encoding="utf-8"))
    if engine.get("version") != "4.2.0-e1":
        raise SystemExit(f"engine.json version {engine.get('version')!r}: expected 4.2.0-e1 (GB Studio 4.1.3)")
    fields = engine["fields"]
    ctypes = {"UBYTE": "unsigned char", "UINT8": "unsigned char", "BYTE": "signed char"}
    got = tuple((f["key"], ctypes[f["cType"]]) for f in fields)
    if got != FIELDS:
        raise SystemExit(f"engine fields differ from the translation's: {got} != {FIELDS}")
    return fields


def runtime(plugin):
    return {"plugin": "Custom Projectile", "upstream": UPSTREAM, "engine_version": "4.2.0-e1",
            "generator": "ngpcraft/projectile_custom.py", "capacity": PLUGIN_CAPACITY,
            "public_variables": [name for name, _ in FIELDS] + ["ngc_vm_projectile_removal", "ngc_vm_variable",
                                                                 "ngc_vm_variable_set"],
            "natives": ["set_removal_script"]}


def manifest(plugin):
    return {"format": "ngpcraft-translated-plugin/1", "id": "custom_projectile", "name": "CustomProjectile",
            "upstream": UPSTREAM, "engine_files": engine_files(plugin), "fields": plugin_fields(plugin),
            "script_variables": [], "requires": [],
            "replaces": {"core/projectiles.c": "projectile_runtime.json"},
            "natives": ["set_removal_script"], "refused_natives": [], "change": CHANGE}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=("write", "check"))
    p.add_argument("--plugin", required=True, type=Path, help="a project's plugins/CustomProjectile")
    args = p.parse_args()
    data, man = runtime(args.plugin), manifest(args.plugin)
    if args.action == "write":
        write_json(OUT / "projectile_runtime.json", data)
        write_json(OUT / "manifest.json", man)
        print(f"wrote {OUT.relative_to(ROOT)}")
        return 0
    stale = [name for name, value in (("projectile_runtime.json", data), ("manifest.json", man))
             if json.loads((OUT / name).read_text(encoding="utf-8")) != json.loads(json.dumps(value))]
    if stale:
        print(f"translated CustomProjectile is stale ({', '.join(stale)}): run write")
        return 1
    print("translated CustomProjectile up to date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
