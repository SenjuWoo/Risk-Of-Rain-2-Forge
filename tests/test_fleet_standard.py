"""Fleet standard guards: agent surface, records, public text, shipped files, workflows, launchers."""
from __future__ import annotations

from functools import lru_cache
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock
import zipfile

from ror2forge import core

ROOT = Path(__file__).resolve().parents[1]
AGENT_DOCS = ("AGENTS.md", "README.md", "skills/ror2-forge/SKILL.md")
FORGE_DIRS = {"docs", "skills", "ror2forge", "scripts", "templates", "tests", ".github", "assets"}


@lru_cache
def tracked() -> set[str]:
    run = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True)
    return {name for name in run.stdout.decode("utf-8").split("\0") if name}


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


class AgentSurface(unittest.TestCase):
    """Two entry files every agent session loads: one import line, and one small home for the contract."""

    def test_claude_md_imports_agents_md_and_agents_md_stays_small(self):
        self.assertEqual(read("CLAUDE.md").strip(), "@AGENTS.md")
        self.assertLess(len(read("AGENTS.md").encode("utf-8")), 6144)


class ShippedFiles(unittest.TestCase):
    """The release archive is `git archive` of the tagged tree: a documented file ships only if it is tracked."""

    def named_paths(self) -> set[str]:
        found = set()
        for doc in AGENT_DOCS:
            text = read(doc)
            for target in re.findall(r"\]\(([^)#\s]+)\)", text):
                if not re.match(r"[a-z]+:", target):
                    found.add(target)
            tokens = [token for span in re.findall(r"`([^`\n]+)`", text) for token in span.split()]
            for span in (token.strip(".,;:()") for token in tokens if re.fullmatch(r"[A-Za-z0-9_./-]+[.,;:)]?", token)):
                first = span.split("/")[0]
                if "/" in span and first in FORGE_DIRS and "." in span.rsplit("/", 1)[-1]:
                    found.add(span)
                elif re.fullmatch(r"[A-Z_]+\.md|forge\.(cmd|ps1|py)|forge_mcp\.py|mcp\.ps1|uabs-companion\.json", span):
                    found.add(span)
        return found

    def test_every_documented_file_is_tracked(self):
        named = self.named_paths()
        self.assertIn("forge_mcp.py", named)
        missing = sorted(name for name in named if name not in tracked())
        self.assertEqual(missing, [], "documented but not in the release archive")

    def test_the_archive_holds_every_committed_file(self):
        # An export-ignore attribute drops files without an error, and release-check cannot see it: its reference
        # is a `git archive` too.
        def git(*args):
            return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout
        with zipfile.ZipFile(io.BytesIO(git("archive", "--worktree-attributes", "--format=zip", "HEAD"))) as archive:
            shipped = {name for name in archive.namelist() if not name.endswith("/")}
        committed = {name for name in git("ls-tree", "-r", "-z", "--name-only", "HEAD").decode("utf-8").split("\0") if name}
        self.assertEqual(sorted(committed - shipped), [])

    def test_bridge_and_payload_are_tracked(self):
        files = tracked()
        for name in ("forge_mcp.py", "ror2forge/mcp_server.py", "mcp.ps1", "requirements-mcp.txt", "VERSION",
                     *(f"docs/{doc}" for doc in set(core.GUIDE_TOPICS.values()))):
            self.assertIn(name, files)


