"""Owned mod operations and read-only game inspection; no live deployment.

Requires Python 3.11+ and .NET for builds. JSON evidence lives beside builds;
optional diagnostic details go to stderr through the CLI's --debug switch.
"""
from __future__ import annotations

from collections import deque
from .assets import check_literals
from .safefs import Budget, read_bounded
from datetime import datetime, timezone
import difflib
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import subprocess
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
import zlib

from . import __version__

ROOT = Path(__file__).resolve().parents[1]
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}\Z")
VERSION = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z")
DEPENDENCY = re.compile(r"[A-Za-z0-9_]+-[A-Za-z0-9_]+-[0-9]+\.[0-9]+\.[0-9]+\Z")
PINS = {"BepInEx.Core": "5.4.21", "RiskOfRain2.GameLibs": "1.5.0-r.1",
        "UnityEngine.Modules": "2021.3.45"}
# What `forge new` writes into every mod; `forge updates` reads the same names, so a pin cannot drift out of the
# report. Thunderstore dependencies are minimums: managers already install that version or newer.
SCAFFOLD_DEPENDENCIES = ("bbepis-BepInExPack-5.4.2122", "RiskofThunder-RoR2BepInExPack-1.50.1")
_HOOKGEN = "RiskofThunder-HookGenPatcher-1.2.9"
TEMPLATE_REFERENCES = {
    "stats": {"R2API.RecalculateStats": "1.7.0"},
    "item": {"R2API.Items": "1.0.8", "R2API.Language": "1.1.0", "R2API.RecalculateStats": "1.7.0"},
}
TEMPLATE_DEPENDENCIES = {
    "stats": ("RiskofThunder-R2API_RecalculateStats-1.7.0", _HOOKGEN),
    "item": ("RiskofThunder-R2API_Items-1.0.8", "RiskofThunder-R2API_Language-1.1.0",
             "RiskofThunder-R2API_RecalculateStats-1.7.0", _HOOKGEN),
}
# Every pin the templates write, once each: what `forge updates` checks.
R2API_REFERENCES = {name: version for refs in TEMPLATE_REFERENCES.values() for name, version in refs.items()}
SCAFFOLD_PINS = tuple(dict.fromkeys((*SCAFFOLD_DEPENDENCIES, *(d for deps in TEMPLATE_DEPENDENCIES.values() for d in deps))))


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def safe_name(value: str) -> str:
    if not NAME.fullmatch(value) or value.upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        raise ValueError("Use 1–64 letters/digits/underscores, starting with a letter; no device names.")
    return value


def owned(path: Path) -> Path:
    """Resolve links before writing so a junction cannot redirect output to a profile."""
    resolved = path.resolve()
    if not resolved.is_relative_to(ROOT.resolve()) or resolved == ROOT.resolve():
        raise ValueError(f"Output must remain inside the forge workspace: {path} "
                         f"(accepted root: {ROOT.resolve()}; mods live in its projects/ folder)")
    return resolved


def _reparse_point(path: Path) -> bool:
    """True for a symlink or a Windows reparse point (junction), without following it."""
    try:
        info = path.lstat()
    except OSError:
        return False
    return path.is_symlink() or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def project_input(folder: Path, path: Path) -> Path:
    """Validate an input file against one project's own boundary.

    `owned()` only promises the forge workspace, which is too wide: a link from projects/A into projects/B
    still lands inside the workspace while handing another mod's bytes to the packer. Every input is checked
    for reparse points from the file up to its project root, then resolved and re-checked against that root.
    """
    folder = folder.resolve()
    candidate = path.absolute()
    for ancestor in (candidate, *candidate.parents):
        if ancestor == folder.parent:
            break
        if _reparse_point(ancestor):
            raise ValueError(f"Project inputs may not be links or junctions: {ancestor}")
    resolved = candidate.resolve()
    if resolved != folder and folder not in resolved.parents:
        raise ValueError(f"Input escapes its project: {path}")
    return resolved


def project(name: str) -> Path:
    return owned(ROOT / "projects" / safe_name(name))


def config() -> dict:
    path = ROOT / "forge.local.json"
    return read_json(path) if path.is_file() else {}


def discover() -> dict:
    """Use explicit overrides, then Steam library manifests and known manager roots."""
    settings = config()
    game_candidates = []
    override = os.environ.get("ROR2_GAME_DIR") or settings.get("game_dir")
    if override:
        game_candidates.append(Path(override))
    steam_roots = []
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                steam_roots.append(Path(winreg.QueryValueEx(key, "SteamPath")[0]))
        except OSError:
            pass
    if os.environ.get("PROGRAMFILES(X86)"):
        steam_roots.append(Path(os.environ["PROGRAMFILES(X86)"]) / "Steam")
    steam_roots.extend([Path.home() / ".steam/steam", Path.home() / ".local/share/Steam"])
    for steam in list(steam_roots):
        libraries = steam / "steamapps/libraryfolders.vdf"
        if libraries.is_file():
            steam_roots.extend(Path(s.replace("\\\\", "\\")) for s in re.findall(r'"path"\s+"([^"\r\n]+)"', libraries.read_text(encoding="utf-8", errors="replace")))
    for steam in dict.fromkeys(steam_roots):
        game_candidates.append(steam / "steamapps/common/Risk of Rain 2")
    game = next((p.resolve() for p in game_candidates if (p / "Risk of Rain 2_Data/Managed/RoR2.dll").is_file()), None)
    if override and (game is None or game != Path(override).resolve()):
        raise ValueError(f"Configured ROR2_GAME_DIR/game_dir ({override}) does not contain the RoR2 managed assembly; "
                         "point it at the folder that holds 'Risk of Rain 2_Data', e.g. "
                         r"C:\Program Files (x86)\Steam\steamapps\common\Risk of Rain 2, or unset it to use Steam discovery.")
    manager_candidates = []
    manager_override = os.environ.get("ROR2_MODMAN_DIR") or settings.get("modman_dir")
    if manager_override:
        manager_candidates.append(Path(manager_override))
    appdata = Path(os.environ.get("APPDATA", Path.home() / ".config"))
    manager_candidates.extend([appdata / "r2modmanPlus-local/RiskOfRain2", appdata / "r2modman/RiskOfRain2", appdata / "Thunderstore Mod Manager/DataFolder/RiskOfRain2"])
    managers = list(dict.fromkeys(p.resolve() for p in manager_candidates if (p / "profiles").is_dir()))
    profiles = []
    for manager in managers:
        for profile in sorted((manager / "profiles").iterdir()):
            if profile.is_dir():
                manifests = []
                plugins = profile / "BepInEx/plugins"
                for manifest in sorted(plugins.glob("RiskofThunder-*/manifest.json")):
                    try:
                        metadata = read_json(manifest)
                        manifests.append({"name": metadata.get("name"), "version": metadata.get("version_number")})
                    except (OSError, ValueError):
                        continue
                profiles.append({"name": profile.name, "path": str(profile), "bepinex_core": (profile / "BepInEx/core/BepInEx.dll").is_file(),
                                 "log": str(profile / "BepInEx/LogOutput.log"), "package_manifests": manifests,
                                 "note": "Manifest presence is not proof a plugin is enabled or loaded."})
    result = {"game_dir": str(game) if game else None, "profiles": profiles,
              "game_searched": [str(p) for p in dict.fromkeys(game_candidates)]}
    if game:
        managed = game / "Risk of Rain 2_Data/Managed/RoR2.dll"
        globals_file = game / "Risk of Rain 2_Data/globalgamemanagers"
        head = b""
        if globals_file.is_file():
            with globals_file.open("rb") as stream:
                head = stream.read(1048576)        # the version string sits in the header; never load the whole file
        unity = re.search(rb"20[0-9]{2}\.[0-9]+\.[0-9]+[abfp][0-9]+", head)
        manifest = game.parent.parent / "appmanifest_632360.acf"
        build = re.search(r'"buildid"\s+"([0-9]+)"', manifest.read_text(encoding="utf-8", errors="replace")) if manifest.is_file() else None
        result.update({"steam_build": build.group(1) if build else None, "unity": unity.group().decode() if unity else None,
                       "assembly": str(managed), "assembly_sha256": sha256(managed), "runtime": "Unity Mono"})
    return result



WWISE_VERSION = "2023.1"      # the game's own Wwise major.minor; a bank from another one does not load
WWISE_ROOTS = (Path(r"C:\Program Files (x86)\Audiokinetic"), Path(r"C:\Program Files\Audiokinetic"))


def wwise_status() -> dict:
    """Locate Wwise authoring installs. Custom sound banks cannot be built without one."""
    installs = []
    for root in WWISE_ROOTS:
        if not root.is_dir():
            continue
        for directory in sorted(root.glob("Wwise *")):
            console = directory / "Authoring" / "x64" / "Release" / "bin" / "WwiseConsole.exe"
            installs.append({"path": str(directory), "version": directory.name.replace("Wwise ", ""),
                             "console": str(console) if console.is_file() else None})
    matching = [i for i in installs if i["version"].startswith(f"{WWISE_VERSION}.") and i["console"]]
    return {"required": WWISE_VERSION, "installs": installs, "ready": bool(matching),
            "note": None if matching else f"No Wwise {WWISE_VERSION} authoring install found; custom sound banks need it (account-gated download). See docs/AUDIO.md."}


# `forge guide TOPIC` -> the document it returns. One table serves guide(), doctor's payload check and the
# capability listing, so a topic cannot exist in one and be missing from another.
GUIDE_TOPICS = {"overview": "AGENT_GUIDE.md", "code": "RECIPES.md", "content": "RECIPES.md", "assets": "RECIPES.md",
                "networking": "RECIPES.md", "debugging": "RECIPES.md", "character": "CHARACTER_PIPELINE.md",
                "audio": "AUDIO.md", "extraction": "EXTRACTION.md", "runtime": "RUNTIME.md",
                "thunderstore": "THUNDERSTORE.md", "checklist": "SURVIVOR_CHECKLIST.md", "tasks": "TASKS.md",
                "toolchain": "TOOLCHAIN.md"}
TEMPLATES = ("plugin", "stats", "item", "procedural")


def payload_problems() -> list[dict]:
    """The forge's own files: what a damaged checkout or a partial extraction is missing."""
    root = Path(__file__).resolve().parents[1]
    wanted = ["VERSION", "NuGet.Config", "forge.py", "ror2forge/r2api_ownership.json", "src/AsmRefs/AsmRefs.csproj",
              "src/AsmRefs/Program.cs", *(f"templates/{name}.cs" for name in TEMPLATES),
              *sorted({f"docs/{name}" for name in GUIDE_TOPICS.values()})]
    problems = [{"check": "payload", "file": name, "cause": "missing from this checkout",
                 "fix": "restore it with `git checkout -- <file>` or extract the release archive again"}
                for name in wanted if not (root / name).is_file()]
    version_file = root / "VERSION"
    if version_file.is_file() and version_file.read_text(encoding="utf-8").strip() != __version__:
        problems.append({"check": "payload", "file": "VERSION",
                         "cause": f"VERSION says {version_file.read_text(encoding='utf-8').strip()} but the package is {__version__}",
                         "fix": "make VERSION and ror2forge/__init__.py carry the same version"})
    return problems


SKILL_NAME = "ror2-forge"


def tree_hash(folder: Path) -> str | None:
    """Content hash of a skill folder: relative paths plus bytes, never a version stamp. Line endings are
    normalised so a CRLF checkout of the same text is not reported as drift."""
    if not folder.is_dir():
        return None
    digest = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        digest.update(path.relative_to(folder).as_posix().encode("utf-8") + b"\0")
        digest.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()


def skill_locations() -> list[Path]:
    """Where agent hosts keep installed copies of a skill (Claude, Codex, the shared agents folder, Hermes)."""
    home = Path.home()
    found = [home / ".claude/skills" / SKILL_NAME, home / ".codex/skills" / SKILL_NAME,
             home / ".agents/skills" / SKILL_NAME]
    hermes_roots = [home / ".hermes"]
    if os.environ.get("LOCALAPPDATA"):
        hermes_roots.insert(0, Path(os.environ["LOCALAPPDATA"]) / "hermes")
    for hermes in hermes_roots:
        found.append(hermes / "skills" / SKILL_NAME)
        profiles = hermes / "profiles"
        if profiles.is_dir():
            found.extend(sorted(p / "skills" / SKILL_NAME for p in profiles.iterdir() if p.is_dir()))
    return found


def skill_drift() -> dict:
    """Installed copies of the skill compared with skills/ror2-forge by content hash."""
    source_hash = tree_hash(ROOT / "skills" / SKILL_NAME)
    copies = []
    for location in skill_locations():
        found = tree_hash(location)
        if found is not None:
            copies.append({"path": str(location), "matches": found == source_hash})
    return {"source_hash": source_hash[:16] if source_hash else None, "copies": copies,
            "drifted": sum(1 for copy in copies if not copy["matches"])}


