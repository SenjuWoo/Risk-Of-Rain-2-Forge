"""Reproducers and contracts from the 1.17.0 owner upgrade.

Each class names the defect it reproduces: digests that missed compiled sources or depended on where the forge
lives, a doctor that passed with a broken toolchain, usage errors that were not data, a reader failure that blocked
packaging, releases that were never pruned, and listings that could drift from the parser.
"""
import contextlib
import io
import json
import pathlib
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from ror2forge import cli, core, project_ops, verify

REAL_ROOT = core.PACKAGE_ROOT


def scratch() -> pathlib.Path:
    area = REAL_ROOT / "artifacts/test-temp"
    area.mkdir(parents=True, exist_ok=True)
    return pathlib.Path(tempfile.mkdtemp(dir=area))


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class Workspace(unittest.TestCase):
    def setUp(self):
        self.root = scratch()
        self.addCleanup(shutil.rmtree, self.root, True)
        (self.root / "templates").mkdir()
        for name in core.TEMPLATES:
            shutil.copyfile(REAL_ROOT / "templates" / f"{name}.cs", self.root / "templates" / f"{name}.cs")
        patcher = mock.patch.object(core, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)


class DigestTests(Workspace):
    def test_a_compiled_source_in_a_folder_named_content_changes_the_digest(self):
        folder = pathlib.Path(core.new_mod("Mod", "Team")["project"])
        nested = folder / "src/content/Extra.cs"
        nested.parent.mkdir()
        nested.write_text("class A {}", encoding="utf-8")
        before = core.source_digest(folder)
        nested.write_text("class B {}", encoding="utf-8")
        self.assertNotEqual(before, core.source_digest(folder))

    def test_packaged_content_in_a_folder_named_bin_changes_the_package_digest(self):
        folder = pathlib.Path(core.new_mod("Mod", "Team")["project"])
        asset = folder / "content/bin/data.bytes"
        asset.parent.mkdir(parents=True)
        asset.write_bytes(b"1")
        before = core.package_digest(folder)
        asset.write_bytes(b"2")
        self.assertNotEqual(before, core.package_digest(folder))

    def test_a_moved_workspace_keeps_its_digest(self):
        folder = pathlib.Path(core.new_mod("Mod", "Team")["project"])
        before = core.source_digest(folder)
        moved = scratch()
        self.addCleanup(shutil.rmtree, moved, True)
        shutil.copytree(folder, moved / "projects/Mod")
        with mock.patch.object(core, "ROOT", moved):
            self.assertEqual(before, core.source_digest(moved / "projects/Mod"))


class DoctorTests(unittest.TestCase):
    def report(self, which="dotnet", discover=None, tools_present=True):
        results = [subprocess.CompletedProcess([], 0, "10.0.404 [SDK]\n", ""), subprocess.CompletedProcess([], 0, "10.0.404", "")]
        found = discover or mock.Mock(return_value={"game_dir": None, "profiles": [], "game_searched": ["X:/none"]})
        present = pathlib.Path.is_file if tools_present else (lambda path: "tools" not in path.parts and pathlib.Path.exists(path))
        with mock.patch.object(core, "discover", found), mock.patch.object(core.shutil, "which", return_value=which), \
                mock.patch.object(core.subprocess, "run", side_effect=results), \
                mock.patch.object(core, "wwise_status", return_value={}), \
                mock.patch("ror2forge.toolchain.tool_paths", return_value={
                    "ilspycmd": str(REAL_ROOT / ("forge.py" if tools_present else "tools/absent.exe"))}), \
                mock.patch.object(pathlib.Path, "is_file", present):
            return core.doctor()

    def test_a_missing_game_is_reported_with_its_fix_but_does_not_fail(self):
        report = self.report()
        self.assertTrue(report["valid"])
        self.assertTrue(report["checks"]["toolchain"]["ok"] and report["checks"]["payload"]["ok"])
        problem = report["checks"]["discovery"]["problems"][0]
        self.assertIn("ROR2_GAME_DIR", problem["fix"])
        self.assertEqual(problem["searched"], ["X:/none"])

    def test_missing_tools_fail_with_the_setup_fix(self):
        report = self.report(tools_present=False)
        self.assertFalse(report["valid"])
        self.assertIn("forge setup", report["failures"][0]["fix"])

    def test_no_sdk_fails_and_names_the_install(self):
        report = self.report(which=None)
        self.assertFalse(report["valid"])
        self.assertIn(".NET 10 SDK", report["failures"][0]["fix"])

    def test_a_wrong_game_override_is_a_named_failure_not_a_traceback(self):
        report = self.report(discover=mock.Mock(side_effect=ValueError("Configured ROR2_GAME_DIR/game_dir (X:/bad) does not contain")))
        self.assertFalse(report["valid"])
        self.assertEqual(report["failures"][0]["check"], "discovery")
        self.assertIn("unset ROR2_GAME_DIR", report["failures"][0]["fix"])


