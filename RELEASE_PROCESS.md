# Release process

Authoritative steps for cutting a Forge release. Anywhere this file and a chat log disagree, this file wins.

## 1. Version the change

- `VERSION` and `ror2forge/__version__` carry the same MAJOR.MINOR.PATCH string.
- `CHANGELOG.md` gets a matching `# X.Y.Z — title (date)` heading at the top.
- Patch = corrective change to validation, packaging or docs. Minor = new CLI command, new template, new audit
  rule that can block a project. Major = a change that breaks existing project layouts or CLI flags.
- Run `.venv/Scripts/python.exe forge.py release-check --mode prerelease`. It must report `valid: true` and
  `tag_status` of `ok` or `not_required`.

## 2. Test

```
.venv/Scripts/python.exe forge.py verify
```

`verify` is the gate CI runs: version labels, the forge's own payload, a syntax pass, documents against the parser,
the bundle manifest, the unit tests and `scripts/ci_smoke.py`. It ends with a `failures` list (check, file, cause)
and writes the full test and smoke logs to `artifacts/verify/`. `verify --quick` (under a second) skips the tests
and the smoke run and is for iterating only. `ci_smoke` builds, locked/offline-rebuilds, packages, bumps, rebuilds
and repackages every template and removes its own projects and archives, so it can be run again. It is the
only check that exercises the real compiler; unit tests alone do not prove a template still builds.

## 3. Land it

Main is protected: push a branch, open a PR, wait for the required `Windows tests and mod builds` check, then
squash-merge. Re-check CI on the merge commit SHA, not on the PR head. CodeQL default setup also runs
`Analyze (actions)`, `Analyze (csharp)` and `Analyze (python)` on that commit; they are not merge-blocking, but
`release-check` requires all four runs to be successful before a tag on that commit is release-verified.

## 4. Tag and publish

Only after every required check on the merge SHA is green and the alert lists (code scanning, Dependabot, secret
scanning) are empty:

```
git fetch origin && git checkout main && git pull --ff-only
git tag -a vX.Y.Z -m "X.Y.Z — title" <merge-sha>
git push origin vX.Y.Z
.venv/Scripts/python.exe scripts/cut_release.py vX.Y.Z
.venv/Scripts/python.exe scripts/cut_release.py vX.Y.Z --publish
```

`scripts/cut_release.py` is the one builder. Without `--publish` it is a dry run: it builds the source kit twice
from the tag and refuses if the bytes differ, writes `BUILD-RECEIPT.json` (full commit, artifact sha256/size/entry
count, the required check conclusions read from GitHub), `SHA256SUMS` and the release notes (the CHANGELOG section)
into `artifacts/release-X.Y.Z/`, and runs `release-check --mode release --assets` in a detached worktree of the tag.
`--publish` then refuses unless the checks are green, the tag is on origin and no release of that tag exists, and
publishes with one `gh release create` call carrying every asset, so the published-release workflow never sees a
release without its files. It downloads the assets back and compares bytes. It never creates, moves or deletes a
tag and never replaces an asset: a mistake gets a new patch version.

## 5. Verify a release you did not cut

```
.venv/Scripts/python.exe forge.py release-check --mode release --assets <downloaded-folder>
```

Release mode requires a single-`v` tag on HEAD, matching VERSION/package/changelog, and — with `--assets` — the
published files themselves (run it from a checkout whose HEAD is the tag). The archive must be a real ZIP named `Risk-of-Rain-2-Forge-<version>-source.zip`; the
receipt must be an object with `commit`, `artifact{file,sha256,size_bytes,files}` and a non-empty `ci_checks` list.
Every `SHA256SUMS` entry must be well formed, unique, inside the folder, and match the file's bytes and the receipt's
claimed artifact hash and size, and the receipt commit must equal HEAD. It reports `checks.version`, `checks.tag`,
`checks.assets`, `checks.ci` and `release_verified` separately; a missing asset folder is `not release-verified`,
never a pass. `--require-verified` turns anything short of `release_verified: true` into a failure; the
published-release workflow runs with it.

### The source archive

`cut_release.py` builds it with `git -c core.autocrlf=false -c core.eol=lf archive`. Both overrides are required:
without them `text=auto` files are exported with the checkout's native line endings (CRLF on Windows) while the
committed blob keeps LF, and `release-check` compares every member's Git blob hash to the tagged tree and correctly
reports every text file as changed. Archives published before 1.13.9 were built without the `core.eol` override and
therefore fail the content comparison; that is a true statement about those files, not a regression.

`checks.ci` is read independently from the repository's check-runs for the exact commit; nothing in the receipt is
trusted for CI. All four required runs must be present and successful; a missing one is `unknown`, not a pass. `release_verified` requires it to be `verified`. CI runs prerelease mode on every push; the tag
workflow runs release mode; `release-published.yml` re-verifies the downloaded bytes after publication. To re-run
either for an existing tag, name it: `gh workflow run release-published.yml --ref main -f tag=vX.Y.Z` (and the same
for `release.yml`). A dispatch without the tag would look for a release called `main`.

## 6. Install on this PC

The release ends here. The `ror2-forge` command on PATH runs this source tree, so the install is the setup and the
health check on the released tree:

```
git checkout main && git pull --ff-only
.\forge.cmd setup --offline
.\forge.cmd --version
.\forge.cmd doctor
```

`--version` must print the released version, and doctor must report `valid: true` and `checks.skills.drifted: 0`.
A drifted installed skill copy is replaced with this forge's `skills/ror2-forge` folder (doctor names each one).

## Compatibility statement

Keep three states separate in every release note:

- **compile-tested** — a template built with the pinned toolchain.
- **package-tested** — the ZIP validates and its bytes are reproducible.
- **in-game tested** — Risk of Rain 2 was launched with the mod and the log inspected.

The Forge never performs the third one; do not imply it does.

## Regenerating the R2API ownership table

```
.venv/Scripts/python.exe scripts/refresh_r2api_ownership.py
```

It derives modules and `<Type>API` owners from the upstream repository tree and records source, ref and date in
`ror2forge/r2api_ownership.json`. Review the diff before committing: a new module can change which projects the
audit blocks.

## Updating dependency pins

Pins live in code, not in template folders: `PINS` and the scaffold's Thunderstore dependency list in
`ror2forge/core.py` (`new_mod`), `DOTNET_TOOLS` in `ror2forge/toolchain.py`, `requirements-mcp.txt`, the package
sources in `NuGet.Config`, and `REQUIRED_CHECKS` in `ror2forge/core.py`, which must name the same check runs as the
protected branch. The scaffold's Thunderstore pins are `SCAFFOLD_DEPENDENCIES`/`TEMPLATE_DEPENDENCIES` and its extra NuGet
references are `TEMPLATE_REFERENCES`, all in `ror2forge/core.py`. `forge updates` reports all of them; it does
not edit pins, and latest is not the same as compatible. After any pin change: run `forge verify`, and only then re-package. Never accept an update because the number is higher.