def doctor(full: bool = False) -> dict:
    """Forge health by cause. `full` adds every profile's package manifests and the searched game folders."""
    from .toolchain import dotnet_env, tool_paths
    tools = tool_paths()
    discovery_problems = []
    try:
        environment = discover()
    except ValueError as error:
        # A wrong override is a named failure with its fix, not a traceback that hides the rest of the report.
        environment = {"game_dir": None, "profiles": [], "game_searched": []}
        discovery_problems.append({"check": "discovery", "file": "ROR2_GAME_DIR / forge.local.json", "cause": str(error),
                                   "fix": "correct or unset ROR2_GAME_DIR (or game_dir in forge.local.json)", "blocking": True})
    missing = [name for name, path in tools.items() if not Path(path).is_file()]
    sdk = shutil.which("dotnet")
    sdk_versions = []
    selected_sdk, sdk_error = None, None
    if sdk:
        probe = subprocess.run([sdk, "--list-sdks"], capture_output=True, text=True, cwd=ROOT, env=dotnet_env(), timeout=15)
        if probe.returncode == 0:
            sdk_versions = [line.split()[0] for line in probe.stdout.splitlines() if line.strip()]
        selected = subprocess.run([sdk, "--version"], capture_output=True, text=True, cwd=ROOT, env=dotnet_env(), timeout=15)
        if selected.returncode == 0 and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[\w.-]+)?", selected.stdout.strip()):
            selected_sdk = selected.stdout.strip()
        else:
            sdk_error = (selected.stderr or selected.stdout).strip()[:1000] or "The .NET SDK could not be resolved from the forge root."
    ready_for_build = selected_sdk is not None and int(selected_sdk.split(".")[0]) >= 8
    # Three causes that fail for different reasons, each with its fix. Toolchain and payload decide the exit code;
    # a machine without the game still builds and packages, so an absent game is reported, not failed.
    toolchain = []
    if not sdk:
        toolchain.append({"check": "toolchain", "file": "dotnet", "cause": "no .NET SDK on PATH",
                          "fix": "install the .NET 10 SDK (https://dotnet.microsoft.com/download), then run `forge setup`"})
    elif not ready_for_build:
        toolchain.append({"check": "toolchain", "file": "dotnet",
                          "cause": sdk_error or f"selected .NET SDK {selected_sdk} is older than 8, which the templates need",
                          "fix": "install the .NET 10 SDK, or fix the global.json that selects an unavailable one"})
    if missing:
        toolchain.append({"check": "toolchain", "file": ", ".join(missing), "cause": "pinned local tools are not installed",
                          "fix": "run `forge setup` (needs the .NET 10 SDK; `forge setup --offline` reuses tools/cache)"})
    if not environment.get("game_dir") and not discovery_problems:
        discovery_problems.append({"check": "discovery", "file": "Risk of Rain 2", "blocking": False,
                                   "cause": "no installed game found; builds and packaging work, `symbols`/`inspect` need --assembly",
                                   "fix": "set ROR2_GAME_DIR to the folder that holds 'Risk of Rain 2_Data'",
                                   "searched": environment.get("game_searched", [])})
    manager_override = os.environ.get("ROR2_MODMAN_DIR") or config().get("modman_dir")
    if manager_override and not Path(manager_override).is_dir():
        discovery_problems.append({"check": "discovery", "file": "ROR2_MODMAN_DIR / forge.local.json", "blocking": False,
                                   "cause": f"configured mod manager folder {manager_override} does not exist",
                                   "fix": "correct or unset ROR2_MODMAN_DIR (or modman_dir in forge.local.json)"})
    skills = skill_drift()
    skill_problems = [{"check": "skills", "file": copy["path"], "blocking": False,
                       "cause": "installed skill copy differs from skills/ror2-forge in this forge (content hash)",
                       "fix": f"replace that folder with this forge's skills/{SKILL_NAME}, or remove it"}
                      for copy in skills["copies"] if not copy["matches"]]
    if not full:
        skills = {"source_hash": skills["source_hash"], "installed_copies": len(skills["copies"]),
                  "drifted": skills["drifted"]}     # the drifted paths are in `warnings`
    payload = payload_problems()
    failures = toolchain + payload + [problem for problem in discovery_problems if problem.get("blocking")]
    warnings = [problem for problem in discovery_problems + skill_problems if not problem.get("blocking")]
    if not full:
        # Bounded by default: an agent pays for this on every first call. --full restores the lists.
        environment = dict(environment, profiles=[
            {key: value for key, value in profile.items() if key not in ("package_manifests", "note")}
            | {"risk_of_thunder_packages": len(profile.get("package_manifests", []))}
            for profile in environment.get("profiles", [])])
        environment.pop("game_searched", None)
    return {"forge": __version__, "python": os.sys.version.split()[0], "python_executable": os.sys.executable,
            "dotnet": sdk, "sdks": sdk_versions, "selected_sdk": selected_sdk, "sdk_error": sdk_error, "tools": tools, "missing_tools": missing, **environment,
            "ready_for_build": ready_for_build,
            "ready_for_inspection": "ilspycmd" not in missing and bool(environment.get("game_dir")),
            "wwise": wwise_status(), "skills": skills,
            "checks": {"toolchain": {"ok": not toolchain, "problems": toolchain},
                       "discovery": {"ok": not discovery_problems, "problems": discovery_problems},
                       "payload": {"ok": not payload, "problems": payload},
                       "skills": {"ok": not skill_problems, "drifted": skills["drifted"]}},
            # Non-blocking problems (absent game, stale config path, drifted skill copy), each with its fix.
            "failures": failures, "warnings": warnings, "valid": not failures,
            "runtime_verified": False, "setup_command": "forge setup" if missing else None,
            "next": "forge setup" if missing else 'forge plan "<request>"'}


def make_icon() -> bytes:
    """A simple original forge marker; replace this placeholder before publication."""
    rows = []
    for y in range(256):
        row = bytearray([0])
        for x in range(256):
            bolt = (55 < y < 135 and 100 < x + (y - 55) // 2 < 180) or (125 < y < 205 and 120 < x + (y - 125) // 2 < 180)
            row.extend((255, 205, 74, 255) if bolt else (37, 46, 61, 255))
        rows.append(row)
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 256, 256, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b"")


def _git(folder: Path, *arguments: str) -> subprocess.CompletedProcess | None:
    """Run git in one mod project; None when git is absent or does not answer. Never raises."""
    try:
        return subprocess.run(["git", "-C", str(folder), *arguments], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None


def _git_start(folder: Path) -> str:
    """Make a new mod its own repository with one first commit, so every later change has a history."""
    if _git(folder, "init", "--quiet") is None:
        return "skipped: git is not on PATH (run `git init` in the project when it is)"
    _git(folder, "add", "--all")
    commit = ["commit", "--quiet", "--message", "Scaffold from RoR2 Forge"]
    done = _git(folder, *commit)
    if done is None or done.returncode:
        # No identity configured on this machine: commit under a local one rather than leave an empty repository.
        done = _git(folder, "-c", "user.name=RoR2 Forge", "-c", "user.email=forge@localhost", *commit)
    return "initialized" if done is not None and done.returncode == 0 else "initialized without a first commit"


def _git_tag(folder: Path, version: str) -> dict:
    """Tag a packaged release when the project is a clean repository; say why not otherwise."""
    tag = f"v{version}"
    if not (folder / ".git").exists():
        return {"tag": None, "reason": "the project is not a Git repository"}
    status = _git(folder, "status", "--porcelain")
    if status is None or status.returncode:
        return {"tag": None, "reason": "git did not answer for this project"}
    if status.stdout.strip():
        return {"tag": None, "reason": f"uncommitted changes; commit them, then `git tag {tag}`"}
    existing = _git(folder, "tag", "--list", tag)
    if existing is not None and existing.stdout.strip():
        return {"tag": tag, "created": False}
    made = _git(folder, "tag", tag)
    if made is None or made.returncode:
        return {"tag": None, "reason": "git refused the tag: " + ((made.stderr if made else "") or "no commit yet").strip()[:200]}
    return {"tag": tag, "created": True}


def new_mod(name: str, author: str, template: str = "plugin", description: str = "A Risk of Rain 2 mod.",
            git: bool = False) -> dict:
    """Write the project skeleton. `git=True` (what `forge new` passes unless --no-git) also makes it a repository."""
    safe_name(name)
    safe_name(author)
    if template not in TEMPLATES:
        raise ValueError(f"Unknown template; use one of: {', '.join(TEMPLATES)}.")
    if not description or len(description) > 250:
        raise ValueError("Description must contain 1–250 characters.")
    destination = project(name)
    if destination.exists():
        raise ValueError("Project already exists; existing source is never overwritten.")
    owned(destination.parent).mkdir(parents=True, exist_ok=True)
    # Complete the skeleton before exposing it as a usable project.
    staging = Path(tempfile.mkdtemp(prefix=".new-", dir=destination.parent))
    try:
        (staging / "src").mkdir()
        (staging / "content").mkdir()
        guid = f"{author.lower()}.{name.lower()}"
        refs = dict(PINS)
        dependencies = list(SCAFFOLD_DEPENDENCIES)
        refs.update(TEMPLATE_REFERENCES.get(template, {}))
        dependencies.extend(TEMPLATE_DEPENDENCIES.get(template, ()))
        references = "\n".join(f'    <PackageReference Include="{package}" Version="[{version}]" PrivateAssets="all" />' for package, version in refs.items())
        csproj = f'''<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>netstandard2.1</TargetFramework>
    <LangVersion>12.0</LangVersion>
    <Version>1.0.0</Version>
    <AssemblyName>{name}</AssemblyName>
    <RootNamespace>{name}</RootNamespace>
    <Deterministic>true</Deterministic>
    <!-- The project is a Git repository; without this the SDK stamps the commit hash into the DLL, and the same
         source would build to different bytes after every commit. -->
    <IncludeSourceRevisionInInformationalVersion>false</IncludeSourceRevisionInInformationalVersion>
    <RestorePackagesWithLockFile>true</RestorePackagesWithLockFile>
    <CopyLocalLockFileAssemblies>false</CopyLocalLockFileAssemblies>
  </PropertyGroup>
  <ItemGroup>
{references}
  </ItemGroup>
</Project>
'''
        (staging / "src" / f"{name}.csproj").write_text(csproj, encoding="utf-8")
        source = (ROOT / "templates" / f"{template}.cs").read_text(encoding="utf-8")
        for key, value in {"__NAME__": name, "__TOKEN__": f"{author}_{name}".upper(), "__GUID__": guid}.items():
            source = source.replace(key, value)
        (staging / "src/Plugin.cs").write_text(source, encoding="utf-8")
        write_json(staging / "manifest.json", {"name": name, "version_number": "1.0.0", "website_url": "", "description": description, "dependencies": dependencies})
        write_json(staging / "forge.json", {"schema": 1, "name": name, "author": author, "guid": guid, "template": template, "version": "1.0.0", "runtime_verified": False})
        (staging / "README.md").write_text(f"# {name}\n\n{description}\n\nGenerated by RoR2 Forge. Runtime and multiplayer testing is pending.\n\n" + ("Movement speed multiplier is configurable; default 1.0 preserves normal speed. Install on host and clients for testing.\n" if template == "stats"
                else "Adds one common item: movement speed per stack, with name, pickup and description text. Everyone in a multiplayer game needs the mod.\n" if template == "item"
                else "Builds geometry at runtime with no Unity editor, no AssetBundle and no paid tool: a noise-displaced icosphere with radius, subdivision and roughness in the config. Use it for placeholder or shipped shapes.\n" if template == "procedural"
                else "Minimal BepInEx plugin with a configurable diagnostic log.\n") + "\nReplace the placeholder icon and document tested game builds before publishing.\n", encoding="utf-8")
        (staging / "icon.png").write_bytes(make_icon())
        (staging / "STATE.md").write_text("# Mod state\n\nVersion: 1.0.0\nSource: src/\nGoal: edit this mod, build, inspect, package, then test in a separate profile.\nDone: scaffold only.\nNext: build and runtime test.\nRuntime: unverified.\n", encoding="utf-8")
        (staging / "CHANGELOG.md").write_text("# 1.0.0\n\nInitial local source; runtime test pending.\n", encoding="utf-8")
        (staging / ".gitignore").write_text("build/\nsrc/bin/\nsrc/obj/\n", encoding="utf-8")
        staging.rename(destination)
    except BaseException:
        shutil.rmtree(staging)
        raise
    return {"project": str(destination), "template": template, "next": f"forge build {name}",
            "git": _git_start(destination) if git else "skipped: --no-git", "runtime_verified": False}


def project_files(name: str) -> tuple[Path, Path, dict]:
    folder = project(name)
    if not (folder / "forge.json").is_file():
        root = ROOT / "projects"
        existing = sorted(p.name for p in root.iterdir() if (p / "forge.json").is_file()) if root.is_dir() else []
        raise ValueError(f"No forge project named {name} in {root} (existing: {', '.join(existing) or 'none'}); "
                         f"create it with `forge new {name} --author Team`.")
    metadata = read_json(folder / "forge.json")
    if metadata.get("name") != name or metadata.get("schema") != 1:
        raise ValueError("Project metadata does not match its owned folder/schema.")
    csproj = owned(folder / "src" / f"{name}.csproj")
    if not csproj.is_file():
        raise ValueError("Project source file is missing.")
    return folder, csproj, metadata


# Root documentation is excluded by location. packages.lock.json is excluded because `dotnet restore`
# writes it during the build; its content is still reported in the receipt via the SDK/lock info.
ROOT_DOC_FILES = {"README.md", "STATE.md", "CHANGELOG.md", "icon.png", "manifest.json", "forge.json",
                  "packages.lock.json", ".gitignore", "LICENSE", "LICENSE.txt", "LICENSE.md"}


def _not_compiled(parts: tuple[str, ...]) -> bool:
    """Folders the compiler never reads, by *location*: the project's own content/, build/ and .git, and MSBuild's
    bin/obj beside the csproj. A folder that merely shares one of those names deeper in the tree (src/content/X.cs)
    is compiled, and skipping it let an edit after the build ship a stale DLL as current."""
    return parts[0] in {"content", "build", ".git", "bin", "obj"} or (parts[0] == "src" and len(parts) > 1 and parts[1] in {"bin", "obj"})


def source_digest(folder: Path) -> str:
    """Digest of what the compiler reads: sources and build props, not docs or packaged assets.

    Root documentation is excluded by *location*; a same-named file under content/ is a runtime
    asset and must change the digest when it changes. Paths enter the digest relative to the project (ancestor
    build settings by their distance above it), so a moved or copied workspace keeps its receipts.
    """
    digest = hashlib.sha256()
    entries = {}
    for path in folder.rglob("*"):
        parts = path.relative_to(folder).parts
        if (not path.is_file() or path.name == "packages.lock.json"      # written by `dotnet restore`, not authored here
                or (len(parts) == 1 and path.name in ROOT_DOC_FILES) or _not_compiled(parts)):
            continue
        owned(path)
        entries["/".join(parts)] = path
    for depth, parent in enumerate((folder, *folder.parents)):
        for name in ("Directory.Build.props", "Directory.Build.targets", "Directory.Packages.props", "NuGet.Config", "global.json"):
            if (parent / name).is_file():
                entries["../" * depth + name] = parent / name
    for key in sorted(entries):
        digest.update(key.encode())
        digest.update(bytes.fromhex(sha256(entries[key])))
    return digest.hexdigest()


def package_digest(folder: Path) -> str:
    """Digest of the packaged inputs (metadata, icon, README, content, licences).

    Kept separate from source_digest so a content or manifest change invalidates packaging
    provenance without pretending the compiled assembly changed.
    """
    digest = hashlib.sha256()
    names = {"manifest.json", "README.md", "icon.png", "LICENSE", "LICENSE.txt", "LICENSE.md"}
    # Exactly what `package` reads: the named root files and everything under the project's own content/.
    content = folder / "content"
    paths = [p for p in folder.iterdir() if p.is_file() and p.name in names]
    paths += [p for p in content.rglob("*") if p.is_file()] if content.is_dir() else []
    for path in sorted(set(paths)):
        digest.update(str(path.relative_to(folder)).replace("\\", "/").encode())
        digest.update(bytes.fromhex(sha256(path)))
    return digest.hexdigest()


def run_process(command: list[str], *, cwd: Path, env: dict | None = None, timeout: int = 300) -> subprocess.CompletedProcess:
    result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, shell=False)
    if result.returncode:
        raise RuntimeError(f"Command failed ({result.returncode}): {command[0]}\n{(result.stdout + result.stderr)[-10000:]}")
    return result