class CliContractTests(unittest.TestCase):
    def test_usage_errors_are_json_with_usage_and_a_working_example(self):
        for argv, command in ((["nosuchcommand"], None), (["inspect"], "inspect"), ([], None),
                              (["new", "Mod"], "new"), (["build", "Mod", "--bogus"], "build")):
            code, out, err = run_cli(*argv)
            error = json.loads(err)
            self.assertEqual((code, out, error["type"]), (2, "", "UsageError"), argv)
            self.assertTrue(error["usage"].startswith("usage: forge") and error["example"].startswith("forge "), error)
            if command:
                self.assertEqual(error["command"], command)
                self.assertEqual(error["example"], cli.EXAMPLES[command])

    def test_a_failed_operation_carries_its_example_and_the_accepted_values(self):
        code, out, err = run_cli("guide", "nosuchtopic")
        error = json.loads(err)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("runtime", error["error"])                 # the topics that do exist
        self.assertEqual(error["example"], cli.EXAMPLES["guide"])

    def test_an_unknown_project_names_the_root_and_the_command_that_creates_it(self):
        code, _, err = run_cli("build", "NoSuchProject")
        error = json.loads(err)["error"]
        self.assertEqual(code, 1)
        self.assertIn(str(core.ROOT / "projects"), error)
        self.assertIn("forge new NoSuchProject", error)

    def test_version_and_capabilities_come_from_the_parser(self):
        code, out, err = run_cli("--version")
        self.assertEqual((code, json.loads(out), err), (0, {"forge": core.__version__}, ""))
        listing = cli.capabilities()
        parsed = cli.parser()._subparsers._group_actions[0].choices
        self.assertEqual(set(listing["commands"]), set(parsed))
        self.assertEqual(set(listing["commands"]), set(cli.EXAMPLES))
        for name, entry in listing["commands"].items():
            self.assertTrue(entry["summary"], name)
            self.assertNotIn("example", entry, name)   # default listing: syntax only, examples on demand
        for name, entry in cli.capabilities(examples=True)["commands"].items():
            # Every example must parse with the real parser: an example that is itself a usage error is worse than none.
            cli.parser().parse_args(entry["example"].split(" ", 1)[1].replace('"', "").split() if name != "plan"
                                    else ["plan", "x"])
        self.assertEqual(listing["guide_topics"], core.GUIDE_TOPICS)
        self.assertEqual(set(listing["templates"]), {path.stem for path in (REAL_ROOT / "templates").glob("*.cs")})


class ReaderTests(unittest.TestCase):
    def audit_with_reader_exit(self, code, stderr):
        root = scratch()
        self.addCleanup(shutil.rmtree, root, True)
        (root / "Plugin.cs").write_text("class P {}", encoding="utf-8")
        (root / "manifest.json").write_text(json.dumps({"name": "Mod", "version_number": "1.0.0", "dependencies": []}), encoding="utf-8")
        (root / "build/bin").mkdir(parents=True)
        (root / "build/bin/Mod.dll").write_bytes(b"MZ" + b"\0" * 128 + b"BSJB")
        with mock.patch.object(core, "_ensure_reader"), \
                mock.patch.object(core.subprocess, "run", return_value=subprocess.CompletedProcess([], code, "", stderr)):
            return core.audit_project(root)

    def test_a_reader_that_cannot_start_is_unavailable_not_a_blocking_error(self):
        result = self.audit_with_reader_exit(-2147450730, "You must install or update .NET to run this application.")
        self.assertEqual(result["assembly"]["status"], "unavailable")
        self.assertTrue(result["valid"], result["errors"])

    def test_a_file_the_reader_refuses_is_still_an_error(self):
        result = self.audit_with_reader_exit(3, "not a managed assembly")
        self.assertEqual(result["assembly"]["status"], "invalid")
        self.assertFalse(result["valid"])


class PruneTests(Workspace):
    def test_package_keeps_the_current_release_and_one_rollback(self):
        artifacts = self.root / "artifacts"
        artifacts.mkdir()
        for name in ("Team-Mod-1.0.0.zip", "Team-Mod-1.2.0.zip", "Team-Mod-1.10.0.zip", "Team-Mod-2.0.0.zip",
                     "Team-Mod-3.0.0.zip", "Team-ModExtra-1.0.0.zip", "Other-Mod-1.0.0.zip", "Team-Mod-notes.zip",
                     "Team-Mod-01.0.0.zip"):                               # not a version this forge writes: kept
            (artifacts / name).write_bytes(b"x")
        removed = core.prune_releases("Team", "Mod", "2.0.0")
        self.assertEqual(removed, ["Team-Mod-1.0.0.zip", "Team-Mod-1.2.0.zip"])       # 1.10.0 is the rollback, not 1.2.0
        self.assertEqual(sorted(path.name for path in artifacts.iterdir()),
                         ["Other-Mod-1.0.0.zip", "Team-Mod-01.0.0.zip", "Team-Mod-1.10.0.zip", "Team-Mod-2.0.0.zip", "Team-Mod-3.0.0.zip",
                          "Team-Mod-notes.zip", "Team-ModExtra-1.0.0.zip"])

    def test_bump_keeps_the_newest_backup_and_one_before_it(self):
        core.new_mod("Mod", "Team")
        results = [project_ops.bump("Mod", "patch") for _ in range(4)]
        backups = sorted(path.name for path in (self.root / "projects/Mod/build/version-backups").iterdir())
        self.assertEqual(len(backups), 2)
        self.assertTrue(backups[0].startswith("1.0.2-to-1.0.3-") and backups[1].startswith("1.0.3-to-1.0.4-"), backups)
        self.assertEqual([len(result["pruned_backups"]) for result in results], [0, 0, 1, 1])


