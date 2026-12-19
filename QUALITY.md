# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 1.18.3
Commit: ef27c9a
Date: 2026-12-18
Assessor: the forge owner session that moved the MCP pin to 2.4.0 (online `setup` re-locked the wheels; a piped stdio handshake answered initialize, tools/list with 11 tools and tools/call `forge_capabilities` on 2.4.0; `test_mcp` + `test_agent_contract` + `test_toolchain` + `test_updates` 43 OK; `forge verify` 332 tests and three real template builds; CI, CodeQL, both release verifications and the install check green on ef27c9a); scores carry the 1.18.1 evidence on 6dd34c4 where the pin change did not touch them
Verdict: solid
Bar: this forge's previous release, v1.18.0 — full verify gate plus real template builds, published with receipt and checksums

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 4 | cmd: `forge.cmd setup` installed `ilspycmd` 11.3.0.10298 and its smoke printed `ICSharpCode.Decompiler: 11.3.0.10298`; cmd: `forge.py inspect RoR2.CharacterBody --member M:RoR2.CharacterBody.RecalculateStats` exit 0 against the installed RoR2.dll; cmd: `scripts/refresh_r2api_ownership.py` at R2API `54b24f0c6e60` kept 37 modules and 30 types; cmd: `forge.py verify` valid on the release tree (332 tests OK, three real template builds); run: `scripts/cut_release.py v1.18.1 --publish` published all three assets in one call; 1.18.3: `forge_mcp.py` on mcp 2.4.0 answered initialize, tools/list (11 tools) and tools/call `forge_capabilities` |
| Output quality (look, feel, sound, craft against the bar) | 4 | cmd: default `doctor` 2.2 KB (was 4.5 KB), `capabilities` 6.2 KB, `--help` 2.6 KB, all under the 8 KB test ceiling; run: a typo (`buidl`) answers `next: forge build --help` |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | cmd: full unit suite green inside verify and on CI, including the un-skipped MCP conformance test, piped-stdin drain, skill drift by content hash and a configured folder that is gone; seen: the SDK rejects `tools/call` before `initialize` (recorded in STATE) |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: verify `compile` and `docs` checks ok; file: the drain proxy in `ror2forge/mcp_server.py` uses the pinned SDK's private `_lowlevel_server` and `mcp.shared._context_streams`, a known coupling to the pinned SDK, re-proven on mcp 2.4.0 by the conformance test and a live handshake |
| Install, docs and packaging (a stranger can use it) | 4 | run: (1.18.0) a fresh clone ran `.\forge.cmd setup` and `doctor` under Windows PowerShell 5.1 (exit 0, both); cmd: `forge.cmd setup --offline` exit 0 here; cmd: `ror2-forge --version` 1.18.3 through the PATH shim; cmd: `doctor` valid, 0 failures, 0 warnings, `skills.drifted` 0; run: the published zip holds every file AGENTS.md, README and the skill name (106 entries), also guarded by a test |
| Evidence (what was really run or seen, not assumed) | 4 | run: CI, CodeQL (actions, csharp, python), `Release verification` and `Published release verification` green on `ef27c9a` (v1.18.3); 0 open Dependabot, code-scanning and secret-scanning alerts; downloaded assets match `SHA256SUMS` and the local double build |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- The parallel gate is not faster on the 2-core CI runner (Verify step 44 s and 51 s against 38 s sequential in 1.17.2); locally it varies with load (PLAN R04).
- The MCP drain relies on private SDK internals; an SDK pin change must re-run the conformance test before it lands.
- The Hermes profile copies of the skill come from the bundle's profile sync; they match now, but a later sync can bring an older copy back (doctor warns).

## Not checked
- In-game loader startup, gameplay and multiplayer: the forge never launches the game.

## Next to raise the score
- Settle PLAN R04 (parallel only where it is faster), then record host/client evidence for a template (PLAN R05).