def build(name: str, locked: bool = False, offline: bool = False) -> dict:
    from .toolchain import dotnet_env
    folder, csproj, metadata = project_files(name)
    output = owned(folder / "build/bin")
    output.mkdir(parents=True, exist_ok=True)
    # Refuse linked output/source trees before MSBuild executes a project.
    for path in folder.rglob("*"):
        owned(path)
    environment = dotnet_env()
    command = ["dotnet", "restore", str(csproj), "--configfile", str(ROOT / "NuGet.Config"), "--use-lock-file"]
    if locked:
        command.append("--locked-mode")
    if offline:
        command.extend(["--source", environment["NUGET_PACKAGES"], "-p:NuGetAudit=false"])
    before = (source_digest(folder), package_digest(folder))
    log = owned(folder / "build/build.log")
    logs = ""
    try:
        logs = run_process(command, cwd=folder, env=environment).stdout
        logs += run_process(["dotnet", "build", str(csproj), "--no-restore", "--configuration", "Release", "--output", str(output)], cwd=folder, env=environment).stdout
    except Exception as exc:
        log.write_text(logs + str(exc), encoding="utf-8")
        raise
    log.write_text(logs, encoding="utf-8")
    after = (source_digest(folder), package_digest(folder))
    if after != before:
        raise RuntimeError("Project inputs changed while the build ran; no trustworthy receipt was written. Build again.")
    dll = owned(output / f"{name}.dll")
    lock = next((candidate for candidate in (folder / "src/packages.lock.json", folder / "packages.lock.json")
                 if candidate.is_file()), None)
    if locked and lock is None:
        raise RuntimeError("--locked needs an existing packages.lock.json; run a normal build first.")
    receipt = {"project": name, "lock_sha256": sha256(lock) if lock else None, "version": metadata["version"], "assembly": str(dll), "assembly_sha256": sha256(dll), "source_sha256": after[0], "package_sha256": after[1],
               "sdk": run_process(["dotnet", "--version"], cwd=folder, env=environment).stdout.strip(), "built_at": datetime.now(timezone.utc).isoformat(),
               "log": str(log), "warnings": sorted({line.strip() for line in logs.splitlines() if re.search(r"\bwarning [A-Z]+[0-9]+:", line)}), "runtime_verified": False}
    write_json(owned(folder / "build/receipt.json"), receipt)
    return receipt


def assembly_path(assembly: str | None = None) -> Path:
    selected = Path(assembly).resolve() if assembly else Path(discover().get("assembly") or "")
    if not selected.is_file() or selected.suffix.lower() != ".dll":
        raise ValueError("A readable managed DLL is required; run doctor or pass --assembly.")
    return selected


def symbols(query: str, assembly: str | None = None, limit: int = 20) -> dict:
    """Search ILSpy's type inventory rather than decompiling an assembly into context."""
    from .toolchain import tool_command
    if not query.strip() or len(query) > 256 or any(ord(char) < 32 for char in query):
        raise ValueError("Supply a nonempty type search of at most 256 characters without control characters.")
    if not 1 <= limit <= 200:
        raise ValueError("Return 1–200 symbols.")
    selected = assembly_path(assembly)
    result = run_process(tool_command("ilspycmd") + ["--disable-updatecheck", "--list", "cisde", str(selected)], cwd=ROOT, timeout=180)
    matches = []
    for line in result.stdout.splitlines():
        kind, separator, name = line.partition(" ")
        # Compiler-generated helper names are not useful entry points for mod authors.
        if separator and "<" not in name and query.casefold() in name.casefold():
            matches.append({"kind": kind.lower(), "name": name})
    matches.sort(key=lambda item: (item["name"].casefold() != query.casefold(), item["name"].casefold(), item["kind"]))
    return {"assembly": str(selected), "assembly_sha256": sha256(selected), "query": query,
            "total": len(matches), "truncated": len(matches) > limit, "symbols": matches[:limit], "redistribute": False}


def _declaring_assembly(type_name: str) -> Path:
    """The DLL that declares a type: installed RoR2.dll, another game assembly, or an R2API module from the build cache
    or a mod-manager profile. A name in a DLL's metadata may be only a reference, so ILSpy's type list decides."""
    from .toolchain import tool_command
    outer = type_name.split("+")[0].split("`")[0]
    short = outer.rsplit(".", 1)[-1]
    found = discover()
    if outer.startswith("R2API."):
        cached = sorted((ROOT / "tools/cache/packages").glob("r2api.*/*/lib/*/R2API*.dll"),
                        key=lambda path: _version_key(path.parents[2].name), reverse=True)
        installed = [path for profile in found["profiles"]
                     for path in Path(profile["path"]).glob("BepInEx/plugins/RiskofThunder-R2API_*/**/R2API*.dll")]
        candidates = [*cached, *installed]
        missing = (f"No R2API module declaring {type_name} is in the build cache or a mod-manager profile. Build a mod that "
                   "references its package once, or pass --assembly.")
    else:
        default = assembly_path()
        candidates = [default, *sorted(path for path in default.parent.glob("*.dll") if path != default)]
        missing = f"No assembly of the installed game declares {type_name}; search it with `forge symbols`."
    # .NET stores a name that ends a longer one only once, as that one's tail: no NUL stands before it.
    needle, seen = short.encode() + b"\0", set()
    for path in candidates:
        if path.name in seen or needle not in path.read_bytes():
            continue
        seen.add(path.name)
        listing = run_process(tool_command("ilspycmd") + ["--disable-updatecheck", "--list", "cisde", str(path)], cwd=ROOT, timeout=180)
        if any(line.partition(" ")[2].split("`")[0] == outer for line in listing.stdout.splitlines()):
            return path
    raise ValueError(missing)


