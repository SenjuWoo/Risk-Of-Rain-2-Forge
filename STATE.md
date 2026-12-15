# Risk of Rain 2 Forge - state

Current truth only. History lives in `CHANGELOG.md` and Git; policy in `DECISIONS.md`; open work in `PLAN.md`.

- **Goal:** give any agent current tools, exact API inspection, tested templates and an efficient modding playbook
  for Risk of Rain 2, CLI first.
- **Version:** 1.18.0 in source (true agent contract, shipped MCP bridge, one-step release cut). Not yet tagged.
- **Last known-good release:** `v1.17.2` on `793c1b3`, published with source zip, receipt and `SHA256SUMS`;
  `scripts/cut_release.py v1.17.2` rebuilds the same zip byte for byte and `release-check --mode release` verifies it.
  The tag was first on `b678ccb` and was moved once to `793c1b3` before 1.18.0 forbade that. Rollback: `v1.17.1`.
- **NEXT ACTION:** land 1.18.0 through `RELEASE_PROCESS.md` (PR, required check, squash merge, tag the merge SHA,
  `cut_release.py --publish`, install check), then dispatch
  `gh workflow run release-published.yml --ref main -f tag=v1.18.0` once so the newest `main` run of that workflow
  is green.

## Run it

| What | Command |
|---|---|
| Health, by cause, with fixes | `forge.cmd doctor` (`--full` for every list) |
| What this version can do | `forge.cmd capabilities` |
| Gate while iterating (about 1 s) | `forge.cmd verify --quick` |
| Full gate (tests and real builds side by side) | `forge.cmd verify` |
| First-time or repair setup | `forge.cmd setup` (`--offline` reuses `tools/cache`) |
| Dependency drift, read-only | `forge.cmd updates` |
| Release cut (dry run, then `--publish`) | `.venv/Scripts/python.exe scripts/cut_release.py vX.Y.Z` |
| Opt-in MCP bridge | `python forge_mcp.py` or `mcp.ps1` |

Logs: `artifacts/verify/tests.log` and `smoke.log` from the gate (test counts and timings: see the verify output);
each mod's `build/build.log` and `build/receipt.json`; the toolchain receipt in `tools/toolchain-receipt.json`.
Release evidence: `artifacts/release-<version>/`.

## Map

- `ror2forge/`: `cli.py` parser, errors, output; `core.py` operations, doctor, release-check; `verify.py` the gate;
  `toolchain.py` setup; `updates.py` feeds; `tasks.py` routing; `mcp_server.py` the opt-in adapter.
- `forge_mcp.py` bridge entry; `forge.cmd` / `forge.ps1` / `forge.py` launchers; `scripts/` smoke, ownership
  refresh, release cut; `templates/` the three C# templates; `docs/` playbooks served by `forge guide`;
  `skills/ror2-forge/` the router skill; `src/AsmRefs/` the assembly reader.

## Evidence tiers

- Compile and package: exercised by every `forge verify` for all three templates.
- Load: one scaffold-built survivor loaded, registered and spawned in game under RoR2BepInExPack 1.50.1 on Steam
  build 26929763 (single player, a heavily modded profile). The forge itself never launches the game.
- Gameplay, multiplayer and save compatibility of the templates: not exercised.

## Open limits

- The stats template's MMHOOK.RoR2 package declares .NET Framework assets, so NuGet reports NU1701. It compiles;
  no runtime claim is made.
- `bump` handles only the generated literal `PluginVersion` form and refuses raw C# strings.
- The POSIX path of `safefs` has no CI; the forge is Windows first.
- Two Hermes profile copies of the skill (placed by the bundle, not by this forge) predate the current
  `SKILL.md`; doctor reports them as drifted.
- Installed game facts observed here: Steam build 27247517, Unity 2021.3.45f2. Re-run `doctor` after a game patch.

## Dead ends

- Sending `tools/call` to the official MCP SDK (2.3.0) before `initialize` gets -32602; it follows the 2025-06-18
  lifecycle. Clients must initialize first.
- Moving a published tag to fix a release: it broke the receipt/commit link once (1.17.2). Cut a new patch instead.

## Publication

Public MIT repository `SenjuWoo/Risk-Of-Rain-2-Forge`; protected `main` (pull requests, required check
`Windows tests and mod builds`, administrators included). Releases are source kits; no binaries are published.
