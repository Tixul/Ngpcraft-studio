"""Translated engine plugins (docs/M8_PLUGINS_TRADUITS.md): recognised by their
files, refused when modified or unknown, a translation's conditions refused
where the project breaks them, and NO effect on a project without plugins (its
export is the same byte for byte with or without the translations registry).

The plugins come from the corpus project DungeonTrials (its own copies, read
from the zip; Platformer+ = becomingplural/GBS_PlatformerPlus@eb7488b),
Shmup Reloaded from Shin's gbs-plugins zip (corpus gbs-plugins-main.zip) and
CustomProjectile ("4.1.2 and above", corpus CustomProjectile_4.1.2_and_above.zip)."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from ngpcraft import translated
from tools import locations
from ngpcraft.compiler import CompileError

ROOT = Path(__file__).resolve().parents[1]
CORPUS = locations.CORPUS / "DungeonTrials_25.10.20.zip"
PP = "DungeonTrials/plugins/PlatformerPlus/"
APT = "DungeonTrials/plugins/Actors Pass Through Actors (4.1.2)/"
SHIN = locations.CORPUS / "gbs-plugins-main.zip"
SR = "gbs-plugins-main/Shmup Reloaded (4.1.2)/"
SR_320 = "gbs-plugins-main/Shmup Reloaded (3.2.0)/"
CP_ZIP = locations.CORPUS / "CustomProjectile_4.1.2_and_above.zip"
CP = "CustomProjectile/"
# Mico27's Camera Ex Plugin 1.0.2 (MIT), the plugins.gbstudio.dev archive, root = the plugin.
CAMX_ZIP = locations.CORPUS / "Mico27_CameraExPlugin_1.0.2.zip"
# Mico27's Collision Ex Plugin 4.3.10 (MIT), the plugins.gbstudio.dev archive, root = the plugin.
COLX_ZIP = locations.CORPUS / "Mico27_CollisionExPlugin_4.3.10.zip"
# Mico27's Fade Street 4.3.4 (MIT; fade_street.c 0BSD, Gearfo), the plugins.gbstudio.dev archive.
FS_ZIP = locations.CORPUS / "Mico27_FadeStreetPlugin_4.3.4.zip"
MS_ZIP = locations.CORPUS / "kinostl_MenuSceneType_1.0.0.zip"
MS_EXAMPLE = locations.CORPUS / "kinostl_MenuWithStates_example_main.zip"
CS_ZIP = locations.CORPUS / "Mico27_ContinuousScenePlugin_4.3.9.zip"


def extract(prefix, dest, engine_only=True, archive=CORPUS):
    """The plugin folder `prefix` of the corpus zip into dest (its engine/ only by default)."""
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            if name.startswith(prefix) and not name.endswith("/"):
                rel = name[len(prefix):]
                if engine_only and not rel.startswith("engine/"):
                    continue
                target = Path(dest) / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(name))
    return Path(dest)


def platform_project(tmp):
    from tools.platform_oracle import project_case
    return project_case(Path(tmp))


@unittest.skipUnless(CORPUS.is_file(), "corpus project DungeonTrials required")
class RecognitionTests(unittest.TestCase):
    def test_tools_output_is_up_to_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            pp = extract(PP, Path(tmp) / "pp", engine_only=False)
            apt = extract(APT, Path(tmp) / "apt", engine_only=False)
            for tool, plugin in (("tools.translate_platformer_plus", pp), ("tools.translate_actors_pass_through", apt)):
                with self.subTest(tool=tool):
                    run = subprocess.run([sys.executable, "-B", "-m", tool, "check", "--plugin", str(plugin)],
                                         cwd=ROOT, capture_output=True, text=True)
                    self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_recognised_by_files_not_by_folder_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            extract(PP, root / "plugins" / "AnyName")
            extract(APT, root / "plugins" / "Other")
            found = translated.recognize(root, ["AnyName", "Other"])
            self.assertEqual(sorted(found), ["actors_pass_through", "platformer_plus"])
            self.assertEqual(found["platformer_plus"]["folder"], "AnyName")

    def test_line_endings_are_not_a_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = extract(PP, Path(tmp) / "plugins" / "PlatformerPlus")
            path = plugin / "engine/src/states/platform.c"
            path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
            self.assertIn("platformer_plus", translated.recognize(Path(tmp), ["PlatformerPlus"]))

    def test_modified_or_unknown_plugin_refused_with_its_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plugin = extract(PP, root / "plugins" / "PlatformerPlus")
            with open(plugin / "engine/src/states/platform.c", "a", encoding="utf-8") as f:
                f.write("\n/* local change */\n")
            (plugin / "engine/src/extra.c").write_text("", encoding="utf-8")
            (root / "plugins/Mystery/engine").mkdir(parents=True)
            (root / "plugins/Mystery/engine/engine.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(CompileError) as caught:
                translated.recognize(root, ["Mystery", "PlatformerPlus"])
            message = str(caught.exception)
            self.assertIn("plugins/PlatformerPlus: differs from the translated PlatformerPlus", message)
            self.assertIn("engine/src/states/platform.c (modified)", message)
            self.assertIn("engine/src/extra.c (not in the translated plugin)", message)
            self.assertIn("plugins/Mystery: engine plugin not translated", message)

    def test_same_plugin_twice_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            extract(PP, root / "plugins" / "A")
            extract(PP, root / "plugins" / "B")
            with self.assertRaisesRegex(CompileError, "plugins/B: same plugin as plugins/A"):
                translated.recognize(root, ["A", "B"])


@unittest.skipUnless(CORPUS.is_file(), "corpus project DungeonTrials required")
class ExportTests(unittest.TestCase):
    def export(self, root, out):
        from ngpcraft.pipeline import export_project
        return export_project(root, out)

    def test_platformer_plus_replaces_the_platformer_unit(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = platform_project(Path(tmp) / "p")
            extract(PP, project / "plugins" / "PlatformerPlus")
            manifest = self.export(project, Path(tmp) / "out")
            self.assertIn("plugin:platformer_plus", manifest["features"])
            unit = next(u for u in manifest["runtime_units"] if u["id"] == "scene_platform")
            self.assertIn("becomingplural/GBS_PlatformerPlus@eb7488b", " ".join(unit["provenance"]))
            source = (Path(tmp) / "out/src/scene_actors.c").read_text(encoding="utf-8")
            self.assertIn("void ngc_platform_update(void) { pp_sync_in(); platform_update(); pp_sync_out(); }", source)
            self.assertIn("pp_overlap_player", source)
            self.assertNotIn("plat_coyote_frames", source)          # GB Studio's platform.c is gone

    def test_actors_pass_requires_zero_and_no_writer(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = platform_project(Path(tmp) / "p")
            extract(APT, project / "plugins" / "Actors Pass Through Actors (4.1.2)")
            with_plugin = self.export(project, Path(tmp) / "a")
            values = project / "project/engine_field_values.gbsres"
            data = json.loads(values.read_text(encoding="utf-8"))
            data["engineFieldValues"].append({"id": "actors_pass", "value": 1})
            values.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(CompileError, "engine field actors_pass = 1: actors passing through"):
                self.export(project, Path(tmp) / "b")
            data["engineFieldValues"].pop()
            values.write_text(json.dumps(data), encoding="utf-8")
            scene_path = next((project / "project/scenes").rglob("scene.gbsres"))
            scene = json.loads(scene_path.read_text(encoding="utf-8"))
            scene["script"] = [{"command": "EVENT_ENGINE_FIELD_SET", "id": "e1",
                                "args": {"engineFieldKey": "actors_pass", "value": {"type": "number", "value": 1}}}]
            scene_path.write_text(json.dumps(scene), encoding="utf-8")
            with self.assertRaisesRegex(CompileError, "EVENT_ENGINE_FIELD_SET writes actors_pass"):
                self.export(project, Path(tmp) / "c")
            self.assertNotIn("plugin:actors_pass_through", with_plugin["features"])   # no code: actors_pass = 0

    def test_no_effect_without_plugins(self):
        """Same export, file by file, with the translations registry emptied (fresh process:
        the engine memory table is built at import)."""
        with tempfile.TemporaryDirectory() as tmp:
            project = platform_project(Path(tmp) / "p")
            outputs = []
            for empty in (False, True):
                out = Path(tmp) / f"out{int(empty)}"
                code = ("import sys; from pathlib import Path; import ngpcraft.translated as t; "
                        + (f"t.TRANSLATED = Path({str(Path(tmp) / 'none')!r}); " if empty else "")
                        + "from ngpcraft.pipeline import export_project; export_project(sys.argv[1], sys.argv[2])")
                run = subprocess.run([sys.executable, "-B", "-c", code, str(project), str(out)],
                                     cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, run.stderr)
                outputs.append({p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()})
            self.assertEqual(sorted(outputs[0]), sorted(outputs[1]))
            for name in outputs[0]:
                self.assertEqual(outputs[0][name], outputs[1][name], name)


def shmup_project(tmp, **case):
    from tools.genre_oracle import project_case
    return project_case(Path(tmp), "shmup", keep_actors=False, **case)[0]


@unittest.skipUnless(SHIN.is_file(), "Shin's gbs-plugins zip required (corpus gbs-plugins-main.zip)")
class ShmupReloadedTests(unittest.TestCase):
    """Shmup Reloaded (4.1.2): states/shmup.c replaced, trigger.c change in the same unit.
    Its ROM against the plugin's own C: tools/lab_shmup_reloaded.py."""

    def test_tool_output_is_up_to_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = extract(SR, Path(tmp) / "sr", engine_only=False, archive=SHIN)
            run = subprocess.run([sys.executable, "-B", "-m", "tools.translate_shmup_reloaded", "check",
                                  "--plugin", str(plugin)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_recognised_other_version_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            extract(SR, root / "plugins" / "Shooter", archive=SHIN)
            self.assertEqual(translated.recognize(root, ["Shooter"])["shmup_reloaded"]["folder"], "Shooter")
            extract(SR_320, root / "plugins" / "Shmup Reloaded (3.2.0)", archive=SHIN)
            with self.assertRaises(CompileError) as caught:
                translated.recognize(root, ["Shmup Reloaded (3.2.0)"])
            self.assertIn("differs from the translated Shmup Reloaded", str(caught.exception))
            self.assertIn("engine/src/states/shmup.c (modified)", str(caught.exception))

    def test_replaces_the_shmup_unit(self):
        from ngpcraft.pipeline import export_project
        with tempfile.TemporaryDirectory() as tmp:
            project = shmup_project(Path(tmp) / "p", triggers=[(30, 0, 3, 18, "1", None)])
            extract(SR, project / "plugins" / "Shmup Reloaded (4.1.2)", archive=SHIN)
            manifest = export_project(project, Path(tmp) / "out")
            self.assertIn("plugin:shmup_reloaded", manifest["features"])
            unit = next(u for u in manifest["runtime_units"] if u["id"] == "scene_shmup")
            self.assertIn("Shmup Reloaded", " ".join(unit["provenance"]))
            self.assertIn("WTFPL", unit["license"])
            source = (Path(tmp) / "out/src/scene_actors.c").read_text(encoding="utf-8")
            self.assertIn("void ngc_shmup_update(void) { sr_sync_in(); shmup_update(); sr_sync_out(); }", source)
            self.assertIn("    if (tx + 1u >= 30u && tx <= 32u && ty <= 17u) hit = 0u;", source)
            self.assertIn("#define TILE ((short)8)", source)
            self.assertNotIn("add_signed_clamped_u16", source)        # GB Studio's shmup.c is gone

    def test_wide_world_refused(self):
        from ngpcraft.project import load_project
        from ngpcraft.scene_genres import genre_source
        from ngpcraft.world import wide_world
        with tempfile.TemporaryDirectory() as tmp:
            project_dir = shmup_project(Path(tmp) / "p")
            extract(SR, project_dir / "plugins" / "Shmup Reloaded (4.1.2)", archive=SHIN)
            project = load_project(project_dir)
            project.translated = translated.recognize(project_dir, ["Shmup Reloaded (4.1.2)"])
            scene = next(s for s in project.scenes if s["type"] == "SHMUP")
            with wide_world(True), self.assertRaisesRegex(CompileError, "Shmup Reloaded plugin over 255 tiles"):
                genre_source(project, scene, 300, 18)

    def test_no_effect_on_a_shmup_without_plugins(self):
        """A Shoot 'Em Up project exports the same bytes with the translations registry emptied."""
        with tempfile.TemporaryDirectory() as tmp:
            project = shmup_project(Path(tmp) / "p", triggers=[(30, 0, 3, 18, "1", None)])
            outputs = []
            for empty in (False, True):
                out = Path(tmp) / f"out{int(empty)}"
                code = ("import sys; from pathlib import Path; import ngpcraft.translated as t; "
                        + (f"t.TRANSLATED = Path({str(Path(tmp) / 'none')!r}); " if empty else "")
                        + "from ngpcraft.pipeline import export_project; export_project(sys.argv[1], sys.argv[2])")
                run = subprocess.run([sys.executable, "-B", "-c", code, str(project), str(out)],
                                     cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, run.stderr)
                outputs.append({p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()})
            self.assertEqual(outputs[0], outputs[1])


@unittest.skipUnless(CP_ZIP.is_file(), "CustomProjectile zip required (corpus CustomProjectile_4.1.2_and_above.zip)")
class CustomProjectileTests(unittest.TestCase):
    """CustomProjectile: core/projectiles.c replaced (scene_projectiles), its fields and
    removal native in gbvm.c. The pool against the plugin's own C (wasm and cc900):
    tools/lab_custom_projectile.py."""

    def demo(self, tmp, launches=True):
        from tools.lab_custom_projectile import demo_project
        plugin = extract(CP, Path(tmp) / "cp", engine_only=False, archive=CP_ZIP)
        project = demo_project(Path(tmp) / "p", plugin)
        if not launches:
            gun = next((project / "project/scenes").rglob("actors/gun.gbsres"))
            actor = json.loads(gun.read_text(encoding="utf-8"))
            actor["updateScript"] = [e for e in actor["updateScript"] if e["command"] != "EVENT_LAUNCH_PROJECTILE"]
            gun.write_text(json.dumps(actor, indent=2), encoding="utf-8")
        return project

    def test_tool_output_is_up_to_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = extract(CP, Path(tmp) / "cp", engine_only=False, archive=CP_ZIP)
            run = subprocess.run([sys.executable, "-B", "-m", "tools.translate_custom_projectile", "check",
                                  "--plugin", str(plugin)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_recognised_modified_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            extract(CP, root / "plugins" / "Projectiles", archive=CP_ZIP)
            self.assertEqual(translated.recognize(root, ["Projectiles"])["custom_projectile"]["folder"],
                             "Projectiles")
            source = root / "plugins/Projectiles/engine/src/core/projectiles.c"
            source.write_bytes(source.read_bytes().replace(b"MAX_PROJECTILES", b"MAX_PROJECTILES ", 1))
            with self.assertRaises(CompileError) as caught:
                translated.recognize(root, ["Projectiles"])
            self.assertIn("engine/src/core/projectiles.c (modified)", str(caught.exception))

    def test_replaces_the_projectile_unit(self):
        from ngpcraft.pipeline import export_project
        with tempfile.TemporaryDirectory() as tmp:
            manifest = export_project(self.demo(tmp), Path(tmp) / "out")
            self.assertIn("plugin:custom_projectile", manifest["features"])
            unit = next(u for u in manifest["runtime_units"] if u["id"] == "scene_projectiles")
            self.assertIn("CustomProjectile", " ".join(unit["provenance"]))
            actors = (Path(tmp) / "out/src/scene_actors.c").read_text(encoding="utf-8")
            self.assertIn("unsigned char ngc_projectile_launch(unsigned short type, unsigned short x, "
                          "unsigned short y, unsigned char angle)", actors)
            self.assertIn("short cp_x[6];", actors)                                # the plugin's 6, not 5
            self.assertLess(actors.index("proj_actor_groups[4]"), actors.index("static void cp_types"))
            gbvm = (Path(tmp) / "out/src/gbvm.c").read_text(encoding="utf-8")
            self.assertIn("if (ptr == 10u) set_removal_script(THIS);", gbvm)
            self.assertIn("ngc_cp_boot();", gbvm)
            self.assertIn("    projectile_distance = (UBYTE)6u;  /* engine field */", gbvm)
            self.assertIn("    ngc_cp_removal_set = 0u;", gbvm)                    # RAM is not zeroed at boot
            # The plugin stores variable NUMBERS: 40 is the export's heap index 10 (V3 keeps only
            # the variables used), 32 is not a variable of the export (255: reads 0, writes nothing).
            table = gbvm[gbvm.index("ngc_cp_var[256] = {"):].split("};")[0]
            values = [v.strip() for v in table.split("{", 1)[1].split(",") if v.strip()]
            self.assertEqual((len(values), values[40], values[32]), (256, "10u", "255u"))

    def test_fields_without_projectiles_refused(self):
        from ngpcraft.pipeline import export_project
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(CompileError, "CustomProjectile: its engine fields .* no scene launches"):
                export_project(self.demo(tmp, launches=False), Path(tmp) / "out")

    def test_no_effect_on_projectiles_without_plugins(self):
        """A project launching projectiles exports the same bytes with the translations registry emptied."""
        from tools.lab_projectile_events import project_case
        with tempfile.TemporaryDirectory() as tmp:
            project = project_case(Path(tmp) / "p")
            outputs = []
            for empty in (False, True):
                out = Path(tmp) / f"out{int(empty)}"
                code = ("import sys; from pathlib import Path; import ngpcraft.translated as t; "
                        + (f"t.TRANSLATED = Path({str(Path(tmp) / 'none')!r}); " if empty else "")
                        + "from ngpcraft.pipeline import export_project; export_project(sys.argv[1], sys.argv[2])")
                run = subprocess.run([sys.executable, "-B", "-c", code, str(project), str(out)],
                                     cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, run.stderr)
                outputs.append({p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()})
            self.assertEqual(outputs[0], outputs[1])


@unittest.skipUnless(CAMX_ZIP.is_file(), "Camera Ex zip required (corpus Mico27_CameraExPlugin_1.0.2.zip)")
class CameraExTests(unittest.TestCase):
    """Camera Ex: camera.c's camera_update becomes camera_ex_update in scene_actors.c,
    its natives in gbvm.c (camera_ex.py). The camera against the plugin's own C, frame by
    frame on the ROM: tools/lab_camera_ex.py."""

    def demo(self, tmp, events=True):
        from tools.lab_camera_ex import make_project
        plugin = extract("", Path(tmp) / "camx", engine_only=False, archive=CAMX_ZIP)
        project = make_project(Path(tmp) / "p", plugin)
        if not events:
            still = next((project / "project/scenes").rglob("actors/camx_static.gbsres"))
            actor = json.loads(still.read_text(encoding="utf-8"))
            actor["updateScript"] = []
            still.write_text(json.dumps(actor, indent=2), encoding="utf-8")
        return project

    def test_recognised_modified_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            extract("", root / "plugins" / "Camera", archive=CAMX_ZIP)
            self.assertEqual(translated.recognize(root, ["Camera"])["camera_ex"]["folder"], "Camera")
            source = root / "plugins/Camera/engine/src/core/camera_ex.c"
            source.write_bytes(source.read_bytes().replace(b"camera_target_count", b"camera_target_count ", 1))
            with self.assertRaises(CompileError) as caught:
                translated.recognize(root, ["Camera"])
            self.assertIn("engine/src/core/camera_ex.c (modified)", str(caught.exception))

    def test_camera_and_natives(self):
        from ngpcraft.pipeline import export_project
        with tempfile.TemporaryDirectory() as tmp:
            manifest = export_project(self.demo(tmp), Path(tmp) / "out")
            self.assertIn("plugin:camera_ex", manifest["features"])
            unit = next(u for u in manifest["runtime_units"] if u["id"] == "camera_ex")
            self.assertIn("Camera Ex Plugin 1.0.2", " ".join(unit["provenance"]))
            actors = (Path(tmp) / "out/src/scene_actors.c").read_text(encoding="utf-8")
            self.assertIn("static void camx_step(unsigned short target_x, unsigned short target_y, "
                          "unsigned char speed, unsigned char mode)", actors)
            self.assertIn("    camx_count = 0u;               /* camera_ex_reset */", actors)
            self.assertIn("unsigned char ngc_camx_move(", actors)
            gbvm = (Path(tmp) / "out/src/gbvm.c").read_text(encoding="utf-8")
            for name, index in (("vm_camera_targets_begin", 13), ("vm_camera_target_add", 14),
                                ("vm_camera_set_smooth", 15), ("vm_camera_set_lock", 16)):
                self.assertIn(f"    if (ptr == {index}u) {name}(THIS);", gbvm)
            self.assertIn("    case 3u: return (UBYTE *)camera_move_to_frames;", gbvm)

    def test_stock_camera_when_nothing_uses_it(self):
        """The plugin installed but no Camera Ex event and smoothing 0: the export is the
        one without the plugin (camera_ex_update reduces to camera_update)."""
        from ngpcraft.pipeline import export_project
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            project = self.demo(tmp, events=False)
            with_plugin = export_project(project, Path(tmp) / "a")
            shutil.rmtree(project / "plugins/CameraExPlugin")
            export_project(project, Path(tmp) / "b")
            self.assertNotIn("plugin:camera_ex", with_plugin["features"])
            for name in ("scene_actors.c", "gbvm.c", "game.c"):
                self.assertEqual((Path(tmp) / "a/src" / name).read_bytes(), (Path(tmp) / "b/src" / name).read_bytes(), name)

    def test_default_smoothing_alone_selects_the_translation(self):
        from ngpcraft.pipeline import export_project
        with tempfile.TemporaryDirectory() as tmp:
            project = self.demo(tmp, events=False)
            path = project / "project/engine_field_values.gbsres"
            values = json.loads(path.read_text(encoding="utf-8"))
            values["engineFieldValues"].append({"id": "camera_default_smooth_speed", "value": 48})
            path.write_text(json.dumps(values, indent=2), encoding="utf-8")
            manifest = export_project(project, Path(tmp) / "out")
            self.assertIn("plugin:camera_ex", manifest["features"])
            actors = (Path(tmp) / "out/src/scene_actors.c").read_text(encoding="utf-8")
            self.assertIn("    camx_speed = 48u;", actors)
            self.assertNotIn("ngc_camx_set_lock", actors)            # no native called: none emitted

    def test_natives_without_the_plugin_refused(self):
        from ngpcraft.camera_ex import support
        from types import SimpleNamespace
        with self.assertRaisesRegex(CompileError, "without the Camera Ex engine plugin"):
            support(SimpleNamespace(translated={}), "VM_CALL_NATIVE b_vm_camera_set_lock, _vm_camera_set_lock")


@unittest.skipUnless(COLX_ZIP.is_file(), "Collision Ex zip required (corpus Mico27_CollisionExPlugin_4.3.10.zip)")
class CollisionExTests(unittest.TestCase):
    """Collision Ex: GB Studio's states with the plugin's patches (tools/translate_collision_ex.py),
    its macros and collision_ex.c ported (collision_ex.py). The platformer against the plugin's
    own C, tick by tick and slot by slot: tools/lab_collision_ex.py."""

    def demo(self, tmp, case="events", scene_type=None, script=True):
        from tools.lab_collision_ex import make_project
        plugin = extract("", Path(tmp) / "colx", engine_only=False, archive=COLX_ZIP)
        project = make_project(Path(tmp) / "p", plugin, case, scene_type)
        if not script:
            scene_path = next((project / "project/scenes").rglob("scene.gbsres"))
            scene = json.loads(scene_path.read_text(encoding="utf-8"))
            scene["script"] = []
            scene_path.write_text(json.dumps(scene, indent=2), encoding="utf-8")
        return project

    def test_tool_up_to_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = extract("", Path(tmp) / "colx", engine_only=False, archive=COLX_ZIP)
            run = subprocess.run([sys.executable, "-B", "-m", "tools.translate_collision_ex", "check",
                                  "--plugin", str(plugin)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_recognised_modified_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            extract("", root / "plugins" / "Collision", archive=COLX_ZIP)
            self.assertEqual(translated.recognize(root, ["Collision"])["collision_ex"]["folder"], "Collision")
            source = root / "plugins/Collision/engine/src/collision_ex.c"
            source.write_bytes(source.read_bytes().replace(b"prev_valid = TRUE;", b"prev_valid = 2;", 1))
            with self.assertRaises(CompileError) as caught:
                translated.recognize(root, ["Collision"])
            self.assertIn("engine/src/collision_ex.c (modified)", str(caught.exception))

    def test_fields_after_every_core_index(self):
        from ngpcraft.gbvm.assembler import ENGINE_MEMORY
        last = ENGINE_MEMORY["fight_end"]
        self.assertEqual([ENGINE_MEMORY[k] for k in ("player_override_tile_collision", "collided_tile_dir")],
                         [last + 1, last + 8])

    def test_platform_states_and_natives(self):
        from ngpcraft.pipeline import export_project
        with tempfile.TemporaryDirectory() as tmp:
            manifest = export_project(self.demo(tmp), Path(tmp) / "out")
            self.assertIn("plugin:collision_ex", manifest["features"])
            unit = next(u for u in manifest["runtime_units"] if u["id"] == "collision_ex")
            self.assertIn("Collision Ex Plugin 4.3.10", " ".join(unit["provenance"]))
            actors = (Path(tmp) / "out/src/scene_actors.c").read_text(encoding="utf-8")
            self.assertIn("tile = COLLISION_EX_HIT(tile_col_test_range_x(PLAYER_TILE_COL(COLLISION_TOP), new_tile_y, "
                          "tile_x_start, tile_x_end), COLLISION_EX_DIR_DOWN);", actors)
            self.assertIn("#define PLAYER_TILE_COL(mask) (mask)", actors)     # override 0, never written
            self.assertIn("static void collision_ex_tile_update(void)", actors)
            gbvm = (Path(tmp) / "out/src/gbvm.c").read_text(encoding="utf-8")
            self.assertIn("    if (ptr == 17u) vm_get_tile_collision(THIS);", gbvm)
            self.assertIn("    if (ptr == 18u) vm_assign_player_tile_script(THIS);", gbvm)
            self.assertIn("void ngc_vm_tile_event(unsigned char slot)", gbvm)
            self.assertIn("    ngc_cx_boot();", gbvm)

    def test_override_and_box(self):
        from ngpcraft.pipeline import export_project
        with tempfile.TemporaryDirectory() as tmp:
            export_project(self.demo(tmp, "override"), Path(tmp) / "a")
            actors = (Path(tmp) / "a/src/scene_actors.c").read_text(encoding="utf-8")
            self.assertIn("#define PLAYER_TILE_COL(mask) (player_override_tile_collision ? "
                          "player_override_tile_collision : (mask))", actors)
            self.assertIn("    player_override_tile_collision = 1u;", (Path(tmp) / "a/src/gbvm.c").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            export_project(self.demo(tmp, "box"), Path(tmp) / "b")
            self.assertIn("bounding box", (Path(tmp) / "b/src/scene_actors.c").read_text(encoding="utf-8"))

    def test_topdown_patched(self):
        from ngpcraft.pipeline import export_project
        with tempfile.TemporaryDirectory() as tmp:
            export_project(self.demo(tmp, scene_type="TOPDOWN"), Path(tmp) / "out")
            actors = (Path(tmp) / "out/src/scene_actors.c").read_text(encoding="utf-8")
            self.assertIn("if (COLLISION_EX_HIT(col_range_y(PLAYER_TILE_COL(8u), (unsigned char)(tile - 1u), ts, te), "
                          "COLLISION_EX_DIR_LEFT)) player_moving = 0u;", actors)
            self.assertIn("void ngc_topdown_init(void)\n{\n    COLLISION_EX_INIT();", actors)

    def test_unused_plugin_changes_nothing(self):
        """The plugin installed, none of its events, override 0: GB Studio's states, byte for byte."""
        from ngpcraft.pipeline import export_project
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            project = self.demo(tmp, script=False)
            with_plugin = export_project(project, Path(tmp) / "a")
            shutil.rmtree(project / "plugins/CollisionExPlugin")
            export_project(project, Path(tmp) / "b")
            self.assertNotIn("plugin:collision_ex", with_plugin["features"])
            for name in ("scene_actors.c", "gbvm.c", "game.c"):
                self.assertEqual((Path(tmp) / "a/src" / name).read_bytes(), (Path(tmp) / "b/src" / name).read_bytes(), name)

    def test_point_and_click_enter_refused(self):
        from ngpcraft.pipeline import export_project
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(CompileError, "Point & Click scene: not delivered"):
                export_project(self.demo(tmp, scene_type="POINTNCLICK"), Path(tmp) / "out")


@unittest.skipUnless(FS_ZIP.is_file(), "Fade Street zip required (corpus Mico27_FadeStreetPlugin_4.3.4.zip)")
class FadeStreetTests(unittest.TestCase):
    """Fade Street: palette buffers, script-driven fades and three natives (fade_street.py).
    Against the plugin's own C, picture by picture, one scene and a scene change:
    tools/lab_fade_street.py."""

    def demo(self, tmp, case="scene"):
        from tools.lab_fade_street import make_project
        plugin = extract("", Path(tmp) / "fs", engine_only=False, archive=FS_ZIP)
        return make_project(Path(tmp) / "p", plugin, case)

    def scene(self, project):
        path = next((project / "project/scenes").rglob("scene.gbsres"))
        return path, json.loads(path.read_text(encoding="utf-8"))

    def test_recognised_modified_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            extract("", root / "plugins" / "Fade", archive=FS_ZIP)
            self.assertEqual(translated.recognize(root, ["Fade"])["fade_street"]["folder"], "Fade")
            source = root / "plugins/Fade/engine/src/fade_street/fade_street.c"
            source.write_bytes(source.read_bytes().replace(b"return;", b"", 1))
            with self.assertRaises(CompileError) as caught:
                translated.recognize(root, ["Fade"])
            self.assertIn("engine/src/fade_street/fade_street.c (modified)", str(caught.exception))

    def test_dmg_palette_last_index(self):
        from ngpcraft.gbvm.assembler import ENGINE_MEMORY
        self.assertEqual(ENGINE_MEMORY["DMG_palette"], max(v for k, v in ENGINE_MEMORY.items() if k != "DMG_palette") + 1)

    def test_buffers_fades_and_natives(self):
        from ngpcraft.pipeline import export_project
        with tempfile.TemporaryDirectory() as tmp:
            manifest = export_project(self.demo(tmp), Path(tmp) / "out")
            self.assertIn("plugin:fade_street", manifest["features"])
            unit = next(u for u in manifest["runtime_units"] if u["id"] == "fade_street")
            self.assertIn("Fade Street 4.3.4", " ".join(unit["provenance"]))
            # every background slot of the scene compiled by identity (palette_load)
            slots = {slot for _, slot, _ in manifest["scene_engine"]["palette_entries"]}
            self.assertGreaterEqual(len(slots), 4)
            gbvm = (Path(tmp) / "out/src/gbvm.c").read_text(encoding="utf-8")
            for line in ("static UWORD ngc_fs_bkg[32];", "    if (ptr == 19u) set_single_sprite_colour(THIS);",
                         "    if (ptr == 20u) set_single_bkg_colour(THIS);", "    if (ptr == 21u) set_all_palettes(THIS);",
                         "    dest = (options & 2u) ? ngc_fs_bkg : ngc_fs_spr;",
                         "    ngc_fs_push();  /* interrupts.c VBL_isr: Fade Street's palette copy */",
                         "    ngc_fs_boot();  /* core.c fade_init, as Fade Street patches it */"):
                self.assertIn(line, gbvm)
            self.assertEqual(gbvm.count("static void vm_load_palette("), 1)

    def test_scene_change_keeps_the_buffers(self):
        from ngpcraft.pipeline import export_project
        with tempfile.TemporaryDirectory() as tmp:
            manifest = export_project(self.demo(tmp, "scenes"), Path(tmp) / "out")
            self.assertIn("fades", manifest["features"])
            game = (Path(tmp) / "out/src/game.c").read_text(encoding="utf-8")
            self.assertIn("    ngc_fs_scene();  /* Fade Street: load_scene loads no palette, the buffers stay */", game)
            gbvm = (Path(tmp) / "out/src/gbvm.c").read_text(encoding="utf-8")
            self.assertIn("static void fade_in(void) {\n}", gbvm)
            self.assertIn("    /* reset all palettes to white */\n    ngc_fs_boot();", gbvm)

    def test_refusals(self):
        from ngpcraft.pipeline import export_project
        from tools.demo_actor_moves import ev
        with tempfile.TemporaryDirectory() as tmp:
            project = self.demo(tmp)
            path, scene = self.scene(project)
            scene["script"].append(ev("fs-vol", "GF_EVENT_FADE_STREET_VOLUME", start_l=1, start_r=1, end_l=8, end_r=8, total_frames=60))
            path.write_text(json.dumps(scene, indent=2), encoding="utf-8")
            with self.assertRaisesRegex(CompileError, "volume event writes NR50_REG"):
                export_project(project, Path(tmp) / "a")
        with tempfile.TemporaryDirectory() as tmp:
            project = self.demo(tmp)
            path, scene = self.scene(project)
            bg = next(p for p in (project / "assets/backgrounds").glob("*.gbsres")
                      if json.loads(p.read_text(encoding="utf-8"))["id"] == scene["backgroundId"])
            data = json.loads(bg.read_text(encoding="utf-8"))
            data["autoColor"] = True
            bg.write_text(json.dumps(data, indent=2), encoding="utf-8")
            with self.assertRaisesRegex(CompileError, "automatic or native colour"):
                export_project(project, Path(tmp) / "b")

    def test_sdas_syntax_of_plugin_events(self):
        """sdas binary constants and blank-separated macro arguments (Fade Street's raw GBVM)."""
        from ngpcraft.gbvm.assembler import _Expr, _split_blank_args
        self.assertEqual(_Expr("0b10000001", {}, "t").value(), 129)
        self.assertEqual(_split_blank_args("b_set_all_palettes _set_all_palettes"),
                         ["b_set_all_palettes", "_set_all_palettes"])
        self.assertEqual(_split_blank_args("^/(_DMG_palette + 1)/ 0x1234"), ["^/(_DMG_palette + 1)/", "0x1234"])


@unittest.skipUnless(MS_ZIP.is_file() and MS_EXAMPLE.is_file(),
                     "Menu Scene Type zips required (corpus kinostl_MenuSceneType_1.0.0.zip, "
                     "kinostl_MenuWithStates_example_main.zip)")
class MenuSceneTests(unittest.TestCase):
    """Menu Scene Type: the MENU_SCREEN scene type, the menu state table and 10 natives
    (menu_scene.py). Against the plugin's own C, call by call, on its example project:
    tools/lab_menu_scene.py."""

    def test_recognised_modified_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            extract("", root / "plugins" / "Menu", archive=MS_ZIP)
            self.assertEqual(translated.recognize(root, ["Menu"])["menu_scene"]["folder"], "Menu")
            source = root / "plugins/Menu/engine/src/lib/menu_states/menu_state_system.c"
            source.write_bytes(source.read_bytes().replace(b"CHOICE_NONE=0", b"CHOICE_NONE=4", 1))
            with self.assertRaises(CompileError) as caught:
                translated.recognize(root, ["Menu"])
            self.assertIn("engine/src/lib/menu_states/menu_state_system.c (modified)", str(caught.exception))

    def test_example_project(self):
        from ngpcraft.pipeline import export_project
        from tools.lab_menu_scene import make_project
        with tempfile.TemporaryDirectory() as tmp:
            manifest = export_project(make_project(Path(tmp) / "p"), Path(tmp) / "out")
            self.assertIn("plugin:menu_scene", manifest["features"])
            unit = next(u for u in manifest["runtime_units"] if u["id"] == "menu_scene")
            self.assertIn("Menu Scene Type 1.0.0", " ".join(unit["provenance"]))
            gbvm = (Path(tmp) / "out/src/gbvm.c").read_text(encoding="utf-8")
            for line in ("    if (ptr == 24u) invokeMenuState(THIS);", "    if (ptr == 27u) runActorScript(THIS);",
                         "    ngc_ms_on_overlay = 1u;   /* show_actors_on_overlay = TRUE */",
                         "        ngc_ms_on_overlay = ngc_ms_save_overlay;",
                         "    if (s[0] == 0xFFFFu) { if (lock) *lock = SCRIPT_TERMINATED; return; }",
                         "    status = (UBYTE *)VM_REF_TO_PTR(menu_status_id);",
                         "    ngc_ms_boot();  /* Menu Scene Type's statics (.bss on the Game Boy) */"):
                self.assertIn(line, gbvm)
            sprites = (Path(tmp) / "out/src/scene_sprites.c").read_text(encoding="utf-8")
            self.assertIn("ngc_ms_sprites_commit(void)", sprites)
            self.assertIn("        if ((*a & 0x18u) == 0x10u) *a |= 0x08u;", sprites)
            # a plugin event's actor field in a custom script is the script's argument (GB Studio
            # rewrites it from the plugin's own fields, custom_events.plugin_fields)
            self.assertIn("VM_PUSH_VALUE           ^/(.SCRIPT_ARG_0_ACTOR - 2)/",
                          manifest["scripts"]["script_0"]["source"])

    def test_text_areas_refused(self):
        from ngpcraft.pipeline import export_project
        from tools.lab_menu_scene import make_project
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(CompileError, "MENU_PREPARE_TEXT_AREAS: translated Menu Scene Type: text areas.*GB Studio, 28"):
                export_project(make_project(Path(tmp) / "p", text_areas=True), Path(tmp) / "out")

    def test_options(self):
        from ngpcraft.menu_scene import _options
        self.assertEqual(_options("UI_MENU_STANDARD | UI_MENU_CANCEL_B"), 2)
        with self.assertRaisesRegex(CompileError, "GB Studio's own build stops there too"):
            _options("UI_MENU_LAST_0 | UI_MENU_CANCEL_B")

    def test_plugin_fields_lookup(self):
        """handlerCommon.ts buildFieldsLookup on the fields the bridge sends: groups flattened."""
        from ngpcraft.gbvm.custom_events import plugin_fields_lookup
        conditions = [{"key": "textArea", "eq": 0}]
        event = {"fields": [{"key": "actor", "type": "actor"},
                            {"type": "group", "fields": [{"key": "v", "type": "variable", "conditions": conditions}]},
                            {"key": "w", "type": "checkbox", "conditions": {"__undef__": 1}},
                            {"label": "no key"}, {"key": "t", "type": {"__undef__": 1}}]}
        self.assertEqual(plugin_fields_lookup(event),
                         {"actor": {"type": "actor"}, "v": {"type": "variable", "conditions": conditions},
                          "w": {"type": "checkbox"}, "t": {"type": None}})


class NotTranslatedTests(unittest.TestCase):
    """Engine plugins studied and not translated say what to do instead."""

    def test_continuous_scene_points_to_wide_scenes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            extract("", root / "plugins" / "Cont", engine_only=False, archive=CS_ZIP)
            with self.assertRaises(CompileError) as caught:
                translated.recognize(root, ["Cont"])
            text = str(caught.exception)
            self.assertIn("plugins/Cont: engine plugin not translated", text)
            self.assertIn("4095 tiles per axis", text)
            self.assertIn("(Help > NGPC differences from GB Studio, 28)", text)


@unittest.skipUnless(CS_ZIP.is_file(), "Continuous Scene plugin zip required")
class ContinuousSceneTests(unittest.TestCase):
    """Continuous Scene: the connected scenes joined at compile time into one scene
    (continuous_scene.py). The screen against the uncut scene: tools/lab_continuous_scene.py."""

    def cut(self, tmp, case="auto"):
        from tools.lab_continuous_scene import make_project
        plugin = extract("", Path(tmp) / "cs", engine_only=False, archive=CS_ZIP)
        return make_project(Path(tmp) / "p", plugin, case)

    @staticmethod
    def scenes(project):
        return {s.parent.name: (s, json.loads(s.read_text(encoding="utf-8")))
                for s in (project / "project/scenes").rglob("scene.gbsres")}

    @staticmethod
    def edit(path, change):
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def stitch(self, project, out):
        from ngpcraft.continuous_scene import stitch
        return stitch(project, out)

    def test_joined_like_the_uncut_scene(self):
        from ngpcraft.png import read_png
        from ngpcraft.scene_assets import decompress_tile_colors
        for case in ("auto", "set"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                cut, uncut = self.cut(tmp, case)
                report = self.stitch(cut, Path(tmp) / "out")
                self.assertEqual(report[0]["members"], [["path/Piece 0", 0, 0], ["path/Piece 1", 54, 0],
                                                        ["path/Piece 2", 108, 0]])
                out = Path(tmp) / "out"
                self.assertFalse((out / "plugins/ContinuousScenePlugin").exists())
                (_, joined), = self.scenes(out).values()
                (_, single), = self.scenes(uncut).values()
                self.assertEqual((joined["width"], joined["height"]), (161, 18))
                self.assertEqual(joined["script"], [])
                n = 161 * 18
                cells = lambda s: (decompress_tile_colors(s["collisions"], "t", "collisions") + [0] * n)[:n]
                self.assertEqual(cells(joined), cells(single))
                image = next(out.rglob("continuous_scene_cs_0.png"))
                original = next(p for p in (uncut / "assets/backgrounds").glob("*.png")
                                if read_png(p)[:2] == (1288, 144))
                self.assertEqual(read_png(image), read_png(original))

    def test_export_compiles_one_scene(self):
        from ngpcraft.pipeline import export_project
        with tempfile.TemporaryDirectory() as tmp:
            cut, _ = self.cut(tmp)
            manifest = export_project(cut, Path(tmp) / "out")
            self.assertEqual([j["scene"] for j in manifest["continuous_scene"]], ["path/Piece 0"])
            self.assertEqual(manifest["project"]["root"], str(cut))

    def test_scripts_follow_their_scene(self):
        with tempfile.TemporaryDirectory() as tmp:
            cut, _ = self.cut(tmp)
            scenes = self.scenes(cut)
            folder = scenes["cs_1"][0].parent / "actors"
            folder.mkdir()
            actor = {"_resourceType": "actor", "id": "cs-npc", "_index": 0, "name": "npc", "symbol": "actor_cs_npc",
                     "prefabId": "", "coordinateType": "tiles", "x": 3, "y": 10, "spriteSheetId": "", "direction": "down", "moveSpeed": 1,
                     "animSpeed": 15, "paletteId": "", "isPinned": False, "persistent": False,
                     "collisionGroup": "", "collisionExtraFlags": [], "frame": 0, "animate": False,
                     "prefabScriptOverrides": {}, "script": [], "startScript": [], "hit1Script": [],
                     "hit2Script": [], "hit3Script": [],
                     "updateScript": [
                         {"command": "EVENT_ACTOR_MOVE_TO", "id": "m", "args": {
                             "actorId": "$self$", "x": {"type": "number", "value": 3},
                             "y": {"type": "number", "value": 10}, "units": "tiles", "moveType": "horizontal",
                             "collideWith": [], "lockDirection": []}},
                         {"command": "EVENT_ACTOR_GET_POSITION", "id": "g", "args": {
                             "actorId": "$self$", "vectorX": "L0", "vectorY": "L1", "units": "pixels"}},
                         {"command": "EVENT_SWITCH_SCENE", "id": "s", "args": {
                             "sceneId": "cs-scene-2", "x": {"type": "number", "value": 2},
                             "y": {"type": "number", "value": 5}, "direction": "", "fadeSpeed": "2"}}]}
            (folder / "npc.gbsres").write_text(json.dumps(actor, indent=2), encoding="utf-8")
            self.stitch(cut, Path(tmp) / "out")
            moved = json.loads(next((Path(tmp) / "out").rglob("scene_cs_1_npc.gbsres")).read_text(encoding="utf-8"))
            self.assertEqual((moved["x"], moved["y"]), (57, 10))
            move, store, back, switch = moved["updateScript"]
            self.assertEqual(move["args"]["x"], {"type": "number", "value": 57})
            self.assertEqual(back["args"]["value"]["valueB"], {"type": "number", "value": 54 * 8})
            (_, joined), = self.scenes(Path(tmp) / "out").values()
            self.assertEqual((switch["args"]["sceneId"], switch["args"]["x"]["value"]), (joined["id"], 110))

    def test_entry_and_strips_when_inits_differ(self):
        with tempfile.TemporaryDirectory() as tmp:
            cut, _ = self.cut(tmp)
            mark = {"command": "EVENT_SET_VALUE", "id": "mark", "args": {"variable": "0",
                                                                       "value": {"type": "number", "value": 7}}}
            self.edit(self.scenes(cut)["cs_1"][0], lambda s: s["script"].append(mark))
            self.stitch(cut, Path(tmp) / "out")
            (path, joined), = self.scenes(Path(tmp) / "out").values()
            self.assertEqual(joined["script"], [])               # the game enters piece 0, whose On Init is empty
            strips = sorted((t["x"], t["width"]) for t in (json.loads(p.read_text(encoding="utf-8"))
                                                           for p in (path.parent / "triggers").glob("*.gbsres")))
            self.assertEqual(strips, [(54, 1), (107, 1)])

    def test_refusals(self):
        cases = {
            "loops the world": lambda c: self.edit(c["cs_0"][0], lambda s: s["script"][0]["args"].update(
                loop_horizontally=True)),
            "Get Scroll Offset": lambda c: self.edit(c["cs_2"][0], lambda s: s["script"].append(
                {"command": "EVENT_GET_SCROLL_OFFSET", "id": "o", "args": {"x_variable": "0", "y_variable": "1"}})),
            "differ in type": lambda c: self.edit(c["cs_2"][0], lambda s: s.update(type="TOPDOWN")),
            "If Current Scene Is": lambda c: self.edit(c["cs_0"][0], lambda s: s["script"].append(
                {"command": "EVENT_IF_CURRENT_SCENE_IS", "id": "i", "args": {"sceneId": "cs-scene-1"},
                 "children": {"true": [], "false": []}})),
        }
        for words, change in cases.items():
            with self.subTest(words), tempfile.TemporaryDirectory() as tmp:
                cut, _ = self.cut(tmp)
                change(self.scenes(cut))
                with self.assertRaises(CompileError) as caught:
                    self.stitch(cut, Path(tmp) / "out")
                self.assertIn(words, str(caught.exception))
                self.assertIn("(Help > NGPC differences from GB Studio, 28)", str(caught.exception))

    def test_modified_plugin_is_refused(self):
        from ngpcraft.pipeline import export_project
        with tempfile.TemporaryDirectory() as tmp:
            cut, _ = self.cut(tmp)
            source = cut / "plugins/ContinuousScenePlugin/engine/src/core/continuous_scene.c"
            source.write_bytes(source.read_bytes() + b"\n")
            with self.assertRaises(CompileError) as caught:
                export_project(cut, Path(tmp) / "out")
            self.assertIn("4095 tiles per axis", str(caught.exception))


class LinkerTests(unittest.TestCase):
    """scene_link.py cases met by DungeonTrials (Adventure + Platformer in one ROM)."""

    def test_same_name_types_get_a_variant_per_scene_engine(self):
        from ngpcraft.scene_link import link_file
        a = "typedef enum\n{\n    GROUND_STATE = 0,\n    DASH_STATE\n} state_e;\nstate_e adv_state;\nvoid ngc_x(void)\n{\n    adv_state = GROUND_STATE;\n}\n"
        b = "typedef enum\n{\n    FALL_STATE = 0,\n    GROUND_STATE\n} state_e;\nstate_e plat_state;\nvoid ngc_x(void)\n{\n    plat_state = GROUND_STATE;\n}\n"
        text, _ = link_file("x.c", [a, b])
        self.assertIn("} state_e__v1;", text)
        self.assertIn("} state_e__v2;", text)
        self.assertIn("state_e__v1 adv_state;", text)
        self.assertIn("plat_state = GROUND_STATE__v2;", text)
        self.assertIn("adv_state = GROUND_STATE__v1;", text)

    def test_boot_runs_whatever_the_first_scene(self):
        from ngpcraft.scene_link import link_file
        boot = "short v;\nvoid ngc_p_boot(void)\n{\n    v = 5;\n}\n"
        other = "short w;\nvoid ngc_q(void)\n{\n    w = 1;\n}\n"
        text, _ = link_file("x.c", [other, boot, boot])
        self.assertIn("void ngc_p_boot(void)\n{\n    s1_ngc_p_boot();", text)
        with self.assertRaisesRegex(CompileError, "ngc_p_boot differs between scenes"):
            link_file("x.c", [boot, boot.replace("v = 5", "v = 6")])

    def test_pointer_variables(self):
        from ngpcraft.scene_link import link_file
        a = "short *edge;\nvoid ngc_x(void)\n{\n    edge = 0;\n}\n"
        text, report = link_file("x.c", [a, a])
        self.assertIn("short * edge;", text)
        self.assertEqual(report["ram_bytes"], 4)


@unittest.skipUnless(os.environ.get("NGC_TEST_TOSHIBA"), "requires the Toshiba toolchain (NGC_TEST_TOSHIBA)")
class ScriptMemoryTests(unittest.TestCase):
    def test_cc900_sizes_script_memory_as_gbvm(self):
        """cc900 folds 164 + (25 * 64) to 228 (measured 2026-10-10): the emitted declaration,
        compiled by cc900, has VM_HEAP_SIZE + VM_MAX_CONTEXTS * VM_CONTEXT_STACK_SIZE words."""
        from ngpcraft.gbvm import emit
        source = Path(emit.__file__).read_text(encoding="utf-8")
        start = source.index('"UWORD script_memory[')
        line = source[start:source.index("];", start) + 3]
        declaration = "".join(part.strip().strip('"') for part in line.split('"\n'))
        toolchain = Path(os.environ["NGC_TEST_TOSHIBA"])
        env = dict(os.environ, THOME=str(toolchain), PATH=str(toolchain / "bin") + os.pathsep + os.environ["PATH"])
        for heap, contexts, stride in ((164, 25, 64), (164, 5, 16), (164, 1, 16), (8, 2, 120)):
            with self.subTest(contexts=contexts, stride=stride), tempfile.TemporaryDirectory() as tmp:
                c = Path(tmp) / "m.c"
                c.write_text(f"#define UWORD unsigned short\n#define VM_HEAP_SIZE {heap}\n#define VM_MAX_CONTEXTS "
                             f"{contexts}\n#define VM_CONTEXT_STACK_SIZE {stride}\n{declaration}\n",
                             encoding="utf-8")
                subprocess.run(["cc900", "-S", "m.c"], cwd=tmp, env=env, capture_output=True, check=True)
                asm = (Path(tmp) / "m.asm").read_text(encoding="latin-1")
                self.assertIn(f"dsb {2 * (heap + contexts * stride)}", asm)


if __name__ == "__main__":
    unittest.main()