def _version_key(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", text))


_TYPE_LINE = r"^(\t*)(?!\s*//).*\b(?:class|struct|interface|enum)\s+%s\b"


def _header(text: str) -> str:
    """A declaration line up to its body or initializer; `=` inside the parameter list is a default value."""
    depth = 0
    for index, char in enumerate(text):
        depth += (char in "([") - (char in ")]")
        if depth == 0 and (char == "{" or (char == "=" and text[index - 1:index] == " ")):
            return text[:index].rstrip(" ;,")
    return text.rstrip(" ;,")


def _members(source: str, type_name: str) -> tuple[str, list[dict]]:
    """Split ILSpy's output for one type into its direct members: attributes, header, access and full text."""
    lines = source.splitlines()
    short = re.split(r"[.+]", type_name)[-1].split("`")[0]
    start = next((index for index, line in enumerate(lines) if re.match(_TYPE_LINE % re.escape(short), line)), None)
    if start is None:
        raise ValueError(f"No type declaration for {type_name} in the decompiled source; run it without --outline.")
    indent = re.match(r"\t*", lines[start]).group()
    inner, members, attributes, current = indent + "\t", [], [], None
    enum = bool(re.search(r"\benum\b", lines[start]))
    open_type = enum or bool(re.search(r"\binterface\b", lines[start]))      # their members carry no access word
    for line in lines[start + 1:]:
        if line.rstrip() == indent + "}":
            break
        at_depth = line.startswith(inner) and line[len(inner):len(inner) + 1] not in ("", "\t", "{", "}", ")")
        text = line.strip()
        if at_depth and text.startswith("[") and not text.startswith("[]"):
            attributes.append(line)
        elif at_depth and text.startswith("//"):
            continue
        elif at_depth:
            access = re.match(r"(public|protected internal|protected|internal|private)\b", text)
            header = text.rstrip(",") if enum else _header(text)
            called = re.search(r"([A-Za-z_]\w*|this|operator \S+?)\s*(?:<[^()]*>)?\s*[\(\[]", header)
            name = called.group(1) if called else re.split(r"[\s.]", header)[-1] if not enum else header.split(" ")[0]
            current = {"name": name, "access": access.group(1) if access else "public" if open_type else "private",
                       "header": header, "obsolete": next((a.strip() for a in attributes if a.strip().startswith("[Obsolete")), None),
                       "lines": [*attributes, line]}
            members.append(current)
            attributes = []
        elif current is not None:
            current["lines"].append(line)
    return lines[start].strip(), members


def outline(type_name: str, assembly: str | None = None, find: str | None = None) -> dict:
    """Member signatures of one type, without bodies: CharacterBody is 278 KB decompiled."""
    result = inspect(type_name, assembly)
    result.pop("member")
    declaration, members = _members(result.pop("source"), type_name)
    shown = [m for m in members if (find.casefold() in m["header"].casefold() if find
                                    else m["access"].startswith(("public", "protected")))]
    rows = [m["header"] + (f"  // {m['obsolete']}" if m["obsolete"] else "") for m in shown]
    left_out = f"{len(members) - len(rows)} private and internal members are left out (--find WORD searches them); "
    return result | {"declaration": declaration, "total": len(members), "shown": len(rows), "members": rows,
                     "note": ("" if find or len(rows) == len(members) else left_out)
                     + "--member NAME returns the body of every member with that name"}


def inspect(type_name: str, assembly: str | None = None, member: str | None = None) -> dict:
    from .toolchain import tool_command
    if member and re.fullmatch(r"[A-Za-z_]\w*", member):
        # A plain name: ILSpy itself wants a documentation ID with the full parameter list.
        result = inspect(type_name, assembly)
        _, members = _members(result["source"], type_name)
        found = [m for m in members if m["name"] == member]
        if not found:
            close = difflib.get_close_matches(member, sorted({m["name"] for m in members}), n=5, cutoff=0.5)
            raise ValueError(f"{type_name} has no member named {member}" + (f"; close: {', '.join(close)}" if close else "")
                             + ". It may be inherited: inspect the base type, or list this one with --outline.")
        return result | {"member": member, "source": "\n".join("\n".join(m["lines"]) for m in found)}
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.+`]*", type_name):
        raise ValueError("Supply an exact .NET type name, e.g. RoR2.CharacterBody.")
    if not assembly:
        selected = _declaring_assembly(type_name)
    else:
        selected = assembly_path(assembly)
    if member and (len(member) > 1000 or not re.fullmatch(r"[A-Za-z0-9_:.,+`{}()\[\]#@*]+", member)):
        raise ValueError("Use an ILSpy XML documentation member ID or metadata token.")
    selector = ["--member", member] if member else ["--type", type_name]
    command = tool_command("ilspycmd") + ["--disable-updatecheck", *selector, "--referencepath", str(selected.parent), str(selected)]
    result = run_process(command, cwd=ROOT, timeout=180)
    if not result.stdout.strip():
        raise ValueError("ILSpy returned no type source.")
    return {"assembly": str(selected), "assembly_sha256": sha256(selected), "type": type_name, "member": member, "source": result.stdout, "redistribute": False}


def check_manifest(metadata: dict) -> list[str]:
    errors = []
    if not isinstance(metadata, dict):
        return ["manifest.json must be an object"]
    if not isinstance(metadata.get("name"), str) or not re.fullmatch(r"[A-Za-z0-9_]{1,128}", metadata["name"]):
        errors.append("invalid package name")
    if not isinstance(metadata.get("version_number"), str) or not VERSION.fullmatch(metadata["version_number"]):
        errors.append("version must be three numeric components")
    if not isinstance(metadata.get("description"), str) or len(metadata["description"]) > 250:
        errors.append("description must be a string of at most 250 characters")
    url = metadata.get("website_url")
    if not isinstance(url, str) or (url and not re.fullmatch(r"https?://[^\s/]+(?:/[^\s]*)?", url)):
        errors.append("website_url must exist and be empty or an HTTP(S) URL")
    deps = metadata.get("dependencies")
    if not isinstance(deps, list) or any(not isinstance(dep, str) or not DEPENDENCY.fullmatch(dep) for dep in deps):
        errors.append("dependencies must be Team-Package-Version strings")
    return errors


def check_icon(icon: bytes) -> bool:
    """Check complete PNG chunks/CRC and a bounded compressed image stream."""
    if icon[:8] != b"\x89PNG\r\n\x1a\n":
        return False
    offset, chunks, compressed, header = 8, [], bytearray(), None
    try:
        while offset < len(icon):
            length = struct.unpack(">I", icon[offset:offset + 4])[0]
            kind = icon[offset + 4:offset + 8]
            data = icon[offset + 8:offset + 8 + length]
            crc = struct.unpack(">I", icon[offset + 8 + length:offset + 12 + length])[0]
            if len(data) != length or zlib.crc32(kind + data) & 0xffffffff != crc:
                return False
            if kind == b"IDAT":
                compressed.extend(data)
            if kind == b"IHDR":
                if length != 13:
                    return False
                header = struct.unpack(">IIBBBBB", data)
                if header[:2] != (256, 256):
                    return False
            if kind == b"IEND" and length != 0:
                return False
            chunks.append(kind)
            offset += length + 12
        inflater = zlib.decompressobj()
        raw = inflater.decompress(compressed, 2 * 1024 * 1024)
        if not header or not inflater.eof or inflater.unused_data or chunks[0] != b"IHDR" or chunks[-1] != b"IEND" or chunks.count(b"IHDR") != 1:
            return False
        _, _, depth, color, compression, filtering, interlaced = header
        channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
        allowed_depths = {0: {1, 2, 4, 8, 16}, 2: {8, 16}, 3: {1, 2, 4, 8}, 4: {8, 16}, 6: {8, 16}}
        if color not in channels or depth not in allowed_depths[color] or compression or filtering or interlaced not in {0, 1} or (color == 3 and b"PLTE" not in chunks):
            return False
        # Adam7 pass sizes let us validate filter bytes without an image dependency.
        passes = [(0, 0, 1, 1)] if not interlaced else [(0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)]
        position = 0
        for x, y, dx, dy in passes:
            width, height = (256 - x + dx - 1) // dx, (256 - y + dy - 1) // dy
            row_bytes = (width * channels[color] * depth + 7) // 8 + 1
            for _ in range(height):
                if position >= len(raw) or raw[position] > 4:
                    return False
                position += row_bytes
        return position == len(raw)
    except (struct.error, zlib.error, IndexError):
        return False



# Thunderstore's installer keeps only these top-level routes (optionally under BepInEx/) and empties
# every other folder into the package root. A mod that ships assets/ beside its DLL therefore installs
# as loose files and dies on a missing path - a failure that looks fine in the ZIP and in manual
# extraction, which is exactly how it reaches users.
INSTALL_ROUTES = {"plugins", "patchers", "config", "core", "monomod"}


def layout_problems(names: list[str]) -> list[str]:
    """Folders the installer will empty, and therefore paths the installed mod can no longer open."""
    lost: dict[str, int] = {}
    for name in names:
        parts = name.rstrip("/").split("/")
        if len(parts) < 2:
            continue
        head = parts[0].casefold()
        if head == "bepinex" and len(parts) > 2 and parts[1].casefold() in INSTALL_ROUTES:
            continue
        if head in INSTALL_ROUTES:
            continue
        lost[parts[0]] = lost.get(parts[0], 0) + 1
    return [f"top-level folder '{folder}/' ({count} files) is not an install route; the manager empties it "
            f"into the package root, so any code opening '{folder}/...' fails after install. Move it under plugins/."
            for folder, count in sorted(lost.items())]


def validate(archive: str | Path) -> dict:
    path = Path(archive).resolve()
    errors = []
    if not path.is_file() or not zipfile.is_zipfile(path):
        raise ValueError(f"Not a ZIP archive: {path}; pass the file `forge package NAME` reported as \"archive\".")
    with zipfile.ZipFile(path) as package:
        entries = package.infolist()
        names = [entry.filename for entry in entries]
        if len({name.casefold() for name in names}) != len(names):
            errors.append("duplicate or case-colliding archive paths")
        total = sum(entry.file_size for entry in entries)
        if total > 512 * 1024 * 1024 or len(entries) > 10000:
            raise ValueError("Archive exceeds the validator's 512 MiB/10000 entry inspection limit.")
        for entry in entries:
            parts = entry.filename.rstrip("/").split("/")
            if not parts or entry.filename.startswith("/") or "\\" in entry.filename or any(part in {"..", ".", ""} or ":" in part for part in parts):
                errors.append(f"unsafe archive path: {entry.filename}")
            if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                errors.append(f"archive symlink: {entry.filename}")
            if PurePosixPath(entry.filename).name.casefold() in {"ror2.dll", "assembly-csharp.dll", "bepinex.dll", "unityengine.dll", "0harmony.dll"} or PurePosixPath(entry.filename).name.casefold().startswith("unityengine."):
                errors.append(f"third-party runtime/game assembly must not be shipped: {entry.filename}")
        required = {"manifest.json", "README.md", "icon.png"}
        if not required.issubset(names):
            errors.append("ZIP root requires manifest.json, README.md and icon.png")
        else:
            if any(package.getinfo(name).file_size > 8 * 1024 * 1024 for name in required):
                raise ValueError("Package metadata exceeds the 8 MiB per-file inspection limit.")
            try:
                errors.extend(check_manifest(json.loads(package.read("manifest.json").decode("utf-8-sig"))))
                if not package.read("README.md").decode("utf-8-sig").strip():
                    errors.append("README.md must not be empty")
            except (ValueError, UnicodeError) as exc:
                errors.append(f"invalid UTF-8/JSON metadata: {exc}")
            icon = package.read("icon.png")
            if not check_icon(icon):
                errors.append("icon.png must be a 256×256 PNG")
        errors.extend(layout_problems(names))
        if package.testzip():
            errors.append("archive CRC check failed")
    return {"valid": not errors, "archive": str(path), "sha256": sha256(path), "files": names, "errors": errors, "runtime_verified": False}



# ---------------------------------------------------------------- project audit
# R2API split into per-module assemblies at 5.0. A module used in code but missing from the manifest is the
# most common "works on my machine, fails for users" bug: the plugin simply never loads. These checks compare
# what the C# actually references against what the package declares.

R2API_GUID_PREFIX = "com.bepis.r2api."
# Namespaces that ship inside R2API.Core.dll rather than a split module of the same name (read from
# R2API_Core 5.3.0); `using R2API.Utils;` for NetworkCompatibility needs R2API_Core, not an "R2API_Utils".
R2API_CORE_NAMESPACES = {"Utils": "Core", "MiscHelpers": "Core", "AutoVersionGen": "Core"}
# A qualified `R2API.X.Y` names a *type* in the root namespace, not a module. Only types we can map with
# confidence count as a dependency; anything else is ignored rather than guessed into a false error.
# Ownership is data, not a guess: ror2forge/r2api_ownership.json records where every module and API class
# came from (upstream repo, ref, date). Regenerate it with scripts/refresh_r2api_ownership.py.
_OWNERSHIP = json.loads((Path(__file__).with_name("r2api_ownership.json")).read_text(encoding="utf-8"))
R2API_MODULES = set(_OWNERSHIP["modules"])
R2API_TYPE_MODULES: dict[str, str] = dict(_OWNERSHIP["types"])
# A module's Thunderstore package is RiskofThunder-R2API_<module>, except where upstream published it under another
# name. The directory, the assembly (R2API.Rules.dll) and the GUID (com.bepis.r2api.rules) all say "Rules"; the
# package is R2API_Rulebook. Recorded in the ownership file with its evidence, never inferred from the module name.
R2API_PACKAGE_NAMES: dict[str, str] = dict(_OWNERSHIP.get("package_names", {}))
# The pre-5.0 monolith. Its assembly is plain "R2API" (R2API.dll) and it ships in its own package, not in R2API_Core.
LEGACY_R2API_PACKAGE = "tristanmcpherson-R2API"


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


_MODULE_BY_NORM = {_norm(module): module for module in R2API_MODULES}


def _r2api_package(name: str) -> str:
    """Package suffix (RiskofThunder-R2API_<suffix>) that ships a module, a core namespace or a GUID tail."""
    owner = R2API_CORE_NAMESPACES.get(name, name)
    owner = _MODULE_BY_NORM.get(_norm(owner), owner)        # GUID tails are lower case: rules -> Rules
    return R2API_PACKAGE_NAMES.get(owner, owner)


def _source_files(root: Path) -> list[Path]:
    # references/ holds other people's projects kept for reading (a tutorial mod, decompiled samples); their
    # Play_ events and versions are not this mod's. Found on a shipped survivor that kept HenryTutorial there.
    skip = {"bin", "obj", ".git", "node_modules", "dist", "build", "references", "reference"}
    return [f for f in root.rglob("*.cs") if not skip & {part.lower() for part in f.relative_to(root).parts}]


def _manifest_for(root: Path) -> tuple[Path | None, dict]:
    # Installed packages in a dev profile (BepInEx/plugins/*) are real Thunderstore manifests of other mods.
    skip = {"bin", "obj", "bepinex", "node_modules", ".git"}
    candidates = sorted((p for p in root.rglob("manifest.json")
                         if not skip & {x.lower() for x in p.relative_to(root).parts[:-1]}),
                        key=lambda p: (len(p.parts), str(p)))
    if not candidates:
        return None, {}

    def is_package(path: Path) -> bool:
        try:
            value = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return False
        return isinstance(value, dict) and "version_number" in value and "name" in value

    # The shallowest file that is a package manifest wins; a hash index or a Unity Packages/manifest.json named
    # manifest.json is not the mod. With none that qualifies, the shallowest is reported as the broken one.
    path = next((p for p in candidates if is_package(p)), candidates[0])
    try:
        manifest = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as error:
        raise ValueError(f"{path.name} is not valid JSON: {error}") from error
    if not isinstance(manifest, dict):
        raise ValueError(f"{path.name} must be a JSON object")
    return path, manifest


def _packaged_asset(root: Path, asset: str) -> bool | None:
    """Whether an event map's file exists under the packaged asset root; None when it cannot be a packaged path."""
    parts = PurePosixPath(asset.replace("\\", "/")).parts
    if not parts or asset.startswith(("/", "\\")) or ":" in asset or ".." in parts:
        return None
    # The entry is a name or a relative path, never a pattern: "[" in a file name must match itself.
    escaped = re.sub(r"([*?\[])", r"[\1]", "/".join(parts))
    return any(root.rglob(escaped))


def _csharp_literal_end(text: str, i: int) -> int:
    """Return the index just past a C# literal starting at i, or i+1 when this is not a literal.

    Handles normal, verbatim (@), interpolated ($, $$) and raw (\"\"\") strings plus char literals.
    Interpolation holes are treated as part of the literal: this is a lexer for audit scans, not a parser,
    and a brace hole that contains its own quotes is reported as such rather than silently misread.
    """
    n = len(text)
    dollars, verbatim, j = 0, False, i
    while j < n and text[j] in "$@":
        if text[j] == "$":
            dollars += 1
        else:
            verbatim = True
        j += 1
    if j < n and text[j] == "'" and dollars == 0 and not verbatim:
        # char literal: '\'' or 'x'
        k = j + 1
        while k < n:
            if text[k] == "\\":
                k += 2
                continue
            if text[k] == "'" or text[k] == "\n":
                return k + 1
            k += 1
        return n
    if j >= n or text[j] != '"':
        return i + 1
    quotes = 0
    while j + quotes < n and text[j + quotes] == '"':
        quotes += 1
    if quotes >= 3:                      # raw string: ends at the same quote run
        closing = '"' * quotes
        end = text.find(closing, j + quotes)
        return n if end < 0 else end + quotes
    j += 1
    if verbatim:
        # $@"..." and @$"..." follow verbatim rules too: a backslash is literal and "" is the only escape.
        # Scanning them as ordinary strings read `$@"{dir}\"` past its end and blanked the code after it.
        while j < n:
            if text[j] == '"':
                if j + 1 < n and text[j + 1] == '"':
                    j += 2
                    continue
                return j + 1
            j += 1
        return n
    while j < n:
        if text[j] == "\\":
            j += 2
            continue
        if text[j] == '"':
            return j + 1
        if text[j] == "\n":
            return j
        j += 1
    return n


def _strip_csharp(text: str, keep_strings: bool = False) -> str:
    """Return text with comments blanked, and (unless keep_strings) literal contents blanked.

    One scanner serves every audit check: comments are recognised only in code, and a literal is scanned
    through its own rules, so `//` inside "https://..." never starts a comment. Newlines and offsets are
    preserved so messages still line up with the file.
    """
    out, i, n = [], 0, len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            end = text.find("\n", i)
            end = n if end < 0 else end
            out.append(" " * (end - i))
            i = end
        elif ch == "/" and nxt == "*":
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            out.append("".join("\n" if c == "\n" else " " for c in text[i:end]))
            i = end
        elif ch == '"' or ch == "'" or ch in "$@":
            end = _csharp_literal_end(text, i)
            if end <= i:                 # defensive: never spin on a malformed literal
                out.append(ch)
                i += 1
                continue
            chunk = text[i:end]
            out.append(chunk if keep_strings else "".join("\n" if c == "\n" else " " for c in chunk))
            i = end
        else:
            out.append(ch)
            i += 1
    return "".join(out)



def audit_project(root: str | Path, findings_limit: int = 12) -> dict:
    """Cross-check C# R2API usage and BepInDependency GUIDs against the package manifest."""
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError("audit needs a mod directory")
    sources = _source_files(root)
    manifest_path, manifest = _manifest_for(root)
    if not sources:
        raise ValueError("no C# sources found")
    if not manifest:
        raise ValueError("no manifest.json found")

    errors, warnings = [], []
    dependencies = manifest.get("dependencies", [])
    if not isinstance(dependencies, list) or any(not isinstance(dep, str) for dep in dependencies):
        # A foreign project can hand the audit anything; a broken list is a finding, not a traceback.
        errors.append(f"{manifest_path.name} dependencies must be a list of Team-Package-Version strings")
        dependencies = [dep for dep in dependencies if isinstance(dep, str)] if isinstance(dependencies, list) else []
    declared = set()
    for dep in dependencies:
        parts = dep.split("-")
        if len(parts) < 3:
            continue
        package = parts[1]
        if package.lower().startswith("r2api_"):
            package = package[len("r2api_"):]      # RiskofThunder-R2API_Skins vs GUID com.bepis.r2api.skins
        declared.add(_norm(package))
    declared_full = set(dependencies)

    guids, imports, unresolved = set(), set(), set()
    texts = {}
    for path in sources:
        raw = path.read_text(encoding="utf-8-sig", errors="replace")
        text = _strip_csharp(raw)
        texts[path] = text
        # Attributes carry the GUID inside a string literal, so keep literals for this one scan.
        guids.update(re.findall(r'\[BepInDependency\(\s*"([^"]+)"', _strip_csharp(raw, keep_strings=True)))
        # using R2API.X;  global using R2API.X;  using Alias = R2API.X.Y;  using static R2API.X.Y;
        imports.update(re.findall(
            r'^\s*(?:global\s+)?using\s+(?:static\s+)?(?:global\s*::\s*)?(?:[A-Za-z_][\w.]*\s*=\s*(?:global\s*::\s*)?)?R2API\.([A-Za-z0-9_]+)',
            text, re.M))
        # `using R2API;` followed by a bare `SkillsAPI.…` is the most common form in real mods, so known
        # API class names count wherever they appear in code.
        for known, module in R2API_TYPE_MODULES.items():
            if known == "R2API":        # the root static class doubles as the namespace prefix
                continue
            # A mod that declares its own class of that name is not referencing R2API.
            declares_own = re.search(rf"\b(?:class|struct|interface|enum|record)\s+{known}\b", text)
            if not declares_own and re.search(rf"(?<!\.)\b{known}\b", text):
                imports.add(module)
        # A qualified `R2API.X` is a namespace when X is a module, a type when X is a known API class;
        # anything else is recorded as unresolved instead of being guessed into a package name.
        for name in re.findall(r"\bR2API\.([A-Za-z0-9_]+)\s*\.", text):
            if name in R2API_MODULES:
                imports.add(name)
            elif name in R2API_TYPE_MODULES:
                imports.add(R2API_TYPE_MODULES[name])
            elif name in R2API_CORE_NAMESPACES:      # R2API.Utils.NetworkCompatibility: ships in R2API_Core
                imports.add(name)
            else:
                unresolved.add(name)

    _unresolved = sorted(unresolved)
    if _unresolved:
        # Unknown names are not assumed to be packages: report them and let a human decide.
        warnings.append("unresolved R2API references (not in ror2forge/r2api_ownership.json): "
                        + ", ".join(_unresolved) + " - verify the owning module before release")

    # 1. every R2API namespace used needs its own split module in the manifest
    for module in sorted(imports):
        package = _r2api_package(module)
        if _norm(package) not in declared:
            errors.append(f"using R2API.{module}; but no RiskofThunder-R2API_{package} dependency in {manifest_path.name}")

    # 2. every BepInDependency GUID should correspond to a declared package
    for guid in sorted(guids):
        if guid.startswith(R2API_GUID_PREFIX):
            package = _r2api_package(guid[len(R2API_GUID_PREFIX):])
            if _norm(package) not in declared:
                errors.append(f"[BepInDependency(\"{guid}\")] but no matching R2API_{package} dependency in {manifest_path.name}")
        # Non-R2API GUIDs (BepInEx, other mods) have no reliable GUID->package mapping; guessing produced
        # false positives, so they are left alone. The R2API split is the failure this check exists for.

    # 3. searchable attributes only work when the assembly opts in
    # Two views: literals blanked (identifier checks) and literals kept (attribute/event names). Comments are
    # gone from both, so a commented-out line can no longer trip a check.
    joined = "\n".join(texts[path] for path in sources)
    joined_strings = "\n".join(_strip_csharp(path.read_text(encoding="utf-8-sig", errors="replace"), keep_strings=True)
                               for path in sources)
    if "SearchableAttribute.OptIn" not in joined and re.search(r"\[RegisterAchievement|\[Searchable", joined):
        warnings.append("uses searchable/achievement attributes but no [assembly: HG.Reflection.SearchableAttribute.OptIn]")

    # 4. every audio event a source file plays must exist in the shipped event map, or it is silently silent
    # (a transform voice line pointed at a League event that was never extracted, and nothing errored)
    maps = [p for p in root.rglob("events.txt") if not {"bin", "obj", "build"} & {x.lower() for x in p.parts}]
    has_content = (root / "content").is_dir()
    # No content/ folder: a map under assets/, package/ or plugins/ is what a custom packager copies into the zip
    # (docs/, notes and scratch folders are not), so only those count as shipped.
    shipped_dirs = {"assets", "package", "plugins"}
    events_files = ([p for p in maps if (root / "content") in p.parents] if has_content
                    else [p for p in maps if shipped_dirs & {x.lower() for x in p.relative_to(root).parts[:-1]}])
    stray_maps = [p for p in maps if p not in events_files]
    if stray_maps and not events_files:
        errors.append(f"{stray_maps[0].name} sits outside content/ and would not ship; move it under content/ "
                      "or delete it (docs/AUDIO.md)")
    if events_files:
        keys = set()
        for path in events_files:
            # Assets resolve from content/ in the Forge layout, otherwise next to the map (assets/audio/ in a
            # project whose packager copies assets/ into plugins/).
            asset_root = root / "content" if has_content else path.parent
            for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    key, _files = line.split("=", 1)
                    keys.add(key.strip())
                    for asset in (part.strip() for part in _files.split(",")):
                        if not asset:
                            continue
                        found = _packaged_asset(asset_root, asset)
                        if found is None:
                            errors.append(f'event map lists "{asset}" for {key.strip()}: use a file name or a '
                                          "relative path inside the package")
                        elif not found:
                            errors.append(f'event map lists "{asset}" for {key.strip()} but no such file is packaged')
        for ev in sorted(set(re.findall(r'"(Play_[A-Za-z0-9_]+)"', joined_strings)) - keys):
            errors.append(f'"{ev}" is played in C# but missing from {events_files[0].name}')

    # 5. the manifest, csproj and plugin attribute must carry one version (three places drift apart by hand)
    version = manifest.get("version_number")
    # build/ holds version backups and intermediate output; a stale copy there is not the project.
    for csproj in [p for p in root.rglob("*.csproj")
                   if not {"bin", "obj", "build"} & {x.lower() for x in p.parts}]:
        try:
            found = ET.parse(csproj).findtext(".//Version")
        except ET.ParseError as error:
            errors.append(f"{csproj.name} is not valid XML: {error}")
            continue
        if found and version and found != version:
            errors.append(f"{csproj.name} <Version> {found} != manifest version_number {version}")
    declared_versions = _plugin_versions(joined_strings)
    for literal in sorted(declared_versions - {version}):
        if not version:
            break
        if version in declared_versions:
            # Several plugins live in this tree (a dev-only dumper under tools/, say) and one matches: the others
            # may never ship, so they are named, not blocking.
            warnings.append(f'another plugin in this tree declares version "{literal}" (manifest {version}); '
                            "align it if it ships in this package")
        else:
            errors.append(f'C# version constant "{literal}" != manifest version_number {version}')

    # 6-9. survivor polish that compiles, validates and plays, so nothing else catches it (Ultron 1.1.2/1.2.0 audit)
    # Evaluated per file: a correct pattern in one file must not excuse a wrong one in another.
    findings = []
    # The gain wrapper that reads the SFX slider is rarely the file that calls waveOut, and it reads the convar
    # by name (a string literal), so search the literal-keeping view across the whole project.
    reads_volume = bool(_VOLUME_READ.search(joined_strings))
    for path, text in texts.items():
        for warning in survivor_warnings(text, reads_volume):
            if warning not in warnings:
                warnings.append(warning)
        for finding in hot_path_findings(text, path.name):
            findings.append(finding)
            if len(findings) <= findings_limit:
                note = f"{path.name}:{finding['line']}: {finding['message']} - {finding['fix']}"
                if note not in warnings:
                    warnings.append(note)
    if len(findings) > findings_limit:
        warnings.append(f"{len(findings)} per-frame findings; the first {findings_limit} are in findings[] "
                        f"- rerun with --findings-limit {len(findings)} for all of them")

    # 10. an Addressables address that does not exist compiles, packages and fails at runtime
    addresses = check_literals(joined_strings)
    for row in addresses["missing"]:
        warnings.append(f'"{row["address"]}" is not in the installed game\'s asset catalog'
                        + (f'; that file is at {" or ".join(row["same_file"])}' if row["same_file"]
                           else "; search it with `forge assets`"))

    # 11. the compiled assembly is the authority: a reference the source scanner cannot see (extension methods
    # reached through a using static, a type alias, reflection-free API calls) still needs its Thunderstore package.
    target, why = _built_assembly(root, manifest.get("name", ""))
    assembly = {"status": "skipped", "reason": why}
    if target is not None and not _looks_managed(target):
        # A cheap pre-filter, not a parser: without the CLI signature there is no metadata to read, and inventing
        # an error for it would fail every fixture that stands in for a build with a stub file.
        assembly = {"status": "skipped", "reason": "the built file carries no CLI metadata"}
    elif target is not None:
        try:
            assembly = assembly_refs(target)
        except ToolchainMissing as error:
            assembly = {"status": "unavailable", "reason": str(error), "candidate": str(target)}
        except ValueError as error:
            # The reader was available and refused the file: that is a real defect, not a missing toolchain.
            assembly = {"status": "invalid", "reason": str(error), "candidate": str(target)}
            errors.append(f"compiled assembly could not be inspected: {error}")
        if assembly.get("status") == "ok":
            for ref in assembly["references"]:
                name = ref["name"]
                if name == "R2API":
                    # The legacy monolith is its own assembly in its own package; R2API_Core does not contain it.
                    if _norm(LEGACY_R2API_PACKAGE.split("-", 1)[1]) not in declared:
                        errors.append(f"compiled assembly references the legacy R2API.dll but no "
                                      f"{LEGACY_R2API_PACKAGE} dependency is declared in {manifest_path.name}; "
                                      "reference the split modules instead, or declare the legacy package")
                    continue
                if not name.startswith("R2API."):
                    continue                    # another team's assembly that merely starts with the same letters
                # R2API.Skills.Interop and R2API.Animations.Runtime ship inside their module's package.
                package = _r2api_package(name.split(".")[1])
                if _norm(package) not in declared:
                    errors.append(f"compiled assembly references {name} but no RiskofThunder-R2API_{package} "
                                  f"dependency is declared in {manifest_path.name}")

    return {"root": str(root), "manifest": str(manifest_path), "sources": len(sources),
            "r2api_modules": sorted(imports),
        "r2api_unresolved": sorted(unresolved), "dependency_guids": sorted(guids),
            "dependencies_declared": len(declared_full), "assembly": assembly, "addresses": addresses,
            "findings": findings[:findings_limit], "findings_total": len(findings),
            "findings_truncated": len(findings) > findings_limit, "errors": errors, "warnings": warnings,
            "valid": not errors}


_PLUGIN_ATTRIBUTE = re.compile(r"\[\s*(?:BepInEx\s*\.\s*)?BepInPlugin\s*\(")
_VERSION_LITERAL = re.compile(r'"(\d+\.\d+\.\d+)"\Z')


def _call_arguments(text: str, start: int) -> list[str]:
    """Top-level arguments of the call whose opening parenthesis ends at `start`; literals are skipped intact."""
    arguments, depth, begin, i = [], 1, start, start
    while i < len(text) and depth:
        ch = text[i]
        if ch in "\"'$@":
            end = _csharp_literal_end(text, i)
            i = end if end > i else i + 1
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 1:
            arguments.append(text[begin:i].strip())
            begin = i + 1
        i += 1
    if depth:
        return []                       # unbalanced: not something to guess at
    arguments.append(text[begin:i - 1].strip())
    return arguments


def _plugin_versions(source: str) -> set[str]:
    """Version strings the plugin itself declares, read from comment-stripped source with literals kept.

    The third `[BepInPlugin(guid, name, version)]` argument is the plugin's version: a literal is compared directly,
    a constant is followed to its `const string NAME = "x.y.z"` declaration, whatever it is called. Only when no
    attribute is present does the conventional `...Version` name decide, so an unrelated `ConfigVersion` or
    `MinGameVersion` beside a real plugin attribute is never mistaken for the mod's version.
    """
    found, attributes = set(), 0
    for match in _PLUGIN_ATTRIBUTE.finditer(source):
        arguments = _call_arguments(source, match.end())
        if len(arguments) < 3:
            continue
        attributes += 1
        literal = _VERSION_LITERAL.match(arguments[2])
        if literal:
            found.add(literal.group(1))
            continue
        name = re.fullmatch(r"(?:[A-Za-z_]\w*\s*\.\s*)*([A-Za-z_]\w*)", arguments[2])
        if name:
            # `const string Guid = "..", Ver = "x.y.z";` declares several names in one statement.
            found.update(re.findall(
                rf'\bconst\s+string\s+(?:[^;]*?,\s*)?{name.group(1)}\s*=\s*"(\d+\.\d+\.\d+)"', source))
    if not attributes:
        found.update(re.findall(r'\bconst\s+string\s+\w*Version\s*=\s*"(\d+\.\d+\.\d+)"', source))
    return found


class ToolchainMissing(RuntimeError):
    """No .NET SDK/runtime, or the reader could not be built. Advisory, never a failed audit."""


# The reader belongs to this checkout, not to the mod under audit: derive it from the package location, because
# tests (and callers) patch ROOT to a project directory.
PACKAGE_ROOT = Path(__file__).resolve().parents[1]
ASMREFS_PROJECT = PACKAGE_ROOT / "src/AsmRefs/AsmRefs.csproj"
ASMREFS_DLL = PACKAGE_ROOT / "build/tools/asmrefs/asmrefs.dll"
ASMREFS_STAMP = PACKAGE_ROOT / "build/tools/asmrefs/.source-sha256"


def _built_assembly(root: Path, manifest_name: str) -> tuple[Path | None, str]:
    """The exact DLL the build produced, by identity rather than timestamp.

    The build receipt records it; failing that, the project directory name and the manifest name are the only
    identities we can defend. Two unexplained DLLs is an ambiguity, not an invitation to guess.
    """
    receipt_path = root / "build/receipt.json"
    receipt = read_json(receipt_path) if receipt_path.is_file() else {}
    recorded = receipt.get("assembly")
    if recorded:
        path = Path(recorded)
        path = path if path.is_absolute() else (root / path)
        if path.is_file() and _within(root, path):
            return path, ""
        return None, f"the build receipt names {recorded}, which is not in this project"
    built = sorted((root / "build/bin").glob("*.dll")) if (root / "build/bin").is_dir() else []
    if not built:
        return None, "no compiled assembly under build/bin"
    for name in (root.name, manifest_name):
        match = [p for p in built if p.stem.lower() == name.lower()]
        if len(match) == 1:
            return match[0], ""
    if len(built) == 1:
        return built[0], ""
    return None, ("build/bin holds several assemblies and none matches the project or manifest name: "
                  + ", ".join(p.name for p in built[:5]))


def _within(root: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _has_cli_header(head: bytes) -> bool:
    """True when the PE optional header declares a CLI data directory (index 14) with size."""
    if len(head) < 64 or head[:2] != b"MZ":
        return False
    try:
        offset = struct.unpack_from("<I", head, 0x3C)[0]
        if offset + 24 > len(head) or head[offset:offset + 4] != b"PE\0\0":
            return False
        optional = offset + 24
        magic = struct.unpack_from("<H", head, optional)[0]
        if magic == 0x10B:          # PE32
            count_at, dirs_at, entry = optional + 92, optional + 96, 8
        elif magic == 0x20B:        # PE32+
            count_at, dirs_at, entry = optional + 108, optional + 112, 16
        else:
            return False
        if struct.unpack_from("<I", head, count_at)[0] <= 14:
            return False
        if dirs_at + 14 * entry + 8 > len(head):
            return False
        rva, size = struct.unpack_from("<II", head, dirs_at + 14 * entry)
        return size > 0 and rva > 0
    except struct.error:
        return False


def _looks_managed(path: Path) -> bool:
    """True when the file is a PE image carrying a CLI header.

    The documented PE fields (e_lfanew, optional-header magic, data-directory 14) decide it, so an assembly whose
    metadata lies nowhere near the header is still recognised. A file that is not a conforming PE but starts with
    `MZ` and carries the `BSJB` marker is accepted too: build fixtures and some packed assemblies look like that,
    and the metadata reader remains the final judge.
    """
    try:
        with path.open("rb") as handle:
            head = handle.read(1024 * 1024)     # PE headers live in the first few KiB; this bound is generous
    except OSError:
        return False
    return _has_cli_header(head) or (head[:2] == b"MZ" and b"BSJB" in head)


def _reader_sources_hash() -> str:
    """One hash over the reader's inputs, so a changed reader never hides behind a stale binary."""
    digest = hashlib.sha256()
    for path in (ASMREFS_PROJECT, ASMREFS_PROJECT.parent / "Program.cs"):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _ensure_reader() -> None:
    """Build the metadata reader when it is missing or was built from different sources."""
    if not ASMREFS_PROJECT.is_file():
        raise ToolchainMissing("the assembly reader is missing from this checkout")
    wanted = _reader_sources_hash()
    if ASMREFS_DLL.is_file() and ASMREFS_STAMP.is_file() and ASMREFS_STAMP.read_text().strip() == wanted:
        return
    if not shutil.which("dotnet"):
        raise ToolchainMissing("no .NET SDK on PATH")
    from .toolchain import dotnet_env
    try:
        # The forge's private dotnet environment, like every other build here: no first-run writes to the
        # user's profile or PATH.
        built = subprocess.run(["dotnet", "build", str(ASMREFS_PROJECT), "-c", "Release",
                                "-o", str(ASMREFS_DLL.parent), "-nologo", "-v", "q"],
                               cwd=PACKAGE_ROOT, capture_output=True, text=True, timeout=300,
                               env=dotnet_env(PACKAGE_ROOT))
    except (OSError, subprocess.SubprocessError) as error:
        raise ToolchainMissing(f"cannot start dotnet: {error}") from error
    if built.returncode != 0 or not ASMREFS_DLL.is_file():
        raise ToolchainMissing("cannot build the assembly reader: " + (built.stdout or built.stderr).strip()[:200])
    ASMREFS_STAMP.write_text(wanted)


def assembly_refs(dll: str | Path) -> dict:
    """Assembly references of a built mod, read as bytes: the DLL is never loaded or executed.

    System.Reflection.Metadata does the parsing, so this is authoritative where the source scanner is advisory.
    Raises ToolchainMissing when no SDK is available (advisory) and ValueError when the file is not a managed
    assembly (a real defect the caller must report).
    """
    dll = Path(dll).resolve()
    if not dll.is_file():
        raise ValueError(f"no assembly at {dll}")
    _ensure_reader()
    from .toolchain import dotnet_env
    try:
        run = subprocess.run(["dotnet", str(ASMREFS_DLL), str(dll)], cwd=PACKAGE_ROOT, capture_output=True,
                             text=True, timeout=120, env=dotnet_env(PACKAGE_ROOT))
    except (OSError, subprocess.SubprocessError) as error:
        raise ToolchainMissing(f"cannot run the assembly reader: {error}") from error
    if run.returncode in (2, 3):
        # The reader ran and refused the file (2: not a file, 3: no CLI metadata): a defect in the input.
        raise ValueError((run.stderr or run.stdout).strip()[:200] or "assembly reader refused the file")
    if run.returncode != 0:
        # Anything else is the host failing to start the reader (no matching runtime, a broken install).
        # That says nothing about the mod, so it must not block packaging as an audit error.
        raise ToolchainMissing("the assembly reader could not start: "
                               + ((run.stderr or run.stdout).strip()[:200] or f"exit {run.returncode}"))
    payload = json.loads(run.stdout)
    payload["status"] = "ok"
    return payload


_ATTACK = re.compile(r"\bnew\s+(?:BulletAttack|BlastAttack|OverlapAttack)\b")
_DAMAGE_TYPE = re.compile(r"\bdamageType\s*=\s*([^;,\n(]+(?:\([^)]*\))?)")


_HOT_METHODS = re.compile(r"\b(?:override\s+|private\s+|public\s+|protected\s+|internal\s+)*void\s+"
                         r"(Update|FixedUpdate|LateUpdate)\s*\(\s*\)")
_HOT_LOOKUPS = (
    (re.compile(r"\bFindObjectsOfType\b|\bFindObjectsByType\b"), "searches the whole scene each frame",
     "cache the result once (or use an event), then reuse it"),
    (re.compile(r"\bGameObject\s*\.\s*Find\b|\bGameObject\s*\.\s*FindWithTag\b"),
     "name-based lookup each frame", "resolve the object at Awake and keep the reference"),
    (re.compile(r"\bResources\s*\.\s*Load\b"), "synchronous asset load each frame",
     "load once during initialisation; unload explicitly when done"),
    (re.compile(r"\bGetComponent(?:InChildren|InParent)?\s*<"), "component lookup each frame",
     "cache the component in a field"),
)
_HOT_LINQ = re.compile(r"\.(?:Where|Select|SelectMany|OrderBy|ToList|ToArray|Any|First|FirstOrDefault)\s*\(")


def _method_bodies(text: str):
    """(name, start, end) for Update/FixedUpdate/LateUpdate bodies, by brace counting on comment-stripped code."""
    for match in _HOT_METHODS.finditer(text):
        start = text.find("{", match.end())
        if start < 0:
            continue
        depth, index = 0, start
        while index < len(text):
            if text[index] == "{":
                depth += 1
            elif text[index] == "}":
                depth -= 1
                if depth == 0:
                    yield match.group(1), start + 1, index
                    break
            index += 1


def _in_once_guard(body: str, pos: int) -> bool:
    """True when `pos` sits inside `if (!flag) { ... flag = true; ... }`: that block runs once, not every frame."""
    for guard in re.finditer(r"\bif\s*\(\s*!\s*(\w+)\s*(?:&&[^)]*)?\)\s*\{", body):
        depth, i = 1, guard.end()
        while i < len(body) and depth:
            depth += (body[i] == "{") - (body[i] == "}")
            i += 1
        if guard.end() <= pos < i and re.search(rf"\b{guard.group(1)}\s*=\s*true\b", body[guard.end():i]):
            return True
    return False


def hot_path_findings(text: str, name: str = "") -> list[dict]:
    """Advisory findings for work done every frame. Warnings, never errors: a real Update loop is often correct."""
    findings, seen = [], set()
    for method, start, end in _method_bodies(text):
        body = text[start:end]
        for pattern, problem, fix in _HOT_LOOKUPS:
            for hit in pattern.finditer(body):
                if _in_once_guard(body, hit.start()):
                    continue
                line = text.count(chr(10), 0, start + hit.start()) + 1
                key = (method, line, problem)
                if key in seen:
                    continue
                seen.add(key)
                findings.append({"file": name, "line": line, "method": method, "severity": "warning",
                                 "confidence": "high" if "GetComponent" not in hit.group(0) else "medium",
                                 "message": f"{problem} - {hit.group(0).strip()} in {method}()",
                                 "fix": fix, "doc": "docs/TASKS.md"})
        linq = _HOT_LINQ.search(body)
        if linq:
            line = text.count(chr(10), 0, start + linq.start()) + 1
            findings.append({"file": name, "line": line, "method": method, "severity": "warning",
                             "confidence": "medium", "message": f"LINQ in {method}() allocates every frame",
                             "fix": "hand-written loop, or precompute once", "doc": "docs/TASKS.md"})
    return findings


_VOLUME_READ = re.compile(r"cvVolumeSfx|volume_sfx")


def survivor_warnings(source: str, project_reads_volume: bool = False) -> list[str]:
    """Warnings for survivor gaps that play fine in a solo test; each one names the fix in docs/RUNTIME.md.

    project_reads_volume: another file of the same project reads the SFX slider (waveOut player and gain wrapper
    usually live in separate files).
    """
    warnings = []
    if re.search(r"\bAddSurvivorDef\b|ScriptableObject\.CreateInstance<SurvivorDef>", source) and "itemDisplayRuleSet" not in source:
        warnings.append("registers a survivor but never sets CharacterModel.itemDisplayRuleSet, so picked-up items are "
                        "invisible on the model (docs/RUNTIME.md, 'Item displays')")
    if _ATTACK.search(source):
        untagged = sorted({m.group(1).strip().rstrip(",") for m in _DAMAGE_TYPE.finditer(source)
                           if "DamageType." in m.group(1) and "DamageSource" not in m.group(1)
                           and not re.search(r"Generic(Primary|Secondary|Utility|Special)", m.group(1))})
        if untagged:
            warnings.append("attack damageType without a DamageSource (" + "; ".join(untagged[:4]) + "): skill-keyed items "
                            "ignore these hits. Use new DamageTypeCombo(type, DamageTypeExtended.Generic, DamageSource.Primary|...) "
                            "(docs/RUNTIME.md, 'Damage source')")
    if "waveOutWrite" in source and not project_reads_volume and not _VOLUME_READ.search(source):
        warnings.append("plays through waveOut but never reads the game's SFX volume; the in-game slider does nothing "
                        "(docs/AUDIO.md, Route B)")
    # Compress() needs readable pixels; Apply(false, true) then frees the CPU copy, so that pair is the correct
    # pattern. Paired per receiver: an unrelated Apply on another texture must not excuse the leak.
    for match in re.finditer(r"(?:(\w+)\s*\.\s*)?LoadImage\s*\(([^;]*),\s*false\s*\)", source):
        # `tex.LoadImage(bytes, false)` and the static `ImageConversion.LoadImage(tex, bytes, false)`
        receiver, arguments = match.group(1), match.group(2)
        texture = receiver if receiver and receiver != "ImageConversion" else arguments.split(",")[0].strip()
        if not texture or not re.search(rf"\b{re.escape(texture)}\s*\.\s*Apply\s*\([^;)]*,\s*true\s*\)", source):
            warnings.append("ImageConversion.LoadImage(..., false) keeps a CPU copy of every texture; pass true unless "
                            "the pixels are read back (docs/RUNTIME.md, 'Texture memory')")
            break
    return warnings


def plugin_version_declaration(source: str) -> re.Match:
    """Find the generated literal declaration without treating comments as code."""
    # shortcut: raw C# strings need a syntax-aware editor; refuse them instead of guessing.
    if '\"\"\"' in source:
        raise ValueError("Raw C# strings are unsupported by the automated version preflight.")
    tokens = re.compile(r'//[^\r\n]*|/\*[\s\S]*?\*/|@"(?:""|[^"])*"|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|\bconst\s+string\s+PluginVersion\s*=\s*"(?P<version>[^"\r\n]+)"\s*;')
    declarations = [match for match in tokens.finditer(source) if match.group("version") is not None]
    if len(declarations) != 1:
        raise ValueError("Expected one literal const string PluginVersion declaration.")
    return declarations[0]


def _version_tuple(text: str) -> tuple[int, ...]:
    return tuple(map(int, text.split(".")))


def prune_releases(author: str, name: str, current: str) -> list[str]:
    """Keep this mod's current archive and the one before it (the rollback); delete older ones.

    Every release used to stay in artifacts/ forever (nine and ten archives for two shipped survivors). Only this
    mod's own `Author-Name-X.Y.Z.zip` files are candidates, and nothing newer than the current version is touched.
    """
    folder = ROOT / "artifacts"
    pattern = re.compile(rf"{re.escape(author)}-{re.escape(name)}-((?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){{2}})\.zip\Z")
    older = sorted(((_version_tuple(match.group(1)), path) for path in folder.glob(f"{author}-{name}-*.zip")
                    if (match := pattern.fullmatch(path.name)) and _version_tuple(match.group(1)) < _version_tuple(current)),
                   reverse=True)
    removed = []
    for _, path in older[1:]:
        owned(path).unlink()
        removed.append(path.name)
    return sorted(removed)


def package_mod(name: str, skip_audit: bool = False, keep_all: bool = False) -> dict:
    folder, csproj, metadata = project_files(name)
    safe_name(metadata["author"])
    if not VERSION.fullmatch(metadata["version"]):
        raise ValueError("Invalid mod version in forge.json.")
    receipt_path = folder / "build/receipt.json"
    dll = owned(folder / "build/bin" / f"{name}.dll")
    if not receipt_path.is_file() or not dll.is_file():
        raise ValueError(f"No successful build to package; run `forge build {name}` first.")
    receipt = read_json(receipt_path)
    manifest = read_json(folder / "manifest.json")
    errors = check_manifest(manifest)
    if errors:
        raise ValueError("; ".join(errors))
    if manifest["name"] != name or manifest["version_number"] != metadata["version"] or ET.parse(csproj).findtext(".//Version") != metadata["version"]:
        raise ValueError("Manifest, forge.json and csproj name/version must agree.")
    plugin_source = (folder / "src/Plugin.cs").read_text(encoding="utf-8")
    if plugin_version_declaration(plugin_source).group("version") != metadata["version"]:
        raise ValueError("PluginVersion must agree with the package version.")
    if receipt.get("source_sha256") != source_digest(folder) or receipt.get("assembly_sha256") != sha256(dll):
        raise ValueError("Source or DLL changed since the successful build; build again before packaging.")
    lock = next((candidate for candidate in (folder / "src/packages.lock.json", folder / "packages.lock.json")
                 if candidate.is_file()), None)
    if lock is not None and not receipt.get("lock_sha256"):
        raise ValueError("A lockfile is present but the build receipt has no lock provenance; build again "
                         "(receipts older than 1.13.3 cannot vouch for the lock).")
    if lock is not None and sha256(lock) != receipt["lock_sha256"]:
        raise ValueError("packages.lock.json changed since the successful build; build again before packaging.")
    if receipt.get("package_sha256") != package_digest(folder):
        raise ValueError("Manifest, README, icon or content/ changed since the successful build, or the receipt "
                         "predates package provenance; build again before packaging.")

    # Release preflight: a package must never ship with the audit's blocking findings outstanding.
    # Warnings stay advisory; skipping the audit is allowed but reported in the result.
    audit = audit_project(folder)
    if audit["errors"] and not skip_audit:
        raise ValueError("Project audit failed (fix it, or pass --skip-audit explicitly): " + "; ".join(audit["errors"]))
    package_before = package_digest(folder)
    output = owned(ROOT / "artifacts" / f"{metadata['author']}-{name}-{metadata['version']}.zip")
    output.parent.mkdir(parents=True, exist_ok=True)

    # Snapshot every packaged byte now, after boundary validation. The archive is then written from memory,
    # so replacing a file mid-package (including the DLL) cannot put unverified bytes in a trusted ZIP.
    payload: dict[str, bytes] = {}
    budget = Budget()

    def take(archive_name: str, source: Path) -> None:
        # Boundary check first, then one verified open: the bytes come from the same handle that was checked,
        # so swapping the path to a link, or hardlinking another project's file, cannot get past this.
        resolved = project_input(folder, source)
        payload[archive_name] = read_bounded(resolved, budget, archive_name, folder)

    take("manifest.json", folder / "manifest.json")
    take("README.md", folder / "README.md")
    take("icon.png", folder / "icon.png")
    take(f"plugins/{name}/{name}.dll", dll)
    content = folder / "content"
    for item in sorted(content.rglob("*")) if content.exists() else []:
        if not item.is_file():
            continue
        if item.suffix.lower() in {".dll", ".exe", ".pdb", ".cs", ".csproj", ".py", ".ps1", ".cmd", ".bat", ".nupkg", ".zip", ".7z"}:
            raise ValueError(f"content/ is for runtime assets, not code or archives: {item.name}")
        take(f"plugins/{name}/{item.relative_to(content).as_posix()}", item)
    for license_name in ("LICENSE", "LICENSE.txt", "LICENSE.md"):
        if (folder / license_name).is_file():
            take(license_name, folder / license_name)
    if len({path.casefold() for path in payload}) != len(payload):
        raise ValueError("Package paths collide; rename content files.")
    if hashlib.sha256(payload[f"plugins/{name}/{name}.dll"]).hexdigest() != receipt.get("assembly_sha256"):
        raise ValueError("The DLL changed while packaging started; build and package again.")
    with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".zip", delete=False) as stream:
        staging = Path(stream.name)
    try:
        with zipfile.ZipFile(staging, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as package:
            for archive_name, data in sorted(payload.items()):
                entry = zipfile.ZipInfo(archive_name, date_time=(2020, 1, 1, 0, 0, 0))
                entry.compress_type = zipfile.ZIP_DEFLATED
                entry.external_attr = 0o100644 << 16
                package.writestr(entry, data)
        # Read the archive back and compare every member with the snapshot: the staging file, not the
        # source tree, is what gets promoted.
        with zipfile.ZipFile(staging) as written:
            if sorted(written.namelist()) != sorted(payload):
                raise ValueError("Archive members do not match the validated payload; package again.")
            for archive_name, data in payload.items():
                if hashlib.sha256(written.read(archive_name)).hexdigest() != hashlib.sha256(data).hexdigest():
                    raise ValueError(f"Archive member {archive_name} differs from the validated bytes; package again.")
        if package_digest(folder) != package_before:
            raise ValueError("Payload files changed while the archive was written; package again.")
        result = validate(staging)
        if not result["valid"]:
            raise ValueError("; ".join(result["errors"]))
        if output.exists() and sha256(output) != result["sha256"]:
            raise ValueError("Different package bytes already exist for this version; bump the mod version.")
        os.replace(staging, output)
    finally:
        staging.unlink(missing_ok=True)
    pruned = [] if keep_all else prune_releases(metadata["author"], name, metadata["version"])
    return {**result, "archive": str(output), "build_receipt": str(folder / "build/receipt.json"),
            "audit": {"errors": audit["errors"], "warnings": audit["warnings"], "skipped": skip_audit},
            "pruned": pruned, "git": _git_tag(folder, metadata["version"]),
            "runtime_verified": False,
            "note": "A valid archive proves packaging only; it does not show that the mod loads or works in game.",
            "publish": "not requested"}


def _repo_slug() -> str | None:
    """owner/repo from origin, for read-only CI lookups."""
    try:
        url = subprocess.run(["git", "remote", "get-url", "origin"], cwd=ROOT, capture_output=True,
                             text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r"github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?$", url)
    return f"{match.group(1)}/{match.group(2)}" if match else None


# Only these decide whether a commit is safe to release. The release workflows themselves are excluded:
# a job cannot be required to observe its own successful conclusion.
# These are the check runs GitHub reports and the protected branch requires. Code scanning's runs are named
# "Analyze (<language>)"; none is named "CodeQL", so that prefix matched no run and the scans were never read.
REQUIRED_CHECKS = ("Windows tests and mod builds", "Analyze (actions)", "Analyze (csharp)", "Analyze (python)")


def _ci_state(commit: str) -> tuple[str, list[str]]:
    """Independent CI evidence for a commit: verified, failed, pending or unknown. Never trusts a receipt."""
    slug = _repo_slug()
    if not slug or not commit:
        return "unknown", []
    try:
        result = subprocess.run(["gh", "api", f"repos/{slug}/commits/{commit}/check-runs?per_page=100"],
                                capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return "unknown", []
    if result.returncode != 0:
        return "unknown", []
    try:
        runs = json.loads(result.stdout).get("check_runs", [])
    except ValueError:
        return "unknown", []
    relevant = [run for run in runs if isinstance(run, dict) and run.get("name") in REQUIRED_CHECKS]
    names = [f"{run.get('name')}:{run.get('conclusion')}" for run in relevant]
    missing = [required for required in REQUIRED_CHECKS if not any(run.get("name") == required for run in relevant)]
    if missing:
        # A required check that never reported is absent evidence, not a pass.
        return "unknown", names + [f"{required}:missing" for required in missing]
    if any((run.get("status") or "") != "completed" for run in relevant):
        return "pending", names
    if any((run.get("conclusion") or "") != "success" for run in relevant):
        return "failed", names
    return "verified", names


def _git_tree(commit: str) -> dict[str, str]:
    """Blob hashes of every tracked file at a commit, as Git itself computes them."""
    result = subprocess.run(["git", "ls-tree", "-r", "-z", "--full-tree", commit], cwd=ROOT,
                            capture_output=True, timeout=120)
    if result.returncode != 0:
        raise ValueError(f"Cannot read the tagged tree: {result.stderr.decode(errors='replace').strip()}")
    tree: dict[str, str] = {}
    payload = result.stdout if isinstance(result.stdout, bytes) else result.stdout.encode()
    for entry in payload.split(b"\0"):
        if not entry:
            continue
        meta, _, path = entry.partition(b"\t")
        parts = meta.split()
        if len(parts) < 3 or parts[1] != b"blob":
            continue
        tree[path.decode("utf-8", "surrogateescape")] = parts[2].decode()
    return tree


def _expected_export(commit: str, prefix: str) -> dict[str, str]:
    """The exact member bytes Git produces for a commit, keyed by path relative to the archive root.

    Git applies `.gitattributes` rules when exporting (`*.ps1 eol=crlf` and friends), so comparing against raw blobs
    would reject correct archives. Letting Git build the reference from the immutable commit — with line-ending
    conversion pinned — keeps the comparison exact without re-implementing attribute matching here.
    """
    with tempfile.TemporaryDirectory() as scratch:
        reference = Path(scratch) / "reference.zip"
        result = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "archive",
                                 "--format=zip", f"--prefix={prefix}", commit, "-o", str(reference)],
                                cwd=ROOT, capture_output=True, timeout=300)
        if result.returncode != 0:
            raise ValueError(f"Cannot export the tagged tree: {result.stderr.decode(errors='replace').strip()}")
        tree, problems = _archive_tree(reference, prefix)
        if problems:
            raise ValueError(f"Git's own export is unusable: {problems[0]}")
        return tree


def _archive_tree(path: Path, prefix: str) -> tuple[dict[str, str], list[str]]:
    """Blob hashes of archive members, keyed by path relative to the release root directory."""
    tree: dict[str, str] = {}
    problems: list[str] = []
    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            if member.is_dir():
                continue
            name = member.filename
            if not name.startswith(prefix):
                problems.append(f"archive member outside the release root: {name}")
                continue
            data = archive.read(member)
            tree[name[len(prefix):]] = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    return tree, problems


def _compare_tree(expected: dict[str, str], actual: dict[str, str]) -> list[str]:
    """Every published file must exist in the tag with identical bytes, and nothing else may be added."""
    problems: list[str] = []
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    changed = sorted(name for name in set(expected) & set(actual) if expected[name] != actual[name])
    for name in missing[:5]:
        problems.append(f"tagged file missing from the release archive: {name}")
    for name in extra[:5]:
        problems.append(f"release archive contains a file the tag does not: {name}")
    for name in changed[:5]:
        problems.append(f"release archive content differs from the tag: {name}")
    if len(missing) + len(extra) + len(changed) > 15:
        problems.append(f"{len(missing) + len(extra) + len(changed)} files differ from the tag in total")
    return problems


def _check_source_archive(path: Path, expected_files: int | None) -> list[str]:
    """A release source archive must be a real, sane ZIP, not merely a file with the right hash."""
    problems: list[str] = []
    if not zipfile.is_zipfile(path):
        return ["source archive is not a ZIP file"]
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        names = [member.filename for member in members]
        if archive.testzip() is not None:
            problems.append("source archive has a corrupt member")
        if len(members) > 20000:
            problems.append("source archive has too many members")
        if sum(member.file_size for member in members) > 2 * 1024 * 1024 * 1024:
            problems.append("source archive expands beyond 2 GiB")
        folded = [name.casefold() for name in names]
        if len(set(folded)) != len(folded):
            problems.append("source archive has duplicate members")
        for name in names:
            parts = PurePosixPath(name).parts
            if name.startswith("/") or ".." in parts or ":" in name:
                problems.append(f"unsafe member path: {name}")
        if expected_files is not None and len(members) != expected_files:
            problems.append(f"source archive has {len(members)} entries but the receipt claims {expected_files}")
    return problems


def release_check(mode: str = "prerelease", assets: str | Path | None = None,
                  require_verified: bool = False) -> dict:
    """Compare every place the project's own version is written; two modes, never a silent pass.

    prerelease: a pull request or untagged main commit - a tag is optional, and its absence is reported
    as `not_required` rather than as verified. release: a real version tag, where every field and any
    supplied asset directory must agree or the gate fails.
    """
    if mode not in {"prerelease", "release"}:
        raise ValueError("mode must be 'prerelease' or 'release'")
    import ror2forge
    errors, warnings = [], []
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    package_version = ror2forge.__version__
    if not VERSION.fullmatch(version):
        errors.append(f"VERSION is not MAJOR.MINOR.PATCH: {version!r}")
    if version != package_version:
        errors.append(f"VERSION {version} != ror2forge.__version__ {package_version}")
    changelog = ROOT / "CHANGELOG.md"
    heading = None
    if not changelog.is_file():
        errors.append("CHANGELOG.md is missing")
    else:
        for line in changelog.read_text(encoding="utf-8").splitlines():
            match = re.match(r"# (\d+\.\d+\.\d+)\b", line)
            if match:
                heading = match.group(1)
                break
        if heading is None:
            errors.append("CHANGELOG.md has no '# X.Y.Z' heading")
        elif heading != version:
            errors.append(f"CHANGELOG newest heading {heading} != VERSION {version}")
    tag_name, tag_status = None, "unknown"
    try:
        result = subprocess.run(["git", "describe", "--tags", "--exact-match", "HEAD"], cwd=ROOT,
                                capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError) as exc:
        warnings.append(f"git unavailable, tag not verified: {exc}")
        result = None
    if result is not None:
        if result.returncode == 0 and result.stdout.strip():
            tag_name = result.stdout.strip()
            if not re.fullmatch(r"v\d+\.\d+\.\d+", tag_name):
                errors.append(f"tag {tag_name!r} is not a single-v vX.Y.Z tag")
                tag_status = "malformed"
            elif tag_name[1:] != version:
                # On an untagged development branch HEAD still carries the previous release tag; that is
                # expected mid-cycle, so it is a warning there and a hard error for a release gate.
                message = f"tag {tag_name} != VERSION {version}"
                tag_status = "stale" if mode == "prerelease" else "mismatch"
                (warnings if mode == "prerelease" else errors).append(message)
            else:
                tag_status = "ok"
        else:
            tag_status = "absent"
            if mode == "release":
                errors.append("no version tag points at HEAD; tagged releases require one")
    elif mode == "release":
        errors.append("cannot verify the release tag: git is unavailable")
    if mode == "prerelease" and tag_status == "absent":
        tag_status = "not_required"
    # Release assets: the published bytes themselves, never just a claim that they exist.
    asset_errors: list[str] = []
    asset_report = None
    if mode == "release" and not assets:
        # Prepublication a tag has no released files yet: this is incomplete proof, not a broken release.
        warnings.append("release assets were not checked; pass --assets to verify published bytes")
    if assets:
        folder = Path(assets)
        sums, receipts = folder / "SHA256SUMS", folder / "BUILD-RECEIPT.json"
        listed: dict[str, str] = {}
        if not sums.is_file():
            asset_errors.append("SHA256SUMS is missing")
        else:
            for raw in sums.read_text(encoding="utf-8-sig").splitlines():
                line = raw.strip()
                if not line:
                    continue
                parts = line.split(None, 1)
                if len(parts) != 2 or not re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
                    asset_errors.append(f"malformed checksum line: {line[:80]}")
                    continue
                digest, name = parts[0].lower(), parts[1].strip().lstrip("*")
                if name in listed:
                    asset_errors.append(f"duplicate checksum entry: {name}")
                if name.startswith(("/", "\\")) or ".." in Path(name).parts or ":" in name:
                    asset_errors.append(f"unsafe asset path: {name}")
                    continue
                listed[name] = digest
                target = folder / name
                if not target.is_file():
                    asset_errors.append(f"listed asset missing: {name}")
                elif sha256(target) != digest:
                    asset_errors.append(f"asset hash mismatch: {name}")
            if not listed:
                asset_errors.append("SHA256SUMS lists no files")
            if not any(name.endswith("-source.zip") for name in listed):
                asset_errors.append("no source archive is listed in SHA256SUMS")
        receipt: dict = {}
        if not receipts.is_file():
            asset_errors.append("BUILD-RECEIPT.json is missing")
        else:
            try:
                receipt = read_json(receipts)
            except (ValueError, OSError) as exc:
                asset_errors.append(f"BUILD-RECEIPT.json is not valid JSON: {exc}")
        if not isinstance(receipt, dict) or not receipt:
            asset_errors.append("BUILD-RECEIPT.json must be a non-empty JSON object")
            receipt = {}
        artifact: dict = {}
        if receipt:
            for key in ("commit", "artifact", "ci_checks"):
                if key not in receipt:
                    asset_errors.append(f"receipt is missing {key}")
            if not isinstance(receipt.get("artifact"), dict):
                asset_errors.append("receipt artifact must be an object")
            else:
                artifact = receipt["artifact"]
                for key in ("file", "sha256", "size_bytes", "files"):
                    if not artifact.get(key):
                        asset_errors.append(f"receipt artifact is missing {key}")
                if not isinstance(artifact.get("size_bytes"), int) or not isinstance(artifact.get("files"), int):
                    asset_errors.append("receipt artifact size_bytes/files must be integers")
            checks = receipt.get("ci_checks")
            if not isinstance(checks, list) or not checks:
                asset_errors.append("receipt lists no CI checks")
            else:
                for entry in checks:
                    if not isinstance(entry, dict) or entry.get("conclusion") != "success":
                        asset_errors.append("receipt claims CI that did not succeed")
                        break
            expected_name = f"Risk-of-Rain-2-Forge-{version}-source.zip"
            if artifact.get("file") and artifact["file"] != expected_name:
                asset_errors.append(f"receipt artifact {artifact['file']} is not this release's {expected_name}")
            if expected_name not in listed:
                asset_errors.append(f"the release does not publish {expected_name}")
            if artifact.get("file") and artifact["file"] not in listed:
                asset_errors.append("receipt artifact is not covered by SHA256SUMS")
            claimed_file = folder / str(artifact.get("file", ""))
            if artifact.get("sha256") and claimed_file.is_file():
                if sha256(claimed_file) != artifact["sha256"]:
                    asset_errors.append("receipt artifact hash does not match the published file")
                if isinstance(artifact.get("size_bytes"), int) and claimed_file.stat().st_size != artifact["size_bytes"]:
                    asset_errors.append("receipt artifact size does not match the published file")
            source = folder / expected_name
            if source.is_file():
                asset_errors.extend(_check_source_archive(source, artifact.get("files")))
                # A correct structure and checksum prove nothing about the content: compare every byte to the tag.
                tag_commit = subprocess.run(["git", "rev-parse", f"{tag_name}^{{commit}}"], cwd=ROOT,
                                            capture_output=True, text=True, timeout=30).stdout.strip()
                if not tag_commit:
                    asset_errors.append("cannot resolve the release tag to a commit, so the archive is unproven")
                else:
                    try:
                        expected = _expected_export(tag_commit, f"Risk-of-Rain-2-Forge-{version}/")
                    except ValueError as error:
                        asset_errors.append(str(error))
                        expected = None
                    if expected is not None:
                        try:
                            published, stray = _archive_tree(source, f"Risk-of-Rain-2-Forge-{version}/")
                        except (zipfile.BadZipFile, OSError, RuntimeError):
                            asset_errors.append("source archive could not be read for content comparison")
                        else:
                            asset_errors.extend(stray)
                            asset_errors.extend(_compare_tree(expected, published))
            actual = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                    text=True, timeout=20).stdout.strip()
            if not receipt.get("commit"):
                asset_errors.append("receipt has no commit")
            elif receipt["commit"] != actual:
                asset_errors.append(f"receipt commit {receipt['commit']} != HEAD {actual}")
            asset_report = {"files": sorted(listed), "commit_claimed": receipt.get("commit"),
                            "commit_actual": actual}
    version_consistent = not errors          # only the VERSION/tag/changelog checks have run at this point
    errors.extend(asset_errors)
    tag_verified = tag_status in {"ok", "not_required"}
    assets_verified = bool(assets) and not asset_errors
    ci_state, ci_names = (_ci_state((asset_report or {}).get("commit_actual") or "")
                          if assets_verified else ("unknown", []))
    if mode == "release" and ci_state == "failed":
        errors.append("independent CI check for this commit did not succeed")
    release_verified = (not errors and tag_status == "ok" and assets_verified and ci_state == "verified")
    if require_verified and not release_verified and not errors:
        # Without this a gate stays green on "nothing looked wrong", which is not the same as verified.
        errors.append(f"release is not verified: tag {tag_status}, assets "
                      f"{'verified' if assets_verified else 'not checked'}, independent CI {ci_state}")
    return {"mode": mode, "version": version, "package_version": package_version, "changelog": heading,
            "tag": tag_name, "tag_status": tag_status, "assets": asset_report,
            "checks": {"version": version_consistent, "tag": tag_verified,
                       "assets": assets_verified, "ci": ci_state},
            "ci_checks": ci_names,
            "valid": not errors,
            "release_verified": release_verified,
            "verified": release_verified,
            "errors": errors, "warnings": warnings,
            "note": "A matching version set proves the release is labelled consistently; it does not prove the code works."}


