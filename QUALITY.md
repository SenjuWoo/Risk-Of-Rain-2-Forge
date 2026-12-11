# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 1.17.1
Commit: c40c050a6938
Date: 2026-12-11
Assessor: the Hermes session that built 1.17.1 (meta/muse-ember-1.1 via OpenRouter), scored from runs it executed, not from reading the diff afterwards
Verdict: solid
Bar: this forge's previous release, v1.17.0 — full verify gate plus ci_smoke real-compiler template builds, tagged and byte-verified

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 4 | cmd: `.venv/Scripts/python.exe forge.py verify` valid:true, every check ok including smoke (42.8 s of real template builds); cmd: `release-check --mode prerelease` valid:true. The 1.17.1 change itself: default `capabilities` carries no `example`, `--examples` restores one per command, proven by the updated contract test in the green suite |
| Output quality (look, feel, sound, craft against the bar) | 4 | cmd: verify `docs` check ok — documents still match the parser after the listing change; run: JSON shapes unchanged apart from the gated field |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | cmd: 305 unit tests green under the forge venv (system-python `mcp` import errors are an interpreter mismatch, refuted by venv run of test_mcp 5/5); usage errors still carry a working example, covered by test_usage_errors_are_json_with_usage_and_a_working_example |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: verify `compile` check ok on the changed tree; file:ror2forge/cli.py — small diff; EXAMPLES table retained for errors and `--examples`, no dead copies |
| Install, docs and packaging (a stranger can use it) | 4 | cmd: verify `companion` and `docs` checks ok; SKILL.md updated to the new flag; install path unchanged from the released 1.17.0. This version's tag/publish follows RELEASE_PROCESS on merge |
| Evidence (what was really run or seen, not assumed) | 4 | run: full verify gate, full unit suite under venv, prerelease check — all executed this session with outputs recorded; loader/gameplay not exercised (see below) |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- 1.17.1 is assessed before its tag/publish step: the release bytes are not yet cut or download-verified, so packaging evidence is inherited from 1.17.0's process, not this version's artifacts.
- An agent that previously read examples straight out of `capabilities` must now pass `--examples`; intentional (context rot), documented in the skill, but it is a behavior change a returning user will notice.

## Not checked
- In-game loader startup, gameplay and multiplayer: the forge never launches the game (verify evidence says the same). Unchanged by 1.17.1.
- Whether a cold small model still discovers the forge as well with examples gated: not re-run for this patch; the contract test proves the flag works, not that discovery quality is unchanged.

## Next to raise the score
- One cold small-model run through plan -> new -> build -> package to confirm discoverability is unchanged now that worked examples are opt-in.
