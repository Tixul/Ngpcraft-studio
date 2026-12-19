"""Continuous Scene (ngpcraft/continuous_scene.py): connected scenes joined at compile time, screen by screen.

Project: the platformer scene of tools/platform_oracle.py (gbs2 Path to Sample Town,
161 x 18 tiles, the player only) cut into three scenes (54, 54 and 53 tiles wide),
each with its slice of the picture, of the tile colours and of the collisions, placed
side by side in the editor's world view, and the Continuous Scene plugin connecting
them:
- case "auto": an Auto Connect Continuous Scene (prefix scene_cs_) in the first
  scene's On Init;
- case "set": each scene's On Init names its neighbours (Set Continuous Scene, right
  and left, offset 0).

Oracle: the uncut scene. Both projects are exported and built with the same
toolchain; the native emulator (silicon timing, noisy RAM) runs them with the same
pad schedule (platform_oracle.SCHEDULE: the player runs right and left, jumps), and
the screen must be the same at every scene tick.

  python -B -m tools.lab_continuous_scene --out <new dir> --plugin <ContinuousScenePlugin dir>
         --toolchain C:\\t900 [--toolchain-kind toshiba|ngpcraft] --emulator <dir> --bios <file>
         [--case auto|set] [--frames 720]
"""
import argparse
import json
from pathlib import Path
import shutil
import sys

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))
from tools.demo_actor_moves import ev, num  # noqa: E402,F401
from tools.demo_gbs_scene import write_json  # noqa: E402
from tools.platform_oracle import A, B, LEFT, RIGHT, SCHEDULE, encode_collisions, project_case  # noqa: E402

CUTS = (0, 54, 108)
PREFIX = "scene_cs_"
# "cross": run right through both seams to the end, then back left to the start, jumping every 40 pictures.
CROSS = ([[20, 1300, RIGHT | B], [1300, 2600, LEFT | B]]
         + [[f, f + 6, A] for f in range(40, 2600, 40)])
SCHEDULES = {"platform": SCHEDULE, "cross": CROSS}


def _crop_png(source, dest, x0, width):
    from ngpcraft.png import read_png
    from ngpcraft.continuous_scene import _write_png
    w, h, rgba = read_png(source)
    rows = [rgba[y * w + x0 * 8:y * w + (x0 + width) * 8] for y in range(h)]
    _write_png(dest, width * 8, h, [p for row in rows for p in row])


def make_project(root, plugin, case="auto"):
    """(project with the three connected scenes, the uncut project)."""
    from ngpcraft.scene_assets import decompress_tile_colors
    uncut = project_case(root / "uncut")
    path = project_case(root / "cut")
    scene_path = next((path / "project/scenes").rglob("scene.gbsres"))
    scene = json.loads(scene_path.read_text(encoding="utf-8"))
    bg_path = next(p for p in (path / "assets/backgrounds").rglob("*.gbsres")
                   if json.loads(p.read_text(encoding="utf-8"))["id"] == scene["backgroundId"])
    bg = json.loads(bg_path.read_text(encoding="utf-8"))
    width, height = scene["width"], scene["height"]
    cells = (decompress_tile_colors(scene["collisions"], "cut", "collisions") + [0] * width * height)[:width * height]
    colors = decompress_tile_colors(bg.get("tileColors") or "", "cut")
    colors = (colors + [0] * width * height)[:width * height]
    bounds = list(CUTS) + [width]
    folder = scene_path.parent
    shutil.rmtree(folder)
    ids = [scene["id"]] + [f"cs-scene-{k}" for k in range(1, len(CUTS))]
    for k, x0 in enumerate(CUTS):
        w = bounds[k + 1] - x0
        name = f"cs_{k}"
        image = bg_path.parent / f"{name}.png"
        _crop_png(bg_path.with_suffix(""), image, x0, w)
        piece_bg = {**bg, "id": f"cs-bg-{k}", "name": name, "symbol": f"bg_{name}", "filename": image.name,
                    "width": w, "imageWidth": w * 8,
                    "tileColors": encode_collisions([colors[y * width + x0 + x] for y in range(height)
                                                     for x in range(w)])}
        write_json(image.with_name(image.name + ".gbsres"), piece_bg)
        script = []
        if case == "auto" and k == 0:
            script = [ev("cs-auto", "EVENT_AUTO_CONNECT_CONTINUOUS_SCENE", scene_data_symbol_prefix=PREFIX,
                         loop_horizontally=False, loop_vertically=False)]
        if case == "set":
            if k + 1 < len(CUTS):
                script.append(ev(f"cs-right-{k}", "EVENT_SET_CONTINUOUS_SCENE", sceneId=ids[k + 1], direction="1",
                                 offset=0))
            if k > 0:
                script.append(ev(f"cs-left-{k}", "EVENT_SET_CONTINUOUS_SCENE", sceneId=ids[k - 1], direction="3",
                                 offset=0))
        piece = {**scene, "id": ids[k], "_index": scene["_index"] + k, "name": f"path/Piece {k}",
                 "symbol": f"{PREFIX}{k}", "x": scene["x"] + x0 * 8, "width": w, "backgroundId": piece_bg["id"],
                 "collisions": encode_collisions([cells[y * width + x0 + x] for y in range(height)
                                                  for x in range(w)]),
                 "script": script + list(scene.get("script") or [])}
        (folder.parent / name).mkdir(parents=True)
        write_json(folder.parent / name / "scene.gbsres", piece)
    shutil.copytree(plugin, path / "plugins/ContinuousScenePlugin")
    return path, uncut