@unittest.skipUnless(shutil.which("git"), "git is not on PATH")
class GitTests(Workspace):
    def test_a_new_mod_is_a_repository_with_one_commit_and_tags_only_a_clean_tree(self):
        result = core.new_mod("Mod", "Team", git=True)
        folder = pathlib.Path(result["project"])
        self.addCleanup(subprocess.run, ["cmd", "/c", "attrib", "-R", str(folder / ".git" / "*"), "/S"], capture_output=True)
        self.assertEqual(result["git"], "initialized")
        # Without this the SDK stamps the commit hash into the DLL and identical source stops building identically.
        self.assertIn("<IncludeSourceRevisionInInformationalVersion>false<",
                      (folder / "src/Mod.csproj").read_text(encoding="utf-8"))
        self.assertEqual(core._git(folder, "rev-list", "--count", "HEAD").stdout.strip(), "1")
        self.assertEqual(core._git(folder, "status", "--porcelain").stdout.strip(), "")
        self.assertEqual(core._git_tag(folder, "1.0.0"), {"tag": "v1.0.0", "created": True})
        self.assertEqual(core._git_tag(folder, "1.0.0"), {"tag": "v1.0.0", "created": False})
        (folder / "src/Plugin.cs").write_text("// edited", encoding="utf-8")
        refused = core._git_tag(folder, "1.0.1")
        self.assertIsNone(refused["tag"])
        self.assertIn("git tag v1.0.1", refused["reason"])

    def test_no_git_leaves_a_plain_folder(self):
        result = core.new_mod("Plain", "Team", git=False)
        self.assertFalse((pathlib.Path(result["project"]) / ".git").exists())
        self.assertEqual(core._git_tag(pathlib.Path(result["project"]), "1.0.0")["tag"], None)


class VerifyTests(unittest.TestCase):
    def test_quick_mode_passes_here_and_names_what_it_skipped(self):
        report = verify.verify(quick=True)
        self.assertEqual(report["failures"], [])
        self.assertEqual([entry["check"] for entry in report["skipped"]], ["tests", "smoke"])
        self.assertEqual([entry["check"] for entry in report["checks"]], ["version", "payload", "compile", "docs", "companion"])

    def test_a_document_naming_a_command_that_does_not_exist_is_a_failure(self):
        text = ("Run `forge.cmd doctor`, then `forge teleport MyMod` and `forge guide nowhere`. The forge itself is prose.\n"
                "`forge setup --nope` and `forge build X --locked` and `forge --debug verify --quick`\n"
                "```powershell\n.\\forge.cmd warp MyMod\n.venv/Scripts/python.exe forge.py blink X\n"
                "python forge.py package MyMod --keep-all | more --paging\n```\n")
        with mock.patch.object(pathlib.Path, "read_text", return_value=text):
            causes = [failure["cause"] for failure in verify.check_docs()]
        for expected in ("forge teleport", "nowhere", "forge setup --nope", "forge warp", "forge blink"):
            self.assertTrue(any(expected in cause for cause in causes), (expected, causes))
        for clean in ("forge doctor", "itself", "--locked", "--keep-all", "--paging", "--quick", "--debug"):
            self.assertFalse(any(clean in cause for cause in causes), (clean, causes))

    def test_test_failures_are_reported_as_check_file_cause(self):
        output = ("=" * 70 + "\nFAIL: test_x (test_core.CoreTests.test_x)\n" + "-" * 70 +
                  "\nTraceback (most recent call last):\n  File \"t.py\", line 1, in test_x\nAssertionError: 1 != 2\n\n" +
                  "-" * 70 + "\nRan 1 test in 0.001s\n\nFAILED (failures=1)\n")
        with mock.patch.object(verify.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", output)), \
                mock.patch.object(verify, "_log", return_value="artifacts/verify/tests.log"):
            failures = verify.check_tests()
        self.assertEqual(failures, [{"check": "tests", "file": "tests/test_core.py",
                                     "cause": "test_x: AssertionError: 1 != 2", "log": "artifacts/verify/tests.log"}])

    def test_the_companion_manifest_matches_this_checkout(self):
        self.assertEqual(verify.check_companion(), [])
        entry = json.loads((REAL_ROOT / "uabs-companion.json").read_text(encoding="utf-8"))["entry"]
        self.assertEqual(entry["capabilities"]["skills"], ["ror2-forge"])


if __name__ == "__main__":
    unittest.main()
