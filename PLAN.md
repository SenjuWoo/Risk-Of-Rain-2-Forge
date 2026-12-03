# Plan

Current work: **1.17.0 owner upgrade** (2026-12-03). Earlier plans (1.0 to 1.2) are finished; `CHANGELOG.md` is
their record. Policy choices live in `DECISIONS.md`. A row is `complete` only when its Verify passed and Evidence
records `cmd:<command> @ <sha> exit=<n>`. `dc7b570` is the head of pull request 54; `36661ec` is its squash merge
on `main` (the same tree) and the commit tagged `v1.17.0`.

## Baseline (v1.16.1 + the uncommitted 1.50.1 pin, 2026-12-03)

| Measure | Value |
|---|---|
| Unit tests | 284 run, 0 failed, 2 skipped, 55-66 s (37 s of it in one test) |
| `scripts/ci_smoke.py` (3 templates: build, locked/offline rebuild, package, bump) | exit 0 in 36.8 s; a second run fails |
| `forge.cmd --help` cold start | 546 ms median (`python forge.py --help` 172 ms; PATH shim 566-617 ms) |
| `forge.cmd doctor` | 602 ms, exit 0, stderr empty |
| `forge.cmd updates` | 2.0 s, 11 pins, all current |
| Tracked source | 82 files, 1,201,816 bytes; release zip 224,265 bytes |
| Workspace on disk | 528.6 MB (tools 447.9, .venv 54.3, artifacts 20.0) |
| Agent bytes an agent was told to read first | 29,029 (AGENTS 2,591 + CLAUDE 173 + SKILL 3,441 + AGENT_GUIDE 8,281 + STATE 14,543) |
| GitHub | 0 Dependabot / 0 code-scanning / 0 secret-scanning alerts, no open PRs |

