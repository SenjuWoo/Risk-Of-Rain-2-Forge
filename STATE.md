# Risk of Rain 2 Forge - state

Latest change, 1.19.2 (2026-12-29): see the top of `CHANGELOG.md`; evidence in `QUALITY.md`. The open rows of the audit of that day are in the bundle's `PLAN.md` (T01).

Current truth only. History lives in `CHANGELOG.md` and Git; policy in `DECISIONS.md`; open work in `PLAN.md`.

- **Goal:** give any agent current tools, exact API inspection, tested templates and an efficient modding playbook
  for Risk of Rain 2, CLI first.
- **Version:** 1.19.2 (MCP Python SDK 2.4.1).
- **Last known-good release:** `v1.19.2` on merge `24e8be8` (PR #72), source zip sha256 `6622599b…`; CI run 52624978554, CodeQL
  52624977397, release verifications 52625696278 and 52625956232 green, downloaded assets match. Rollback: `v1.19.1`.
- **Upstreams:** `upstreams.json` is read by the bundle's update watch; `mcp` is tested at 2.4.1 (adopted 1.19.1). RoR2EditorKit 6.x is held at the observed
  5.7.1 until a Unity 2021.3 import check (PLAN R07); the R2API ownership row is a commit pin and turns stale on
  every upstream commit by design: refresh with `scripts/refresh_r2api_ownership.py` and review the diff.
- **NEXT ACTION:** the open rows in `PLAN.md`.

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
  `toolchain.py` setup; `updates.py` feeds; `tasks.py` routing; `assets.py` the asset catalog; `mcp_server.py` the opt-in adapter.
- `forge_mcp.py` bridge entry; `forge.cmd` / `forge.ps1` / `forge.py` launchers; `scripts/` smoke, ownership
  refresh, release cut; `templates/` the four C# templates; `docs/` playbooks served by `forge guide`;
  `skills/ror2-forge/` the router skill; `src/AsmRefs/` the assembly reader.

## Evidence tiers

- Compile and package: exercised by every `forge verify` for all four templates.
- Load: one scaffold-built survivor loaded, registered and spawned in game under RoR2BepInExPack 1.50.1 on Steam
  build 26929763 (single player, a heavily modded profile). The forge itself never launches the game.
- Gameplay, multiplayer and save compatibility of the templates: not exercised.

## Open limits

- The stats and item templates' MMHOOK.RoR2 package declares .NET Framework assets, so NuGet reports NU1701. It compiles;
  no runtime claim is made.
- `bump` handles only the generated literal `PluginVersion` form and refuses raw C# strings.
- The POSIX path of `safefs` has no CI; the forge is Windows first.
- Two Hermes profile copies of the skill are placed by the bundle's profile sync, not by this forge; at the 1.18.0
  install they were replaced with `skills/ror2-forge` (doctor drift 0). A later sync can bring an older copy back;
  doctor names it as a drift warning.
- Installed game facts observed here: Steam build 27247517, Unity 2021.3.45f2. Re-run `doctor` after a game patch.

## Dead ends

- `lrapi_returns.json` in StreamingAssets looks like the simpler asset list; some of its rows have no path. The address
  list is `aa/catalog.json`.
- Sending `tools/call` to the official MCP SDK (2.3.0, still so on 2.4.1) before `initialize` gets -32602; it follows the 2025-06-18
  lifecycle. Clients must initialize first.
- Moving a published tag to fix a release: it broke the receipt/commit link once (1.17.2). Cut a new patch instead.

## Publication

Public MIT repository `SenjuWoo/Risk-Of-Rain-2-Forge`; protected `main` (pull requests, required check
`Windows tests and mod builds`, administrators included). Releases are source kits; no binaries are published.
