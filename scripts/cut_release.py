"""Cut a source-kit release in one step, so the release is published with its assets already attached.

    python scripts/cut_release.py vX.Y.Z              dry run: build, receipt, sums, local release-check
    python scripts/cut_release.py vX.Y.Z --publish    the same, then `gh release create` with the assets, then
                                                      download them back and compare bytes

The tag must already exist and point at the merge commit (RELEASE_PROCESS.md section 4). The script never creates,
moves or deletes a tag, never replaces an existing release or asset, and refuses to publish unless the required
checks on that exact commit are green. Prints one JSON object; exit 0 done, 1 refused or failed, 2 bad arguments.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ror2forge import core  # noqa: E402

NAME = "Risk-of-Rain-2-Forge"


class Refused(Exception):
    pass


def git(*args: str, check: bool = True) -> str:
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=300)
    if check and result.returncode != 0:
        raise Refused(f"git {' '.join(args)} failed: {(result.stderr or result.stdout).strip()[:300]}")
    return result.stdout.strip() if result.returncode == 0 else ""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def put(path: Path, data: bytes) -> None:
    """Write release evidence, never replacing different bytes that are already there."""
    if path.exists() and path.read_bytes() != data:
        raise Refused(f"{path} already exists with different bytes; never replaced (use --out for a dry run)")
    path.write_bytes(data)


def build_archive(commit: str, version: str, target: Path) -> None:
    # Both overrides are required: release-check compares every member with Git's own export of the commit.
    subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "archive", "--format=zip",
                    f"--prefix={NAME}-{version}/", commit, "-o", str(target)], cwd=ROOT, check=True,
                   capture_output=True, timeout=300)


def changelog_section(commit: str, version: str) -> tuple[str, str]:
    text = git("show", f"{commit}:CHANGELOG.md")
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if re.match(rf"# {re.escape(version)}\b", line)), None)
    if start is None:
        raise Refused(f"CHANGELOG.md at {commit[:7]} has no '# {version}' heading")
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"# \d+\.\d+\.\d+\b", lines[i])), len(lines))
    title = lines[start][2:].strip()
    return title, "\n".join(lines[start + 1:end]).strip() + "\n"


def local_release_check(commit: str, assets: Path) -> dict:
    """release-check --mode release in a detached worktree of the tag, so HEAD is the released commit."""
    scratch = Path(tempfile.mkdtemp(prefix="cut-release-", dir=ROOT / "artifacts"))
    worktree = scratch / "tree"
    try:
        git("worktree", "add", "--detach", str(worktree), commit)
        run = subprocess.run([sys.executable, str(worktree / "forge.py"), "release-check", "--mode", "release",
                              "--assets", str(assets)], cwd=worktree, capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=600)
        try:
            return json.loads(run.stdout or run.stderr)
        except ValueError:
            return {"valid": False, "errors": [(run.stdout + run.stderr).strip()[:400]]}
    finally:
        git("worktree", "remove", "--force", str(worktree), check=False)
        shutil.rmtree(scratch, ignore_errors=True)
        git("worktree", "prune", check=False)


def cut(tag: str, publish: bool, out: Path | None) -> dict:
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ValueError(f"tag must be vX.Y.Z, got {tag!r}")
    version = tag[1:]
    commit = git("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}", check=False)
    if not commit:
        raise Refused(f"tag {tag} does not exist; tag the merge commit first (RELEASE_PROCESS.md section 4)")
    if git("show", f"{commit}:VERSION").strip() != version:
        raise Refused(f"VERSION at {tag} is not {version}")
    title, notes = changelog_section(commit, version)
    ci_state, ci_names = core._ci_state(commit)
    folder = out or ROOT / "artifacts" / f"release-{version}"
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / f"{NAME}-{version}-source.zip"
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        first, second = Path(scratch) / "a.zip", Path(scratch) / "b.zip"
        build_archive(commit, version, first)
        build_archive(commit, version, second)
        if sha256(first) != sha256(second):
            raise Refused("two builds of the same commit differ; the archive is not reproducible")
        put(final, first.read_bytes())
    with zipfile.ZipFile(final) as archive:
        entries = len(archive.infolist())
    checks = [{"name": entry.rsplit(":", 1)[0], "conclusion": entry.rsplit(":", 1)[1]} for entry in ci_names]
    receipt = {"version": version, "commit": commit,
               "artifact": {"file": final.name, "sha256": sha256(final), "size_bytes": final.stat().st_size,
                            "files": entries},
               "ci_checks": sorted(checks, key=lambda item: item["name"]),
               "built_twice_identical": True, "builder": "scripts/cut_release.py"}
    receipt_path = folder / "BUILD-RECEIPT.json"
    put(receipt_path, (json.dumps(receipt, indent=2) + "\n").encode("utf-8"))
    put(folder / "SHA256SUMS",
        f"{sha256(final)}  {final.name}\n{sha256(receipt_path)}  BUILD-RECEIPT.json\n".encode("utf-8"))
    put(folder / "RELEASE-NOTES.md", notes.encode("utf-8"))
    check = local_release_check(commit, folder)
    report = {"tag": tag, "commit": commit, "title": title, "folder": str(folder),
              "artifact": receipt["artifact"], "ci": ci_state, "ci_checks": ci_names,
              "release_check": {key: check.get(key) for key in ("valid", "release_verified", "checks", "errors")},
              "published": False}
    if not check.get("valid"):
        raise Refused("local release-check failed: " + "; ".join(check.get("errors") or [])[:400])
    if not publish:
        report["next"] = f"python scripts/cut_release.py {tag} --publish"
        return report
    if ci_state != "verified":
        raise Refused(f"required checks on {commit[:7]} are {ci_state}: {ci_names}; publish only on green")
    if not git("ls-remote", "--tags", "origin", f"refs/tags/{tag}", check=False):
        raise Refused(f"tag {tag} is not on origin; push it first (git push origin {tag})")
    existing = subprocess.run(["gh", "release", "view", tag], cwd=ROOT, capture_output=True, text=True, timeout=60)
    if existing.returncode == 0:
        raise Refused(f"release {tag} already exists; a published release is never replaced, cut a new patch")
    # One call: the release is published with every asset attached, so the published-release workflow sees them.
    subprocess.run(["gh", "release", "create", tag, str(final), str(receipt_path), str(folder / "SHA256SUMS"),
                    "--verify-tag", "--title", title, "--notes-file", str(folder / "RELEASE-NOTES.md")],
                   cwd=ROOT, check=True, timeout=600)
    with tempfile.TemporaryDirectory(dir=ROOT / "artifacts") as download:
        subprocess.run(["gh", "release", "download", tag, "--dir", download], cwd=ROOT, check=True, timeout=600)
        for name in (final.name, "BUILD-RECEIPT.json", "SHA256SUMS"):
            if sha256(Path(download) / name) != sha256(folder / name):
                raise Refused(f"published {name} differs from the local bytes")
    report["published"] = True
    report["next"] = "watch the 'Published release verification' run for this tag, then run the install check"
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cut_release", description=__doc__.splitlines()[0])
    parser.add_argument("tag", help="existing release tag, vX.Y.Z")
    parser.add_argument("--publish", action="store_true", help="publish with gh after every check passes")
    parser.add_argument("--out", type=Path, help="asset folder (default artifacts/release-X.Y.Z)")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exit_:
        return int(exit_.code or 0)
    try:
        print(json.dumps(cut(args.tag, args.publish, args.out), indent=2))
        return 0
    except ValueError as error:
        print(json.dumps({"error": str(error), "next": "python scripts/cut_release.py vX.Y.Z"}))
        return 2
    except (Refused, subprocess.CalledProcessError, OSError) as error:
        print(json.dumps({"error": str(error), "tag": args.tag}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