class PublicText(unittest.TestCase):
    """Public tracked text names only SenjuWoo: no user name, other handle, drive layout or home path."""

    def test_no_personal_paths_or_other_handles(self):
        private = {value.lower() for value in (os.environ.get("USERNAME"), os.environ.get("USER"), Path.home().name)
                   if value and len(value) > 2}
        patterns = [re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+(?!<|%|\{|\$|Public\b|you\b|USERNAME\b|name\b)[A-Za-z0-9._-]+", re.I),
                    re.compile(r"(?<![\w.-])/home/(?!<|runner\b|user\b)[a-z0-9._-]+"),
                    re.compile(r"\b[D-Z]:[\\/]+Backup\b", re.I)]
        handles = re.compile(r"github\.com/([A-Za-z0-9-]+)/[A-Za-z0-9._-]+")
        problems = []
        for name in sorted(tracked()):
            path = ROOT / name
            if path.suffix.lower() in {".png", ".jpg", ".zip", ".dll", ".ico"} or not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            lowered = text.lower()
            for word in private:
                if re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", lowered):
                    problems.append(f"{name}: names the local account")
            for pattern in patterns:
                match = pattern.search(text)
                if match:
                    problems.append(f"{name}: {match.group(0)}")
            if name.endswith(".md") and "/" not in name:
                for owner in handles.findall(text):
                    if owner.lower() not in {"senjuwoo", "riskofthunder", "risk-of-thunder", "bepinex",
                                             "icsharpcode", "thunderstore-io", "modelcontextprotocol"}:
                        problems.append(f"{name}: names GitHub owner {owner}")
        self.assertEqual(problems, [])


class Workflows(unittest.TestCase):
    def test_manual_dispatch_names_the_release_tag(self):
        # A dispatch from main must not look for a release called "main" (that run stayed red on main forever).
        for name in ("release-published.yml", "release.yml"):
            text = read(f".github/workflows/{name}")
            self.assertRegex(text, r"workflow_dispatch:\s*\n\s+inputs:\s*\n\s+tag:", name)
            self.assertNotIn("github.ref_name", text, name)
            self.assertIn("inputs.tag", text, name)
            self.assertNotRegex(text, r"run:.*\$\{\{", f"{name}: expressions are passed through env, not interpolated")

    def test_dependabot_updates_the_pinned_actions(self):
        # The workflows pin actions by commit and `forge updates` does not look at them.
        self.assertIn("package-ecosystem: github-actions", read(".github/dependabot.yml"))


@unittest.skipUnless(shutil.which("powershell.exe"), "Windows PowerShell 5.1 is only on Windows")
class WindowsPowerShellLauncher(unittest.TestCase):
    def test_forge_ps1_runs_under_windows_powershell(self):
        env = {key: value for key, value in os.environ.items() if key.upper() != "PSMODULEPATH"}
        run = subprocess.run(["powershell.exe", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                              str(ROOT / "forge.ps1"), "--version"], cwd=ROOT, env=env, capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=120, stdin=subprocess.DEVNULL)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn(read("VERSION").strip(), run.stdout)


class DoctorStandard(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)

    def _skill(self, folder: Path, text: str) -> Path:
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_bytes(text.encode("utf-8"))
        return folder

    def test_skill_drift_is_by_content_hash(self):
        source = self._skill(self.root / "forge/skills/ror2-forge", "same\n")
        same = self._skill(self.root / "a/ror2-forge", "same\r\n")            # CRLF copy of the same text
        drifted = self._skill(self.root / "b/ror2-forge", "same, version 9.9.9 stamp\n")
        with mock.patch.object(core, "ROOT", source.parents[1]), \
                mock.patch.object(core, "skill_locations", return_value=[same, drifted, self.root / "absent"]):
            report = core.skill_drift()
        self.assertEqual(report["drifted"], 1)
        self.assertEqual([copy["matches"] for copy in report["copies"]], [True, False])

    def _doctor(self, full: bool, **environ) -> dict:
        profile_dir = self.root / "profiles/P"
        profile = {"name": "P", "path": str(profile_dir), "bepinex_core": True,
                   "log": str(profile_dir / "BepInEx/LogOutput.log"), "note": "n",
                   "package_manifests": [{"name": f"R2API_{i}", "version": "1.0.0"} for i in range(40)]}
        searched = [str(self.root / "steam-a"), str(self.root / "steam-b")]
        found = {"game_dir": str(self.root / "game"), "profiles": [profile], "game_searched": searched}
        results = [subprocess.CompletedProcess([], 0, "10.0.404 [SDK]\n", ""), subprocess.CompletedProcess([], 0, "10.0.404", "")]
        with mock.patch.object(core, "discover", return_value=found), \
                mock.patch.object(core.subprocess, "run", side_effect=results), \
                mock.patch.object(core, "wwise_status", return_value={}), \
                mock.patch.object(core, "skill_drift", return_value={"source_hash": "x", "copies": [], "drifted": 0}), \
                mock.patch.dict(os.environ, environ), \
                mock.patch.object(core, "config", return_value={}):
            return core.doctor(full=full), searched

    def test_default_doctor_is_bounded_and_full_restores_the_lists(self):
        (brief, _), (full, searched) = self._doctor(False), self._doctor(True)
        self.assertNotIn("package_manifests", brief["profiles"][0])
        self.assertEqual(brief["profiles"][0]["risk_of_thunder_packages"], 40)
        self.assertNotIn("game_searched", brief)
        self.assertEqual(len(full["profiles"][0]["package_manifests"]), 40)
        self.assertEqual(full["game_searched"], searched)

    def test_a_configured_path_that_is_gone_is_a_named_warning(self):
        report, _ = self._doctor(False, ROR2_MODMAN_DIR=str(self.root / "gone"))
        self.assertTrue(report["valid"])
        self.assertTrue(any("ROR2_MODMAN_DIR" in warning["fix"] for warning in report["warnings"]))


if __name__ == "__main__":
    unittest.main()
