"""One gate for the forge itself: run every check, end with a `failures` list.

`forge verify` is what a maintainer runs before a release and what CI runs on every push, so the two cannot
disagree. `--quick` is for iterating: it finishes in seconds and names what it skipped. Full logs of the slow
checks are written to artifacts/verify/ and each failure points at its log.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from . import core
from .toolchain import tool_paths

ROOT = Path(__file__).resolve().parents[1]
# Documents an agent reads for command names. A command written there that the parser does not have is a lie.
COMMAND_DOCS = ("README.md", "AGENTS.md", "docs/AGENT_GUIDE.md", "skills/ror2-forge/SKILL.md", "RELEASE_PROCESS.md")
# A call is `forge`, `forge.cmd` or `forge.py` (after any launcher or path), global flags, then a command word.
# It is looked for inside inline code spans and fenced blocks only, so prose about "the forge" never matches.
_CALL = re.compile(r"(?:^|[\s\\/])forge(?:\.cmd|\.py)?((?:\s+--[a-z-]+)*)\s+([a-z][a-z-]*)(?=\s|$)([^|;&\n]*)")
_FLAG = re.compile(r"(?<![\w-])--[a-z][a-z-]*")
_GLOBAL_FLAGS = {"--debug", "--version", "--help"}


def _code_snippets(text: str) -> list[str]:
    """Every fenced-block line and every inline code span of a Markdown document."""
    snippets, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif fenced:
            snippets.append(line)
        else:
            snippets.extend(re.findall(r"`([^`\n]+)`", line))
    return snippets


def _failure(check: str, file: str, cause: str, **extra) -> dict:
    return {"check": check, "file": file, "cause": " ".join(str(cause).split())[:400], **extra}


def check_version() -> list[dict]:
    report = core.release_check("prerelease")
    return [_failure("version", "VERSION", error) for error in report["errors"]]


def check_payload() -> list[dict]:
    return [_failure("payload", problem["file"], problem["cause"], fix=problem["fix"])
            for problem in core.payload_problems()]


def check_compile() -> list[dict]:
    failures = []
    for path in sorted([*ROOT.glob("ror2forge/*.py"), *ROOT.glob("scripts/*.py"), *ROOT.glob("tests/*.py"), ROOT / "forge.py",
                          ROOT / "forge_mcp.py"]):
        try:
            # doraise without writing a .pyc next to the source.
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        except (SyntaxError, UnicodeError) as error:
            failures.append(_failure("compile", path.relative_to(ROOT).as_posix(), error))
    return failures


def check_docs() -> list[dict]:
    """Commands, their flags and guide topics written in the documents must exist in this version's parser."""
    from .cli import capabilities
    known = capabilities()
    flags = {name: {argument["name"] for argument in entry["arguments"]} | _GLOBAL_FLAGS
             for name, entry in known["commands"].items()}
    failures = []
    for name in COMMAND_DOCS:
        path = ROOT / name
        if not path.is_file():
            failures.append(_failure("docs", name, "document is missing"))
            continue
        found = set()
        for snippet in _code_snippets(path.read_text(encoding="utf-8")):
            for leading, command, rest in _CALL.findall(snippet):
                if command not in flags:
                    found.add(f"mentions `forge {command}`, which this version does not have")
                    continue
                for flag in sorted(set(_FLAG.findall(leading + rest)) - flags[command]):
                    found.add(f"mentions `forge {command} {flag}`; that command has no such flag")
                topic = re.match(r"\s+([a-z][a-z-]*)", rest) if command == "guide" else None
                if topic and topic.group(1) not in known["guide_topics"]:
                    found.add(f"mentions guide topic `{topic.group(1)}`, which does not exist")
        failures.extend(_failure("docs", name, cause) for cause in sorted(found))
    return failures


def check_companion() -> list[dict]:
    """The bundle manifest must describe launchers and a doctor entry that really exist here."""
    path = ROOT / "uabs-companion.json"
    try:
        entry = json.loads(path.read_text(encoding="utf-8"))["entry"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        return [_failure("companion", path.name, f"unreadable manifest: {error}")]
    failures = []
    for marker in entry.get("markers", []):
        if not (ROOT / marker).exists():
            failures.append(_failure("companion", path.name, f"marker {marker} does not exist"))
    for launch in entry.get("launch", []):
        if not (ROOT / launch.get("launcher", "")).is_file():
            failures.append(_failure("companion", path.name, f"launcher {launch.get('launcher')} does not exist"))
    for skill in entry.get("capabilities", {}).get("skills", []):
        if not (ROOT / "skills" / skill / "SKILL.md").is_file():
            failures.append(_failure("companion", path.name, f"skill {skill} does not exist under skills/"))
    return failures


def _python() -> str:
    """The forge environment when it exists (it carries the MCP SDK the adapter tests need), else this Python."""
    candidate = Path(tool_paths(ROOT)["python"])
    return str(candidate) if candidate.is_file() else sys.executable


def _log(name: str, text: str) -> str:
    folder = ROOT / "artifacts" / "verify"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text, encoding="utf-8")
    return f"artifacts/verify/{name}"


