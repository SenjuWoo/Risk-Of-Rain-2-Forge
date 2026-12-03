# Contributing

This is a Windows-first WIP. Small, focused bug fixes and tested modding workflows are welcome. Open an issue before a large change; describe the modding task and the evidence that the proposed tool helps.

1. Fork/clone, install Python 3.11+ and .NET 10 SDK, then run `forge.cmd setup`.
2. Iterate against `forge.cmd verify --quick` (under a second).
3. Before a pull request run `forge.cmd verify`: the unit tests plus real builds and packages of all three templates, the same gate CI runs. It ends with a `failures` list and writes full logs to `artifacts/verify/`. Its smoke projects (CIPlugin/CIStats/CIProcedural) are created and removed by the run.
4. Include a regression check for nontrivial behavior, update relevant help/docs, and describe exact validation in the PR.

Keep CLI JSON stable, stderr useful, dependencies pinned and MCP explicitly opt-in. Do not register global services or change personal agent/model settings. One writer owns each generated mod project. Installed game/profile/save folders are read-only references.

Do not commit game assemblies, decompiled source, local paths/credentials, tools caches or generated mods. Report game/Unity/loader versions and distinguish compilation from game, multiplayer and save evidence. For dependency changes, update the actual manifest/pin and regenerate local caches/locks through setup; caches stay untracked.

Original contributions are submitted under the repository's MIT license. Identify the source/license of any third-party material. Report security issues using SECURITY.md.