## Tasks, ranked by cost to the owner

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| F01 | `source_digest` skips any folder named `content`/`build` at any depth, so `src/content/X.cs` compiles but an edit after the build is not seen and the stale DLL packages as current | complete | - | cmd:python -m unittest tests.test_upgrade_1_17 | cmd:python -m unittest tests.test_upgrade_1_17 tests.test_doctor tests.test_assembly_refs @ dc7b570 exit=0 |
| F02 | `source_digest` hashes absolute paths: a moved or copied forge refuses every existing build as "source changed" | complete | F01 | cmd:python -m unittest tests.test_upgrade_1_17 | cmd:python -m unittest tests.test_upgrade_1_17 tests.test_doctor tests.test_assembly_refs @ dc7b570 exit=0 |
| F03 | `ci_smoke.py` leaves its projects and zips behind; the second local run fails with "Project already exists" although RELEASE_PROCESS tells the maintainer to run it | complete | - | cmd:python forge.py verify (twice) | cmd:python forge.py verify @ 36661ec exit=0 |
| F04 | `doctor` exits 0 with tools or the SDK missing, gives no fix per failure, does not separate toolchain / discovery / payload, and a bad `ROR2_GAME_DIR` makes it raise instead of report | complete | - | cmd:python -m unittest tests.test_upgrade_1_17 tests.test_doctor | cmd:python -m unittest tests.test_upgrade_1_17 tests.test_doctor tests.test_assembly_refs @ dc7b570 exit=0 |
| F05 | Usage errors are argparse prose (not JSON); runtime errors carry no working example; path errors do not list the accepted roots; an unknown guide topic does not list the topics | complete | - | cmd:python -m unittest tests.test_upgrade_1_17 | cmd:python -m unittest tests.test_upgrade_1_17 tests.test_doctor tests.test_assembly_refs @ dc7b570 exit=0 |
| F06 | Assembly reader targets net8.0 with no roll-forward and is built outside the private dotnet environment; when it cannot start, the audit reports an error and blocks `package` instead of reporting the reader unavailable | complete | - | cmd:python -m unittest tests.test_assembly_refs tests.test_upgrade_1_17 | cmd:python -m unittest tests.test_upgrade_1_17 tests.test_doctor tests.test_assembly_refs @ dc7b570 exit=0; 150 seeded random corruptions of a built DLL: reader exit 0 x133, 3 x17, no crash |
| F07 | Scaffold minimum `RoR2BepInExPack` 1.49.0 -> 1.50.1: in-flight change with in-game load evidence that no tracked file records | complete | - | cmd:python forge.py updates | cmd:python forge.py updates @ dc7b570 exit=0 (11 pins, 0 updates); in-game load recorded in STATE.md |
| F08 | No `verify`: the gate is a hand-kept list of CI steps with no `failures` list and no quick mode | complete | F03 | cmd:python forge.py verify | cmd:python forge.py verify @ 36661ec exit=0 |
| F09 | No capability listing generated from the parser, no `--version`; command lists in docs are hand-kept and can drift | complete | F05 | cmd:python -m unittest tests.test_upgrade_1_17 | cmd:python -m unittest tests.test_upgrade_1_17 tests.test_doctor tests.test_assembly_refs @ dc7b570 exit=0 |
| F10 | Field report: `package` and `bump` keep every release zip and every backup; keep the current one plus one rollback and report what was removed | complete | - | cmd:python forge.py verify | cmd:python forge.py verify @ 36661ec exit=0 |
| F11 | Scaffolded projects are not Git repositories and releases are not tagged | complete | - | cmd:python -m unittest tests.test_upgrade_1_17 | cmd:python -m unittest tests.test_upgrade_1_17 tests.test_doctor tests.test_assembly_refs @ dc7b570 exit=0 |
| F12 | No `uabs-companion.json`; the bundle's own row for this forge is wrong (says template builds need the game, names skills that do not exist, says `updates` checks for a newer Forge) | complete | F09 | cmd:python -m unittest tests.test_upgrade_1_17 | cmd:python -m unittest tests.test_upgrade_1_17 tests.test_doctor tests.test_assembly_refs @ dc7b570 exit=0 |
| F13 | Cold start: `forge.cmd` pays a PowerShell start plus eager imports of the whole core for `--help` | complete | F05 | cmd:Measure-Command { .\forge.cmd --help } | cmd:Measure-Command { .orge.cmd --help } @ dc7b570 exit=0: 118 ms (verifier: 149 ms median of 5), was 546 ms |
| F14 | One MCP adapter test takes 37 s inside the full suite and 1 s alone | not reproducible | - | cmd:python -m unittest discover -s tests --durations 5 | cmd:python -m unittest discover -s tests --durations 3 @ dc7b570 exit=0: slowest test 1.5 s, suite 11.6 s; the 37 s was a one-off |
| F15 | STATE.md is a 14.5 KB append-only log that cites evidence files no longer on disk; TOOLCHAIN/AGENT_GUIDE observed versions are stale (Steam build, SDK); SKILL.md repeats the docs; PLAN.md described 1.0-1.2; no DECISIONS.md | complete | F01-F14 | file:STATE.md | file:STATE.md (4.0 KB), file:DECISIONS.md; cmd:python forge.py verify @ 36661ec exit=0 |
| F16 | Workspace leftovers: three old snapshot zips, the 1.16.0 release folder, smoke projects and zips, a 17 MB captured log, four squash-merged local branches | complete (owner agreed 2026-12-03) | release | cmd:git branch; dir artifacts | cmd:git branch; dir artifacts @ 4206489 exit=0: only `main`; artifacts holds release-1.17.0, release-1.16.1 (rollback), the in-game pin evidence without its 17 MB log, and verify/ |
| F17 | Release 1.17.0 through RELEASE_PROCESS: gate, PR, checks green on the merge commit, tag, two identical archives, publish, download and verify, alerts | complete | F01-F15 | cmd:python forge.py release-check --mode release --assets <downloaded> --require-verified | cmd:python forge.py release-check --mode release --assets <downloaded> --require-verified @ 36661ec exit=0 (release_verified true; two archives identical, sha256 516073aa...8218; published bytes match) |

## Checked and not a defect

- `ready_for_build` accepts SDK 8+ while `setup` needs 10+: both are right (the templates compile with 8; ilspycmd
  needs 10). Doctor now says which is which.
- Install under an MSIX-packaged desktop app: every write stays inside the forge root (`tools/`, `.venv/`,
  `projects/`, `artifacts/`, `build/`); no new top-level AppData folder is created, so nothing is redirected. The
  whole baseline above was run from such an app.
- All 11 pins are current on the official feeds (`forge updates`, cross-checked against Thunderstore and NuGet). No
  NuGet pin moves. MMHOOK/HookGenPatcher is still the route the R2Wiki documents; BepInEx 6 is still bleeding edge.
- `tcli` is installed by `setup` and never invoked. Kept: it is the documented optional publishing tool.
