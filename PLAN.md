# Plan

Pending and active rows only. A finished row leaves at the release that finishes it; `CHANGELOG.md` and Git are the
archive. Policy lives in `DECISIONS.md`. A row is done only when its Verify ran and passed.

| ID | Task | Status | Owner | Verify |
|---|---|---|---|---|
| R04 | The parallel `verify` was not faster on the 2-core CI runner: the Verify step took 44 s (PR run 49634757399) and 51 s (main run 49635232097) against 38 s sequential in 1.17.2 (run 48941120597; 1.18.0 also adds tests). Run tests and template builds side by side only with 4+ CPUs, or revert to sequential | pending | forge | Verify step time on the next PR no slower than 38 s plus the added tests; local `forge verify` still parallel |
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
