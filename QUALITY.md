# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 1.19.2
Commit: 24e8be850093
Date: 2026-12-29
Assessor: claude-opus-5-6, forge owner session
Verdict: usable-with-gaps
Bar: what an expert RoR2 modder does by hand today: ILSpy or dnSpy for the API, an address list for assets, a proven template, a clean Thunderstore package that works in a two-player run

| Dimension | Score | Evidence |
|---|---|---|
| `inspect` finds the game's types (1.19.2) | 4 | compare: of the 57 types the routes recommend, 43 were called missing on 1.19.1; the search now finds names stored as the tail of a longer one, and ILSpy's list still decides. |
| Works as asked (every requested feature, end to end) | 3 | cmd: `forge.cmd verify` valid; run: `new --template item`, `build`, `audit` on a scratch mod with 0 errors and 0 warnings, both asset addresses confirmed in the installed catalog; cmd: 29 everyday requests reach their route (11 of 24 tried on 1.18.3 matched nothing or only a side word). Not run: any mod in the game |
| Output quality (look, feel, sound, craft against the bar) | 4 | cmd: `inspect RoR2.CharacterBody` 278 KB, with `--outline` 18 KB; run: `assets "Mithrix"` answers `BrotherBody.prefab` first, `assets "MUL-T"` the Toolbot survivor and body, with type and GUID |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | cmd: a catalog from another Addressables version, a missing game, a misspelled member and an unknown type each give a named error or `unchecked` (tests); usage errors stay one JSON envelope |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: seven mutations of the new code each turn their test red; `tests/test_live_game.py` checks every type and address the forge hands out against the installed game; file: the MCP drain proxy still depends on private SDK internals of the pinned version |
| Install, docs and packaging (a stranger can use it) | 4 | cmd: verify `docs` check ok; run (1.18.3 and 1.19.1): published zip, `setup --offline`, `doctor` valid, no drifted skill copy. 1.19.1 changes the MCP SDK pin only: cmd: online `setup` re-locked the wheels, `tests.test_mcp` and `tests.test_agent_contract` ran on 2.4.1; everything else stands as assessed on 1.19.0 |
| Evidence (what was really run or seen, not assumed) | 3 | file: each score names its command; loader, gameplay and multiplayer tiers of the templates stay unproven |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- No template has been loaded in the game by the forge; the item template's pickup, icon and stack effect are unseen.
- The MCP drain relies on private SDK internals; an SDK pin change must re-run the conformance test before it lands.
- `audit` checks only literal `RoR2/...` addresses; addresses built at runtime and type mismatches are not seen.

## Not checked
- In-game loader startup, gameplay and multiplayer: the forge never launches the game.

## Next to raise the score
- Load the item and stats templates in a disposable profile with a host and a client (PLAN R05, R06).
