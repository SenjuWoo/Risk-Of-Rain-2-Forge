# Risk of Rain 2 Forge - state

History lives in `CHANGELOG.md` and `VALIDATION.md`; policy in `DECISIONS.md`; the task table in `PLAN.md`.

- **Goal:** give any agent current tools, exact API inspection, tested templates and an efficient modding playbook
  for Risk of Rain 2, CLI first.
- **Version:** 1.17.2 (2026-12-11): AI-first contract (`--json` on every command, agent-contract test). Released and verified:
  tag `v1.17.1` on merge `a7aef93`, GitHub release assets byte-checked against the receipt (zip sha256
  `3ee2b9a7…`), `release-check --mode release` verified. Previous: 1.17.0 owner upgrade, tag `v1.17.0`
  on `36661ec`. Rollback: v1.17.0.
- **NEXT ACTION:** none owed. The next feature work is the first item under Open.

## Run it

| What | Command |
|---|---|
| Health, by cause, with fixes | `forge.cmd doctor` |
| What this version can do | `forge.cmd capabilities` |
| Gate while iterating (under 1 s) | `forge.cmd verify --quick` |
| Full gate (tests + real builds, about 1 min) | `forge.cmd verify` |
| First-time or repair setup | `forge.cmd setup` (`--offline` reuses `tools/cache`) |
| Dependency drift, read-only | `forge.cmd updates` |

Logs: `artifacts/verify/tests.log` and `smoke.log` from the gate; each mod's `build/build.log` and
`build/receipt.json`; the toolchain receipt in `tools/toolchain-receipt.json`. Release evidence:
`artifacts/release-<version>/`.

## Done

- JSON CLI (18 commands), optional eight-tool MCP adapter (off by default), router skill in `skills/ror2-forge/`.
- Pinned local tools (ilspycmd 11.2.0.10050, tcli 0.2.4, MCP SDK 2.3.0), offline caches, three templates
  (plugin, stats, procedural) with NuGet locks and locked/offline rebuilds.
- Exact type and member inspection of installed assemblies, read-only game and profile discovery, log triage,
  project audit (R2API modules, GUIDs, compiled references, version fields, audio events, survivor gaps),
  deterministic guarded packaging and ZIP validation, version bump with rollback.
- Survivor playbooks from four shipped characters (`docs/CHARACTER_PIPELINE.md`, `RUNTIME.md`, `AUDIO.md`,
  `EXTRACTION.md`, `THUNDERSTORE.md`, `SURVIVOR_CHECKLIST.md`), routed by `forge plan`.
- Reproducible source-kit releases verified after publication (`release-check --require-verified`).

## Measured (2026-12-03, this machine)

| Measure | 1.16.1 | 1.17.0 |
|---|---|---|
| Unit tests | 284, 13 s warm | 305, 13 s warm |
| Full gate | tests + smoke by hand, smoke failed on a second run | `forge verify` 45-54 s, repeatable |
| `forge.cmd --help` | 546 ms | 118 ms |
| `forge.cmd doctor` | 602 ms | 291 ms |
| Quick gate | none | `verify --quick` 0.3 s |
| Bytes an agent is told to read before starting | 29,029 | 6,367 (AGENTS + CLAUDE + SKILL; guides load on demand) |

## Evidence tiers

- Compile and package: exercised on every push by `forge verify` for all three templates.
- Load: one scaffold-built survivor loaded, registered and spawned in game under RoR2BepInExPack 1.50.1 on Steam
  build 26929763 (single player, a heavily modded profile). The forge itself never launches the game.
- Gameplay, multiplayer and save compatibility of the templates: not exercised.

## Open

- Host/client proof for the templates and the survivor route; item/content templates; a matching-Unity asset
  project (`docs/ROADMAP.md`).
- The stats template's MMHOOK.RoR2 package declares .NET Framework assets, so NuGet reports NU1701. It compiles;
  no runtime claim is made.
- `bump` handles only the generated literal `PluginVersion` form and refuses raw C# strings.
- The POSIX path of `safefs` has no CI; the forge is Windows first.
- Installed game facts observed here: Steam build 26929763, Unity 2021.3.45f2. Re-run `doctor` after a game patch.

## Publication

Public MIT repository `SenjuWoo/Risk-Of-Rain-2-Forge`; protected `main` (pull requests, required check
`Windows tests and mod builds`, administrators included). Releases are source kits; no binaries are published.
