"""Task-aware guidance and per-frame findings: the agent gets the right docs, and only warnings that mean something."""
import pathlib
import tempfile
import unittest

from ror2forge import core, tasks

ROOT = core.PACKAGE_ROOT


# What people really type, and the route that must be in the answer.
REQUESTS = {
    "add a new survivor with a custom model": "survivor", "port a character model from blender": "survivor",
    "item that gives +10% crit on kill": "item", "new equipment that teleports": "item", "lunar items drop more": "item",
    "increase move speed": "stats", "make loader jump higher": "stats", "make beetles bigger": "stats",
    "Make Commando deal 10% more damage": "stats",
    "reskin commando to be a nude futa": "skin", "skin for huntress": "skin", "two new outfits for Railgunner": "skin",
    "new boss that spawns on stage 5": "enemy", "custom elite with fire aura": "elite",
    "change bandit's voice lines": "audio", "change the main menu music": "audio",
    "artifact that doubles gold": "artifact", "lunar coin always drop": "economy", "cheaper chests": "economy",
    "show dps meter on screen": "ui", "buff that stacks bleed": "buff", "multiplayer lobby size 16": "networking",
    "a new stage": "stage", "unlock all characters": "unlock", "drones that heal": "companion",
    "networked projectile": "projectile", "harder than monsoon": "difficulty",
    "Create a procedurally generated environmental hazard": "procedural",
    "publish my mod to thunderstore": "publish", "my mod is broken after the patch": "repair",
}


class PlanTests(unittest.TestCase):
    def test_everyday_requests_reach_their_route(self):
        missed = {text: tasks.plan(text)["categories"] for text, route in REQUESTS.items()
                  if route not in tasks.plan(text)["categories"]}
        self.assertEqual(missed, {})
        self.assertEqual(set(tasks.CATEGORIES) - set(REQUESTS.values()), {"config", "skill", "vfx", "animation"})

    def test_a_simple_request_is_not_handed_the_survivor_pipeline(self):
        for text in ("Make Commando deal 10% more damage", "Create a procedurally generated environmental hazard"):
            plan = tasks.plan(text)
            self.assertEqual(len(plan["categories"]), 1, plan)
            self.assertNotIn("docs/CHARACTER_PIPELINE.md", plan["docs"])

    def test_a_crowded_request_loses_no_feature(self):
        plan = tasks.plan("Create a survivor with complex multiplayer projectile effects, 12 skins, animations, an ability "
                          "that drops items, a companion drone and audio")
        self.assertLessEqual({"survivor", "networking", "projectile", "vfx", "skin", "animation", "skill", "item",
                              "companion", "audio"}, set(plan["categories"]))
        for name in plan["categories"]:
            spec = tasks.CATEGORIES[name]
            self.assertLessEqual(set(spec["docs"]), set(plan["docs"]), name)
            self.assertLessEqual(set(spec["required"]), set(plan["required"]), name)
        self.assertLess(len(str(plan)), 8192)

    def test_every_route_names_real_documents_packages_and_commands(self):
        from ror2forge.cli import parser
        for name, spec in tasks.CATEGORIES.items():
            for doc in spec["docs"]:
                self.assertTrue((ROOT / doc).is_file(), (name, doc))
            for package in spec["required"] + spec["optional"]:
                if package.startswith("R2API."):
                    self.assertIn(package.split(".")[1], core.R2API_MODULES, name)
            self.assertIn(spec.get("template", "plugin"), core.TEMPLATES)
            for step in tasks.plan(next(iter(spec["words"])))["next"]:
                words = step.replace("<Name>", "MyMod").replace("<Team>", "Team").replace("<mod folder>", "x").replace("<zip>", "x.zip")
                parser().parse_args([word.strip('"') for word in words.split()[1:4]] if "assets" in words else words.split()[1:])

    def test_unmatched_request_is_honest(self):
        plan = tasks.plan("do something interesting")
        self.assertEqual(plan["categories"], [])
        self.assertTrue(plan["next"])


class FindingBudgetTests(unittest.TestCase):
    def audit(self, limit):
        with tempfile.TemporaryDirectory(dir=ROOT / "artifacts") as scratch:
            root = pathlib.Path(scratch)
            (root / "manifest.json").write_text(
                '{"name":"Many","version_number":"1.0.0","website_url":"","description":"d","dependencies":[]}',
                encoding="utf-8")
            (root / "src").mkdir()
            lines = ["class P {", "  void Update() {"]
            lines += ["    var o%d = FindObjectsOfType<Enemy>();" % i for i in range(15)]
            lines += ["  }", "}"]
            (root / "src/P.cs").write_text("\n".join(lines) + "\n", encoding="utf-8")
            return core.audit_project(root, findings_limit=limit)

    def test_total_is_exact_and_truncation_is_explicit(self):
        result = self.audit(12)
        self.assertEqual(result["findings_total"], 15)
        self.assertTrue(result["findings_truncated"])
        self.assertEqual(len(result["findings"]), 12)
        self.assertEqual(len(result["warnings"]), 13, result["warnings"])
        self.assertTrue(result["warnings"][-1].startswith("15 per-frame findings"))
        self.assertIn("--findings-limit 15", result["warnings"][-1])

    def test_limit_can_be_raised_without_changing_the_count(self):
        result = self.audit(20)
        self.assertEqual(result["findings_total"], 15)
        self.assertFalse(result["findings_truncated"])
        self.assertEqual(len(result["findings"]), 15)
        self.assertFalse(any("per-frame findings" in warning for warning in result["warnings"]))


class HotPathTests(unittest.TestCase):
    def findings(self, source):
        return core.hot_path_findings(source, "P.cs")

    def test_scene_search_in_update_is_flagged_with_a_line(self):
        source = "class P {\n  void Update() {\n    var e = FindObjectsOfType<Enemy>();\n  }\n}"
        hits = self.findings(source)
        self.assertEqual(len(hits), 1, hits)
        self.assertEqual(hits[0]["line"], 3)
        self.assertEqual(hits[0]["severity"], "warning")

    def test_physics_in_fixed_update_is_not_a_problem(self):
        self.assertEqual(self.findings("class P {\n  void FixedUpdate() { rb.velocity = v; }\n}"), [])

    def test_a_comment_or_string_does_not_trip_it(self):
        source = ("class P {\n  void Update() {\n    // GameObject.Find was removed\n"
                  "    var s = \"GameObject.Find(x)\";\n  }\n}")
        self.assertEqual(self.findings(core._strip_csharp(source)), [])

    def test_linq_in_update_is_a_lower_confidence_warning(self):
        hits = self.findings("class P {\n  void LateUpdate() {\n    var x = list.Where(v => v).ToList();\n  }\n}")
        self.assertEqual(len(hits), 1, hits)
        self.assertEqual(hits[0]["confidence"], "medium")

    def test_findings_reach_the_audit_payload(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "artifacts") as scratch:
            root = pathlib.Path(scratch)
            (root / "manifest.json").write_text(
                '{"name":"Hot","version_number":"1.0.0","website_url":"","description":"d","dependencies":[]}',
                encoding="utf-8")
            (root / "src").mkdir()
            (root / "src/P.cs").write_text(
                "class P {\n  void Update() {\n    var e = FindObjectsOfType<Enemy>();\n  }\n}\n", encoding="utf-8")
            result = core.audit_project(root)
        self.assertTrue(result["findings"], result["warnings"])
        self.assertEqual(result["findings"][0]["file"], "P.cs")
        self.assertTrue(any("FindObjectsOfType" in warning for warning in result["warnings"]))


if __name__ == "__main__":
    unittest.main()