LOG_ROOTS = ("artifacts", "logs")


def _log_allowed(path: Path) -> bool:
    """A path this tool may read as a log: a discovered profile log, or a forge diagnostic log."""
    resolved = path.resolve()
    if any(Path(profile["log"]).resolve() == resolved for profile in discover()["profiles"]):
        return True
    for name in LOG_ROOTS:
        root = (ROOT / name).resolve()
        if resolved.is_relative_to(root) and resolved.suffix.lower() == ".log":
            return True
    return False


def logs(path: str | None = None, lines: int = 250) -> dict:
    if not 1 <= lines <= 5000:
        raise ValueError("Read 1–5000 trailing lines.")
    selected = Path(path).resolve() if path else None
    if selected is None:
        candidates = [Path(profile["log"]) for profile in discover()["profiles"] if Path(profile["log"]).is_file()]
        if not candidates:
            raise ValueError("No BepInEx log exists yet; launch a test profile or pass --path.")
        selected = max(candidates, key=lambda item: (item.stat().st_mtime_ns, str(item)))
    if not _log_allowed(selected):
        raise ValueError("Only discovered BepInEx logs and forge logs under artifacts/ or logs/ can be read. Accepted: "
                         + "; ".join([f"*.log under {ROOT / name}" for name in LOG_ROOTS]
                                     + [profile["log"] for profile in discover()["profiles"]])
                         + ". Copy another log into artifacts/ first.")
    if selected.stat().st_size > 64 * 1024 * 1024:
        raise ValueError("Log is larger than 64 MiB; copy the tail you need instead.")
    with selected.open(encoding="utf-8-sig", errors="replace") as stream:
        tail = [line[:4000] for line in deque(stream, maxlen=lines)]
    issues = [line.rstrip() for line in tail if re.search(r"error|exception|could not load|missingmethod|typeload|failed", line, re.I)]
    return {"path": str(selected), "tail": "".join(tail), "possible_issues": issues,
            "note": "Text matches are triage candidates, not a crash diagnosis or runtime success proof."}


