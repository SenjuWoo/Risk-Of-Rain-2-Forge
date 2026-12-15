# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 1.18.0
Commit: b7bd32c
Date: 2026-12-15
Assessor: the forge owner session that built 1.18.0, scored from runs it executed on this PC
Verdict: solid
Bar: this forge's previous release, v1.17.2 — full verify gate plus real template builds, published with receipt and checksums

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 4 | cmd: `forge.cmd verify` valid, every check ok (tests and three real template builds); cmd: `forge.py bogus --json` exit 2, envelope on stdout, stderr empty; run: `mcp.ps1` under Windows PowerShell 5.1 answered initialize and `forge_run(["--version"])` with structured content; cmd: `scripts/cut_release.py v1.17.2 --out <scratch>` rebuilt the published zip byte for byte (sha256 11a0a21e…) and `release-check --mode release` reported release_verified true |
| Output quality (look, feel, sound, craft against the bar) | 4 | cmd: default `doctor` 2.8 KB (was 4.5 KB), `capabilities` 6.2 KB, `--help` 2.6 KB, all under the 8 KB test ceiling; run: a typo (`buidl`) answers `next: forge build --help` |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | cmd: full unit suite green inside verify, including the un-skipped MCP conformance test, piped-stdin drain, skill drift by content hash with a CRLF copy, and a configured folder that is gone; seen: the SDK rejects `tools/call` before `initialize`, so clients must initialize (recorded in STATE) |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: verify `compile` and `docs` checks ok; file: the drain proxy in `ror2forge/mcp_server.py` uses the pinned SDK's private `_lowlevel_server` and `mcp.shared._context_streams`, a known coupling to mcp 2.3.0 |
| Install, docs and packaging (a stranger can use it) | 4 | cmd: `forge.cmd setup --offline` exit 0; cmd: `ror2-forge --version` 1.18.0 through the PATH shim; cmd: `ror2-forge doctor` valid, 0 failures, 2 warnings; run: `git archive` of the commit holds every file AGENTS.md, README and the skill name (105 entries), also guarded by a test |
| Evidence (what was really run or seen, not assumed) | 4 | run: every row above was executed this session; CI, CodeQL and the published-release workflow have not run on 1.18.0 yet (not pushed) |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Two Hermes profile copies of the skill, placed by the bundle's profile sync, are older than `skills/ror2-forge`; doctor names them, but this forge has no installer that refreshes them (PLAN R03).
- The parallel gate was measured only here and varies with load: 22 s and 65 s wall in two runs (the audit measured 83 s sequential); the CI runner time is unmeasured until the PR runs (PLAN R04).
- The MCP drain relies on private SDK internals; an SDK pin change must re-run the conformance test before it lands.

## Not checked
- In-game loader startup, gameplay and multiplayer: the forge never launches the game.
- `cut_release.py --publish` (it publishes): only the dry run was exercised, against v1.17.2.
- CI and CodeQL on the 1.18.0 commits.

## Next to raise the score
- Run the 1.18.0 release through `cut_release.py --publish`, then compare the CI job time of the parallel gate with 1.17.2's.
