"""What the forge hands out, checked against the installed game: skipped where there is none (CI), so a game update that
renames a type or moves an asset shows up on the next local gate."""
from pathlib import Path
import re
import unittest

from ror2forge import assets, core, tasks
from ror2forge.toolchain import tool_command, tool_paths

GAME = core.discover().get("assembly")
READY = bool(GAME) and Path(tool_paths(core.ROOT)["ilspycmd"]).is_file()


@unittest.skipUnless(READY, "needs an installed Risk of Rain 2 and the pinned ILSpy")
class LiveGameTests(unittest.TestCase):
    def test_every_type_a_route_names_exists(self):
        listing = core.run_process(tool_command("ilspycmd") + ["--disable-updatecheck", "--list", "cisde", GAME], cwd=core.ROOT)
        types = {line.partition(" ")[2] for line in listing.stdout.splitlines()}
        named = {name for spec in tasks.CATEGORIES.values() for name in spec["inspect"] if not name.startswith("R2API.")}
        self.assertEqual(sorted(named - types), [])

    def test_every_address_in_templates_and_guides_exists(self):
        catalog = assets.installed()
        self.assertGreater(len(catalog), 10_000)
        for path in [*(core.ROOT / "templates").glob("*.cs"), *(core.ROOT / "docs").glob("*.md")]:
            used = set(re.findall(r"RoR2/[A-Za-z0-9_/ ]+\.[A-Za-z0-9]+", path.read_text(encoding="utf-8")))
            self.assertEqual(sorted(used - set(catalog)), [], path.name)


if __name__ == "__main__":
    unittest.main()