def check_tests() -> list[dict]:
    run = subprocess.run([_python(), "-m", "unittest", "discover", "-s", "tests"], cwd=ROOT, capture_output=True,
                         text=True, encoding="utf-8", errors="replace", timeout=1800)
    output = run.stderr + run.stdout
    log = _log("tests.log", output)
    failures = []
    # unittest prints "FAIL: test_name (module.Class.test_name)" then the traceback up to the next ruler.
    for block in re.split(r"^={70}\n", output, flags=re.M)[1:]:
        head = re.match(r"(FAIL|ERROR): (\S+) \(([\w.]+)\)", block)
        if not head:
            continue
        body = block.split("-" * 70)
        lines = [line for line in (body[1] if len(body) > 1 else block).strip().splitlines() if line.strip()]
        failures.append(_failure("tests", f"tests/{head.group(3).split('.')[0]}.py",
                                 f"{head.group(2)}: {lines[-1].strip() if lines else head.group(1)}", log=log))
    if run.returncode and not failures:
        tail = [line for line in output.strip().splitlines() if line.strip()]
        failures.append(_failure("tests", "tests/", tail[-1] if tail else f"unittest exited {run.returncode}", log=log))
    return failures


def check_smoke() -> list[dict]:
    """Real compiler, real packages: build, locked/offline rebuild, package, bump and repackage every template."""
    missing = [name for name, path in tool_paths(ROOT).items() if not Path(path).is_file()]
    if missing:
        return [_failure("smoke", "tools/", f"pinned tools are not installed: {', '.join(missing)}", fix="run `forge setup`")]
    run = subprocess.run([_python(), str(ROOT / "scripts/ci_smoke.py")], cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=1800)
    log = _log("smoke.log", run.stdout + run.stderr)
    if run.returncode == 0:
        return []
    tail = [line for line in (run.stderr or run.stdout).strip().splitlines() if line.strip()]
    return [_failure("smoke", "scripts/ci_smoke.py", tail[-1] if tail else f"exit {run.returncode}", log=log)]


QUICK = (("version", check_version), ("payload", check_payload), ("compile", check_compile),
         ("docs", check_docs), ("companion", check_companion))
FULL = (("tests", check_tests), ("smoke", check_smoke))


def _timed(name: str, check) -> tuple[dict, list[dict]]:
    started = time.perf_counter()
    try:
        found = check()
    except Exception as error:      # a check that cannot run is a failure of that check, never a silent pass
        found = [_failure(name, "", f"{type(error).__name__}: {error}")]
    return {"check": name, "ok": not found, "seconds": round(time.perf_counter() - started, 2)}, found


def _prepare_reader() -> None:
    """Build the assembly reader once before the slow checks run side by side: the unit tests and the smoke
    packages both use it, and two first builds into one output folder would collide. A reader that cannot be
    built here is reported by the check that needs it."""
    try:
        core._ensure_reader()
    except Exception:
        pass


def verify(quick: bool = False) -> dict:
    checks, failures = [], []
    for name, check in QUICK:
        entry, found = _timed(name, check)
        checks.append(entry)
        failures.extend(found)
    if not quick:
        # The unit tests and the real template builds are independent subprocesses with their own logs and
        # their own folders (tests: temporary folders; smoke: projects/CI*, artifacts/ForgeCI-*), so they run side by
        # side where there are cores for it (a 2-core CI runner was slower that way); the result order stays fixed.
        from concurrent.futures import ThreadPoolExecutor
        _prepare_reader()
        with ThreadPoolExecutor(max_workers=len(FULL) if (os.cpu_count() or 1) >= 4 else 1) as pool:
            futures = [pool.submit(_timed, name, check) for name, check in FULL]
            for future in futures:
                entry, found = future.result()
                checks.append(entry)
                failures.extend(found)
    skipped = ([{"check": name, "reason": "--quick; run `forge verify` before a release"} for name, _ in FULL]
               if quick else [])
    exercised = "compile and package (every template, real compiler)" if not quick and not any(
        failure["check"] == "smoke" for failure in failures) else "none"
    return {"mode": "quick" if quick else "full", "checks": checks, "skipped": skipped, "failures": failures,
            "valid": not failures,
            "evidence": {"exercised": exercised,
                         "not_exercised": "loader startup, gameplay and multiplayer: the forge never launches the game"}}
