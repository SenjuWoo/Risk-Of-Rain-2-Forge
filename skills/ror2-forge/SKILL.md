---
name: ror2-forge
description: Build, inspect, debug and package Risk of Rain 2 mods with the local agent-first forge, verified installed assemblies and pinned tools.
---

# Risk of Rain 2 Forge

Find the forge root from the user-provided workspace or `ROR2_FORGE_ROOT`; never guess machine paths. Run it as `forge.cmd <command>` there (or `ror2-forge <command>` when that is on PATH). Every command prints one JSON object; a failure prints a JSON error with `fix`, `next` and a working example on stderr, or on stdout with `--json`. Exit 0 done, 1 failed, 2 wrong command line. The full agent contract is `AGENTS.md` in the forge root.

1. `forge doctor` - toolchain, game discovery and the forge's own files, each failure with its fix. If tools are missing run `forge setup`, then doctor again.
2. `forge plan "<request>"` - the route, the documents to read and what to avoid. Read only the documents it returns (`forge guide <topic>`).
3. `forge capabilities` - every command and argument in this version (add `--examples` for one working call per command). Use it instead of remembering syntax.

The loop: `new <Name> --author <Team> --template plugin|stats|item|procedural` -> `symbols <query>`, `inspect <Exact.Type> --outline` (or `--find <word>`), `inspect <Exact.Type> --member <Name>` before writing against any game or R2API type -> `assets "<in-game name or address part>"` for every Addressables address and GUID -> `build <Name>`, then `build <Name> --locked` -> `audit projects/<Name>` -> `package <Name>` -> `validate <zip>`. Update with `bump <Name> patch|minor|major|X.Y.Z`, then rebuild. `audit <dir>` and `validate <zip>` also work on a mod in any other folder.

A survivor or character: read `forge guide checklist` first, then `forge guide character`, `forge guide runtime` and, before any sound code, `forge guide audio` (Unity audio is disabled in this game). Assets from another game: `forge guide extraction`. A public page: `forge guide thunderstore`.

Rules that are not negotiable:

- Installed game, mod-manager profiles, saves and supplied references are read-only. The forge never deploys, launches, uploads or edits agent settings.
- Never write against a remembered API: `symbols` and `inspect` read the installed assemblies, `assets` the installed asset catalog. Keep decompiled source private and never ship game DLLs.
- A build proves compile, a valid ZIP proves packaging. Loader startup, gameplay and multiplayer are separate evidence gathered in a disposable profile; say which tiers you ran.
- Dependency pins change only after `forge updates` plus a build and a run against the newer version; a Thunderstore dependency is a minimum.
- MCP is optional, off by default, and scoped to an explicitly selected RoR2 task; never register it globally.
