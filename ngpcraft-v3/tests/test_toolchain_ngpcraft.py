"""The NgpCraft toolchain path of build-rom (docs/TOOLCHAIN_NGPCRAFT.md).

The contract tests need nothing; the build test needs the toolchain bundled in
toolchains/ngpcraft (tools/sync_ngpcraft_toolchain.py) and compiles a small export
(its first run fills the per-user compile cache: slower).
"""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest

from ngpcraft.compiler import CompileError, analyze
from ngpcraft.emitter import export
from ngpcraft import toolchain_ngpcraft
from ngpcraft.toolchain import build_rom, check_toolchain, toolchain_kind

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "ngpcraft" / "_ngpcraft_build.py"


def driver():
    spec = importlib.util.spec_from_file_location("_ngpcraft_build_under_test", DRIVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture():
    return {"schema": "ngpcraft-ir/0.1", "start": "room", "scenes": [{"id": "room"}]}


MAP = """=== Public symbols ===
  _main                    0x00200100
  _counter                 0x00004000
  _memcpy                  0x00200200
=== Placed sections ===
  f_code           ROM 0x00200100     64 bytes  [game.asm]
  f_area           ROM 0x00004000      4 bytes  [game.asm]
  f_data           ROM 0x00200180      6 bytes  [gbvm.asm]  (RAM 0x00004004)
  f_code           ROM 0x00200200     32 bytes  [memcpy.asm]
"""


class ToolchainChoiceTests(unittest.TestCase):
    def test_kind_defaults_to_toshiba_and_unknown_is_refused(self):
        previous = os.environ.pop("NGPCRAFT_TOOLCHAIN", None)
        try:
            self.assertEqual(toolchain_kind(None), "toshiba")
            self.assertEqual(toolchain_kind("NgpCraft"), "ngpcraft")
            os.environ["NGPCRAFT_TOOLCHAIN"] = "ngpcraft"
            self.assertEqual(toolchain_kind(None), "ngpcraft")
            with self.assertRaises(CompileError):
                toolchain_kind("gcc")
        finally:
            os.environ.pop("NGPCRAFT_TOOLCHAIN", None)
            if previous is not None:
                os.environ["NGPCRAFT_TOOLCHAIN"] = previous

    def test_missing_toolchain_is_reported_not_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = check_toolchain(tmp, "ngpcraft")
            self.assertFalse(report["ready"])
            self.assertTrue(report["missing"])


class DriverContractTests(unittest.TestCase):
    def test_zero_f_data_is_accepted_and_values_are_refused(self):
        initialised_data = driver().initialised_data
        zeroes = "\tf_data section data large align=2,2\nS1:\n\tdb 0\n\tdw 0,0x0 ; two\n" \
                 "\tf_code section code large align=1,1\n\tld A,5\n"
        self.assertEqual(initialised_data(zeroes), [])
        self.assertEqual(initialised_data("\tf_data section data\nS2:\n\tdb 0,7\n"), ["db 0,7"])
        # A line the check does not understand is refused, never guessed.
        self.assertEqual(initialised_data("\tf_data section data\n\tds 4\n"), ["ds 4"])

    def test_map_reads_f_data_as_ram_and_library_modules(self):
        sections, symbols = toolchain_ngpcraft.read_map(MAP, ["game.rel", "gbvm.rel"])
        data = next(s for s in sections if s["section"] == "f_data")
        self.assertEqual((data["region"], data["address"], data["object"]), ("ram", 0x4004, "gbvm.rel"))
        library = next(s for s in sections if s["address"] == 0x200200)
        self.assertEqual(library["object"], "memcpy.asm")
        self.assertEqual(symbols["_counter"]["section"], "f_area")
        self.assertEqual(symbols["_main"]["section"], "f_code")


@unittest.skipUnless(toolchain_ngpcraft.locate(None)["ready"],
                     "NgpCraft toolchain not in toolchains/ngpcraft (tools/sync_ngpcraft_toolchain.py)")
class NgpcraftBuildTests(unittest.TestCase):
    def test_empty_game_builds_and_reports_the_toolchain(self):
        with tempfile.TemporaryDirectory() as tmp:
            export(analyze(fixture()), tmp, "rom")
            result = build_rom(tmp, kind="ngpcraft")
            self.assertTrue(result["complete_rom"])
            self.assertEqual(result["toolchain"]["kind"], "ngpcraft")
            self.assertEqual(result["toolchain"]["modules"], 3)
            self.assertGreater(len((Path(tmp) / result["rom"]).read_bytes()), 0)


if __name__ == "__main__":
    unittest.main()