def lookup(namespace: str, name: str, version: str | None = None) -> dict:
    for token in (namespace, name):
        safe_name(token)
    if version and not VERSION.fullmatch(version):
        raise ValueError("Version must be three numeric components.")
    url = f"https://thunderstore.io/api/experimental/package/{namespace}/{name}/" + (f"{version}/" if version else "")
    request = urllib.request.Request(url, headers={"User-Agent": f"RoR2Forge/{__version__}", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = response.read(4 * 1024 * 1024 + 1)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise ValueError(f"Thunderstore has no package {namespace}/{name}" + (f" version {version}" if version else "")
                             + f" (HTTP 404 from {url}); team and package names are case-sensitive, "
                             "e.g. `forge lookup RiskofThunder R2API_Items`.") from error
        raise
    if len(payload) > 4 * 1024 * 1024:
        raise ValueError("Unexpectedly large package response.")
    return {"url": url, "metadata": json.loads(payload), "read_only": True}


def guide(topic: str = "overview") -> dict:
    mapping = GUIDE_TOPICS
    if topic not in mapping:
        raise ValueError(f"Unknown guide topic: {topic} (topics: {', '.join(mapping)})")
    path = ROOT / "docs" / mapping[topic]
    return {"topic": topic, "path": str(path), "text": path.read_text(encoding="utf-8")}
