"""FIGHTING scenes: the template "versus fight" (tools/make_fight_template.py) is the test project."""
import json, os, re, tempfile, unittest
from pathlib import Path
from ngpcraft import fighting
from ngpcraft.compiler import CompileError
from ngpcraft.pipeline import export_project
from tools.make_fight_template import TEMPLATES, make, moves, uid

TEMPLATE = TEMPLATES / "ngpc_fight"


def edit(path, change):
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")


class FightingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.project = make(Path(cls.tmp.name) / "whole")
        cls.out = Path(cls.tmp.name) / "export"
        cls.manifest = export_project(cls.project, cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def refused(self, message, change):
        """change(folder) breaks a fresh copy ; the export says why."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = make(Path(tmp) / "p")
            change(folder)
            with self.assertRaisesRegex((CompileError, ValueError), message):
                export_project(folder, Path(tmp) / "out")

    def test_the_shipped_template_is_the_generated_one(self):
        files = lambda root: {p.relative_to(root).as_posix(): p.read_bytes().replace(b"\r\n", b"\n") for p in root.rglob("*") if p.is_file()}
        self.assertEqual(files(TEMPLATE), files(self.project))

    def test_export_holds_the_engine_and_the_data_once(self):
        src = self.out / "src"
        for module in fighting.MODULES:
            self.assertTrue((src / f"{fighting.unit_name(module)}.c").is_file(), module)
        data = (src / "fight_data.c").read_text(encoding="utf-8")
        self.assertEqual(data.count("static const FightChar "), 2)
        self.assertIn("fight_scenes[1]", data)
        self.assertIn("fight_callback_attach(THIS)", (src / "gbvm.c").read_text(encoding="utf-8"))

    def test_other_projects_do_not_carry_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            export_project(TEMPLATES / "ngpc", Path(tmp) / "out")
            self.assertEqual([p.name for p in (Path(tmp) / "out/src").glob("fight*")], [])
            self.assertNotIn("fight_callback", (Path(tmp) / "out/src/gbvm.c").read_text(encoding="utf-8"))

    def test_a_fight_needs_no_player_sprite(self):
        """A project made before the FIGHTING type has no default player sprite for it: the fight draws its fighters."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = make(Path(tmp) / "p")
            edit(folder / "project/settings.gbsres", lambda d: d["defaultPlayerSprites"].pop("FIGHTING"))
            export_project(folder, Path(tmp) / "out")
            self.assertIn("fight_scenes[1]", (Path(tmp) / "out/src/fight_data.c").read_text(encoding="utf-8"))

    def test_the_bars_never_scroll(self):
        """The planes panel offers a scrolling second background (1/2 by default): the bars' plane stays still."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = make(Path(tmp) / "p")
            edit(folder / "ngpcraft.json", lambda d: d["resources"][uid("scene", "fight")]["second_background"].update(
                scroll_x="1/2", scroll_y="1/2", loop_x=True, behind=True))
            export_project(folder, Path(tmp) / "out")
            for name in ("scene_actors.c", "scene_stream.c", "gbvm.c"):
                self.assertEqual((Path(tmp) / "out/src" / name).read_bytes(), (self.out / "src" / name).read_bytes(), name)

    def test_a_project_in_gb_studio_colours(self):
        """The fight reads its pictures in their own colours whatever the project's colour default (Ville Duel, 18/12:
        the bars lost their yellow and the fighters were drawn with blank tiles)."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = make(Path(tmp) / "p")
            edit(folder / "ngpcraft.json", lambda d: d["ngpc"].pop("default_color"))
            export_project(folder, Path(tmp) / "out")
            name = "src/fight_data.c"
            self.assertEqual((Path(tmp) / "out" / name).read_bytes(), (self.out / name).read_bytes())

    def test_a_shake_elsewhere_leaves_the_fight_its_fast_stream(self):
        """A shake needs the slow cell by cell stream; it reaches the fight only if the fight's own scripts shake."""
        shake = dict(command="EVENT_CAMERA_SHAKE", args=dict(units="frames", frames=10, magnitude=dict(type="number", value=2)))
        counts = []
        for scenes in (("title",), ("title", "fight")):
            with tempfile.TemporaryDirectory() as tmp:
                folder = make(Path(tmp) / "p")
                for name in scenes:
                    edit(folder / f"project/scenes/{name}/scene.gbsres", lambda d: d["script"].append(
                        dict(id=uid("event", f"shake {name}"), **shake)))
                export_project(folder, Path(tmp) / "out")
                counts.append((Path(tmp) / "out/src/scene_stream.c").read_text(encoding="utf-8").count("ngc_scroll_offset"))
        self.assertGreater(counts[0], 0)
        self.assertGreater(counts[1], counts[0])

    def test_every_animation_the_engine_asks_for_is_drawn(self):
        called = set()
        for name in ("states.c", "fight.c"):
            text = fighting._source(name)
            for found in re.findall(r"(?:fight_anim|need_anim|pose)\(f,([^;]*)\);", text):
                called |= {int(v, 16) for v in re.findall(r"0x[0-9A-F]+", found)}
            for found in re.findall(r"an\[5\]=\{([^}]*)\}", text):
                called |= {int(v, 16) for v in found.split(",")}
        self.assertGreater(len(called), 40)
        fighter = json.loads((self.project / "fighters/kai.json").read_text(encoding="utf-8"))
        self.assertEqual([hex(n) for n in sorted(called) if not fighter["animations"][n]["frames"]], [])

    def test_power_scales_the_blows(self):
        self.assertLess(moves(128)[2]["damage"], moves(256)[2]["damage"])

    def test_the_engine_gets_the_width_and_the_floor_of_the_scene(self):
        self.assertRegex(self.data(), r"\b144,0,")
        self.assertRegex(self.data(lambda d: d.update(floor=140)), r"\b144,8,")

    def data(self, change=lambda fight: None):
        with tempfile.TemporaryDirectory() as tmp:
            folder = make(Path(tmp) / "p")
            edit(folder / "ngpcraft.json", lambda d: change(d["resources"][uid("scene", "fight")]["fighting"]))
            export_project(folder, Path(tmp) / "out")
            return (Path(tmp) / "out/src/fight_data.c").read_text(encoding="utf-8")

    def script(self, folder, *added):
        edit(folder / "project/scenes/fight/scene.gbsres", lambda d: d["script"].extend(
            dict(id=uid("event", f"added {n}"), command=c, args=a) for n, (c, a) in enumerate(added)))

    def test_scripts_act_on_the_fight(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = make(Path(tmp) / "p")
            self.script(folder, *(("EVENT_NGPC_FIGHT_SET", dict(info=i, operation=o, value=dict(type="number", value=10)))
                                  for i in fighting.SETTABLE for o in fighting.OPERATIONS),
                        *(("EVENT_NGPC_FIGHT_END_ROUND", dict(winner=w)) for w in fighting.WINNERS))
            export_project(folder, Path(tmp) / "out")
            self.assertIn("fight_end", (Path(tmp) / "out/src/gbvm.c").read_text(encoding="utf-8"))
        orders = fighting._source("fight_scene.c")
        table = re.search(r"info\[ORDERS\]=\{([^}]*)\}", orders)[1].replace("&", "").split(",")
        self.assertEqual(tuple(table), fighting.SETTABLE)
        for args in (dict(info="fight_wins1", operation="set"), dict(info="fight_clock", operation="mul")):
            self.refused("expected one of", lambda p: self.script(p, ("EVENT_NGPC_FIGHT_SET", {**args, "value": dict(type="number", value=1)})))
        self.refused("expected one of", lambda p: self.script(p, ("EVENT_NGPC_FIGHT_END_ROUND", dict(winner="both"))))

    def test_refusals_say_where(self):
        sidecar = lambda folder, change: edit(folder / "ngpcraft.json", lambda d: change(d["resources"][uid("scene", "fight")]))
        scene = lambda folder, change: edit(folder / "project/scenes/fight/scene.gbsres", change)
        kai = lambda folder, change: edit(folder / "fighters/kai.json", change)
        for message, change in (
                ("no fighter in its list", lambda p: sidecar(p, lambda d: d["fighting"].update(fighters=[]))),
                ("at most 16 different", lambda p: sidecar(p, lambda d: d["fighting"].update(fighters=["fighters/kai.json"] * 2))),
                ("not found in the project", lambda p: sidecar(p, lambda d: d["fighting"].update(fighters=["fighters/none.json"]))),
                ("second_background", lambda p: sidecar(p, lambda d: d.pop("second_background"))),
                ("rows 0 to 2, 17 and 18", lambda p: sidecar(p, lambda d: d["fighting"]["hud"]["energy"][0].update(y=8))),
                ("at least 160x160", lambda p: edit(p / "project/scenes/fight/scene.gbsres", lambda d: d.update(height=19))),
                ("expected 132 to 140", lambda p: sidecar(p, lambda d: d["fighting"].update(floor=150))),
                ("kai.json: unknown field speed", lambda p: kai(p, lambda d: d.update(speed=1))),
                ("animation 0, step 0: picture 200", lambda p: kai(p, lambda d: d["animations"][0]["frames"][0].__setitem__(1, 200))),
                ("scripts 0, line 1: 'HALT'", lambda p: kai(p, lambda d: d["scripts"]["0"].__setitem__(0, "HALT"))),
                ("portrait 'fighters/x.png' not found", lambda p: kai(p, lambda d: d.update(portrait="fighters/x.png")))):
            with self.subTest(message):
                self.refused(message, change)


ENV = os.environ.get("NGC_TEST_TOSHIBA")


@unittest.skipUnless(ENV, "requires the Toshiba toolchain")
class FightingRomTests(unittest.TestCase):
    def test_the_template_links(self):
        from ngpcraft.toolchain import build_rom
        with tempfile.TemporaryDirectory() as tmp:
            export_project(TEMPLATE, Path(tmp) / "out")
            build_rom(Path(tmp) / "out", Path(ENV), kind="toshiba")
            self.assertTrue((Path(tmp) / "out/rom/game.ngc").stat().st_size > 100000)


if __name__ == "__main__":
    unittest.main()
