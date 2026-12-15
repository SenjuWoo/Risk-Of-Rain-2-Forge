# Plan

Pending and active rows only. A finished row leaves at the release that finishes it; `CHANGELOG.md` and Git are the
archive. Policy lives in `DECISIONS.md`. A row is done only when its Verify ran and passed.

| ID | Task | Status | Owner | Verify |
|---|---|---|---|---|
| R01 | Land and release 1.18.0 through `RELEASE_PROCESS.md`: PR, required check, squash merge, tag the merge SHA, `scripts/cut_release.py v1.18.0 --publish`, install check (section 6) | pending | release stage | `release-check --mode release --assets artifacts/release-1.18.0 --require-verified` exit 0 |
| R02 | Clear the stale red `Published release verification` run on `main` (a 2026-11-07 dispatch that asked for a release named `main`): after R01 merges, run `gh workflow run release-published.yml --ref main -f tag=v1.18.0` once | pending | release stage | `gh run list --workflow release-published.yml --branch main --limit 1 --json conclusion` is `success` |
| R03 | Two Hermes profile copies of `skills/ror2-forge` (profiles `code` and `minecraft`, placed by the bundle's profile sync on 2026-11-06) predate the current skill; refresh or remove them | owner decision | owner / bundle | `forge doctor` reports `checks.skills.drifted: 0` |
| R04 | Measure the parallel `verify` on the CI runner (tests and template builds side by side) against the sequential 1.17.2 job time; revert to sequential if the job gets slower | pending | forge | CI job duration on the 1.18.0 PR versus run 48941120597 (1m42s) |
| R05 | Host/client proof for the templates and the survivor route in a deliberately selected test profile; record loader, game build and log evidence | pending | owner (needs the game) | a recorded two-player session per template |
| R06 | Item/content templates, only after verifying current content-provider registration, module GUIDs and multiplayer behaviour | pending | forge | `forge verify` builds the new template; in-game load recorded |
| R07 | A matching-Unity EditorKit/ThunderKit asset project: import, build and runtime shader checks before any automation | pending | owner (needs Unity) | a built bundle loaded in game |
| R08 | Scope the stats template's MMHOOK NU1701 warning with runtime evidence, or replace the reference | pending | forge | in-game load of the stats template with the warning explained |
| R09 | Compiler-aware version editing for `bump` (raw C# strings, custom declarations) when that becomes a scoped requirement | idea | forge | `tests.test_project_ops` covers raw-string sources |
| R10 | CI for the POSIX path of `safefs` | idea | forge | a Linux job running `tests.test_security` |
| R11 | Exercise setup and recovery on another clean Windows machine and follow package-feed drift | pending | owner | `forge setup` then `forge verify` on that machine |

## Checked and not a defect

- `ready_for_build` accepts SDK 8+ while `setup` needs 10+: both are right (the templates compile with 8; ilspycmd
  needs 10). Doctor says which is which.
- `tcli` is installed by `setup` and never invoked: it is the documented optional publishing tool.
- Every write stays inside the forge root (`tools/`, `.venv/`, `projects/`, `artifacts/`, `build/`), so an
  MSIX-packaged host redirects nothing.