def screens(project, out, toolchain, kind, emulator, bios, frames, schedule=SCHEDULE):
    from ngpcraft.pipeline import export_project
    from ngpcraft.toolchain import build_rom
    from tools.probe_rom import power_on_ram, verified_tick
    export_project(project, out)
    build_rom(out, Path(toolchain), kind=kind)
    rom = (out / "rom/game.ngc").read_bytes()
    build = json.loads((out / "rom/build-report.json").read_text(encoding="utf-8"))
    tick = verified_tick(rom, build)
    sys.path.insert(0, str(emulator))
    from core import native
    m = native.NativeMachine(rom, bios=Path(bios).read_bytes())
    m.set_timing_silicon(word_wait=10, bios_wait=8)
    m.reset(bios_handoff=True)
    power_on_ram(m, "noise")
    m.set_breakpoints([tick])
    pictures = []
    act_x = build["link_audit"]["public_symbols"]["_act_x"]["address"]
    xs = []
    for frame in range(frames):
        status, _ = m.run(3_000_000, record=False)
        if status.stop_status != 40:
            return pictures, xs, {"frame": frame, "status": status.stop_status, "pc": hex(m.cpu().pc)}
        pictures.append(bytes(v & 0xFF for v in m.framebuffer()) + bytes((v >> 8) & 0xF for v in m.framebuffer()))
        xs.append(int.from_bytes(bytes(m.read(act_x, 2)), "little"))
        held = 0
        for start, end, mask in schedule:
            if start <= frame < end:
                held |= mask
        m.write(0x00B0, bytes([held]))
        m.write(0x6F82, bytes([held]))
    return pictures, xs, None


def run(out, plugin, toolchain, kind, emulator, bios, case="auto", frames=720, schedule="platform"):
    out = Path(out)
    if out.exists():
        raise SystemExit(f"{out}: must not exist")
    cut, uncut = make_project(out, Path(plugin), case)
    joined, xs, stop_j = screens(cut, out / "export_cut", toolchain, kind, emulator, bios, frames, SCHEDULES[schedule])
    single, _, stop_s = screens(uncut, out / "export_uncut", toolchain, kind, emulator, bios, frames,
                                SCHEDULES[schedule])
    different = [k for k, (a, b) in enumerate(zip(joined, single)) if a != b]
    result = {"case": case, "schedule": schedule, "toolchain": kind, "frames": frames,
              "player_x_raw": [min(xs), max(xs)] if xs else None, "joined_frames": len(joined), "joined_stop": stop_j,
              "uncut_frames": len(single), "uncut_stop": stop_s, "different": len(different),
              "first_different": different[:5],
              "verdict": "PASS" if not different and len(joined) == len(single) == frames else "FAIL"}
    write_json(out / "result.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True)
    parser.add_argument("--plugin", required=True)
    parser.add_argument("--toolchain", required=True)
    parser.add_argument("--toolchain-kind", default="toshiba")
    parser.add_argument("--emulator", required=True)
    parser.add_argument("--bios", required=True)
    parser.add_argument("--case", default="auto", choices=("auto", "set"))
    parser.add_argument("--frames", type=int, default=720)
    parser.add_argument("--schedule", default="platform", choices=sorted(SCHEDULES))
    a = parser.parse_args()
    result = run(a.out, a.plugin, a.toolchain, a.toolchain_kind, a.emulator, a.bios, a.case, a.frames, a.schedule)
    print(json.dumps(result))
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
