# 1.19.2 — `inspect` finds the game's main types (2026-12-29)

- `forge inspect` said that no assembly declares `RoR2.CharacterBody`, `RoR2.ItemDef`, `RoR2.SkinDef` and 40 other types its own
  routes recommend. .NET stores such a name as the tail of a longer one, and the search only knew names that stand alone.

# 1.19.1 — MCP Python SDK 2.4.1 (2026-12-23)

- The optional MCP bridge moves from `mcp` 2.4.0 to 2.4.1 (`requirements-mcp.txt`). For a stdio server the update only
  cuts log messages at 4,096 characters; the rest is HTTP request decoding, a limit on elicitation lists and
  documentation. The stdio handshake (initialize, tools/list, tools/call) and the agent-contract conformance test ran on
  2.4.1. Run `forge setup` online once to re-lock the wheels; `setup --offline` refuses a stale lock without touching the
  working environment.

# 1.19.0 — Real asset addresses, readable types, an item template (2026-12-22)

**New**

- `forge assets QUERY [--type TYPE]` reads the asset catalog the game ships and returns exact Addressables addresses with
  type and GUID (about 40,000 of them). In-game English names work: "Mithrix" finds `RoR2/Base/Brother/BrotherBody.prefab`,
  "Soldier's Syringe" its `ItemDef`.
- `forge audit` checks every `"RoR2/..."` address in the source against that catalog and names the right one when the file
  moved. Such a mistake compiles, packages and fails only in the game. Without an installed game it reports `unchecked`.
- `forge inspect TYPE --outline` lists signatures without bodies and marks obsolete members; `--find WORD` narrows it.
  `CharacterBody` goes from 278 KB to 18 KB. `--member` takes a plain name and returns every overload; a wrong name gets
  the close ones.
- `forge inspect` finds the DLL by type, so `R2API.CustomItem` or `UnityEngine.Networking.NetworkBehaviour` work without
  `--assembly`.
- `forge new --template item`: one common item with text and a movement speed effect per stack. It compiles and packages in
  every gate; it has not been run in the game yet.
- MCP bridge: `forge_assets`, and `outline` / `find` on `forge_inspect`.

**Changed**

- `forge plan` recognises skins and reskins, elites, artifacts, difficulties, unlocks, gold and chests, publishing and
  broken mods, reads plurals, and keeps every feature of a crowded request; before, it kept three and dropped the rest. It
  also returns the types to inspect first and the next commands. `docs` lists all documents, the specific ones first; the
  separate `primary_docs`, `additional_docs` and `excluded` fields are gone.
- Item requests are routed to `R2API.Items` and `R2API.Language`; unlock requests are told that `R2API.Unlockable` is
  obsolete.
- The recipes name the inventory calls that replaced `GetItemCount` and `GiveItem`.
- `forge verify` runs tests and template builds side by side only with four or more processors.
- `VALIDATION.md`, the validation log of the releases up to 1.3.0, is removed; Git history keeps it.

# 1.18.3 — MCP Python SDK 2.4.0 (2026-12-18)

- The optional MCP bridge moves from `mcp` 2.3.0 to 2.4.0 (`requirements-mcp.txt`). 2.4.0 requires Python 3.11+
  (the forge already does), writes tool JSON text without indentation and drops generated schema titles. The drain
  proxy's use of the SDK's private stream helpers still works: the stdio handshake (initialize, tools/list,
  tools/call), the agent-contract conformance test and the full gate ran on 2.4.0. Run `forge setup` online once
  to re-lock the wheels; `setup --offline` refuses a stale lock without touching the working environment.

# 1.18.2 — Learning-loop rule for agents (2026-12-18, docs only)

- `AGENTS.md` gains the learning-loop rule: read `lesson-inbox/` before working and take each lesson on its merits,
  and hand anything learned about another owner's tool, forge or skill that the next agent should not have to
  rediscover to that owner through the bundle's lesson tool. No code, template or pin changed.

# 1.18.1 — ILSpy 11.3, a current R2API ownership map, declared upstreams (2026-12-17)

- `ilspycmd` moves from 11.2.0.10050 to 11.3.0.10298, a security-fix release (hardened malformed-metadata handling,
  decompiler fixes; the command-line contract is pinned upstream). An existing local 11.2 install is a version
  conflict for `setup`: remove it with `dotnet tool uninstall ilspycmd --tool-path tools/bin`, then run
  `forge setup` online once.
- `ror2forge/r2api_ownership.json` is regenerated from R2API `54b24f0c6e60` (was `b0ad023cc271`). The four upstream
  commits change Addressables and StringSerializerExtensions internals and CI only; modules and `<Type>API` owners
  are unchanged (37 modules, 30 types), so the audit blocks the same projects as before.
- `upstreams.json` declares the forge's external dependencies for the bundle's update watch. RoR2EditorKit 6.x is
  held at the observed 5.7.1: 6.0.0 reworks the inspector framework, and an import check needs a Unity 2021.3
  editor project (PLAN R07).

# 1.18.0 — A true agent contract, an MCP bridge that ships, a one-step release cut (2026-12-15)

The 1.17.2 agent contract claimed more than the forge did. Every claim is now met and tested, or removed.

**Agent contract**

- `--json` errors go to stdout as one envelope and stderr stays empty (they went to stderr before). Every error
  envelope now carries `fix` and `next`, the command to run next (`forge build --help`, or the closest command for
  a typo). Without `--json` errors stay on stderr as before. Output is compact when piped, indented at a terminal.
- MCP bridge: the 1.17.2 entry named a `forge_mcp.py` bridge that did not ship; it ships now. `python forge_mcp.py`
  (or `mcp.ps1`) starts the opt-in stdio server, renamed from `ror2-forge` to `forge`, with `forge_plan`,
  `forge_capabilities`, `forge_doctor` and `forge_run` (any CLI command as an argument list, no shell) beside the
  existing typed tools. The server now answers every request it received before stdin closed; the SDK alone
  cancelled the last ones. The conformance test runs instead of skipping.
- `doctor` is bounded: profile package lists become a count and the searched folders drop out unless
  `doctor --full`. It also reports installed copies of the `ror2-forge` skill whose content hash differs from
  `skills/ror2-forge`, and a configured mod manager folder that no longer exists, as `warnings` with a fix.
- `capabilities --full` (the same as `--examples` today). Default listings are held under 8 KB by a test.
- `CLAUDE.md` is the single line `@AGENTS.md`; the stamped duplicate contract block (with broken markup) is gone
  from `CLAUDE.md` and the skill.

**Gate and release**

- `forge verify` runs the unit tests and the real template builds side by side (the assembly reader is built once
  first).
- `scripts/cut_release.py vX.Y.Z [--publish]` builds the source kit twice, writes the receipt, sums and notes, runs
  `release-check` in a worktree of the tag, and publishes with every asset in one `gh release create` call. It never
  moves a tag or replaces an asset. The 1.17.2 release was first published without assets, which failed the
  post-publish verifier.
- `release-published.yml` and `release.yml` take the tag as a dispatch input and check it out; a dispatch from
  `main` used to look for a release named `main` and left a red run on `main`.
- CI runs `forge.ps1` under Windows PowerShell 5.1. New tests guard the public text, the files the docs name being
  in the release archive, `CLAUDE.md`, the absence of a roadmap file and the `QUALITY.md` version.
- `docs/ROADMAP.md` is gone; its open items are rows in `PLAN.md`. `RELEASE_PROCESS.md` ends with the install
  check on this PC.

# 1.17.2 - Agent contract (2026-12-11)

AI-first contract: --json accepted on every command, capabilities and plan on every forge, an opt-in stdio MCP bridge (python forge_mcp.py: plan, capabilities, doctor, run), and an agent-contract test in the suite. `capabilities --json` is accepted.

# 1.17.1 — Examples on demand (2026-12-11)

Context rot: `forge capabilities` no longer prints a worked example per command by default; add
`--examples` for one working call per command. Usage errors still carry the right call — they are
asked for by failing, not seen by default.

# 1.17.0 — Owner upgrade: one gate, errors as data, a faster start (2026-12-03)

A full audit of the forge against its own standard. Baseline was green (284 tests, three template builds); the
defects below were found by reading every module and reproducing each one before fixing it.

**Wrong results, fixed**

- `source_digest` skipped every folder named `content` or `build` at any depth. A compiled file such as
  `src/content/Extra.cs` could be edited after the build and `package` shipped the stale DLL as current. Folders are
  now excluded by position (`content/`, `build/`, `.git/`, `src/bin`, `src/obj`). `package_digest` had the mirror
  defect for assets under `content/bin` or `content/build`.
- Both digests hashed absolute paths, so a moved or copied forge refused every existing build as "source changed".
  Paths are now relative to the project. **Receipts written before 1.17.0 no longer match: rebuild once.**
- The assembly reader crashed on a truncated or corrupt DLL instead of refusing it, targeted a fixed `net8.0` (a
  machine with only a newer SDK needs a download or has no runtime for it) and was built outside the forge's private
  dotnet environment. It now targets the SDK that builds it, rolls forward, and exits 3 for an unreadable image. When
  the reader cannot start at all the audit says `unavailable`; it no longer blocks `package` with a false error.
- `doctor` exited 0 with the SDK or the pinned tools missing, and a wrong `ROR2_GAME_DIR` made it raise. It now
  reports `checks.toolchain`, `checks.discovery` and `checks.payload`, each problem with its fix, plus a `failures`
  list; it exits 1 for a broken toolchain or payload or a wrong configured path. A missing game is reported with the
  folders searched and still exits 0, because builds and packaging need no game. Existing fields are unchanged.
- `scripts/ci_smoke.py` left its projects and archives behind, so a second local run failed with "Project already
  exists". It now cleans up before and after, and fails if a successful command writes to stderr.
- A scaffolded project inside a Git repository got the commit hash stamped into its DLL by the SDK, so identical
  source built to different bytes after each commit. The scaffold now disables that stamp.

**New**

- `forge verify [--quick]`: one gate for the forge itself. Version labels, own payload, syntax, documents checked
  against the parser (commands, flags and guide topics in code spans and fenced blocks), the bundle manifest, the unit tests and the real template builds; it ends with a `failures`
  list of `{check, file, cause}` and writes full logs to `artifacts/verify/`. `--quick` runs in under a second and
  lists what it skipped. CI now runs this command instead of a hand-kept list of steps.
- `forge capabilities`: every command, argument, default, example, exit code, guide topic and template, generated
  from the parser. `forge --version`.
- Errors are data. A wrong command line is a JSON error with `usage` and a working `example` (exit 2) instead of
  argparse prose; every failed operation carries the example for its command. An unknown project names the
  projects folder, the projects that exist and the command that creates one; an unknown guide topic lists the
  topics; a refused log path lists the accepted roots; a Thunderstore 404 says names are case-sensitive.
- `package` and `bump` keep the current release plus one rollback (field report: two survivors had nine and ten
  archives, about 0.9 GB). `package` deletes this mod's own older archives and reports them under `pruned`;
  `--keep-all` opts out. `bump` keeps its newest backup and the one before it.
- `forge new` makes the project its own Git repository with one first commit (`--no-git` opts out) and writes a
  `.gitignore`. `package` tags `vX.Y.Z` when the tree is clean and otherwise says what to commit.
- `uabs-companion.json` describes the forge to the starter bundle (launcher, doctor, skill, requirements).

**Faster**

- `forge.cmd` starts the forge's own Python directly and falls back to the PowerShell resolver only before `setup`
  or when that interpreter is gone; operation modules are imported on demand. `forge.cmd --help` 546 ms -> 118 ms,
  `doctor` 602 ms -> 291 ms.

**Pins**

- The scaffold's Thunderstore minimum for `RiskofThunder-RoR2BepInExPack` is 1.50.1 (was 1.49.0). Evidence: a
  survivor built on the `plugin` scaffold loaded, registered and spawned in game under 1.50.1 on Steam build
  26929763; the 1.50.x changelog lists no breaking change. All eleven pins are current on the official feeds.

**Docs**

- `STATE.md` is a short current-state handoff instead of an append-only log; `DECISIONS.md` records policy;
  `PLAN.md` holds the ranked task table with evidence; the skill is a router that loads guides on demand.

## Included from 2026-11-25: README and presentation pass (docs only)

- README rebuilt around a cover image and three terminal shots captured from real runs (`doctor` + `plan`,
  `symbols` + `lookup` + `updates`, and a `stats` mod through `new`, `build`, `package` and `validate`), with a
  "What you get" list, a tour, the full command table and a flow diagram. Every existing instruction was kept.
- Corrected: the README said the project "has no stable binary release"; releases since 1.3.0 are stable source kits
  (source ZIP, `SHA256SUMS`, build receipt) and no binaries are published. It also now says plainly that there is no
  survivor template; a survivor is built on a template by following the character pipeline.
- `RELEASE_PROCESS.md`: merging now needs only the `Windows tests and mod builds` check; the CodeQL `Analyze (...)`
  runs are not merge-blocking, but `release-check` still requires all four on a tagged commit. The step 4
  `git archive` command now carries the `core.autocrlf=false` / `core.eol=lf` overrides that the same file says are
  required (without them the archive fails `release-check`'s blob comparison).
- New `docs/presentation/` images: `hero.png`, `social-preview.png` and the three screenshots. No code, template or
  pin changed; VERSION stays 1.16.1 and no tag is cut.

# 1.16.1 — `forge updates` covers the template's own pins (2026-11-15)

- `forge updates` now reports the pins `forge new` writes into every mod, not only the toolchain's. Added: the stats
  template's `R2API.RecalculateStats` NuGet reference, and the Thunderstore dependencies `bbepis-BepInExPack`,
  `RiskofThunder-RoR2BepInExPack`, `RiskofThunder-R2API_RecalculateStats` and `RiskofThunder-HookGenPatcher`.
  RoR2BepInExPack 1.50.0 was live against the template's 1.49.0, and nothing said so.
- For a Thunderstore pin the report confirms the pinned version is still served. A pin the site no longer serves, a
  latest older than the pin, or malformed metadata is `unknown`, never `current`. A deprecated package is flagged.
- Pins are unchanged. A Thunderstore dependency is a minimum, so `update_available` is information. The scaffold's
  pins now live in `SCAFFOLD_DEPENDENCIES`, `STATS_DEPENDENCIES` and `STATS_REFERENCES` in `ror2forge/core.py`, the same
  names the report reads, so a pin cannot drift out of it. `forge new` writes the same bytes as before.

# 1.16.0 — Owner audit: true audit results and a release gate that reads every check (2026-11-15)

Fixes found by auditing the whole project and running the audit on four shipped survivors.

- `forge audit` no longer reports false blocking errors for R2API Rulebook. Its module, assembly (`R2API.Rules.dll`)
  and GUID (`com.bepis.r2api.rules`) say `Rules`, but the package is `RiskofThunder-R2API_Rulebook`. The ownership file
  now records package names that differ from the module (`package_names`), with the evidence, and the refresh script
  keeps them.
- Messages name packages that exist: `R2API.Utils` asks for `R2API_Core`, not `R2API_Utils`. `R2API.Skills.Interop`
  and `R2API.Animations.Runtime` count as their module. The legacy `R2API.dll` asks for `tristanmcpherson-R2API`, not
  `R2API_Core`. An unrelated assembly whose name only starts with `R2API` is ignored.
- Version check follows `[BepInPlugin(guid, name, version)]`. It compares a literal, or the constant the attribute
  names, whatever that constant is called (`PLUGIN_VERSION`, `Info.Ver`). Before, any `const string ...Version`
  blocked packaging (`ConfigVersion = "2.0.0"`), and a drifted `PLUGIN_VERSION` or literal went unseen. If a second,
  dev-only plugin in the tree declares another version while one plugin matches, that is a warning.
- The audit picks the shallowest `manifest.json` that is a package manifest. Installed packages under
  `BepInEx/plugins` never count. On a shipped survivor, `tools/hashes/manifest.json` had produced 13 false errors.
- `references/` folders (third-party projects kept for reading) are no longer audited as the mod's source.
- `$@"..."` and `@$"..."` follow verbatim string rules. A string ending in `\"` hid the code after it from every check.
- Malformed input is a finding or a clear error, not a traceback: non-list or non-string dependencies, a manifest that
  is not a JSON object or not JSON, a csproj that is not XML, an absolute or `..` path in `events.txt`.
- `package` before `build` says to run `forge build NAME`, instead of a raw `FileNotFoundError`.
- Release gate: the independent CI check matched check runs starting with `CodeQL`. GitHub names them
  `Analyze (actions|csharp|python)`, so code scanning was never read. All four required runs must now be present and
  successful. A missing run is `unknown`.
- `release-check --require-verified` fails unless the tag, published bytes and CI evidence all verify. The
  published-release workflow uses it and now has `checks: read`. v1.15.7's run passed while it reported
  `release_verified: false`. The tag name reaches that workflow's script through the environment, not interpolation.
- Tests that never ran now run: the directory-link isolation test skipped on every platform because `content/` already
  existed, and the real assembly-reader test skipped in CI because nothing had built the reader yet.
- `guide tasks` and `guide toolchain` added. README command table lists `plan`, `audit`, `release-check` and the
  procedural template. RELEASE_PROCESS names the real pin locations and the four required checks. SECURITY,
  WORKSPACE_OWNERSHIP, CONTRIBUTING, ROADMAP and the skill updated.

# 1.15.7 — No more leftover PATH entries (2026-11-12)

- Forge no longer leaves entries on the user's `PATH`. It gives the .NET CLI a private home under `tools/cache`, and the
  CLI's first run added `<that home>\.dotnet\tools` to the user `PATH`: one dead entry for every copy, worktree or
  extracted release of the kit that ever ran. The toolchain environment now sets `DOTNET_ADD_GLOBAL_TOOLS_TO_PATH=false`.
  Forge never used that folder; its tools are restored into `tools/` and called by full path.
- Entries left by earlier versions are not removed for you. They end in `tools\cache\dotnet-home\.dotnet\tools` and
  can be deleted from the user `Path` variable.
- `forge.cmd` pins delayed expansion off, so a kit folder whose name contains `!` is passed through intact.

# 1.15.6 — Audio route B brought up to date (2026-11-12, docs only)

- `docs/AUDIO.md`: all four survivors built with the kit use the WinMM route, not two; the two mixer designs compared (one stream with a
  mixing thread vs one handle per clip) with their formats; left/right pan against the scene camera, own body centred and
  other players positioned, pause by not advancing voices, click-free stop fade, footsteps from ankle height when there is
  no Animator. Removed false lines: "no panning" as a hard limit, "48 kHz stereo for both characters" (Gnar is 44.1 kHz
  mono), "pause is still not done" (Gnar and Manaka pause), "position advances by ~44100" (it is the stream's rate), and
  the claim that `forge audit` checks camera-distance falloff (it checks the SFX slider read only).
- `docs/EXTRACTION.md`: Unity AudioClips via UnityPy and its FMOD wrapper; load the loose `*.resource` files with
  `data.unity3d` or FMOD fails with `FORMAT`; mis-decoded asset names; route 2 now names all four survivors.
- `docs/RUNTIME.md` and `docs/CHARACTER_PIPELINE.md`: a skill's timed buff behind `isAuthority` never applies for
  non-host players; per-shot `DamageSource` through `FireProjectileInfo.damageTypeOverride`; audio sections no longer say
  only one character shipped sound.
- Skill: AUDIO.md names five interop bugs, not four.
- `CHANGELOG.md`: the 1.14.2 `PE\0\0` note held two literal NUL bytes, which made the file read as binary; now text.
- `STATE.md`: the 1.3-era "voice lines remain WIP" line is marked superseded.

# 1.15.5 — Lessons from the Manaka survivor rebuild (2026-11-12, docs only)

- `docs/EXTRACTION.md`: bake the player prefab, not NPC lookalikes; decrypting an encrypted AssetBundle through the game's own
  stream; UnityPy versus AssetRipper for clips; humanoid channel names, Avatar T-pose, prefab root scale; baker guards.
- `docs/RUNTIME.md`: spring-damper soft-body jiggle recipe with measured numbers, a verification camera that survives
  `CameraRigController`, harness operations (spawn, hp, give, shape), locomotion thresholds, count bodies not hurtboxes.
- `docs/CHARACTER_PIPELINE.md`: six new failure rows (wrong prefab, bust clipping, overlay decals, invisible effects,
  unwired item displays, stale config meaning).
- `docs/THUNDERSTORE.md`: baked-asset package layout, icon size, tested pins, shipping only drawn assets, NSFW and rights.
- `docs/SURVIVOR_CHECKLIST.md`: rows 13-17.

# 1.15.4 — Thunderstore README images, audit layout tests (2026-11-11)

- `docs/THUNDERSTORE.md`: images inside the package zip do not render (Thunderstore markdown guide); README pictures need
  absolute https URLs on a host you control. The description limit is 250 characters. The earlier claim that frames go
  in a separate gallery upload is gone; the wiki documents none.
- `tests/test_audit_layouts.py`: regression tests for the 1.15.3 audit fixes (literal volume read in another file,
  qualified `R2API.Utils`, `assets/audio` event maps, `GetComponent` confidence, run-once guards with `&&` and `||`).

# 1.15.3 — Audit stops flagging valid projects that do not use the Forge layout (2026-11-11)

Found auditing the Gnar survivor (1.3.3): its audit reported one error and three warnings, all wrong.

- `events.txt` check: a project without a `content/` folder ships its map from wherever its packager copies assets, so a
  map under `assets/`, `package/` or `plugins/` now counts as shipped and gets the full check (every `Play_` literal
  has a key; every listed clip exists next to the map). A map in `docs/` or similar is still an error, and so is any
  map outside `content/` when `content/` exists.
- `R2API.Utils.NetworkCompatibility(...)` written fully qualified (no `using R2API.Utils;`) is recognised as R2API_Core
  instead of landing in "unresolved R2API references".
- "plays through waveOut but never reads the SFX volume" is judged across the whole project and reads the literal-keeping
  view, so `ReadConVar(console, "volume_sfx")` in a wrapper file satisfies it.
- Per-frame lookups inside a one-shot `if (!flag) { ... flag = true; ... }` block are not reported; a guard that never
  latches still is. `GetComponent` findings are now correctly medium confidence (the test looked at the wrong string).

# 1.15.2 — Essential guidance is never budgeted away (2026-11-07)

- `forge plan` keeps a category-specific second document even when several categories match: the survivor route now
  returns `SURVIVOR_CHECKLIST.md` alongside `CHARACTER_PIPELINE.md`, and `audio` keeps `AUDIO.md`, in the same answer.
  Generic reading (`RECIPES`, `RUNTIME`, `THUNDERSTORE`) fills the remaining slots, up to five documents; a plain stat
  request still returns two.
- Categories beyond the top three come back in `excluded` with the document to read and an `action`, so a smaller agent
  can follow up instead of guessing what was dropped.
- `docs/TASKS.md`: the debugger switch is `debug_enabled=true` in the profile's `doorstop_config.ini` (not
  `BepInEx.cfg`), and the GC row now says what the APIs actually report — `CollectionCount(0)` is collection frequency,
  `GetTotalMemory(false)` is approximate current managed heap. Allocation volume has no public Mono API, so it is
  **UNMEASURED** unless a real profiler is attached.
- 2 new tests (216 total).

# 1.15.1 — Router completeness, honest profiling, audit counts (2026-11-07)

- `forge plan` no longer drops a recognised feature's own document behind the four-file cap. Each chosen category keeps
  its primary document (`primary_docs`), secondary reading fills the remaining slots (`additional_docs`), `docs` stays as
  their union so existing consumers keep working, and categories beyond the top three are listed in `excluded` instead of
  vanishing. "survivor with multiplayer effects, skins, animations and audio" now returns `docs/AUDIO.md`.
- `docs/TASKS.md` profiling section rewritten against the real game: the developer console (`Ctrl+Alt+~`) exposes game
  commands such as `fps_max` and no profiling counters; the invented `profiler.*` commands are gone. The guide now
  describes self-instrumentation (`Time.unscaledDeltaTime`, `Stopwatch`, `GC.CollectionCount`, BepInEx timestamps),
  optional debugger/RuntimeUnityEditor inspection, overhead limits, and when to report **UNMEASURED**.
- `forge audit` findings are consistent: `findings_total` and `findings_truncated` are always reported, the default view
  returns 12, `--findings-limit N` returns more, and warnings only repeat the findings actually shown plus one explicit
  "N findings" line. Advisory as before; nothing fails a build.
- 6 new tests (214 total): audio survives a crowded request, every chosen category keeps its document, projectile +
  multiplayer, excluded categories, exact totals above the limit, and a raised limit.

# 1.15.0 — Task routing and per-frame findings (2026-11-07)

- `forge plan "<request>"` classifies a plain-language mod request into 17 categories (stats, config, item, buff,
  survivor, skill, enemy, companion, projectile, stage, procedural, vfx, animation, audio, ui, networking) and returns
  only what that task needs: at most four documents, the required and optional frameworks, the checks that must pass,
  and the tempting wrong turns. A stat tweak no longer drags in the survivor pipeline or the Unity editor route.
  Data lives in `ror2forge/tasks.py`; behaviour is documented in `docs/TASKS.md`.
- `forge audit` now reports per-frame **findings** (`findings[]` in JSON, plus one warning line each): scene searches,
  `GameObject.Find`, `Resources.Load` and `GetComponent` inside `Update`/`FixedUpdate`/`LateUpdate`, and LINQ in those
  loops (medium confidence). Each carries file, line, method, severity, confidence, a fix and a doc reference.
  `FixedUpdate` physics, single allocations and comment/string look-alikes are deliberately not flagged; these are
  warnings and never fail a build.
- `docs/TASKS.md` documents the categories, the finding table and how to *measure* an optimisation instead of
  claiming one.
- AGENTS.md, `docs/AGENT_GUIDE.md` and the repo skill now start with `forge plan`.
- 11 new tests (208 total).

# 1.14.2 — Managed-PE detection by header, and no leaked handle (2026-11-06)

- `_looks_managed()` read the file through an unclosed handle (`path.open("rb").read(...)`), which emits a
  `ResourceWarning` and holds the file open on Windows until collection. It now uses a context manager, and the test
  suite asserts no such warning and that the file can be deleted immediately.
- The 4 MiB `BSJB` string scan is replaced by the documented PE check: `e_lfanew` → `PE\0\0` → optional-header
  magic → data-directory 14 (CLI header) with a non-zero RVA and size. An assembly whose metadata lies beyond any
  scan window is now recognised for what it is. Files that are not a conforming PE but carry the `MZ` + `BSJB`
  markers still pass, so build fixtures and packed assemblies behave as before, and the metadata reader remains the
  final judge. The no-.NET path is untouched.
- 6 detection tests: PE32+ with and without a CLI directory, a native image, a marker-only stub, random bytes, and
  the handle check.

# 1.14.1 — Honest failures without .NET, and the right DLL (2026-11-06)

- **No .NET SDK no longer crashes the audit.** `subprocess.run(["dotnet", ...])` raised `FileNotFoundError` from the
  reader, which surfaced as an uncaught error in every packaging test on a machine without the SDK. Launch failures
  and timeouts are now translated into `ToolchainMissing`, and the audit records `assembly.status = "unavailable"`
  without touching its other findings. Verified by running the whole suite with `dotnet` removed from `PATH`:
  191 tests, 5 skipped, no errors.
- **A malformed managed assembly stays a real error.** The reader being available and refusing the file is reported
  as `assembly.status = "invalid"` and fails the audit; only a missing toolchain is advisory. A cheap `BSJB`
  pre-filter decides whether to invoke the reader at all, so a stub file is "skipped" rather than called malformed.
- **The audit inspects the DLL the build produced, not whichever is newest.** Selection order: the build receipt's
  `assembly` path (must be inside the project), then the project directory name, then the manifest name, then a sole
  candidate. Two unexplained assemblies are refused with a reason instead of being guessed at. Reproduced the
  reported case — a newer unrelated DLL next to the real one — and it is never selected now.
- **The reader binary can no longer go stale.** A `.source-sha256` stamp over `Program.cs` and the project file is
  written after a build; a changed reader rebuilds on next use, an unchanged one is reused.
- 12 assembly tests (was 8) covering selection, ambiguity, missing toolchain, launch failure, invalid assembly and
  cache freshness.

# 1.14.0 — The compiled assembly decides R2API dependencies (2026-11-06)

- `forge audit` now reads the built DLL's assembly references with `System.Reflection.Metadata`
  (`tools/AsmRefs`, built on demand into `build/tools/asmrefs`) and fails when a referenced `R2API.*` assembly has no
  matching `RiskofThunder-R2API_*` dependency. The source scanner cannot see an extension method reached through
  `using static`, an alias, or a type that is only named at the call site; the metadata table can.
- The DLL is parsed as bytes and never loaded or executed. If no .NET SDK is present the audit records
  `assembly.status = unavailable` and stays advisory instead of failing — a missing toolchain must not block a check.
- `audit` reports an `assembly` block (status, name, version, references) alongside the existing source findings.
- 8 regression tests: missing package is an error, declared package passes, `R2API` maps to `R2API_Core`, non-R2API
  references are ignored, unreadable/mock DLLs degrade honestly, and the reader refuses a file that is not a managed
  assembly.

# 1.13.10 — Compare against Git's real export, not raw blobs (2026-11-06)

- `.gitattributes` forces `eol=crlf` for `*.ps1`/`*.cmd`, so a correct archive legitimately differs from the stored
  blobs. Comparing blobs rejected those files. The reference is now Git's own export of the tagged commit
  (`-c core.autocrlf=false -c core.eol=lf archive`), hashed member by member; a forged archive still cannot match,
  because the reference is derived from the immutable commit, not from the artifact under test.
- Regression test proves attribute-driven line endings are accepted and that any rewritten byte is still refused.
- 180 tests. v1.13.9 is superseded (it rejected three correct `.ps1`/`.cmd` files).

# 1.13.9 — Text archives must be exported without line-ending conversion (2026-11-06)

- `git archive` applies the checkout's EOL conversion for `text=auto` files, so `core.autocrlf=false` alone still
  produced CRLF for files with `eol: unspecified` and the tree comparison correctly rejected the archive. The release
  build now uses `git -c core.autocrlf=false -c core.eol=lf archive`, which reproduces the stored blobs exactly.
  `RELEASE_PROCESS.md` documents both flags and why.
- `checks.version` no longer flips to false because an asset error's message contains the word "VERSION": the version
  verdict is taken before asset errors are appended.
- v1.13.8 is superseded: its published archive carries CRLF text and fails the content check. It was left in place,
  unmodified, with a note pointing here.

# 1.13.8 — Published source must equal the tag; handle-proven reads (2026-11-06)

- A release archive is now compared, byte for byte, to the tagged commit: `git ls-tree` gives the blob hash of every
  tracked file, the ZIP is re-hashed with Git's blob formula, and missing, added or altered files are errors. A
  fabricated ZIP with the right name, entry count and checksum therefore fails. Verified against a real temporary
  repository as well as with supplied trees.
- Release archives must be built with `git -c core.autocrlf=false archive`, otherwise Git exports CRLF in the ZIP and
  the tree comparison correctly reports every text file as changed. Documented in `RELEASE_PROCESS.md`.
- Packaging reads are now proven from a handle, not a path (`safefs.read_bounded(path, budget, name, root)`):
  Windows uses `CreateFileW` with `FILE_FLAG_OPEN_REPARSE_POINT` plus `GetFinalPathNameByHandleW` and refuses a file
  whose real path has left the project; POSIX walks directory descriptors with `O_NOFOLLOW`/`O_DIRECTORY` and opens
  the file relative to the last one. Renaming a directory and replacing it with a junction no longer redirects a
  read that was validated earlier — the reported reproduction now raises instead of returning foreign bytes.
- `refresh_r2api_ownership.py` pins an upstream commit SHA, refuses a truncated tree, applies curated mappings after
  derivation (they were previously persisted without ever reaching the type map), and migrates the legacy
  URL-valued `curated` section into `curated_sources` provenance.
- 9 new regression tests; 178 total.

# 1.13.7 — CI evidence counts only the checks that gate a release (2026-11-06)

- `_ci_state` now evaluates an explicit `REQUIRED_CHECKS` set (`Windows tests and mod builds`, `CodeQL`). Release
  workflows are excluded by construction, because a job cannot be required to observe its own conclusion: the
  v1.13.6 publication read its own in-progress `Tagged release gate` and reported `ci: pending`, so a fully green
  release looked unverified. Re-checked now, v1.13.6 verifies correctly.
- Regression tests cover the self-reference case and a failing required check.
- 169 tests.

# 1.13.6 — Trustworthy release proof, hardlinks and bounded packaging (2026-11-06)

- `release-check --mode release --assets` now refuses fabrications instead of trusting a matching checksum:
  the receipt must be a JSON object with `commit`, an `artifact` object carrying `file`/`sha256`/`size_bytes`/`files`
  of the right types, and a non-empty `ci_checks` list whose conclusions are all `success`; the published archive
  must be named `Risk-of-Rain-2-Forge-<version>-source.zip`, must really be a ZIP, and must pass CRC, duplicate,
  unsafe-path, member-count and expansion checks. A text file with the right hash, `{}`, `[]`, and a receipt
  claiming failed CI all fail.
- CI evidence is now independent: `checks.ci` is `verified`, `failed`, `pending` or `unknown`, read from the
  repository's check-runs for the exact commit via `gh`, never from the receipt. `release_verified` requires
  `verified`; a fabricated "success" with no reachable CI is `not verified`, not a pass.
- Packaging reads through one verified handle (`ror2forge/safefs.py`): `O_NOFOLLOW` on the final component,
  `st_nlink` hardlink rejection, and a bounded read from the same descriptor. A file swapped to a link between
  path validation and reading can no longer smuggle another project's bytes, and a hardlink to another project's
  file is refused with an explicit message.
- Packaging has quotas: files, per-file and total bytes are charged before content is read, so an oversized tree
  fails before memory grows. Limits: 10,000 files, 256 MiB per file, 1 GiB total.
- A lockfile present without `lock_sha256` in the receipt is refused (the old optional-field check let a receipt
  omit lock provenance entirely).
- 18 new regression tests across `tests/test_release_contract.py` and `tests/test_security.py`.

# 1.13.5 — Ownership corrections for declared classes and ContentAddition (2026-11-06)

- A mod that declares its own `class SkillsAPI {}` is no longer treated as using R2API.Skills; the bare-name
  check now skips any name the file itself declares as a class, struct, interface, enum or record.
- `ContentAddition` is mapped to `R2API.ContentManagement`. It lives in a module-root file that is not named
  `*API.cs`, so the tree-derived table missed it and a mod could use it without declaring the package. Curated
  entries are recorded under `curated` in `ror2forge/r2api_ownership.json` with their upstream source, and the
  refresh script preserves them while regenerating the derived tables.
- The survivor-warning test that encoded the old false negative now declares the ContentManagement dependency.
- 164 tests.

# 1.13.4 — Separate the tag gate from published-asset proof (2026-11-06)

- `release-check --mode release` without `--assets` no longer fails the tag gate: an unpublished tag has no
  downloadable files, so the run reports `checks.assets: false`, `release_verified: false` and a warning instead
  of an error. That is the honest state, and it keeps the tag workflow about labels and the tag about bytes.
- New `release-published.yml` runs on `release: published` (and manually): it downloads the actual release files
  and runs `release-check --mode release --assets published`, so a published release is verified by the bytes
  users download. The tag workflow stays prepublication-only.
- This is the fix for the v1.13.3 tag run, which failed because 1.13.3 introduced the asset requirement and the
  tag workflow did not pass an asset folder. v1.13.3 stays published untouched.

# 1.13.3 — Project isolation, package snapshots and real release verification (2026-11-06)

- Packaged inputs are validated against their **own project**, not the whole forge workspace. A link or junction
  from `projects/Victim/` into `projects/Other/` used to satisfy `owned()` and ship another mod's bytes; every
  packaged file is now checked for reparse points from the file up to its project root, then resolved and
  re-checked against that root. Plain `..` traversal, absolute paths and case aliases are covered by the same
  check.
- Packaging writes from an **in-memory snapshot** taken after validation, then reads the staged archive back and
  compares every member. Replacing the DLL, a content asset or the manifest during ZIP creation either lands the
  original bytes in the archive or fails the package; the staging file is what gets promoted.
- `release-check --mode release` now verifies the **published bytes**: it requires `SHA256SUMS`,
  `BUILD-RECEIPT.json` and a source archive, rejects empty/malformed/duplicate/unsafe checksum entries, checks
  every hash and size, requires the receipt to cover its artifact with a matching hash and commit, and reports
  `checks.version/tag/assets` plus `release_verified` separately. A receipt with only a commit no longer passes;
  no `--assets` means not release-verified.
- `packages.lock.json` is hashed into the build receipt as `lock_sha256`; packaging refuses a changed lock, and
  `--locked` refuses to run when no lock exists. This closes the case where the lock could change without
  touching any digest.
- `forge logs` (and therefore the MCP log tool) only reads discovered BepInEx logs and forge logs under
  `artifacts/` or `logs/`; arbitrary files such as `VERSION` are refused, lines are capped at 4,000 characters
  and files above 64 MiB are rejected.
- The `procedural` template is now built, bumped and repackaged in `scripts/ci_smoke.py` and exposed through the
  MCP `forge_new` tool, matching the CLI.
- 19 new regression tests (161 total, 3 skipped where this Windows session cannot create links).

# 1.13.2 — Lexer, ownership data and release modes (2026-11-06)

- The C# scanner is one tested lexer instead of per-check regexes. It understands normal, verbatim (`@"…"`),
  interpolated (`$"…"`, `$@"…"`, `@$"…"`) and raw (`"""…"""`) strings plus char literals, so `//` inside
  `"https://example.com"` no longer swallows the rest of the line and hides a missing audio event. Comments can
  no longer satisfy an event, dependency, version or survivor check.
- R2API ownership is data: `ror2forge/r2api_ownership.json` records the upstream repository, ref and date it was
  derived from, and `scripts/refresh_r2api_ownership.py` regenerates it. `R2API.SkillsAPI` now resolves to the
  Skills module, so a mod using it without `RiskofThunder-R2API_Skills` fails the audit instead of passing with
  zero detected dependencies. Bare `SkillsAPI.…` after `using R2API;` is detected too; names that are neither a
  known module nor a known class are reported in `r2api_unresolved` instead of being guessed into a package.
- `forge release-check` has two modes. `prerelease` allows an untagged HEAD and reports `tag_status:
  not_required`; `release` requires a single-`v` tag on HEAD, every version field and the changelog heading,
  and verifies `SHA256SUMS`/`BUILD-RECEIPT.json` when given `--assets`. Missing changelog, missing git and
  malformed tags are errors, not silent passes. CI runs prerelease mode; a tag-triggered workflow runs release
  mode.
- Build provenance is taken on both sides of the compiler: if sources or packaged inputs change while `dotnet`
  runs, no receipt is written and the build fails. Packaging re-checks the payload digest before publishing the
  archive.
- Audio event maps must live under `content/` (the only place that ships), and every file the map lists must be
  present in the package; a map in `docs/` is now reported instead of silently accepted.
- `RELEASE_PROCESS.md` documents versioning, the tag/release sequence, how to verify a published release, how to
  regenerate the ownership table and the rule that latest is not compatible.

# 1.13.1 — Review follow-ups: provenance, comments, aliases (2026-11-06)

- Packaging requires package provenance. A receipt written before 1.13.0 has no `package_sha256`, and that
  absence used to skip the freshness gate entirely; it is now refused with a rebuild instruction. Rebuilding
  writes the field, so the migration path is the same as any other stale build.
- Audit checks 3-5 read the comment-stripped source. `// const string FakeVersion = "9.9.9";` no longer reports
  a version mismatch, and `// var sound = "Play_Deleted";` no longer reports a missing audio event. Two views are
  used: literals blanked for identifiers, literals kept for attribute and event names.
- Qualified references no longer invent modules. `R2API.RecalculateStatsAPI.X` is a type in the root namespace,
  not a `R2API_RecalculateStatsAPI` package; known namespaces (`R2API.Skins.…`) still count, known types map to
  their real module, and an unknown name is ignored instead of guessed. `using global::R2API.Skins;` is detected.
- The texture warning pairs `LoadImage(..., false)` with `Apply(false, true)` on the *same* texture, including the
  static `ImageConversion.LoadImage(tex, …)` form, so an unrelated `Apply` in the same file cannot excuse a leak.
- New `forge release-check`: compares `VERSION`, the package version, the newest CHANGELOG heading and the tag on
  HEAD, and reports unknown rather than passing when it cannot check a source.
- The analyzer is a regex pass over stripped source, not a C# parser. Supported forms are listed in
  `docs/AGENT_GUIDE.md`; anything outside them is reported as unchecked rather than as clean.

# 1.13.0 — Release preflight and honest validation (2026-11-06)

- `forge package` runs the project audit first and refuses to build an archive while it reports blocking
  findings. `--skip-audit` still exists for a deliberate override, and the package result records
  `audit.errors`, `audit.warnings` and `skipped`, so a bypass is visible in the output instead of silent.
  The result also states that a valid archive proves packaging only.
- `forge audit` reads C# through a comment/string stripper and understands `global using R2API.X;`,
  `using Alias = R2API.X.Y;`, `using static R2API.X.Y;` and fully qualified `R2API.X.` references. The
  earlier `^using` regex missed all of those, and a commented-out using could be counted as a dependency.
  Attributes still resolve their GUIDs from string literals, so `[BepInDependency("com.bepis.r2api.skins")]`
  keeps working.
- Survivor warnings are evaluated per source file. A correct `Apply(false, true)` in one file no longer
  silences a `LoadImage(..., false)` leak in another, and a comment mentioning `itemDisplayRuleSet` no longer
  suppresses the missing-rule-set warning.
- `source_digest` excludes documentation by *location*: the root `README.md`, `STATE.md`, `CHANGELOG.md`,
  `icon.png`, `manifest.json` and `forge.json` are ignored, while `content/README.md` now counts. A new
  `package_digest` covers the packaged inputs (manifest, README, icon, content, licences) and is written into
  `build/receipt.json`; packaging refuses a payload that changed after the build.
- The version cross-check ignores `build/`, so the csproj copy that `forge bump` keeps in
  `build/version-backups` can no longer be mistaken for the project version (it made the new preflight refuse
  a correctly bumped project).
- `tests/test_audit_regressions.py` adds eleven regression tests for the above, including two adversarial
  cases (a comment that mimics a fix, and a foreign file with the compensating call).

# 1.12.2 — Cloth on a baked rig (2026-11-04)

- `docs/RUNTIME.md` gains "Cloth on a baked rig": drive the cloth bones yourself in `LateUpdate` (`DefaultExecutionOrder` above the animation driver) from ground speed, vertical speed and turn rate, in world space, with the swing falling off by chain depth; and give the cloth a visible inside by appending a reversed-winding, flipped-normal copy of every submesh weighted to cloth bones. Measured on Odinforce Ultron's cape (3,222 -> 6,444 and 14,493 -> 28,986 vertices) with the outside unchanged.
- `docs/CHARACTER_PIPELINE.md` failure modes gained two rows: a rigid or one-sided cape, and an ultimate that lands shorter than the primary because its impact point had its own range cap.

# 1.12.1 — Dash movement and projectile ultimates (2026-11-04)

- `docs/RUNTIME.md`: a dash must move through `characterMotor.rootMotion` (the kinematic controller sweeps it), never `Motor.SetPosition` plus `velocity` — measured on Kisame 1.1.0, which passed through geometry and dropped out of the map. Also records why a hand-rolled forward `SphereCast` on top of the controller cut an 18 m rush to 7.4 m, the 15% slope headroom with a `duration * 1.2` end condition (18.29 m measured), the `hurtBoxesDeactivatorCounter` and `AddOneStock()` patterns, and why a projectile ultimate needs a per-step contact test and `FalloffModel.None` to match its tooltip.
- `docs/CHARACTER_PIPELINE.md` failure modes gained two rows for those symptoms.

# 1.12.0 — Shark sync, effect blend codes and bounded test runs (2026-11-04)

- `docs/RUNTIME.md` records three Kisame lessons: flying skill states run on every client so everyone sees the projectile while the server applies damage; Storm 4 NUD blend factors (dst 1 alpha, 2/7 additive, 3/5 reverse-subtract, high bits are flags) with per-vertex RGBA and DISABLEREMAP/VERTEXCOLOR/VERTEXALPHA materials, boost/bias 1/0, and the alpha-test reference in curve slot 16; automated game runs must be time-bounded with harness state restored in a finally (a hidden-layer throw once cost ~50 minutes).
- `docs/CHARACTER_PIPELINE.md` failure modes gained three rows for those symptoms.

# 1.11.0 — Survivor checklist (2026-11-03)

- New `docs/SURVIVOR_CHECKLIST.md`, also `forge guide checklist`: twelve defaults of a survivor (item displays, damage source, authority, clone leftovers, audio volume and distance, texture memory, package layout, R2API names, live model, buffs, costumes, tooltips) and a definition of done. Written so a weaker model reads one page and cannot skip the items that compile, validate and play solo. The agent guide, skill and `AGENTS.md` send survivor work there first.
- `docs/CHARACTER_PIPELINE.md` failure modes gained five rows: invisible items, skill items ignoring hits, T-pose after a costume swap, invented or clamped costumes, and sound that ignores the slider.
- `docs/RUNTIME.md` records Gnar's reuse of the item display recipe (own bone map, build factor 0.9, rebuild on every form swap).
- 1 regression test.

# 1.10.1 — Audit accepts Compress then Apply(false, true) (2026-11-03)

- The `LoadImage(..., false)` warning no longer fires when the source also calls `Apply(..., true)`. `Compress()` needs readable pixels and `Apply(false, true)` frees the CPU copy, so Gnar's DXT path is correct; passing `true` would make `Compress` throw and ship 4x the VRAM. Reported by the Gnar session, checked against `GnarAssets.cs`.
- 1 regression test.

# 1.10.0 — Survivor polish: item displays, damage source, audio volume (2026-11-03)

- `forge audit` warns (does not fail) on four survivor gaps that compile, validate and play solo: a registered survivor with no `itemDisplayRuleSet`, a `BulletAttack`/`BlastAttack`/`OverlapAttack` whose `damageType` is a literal `DamageType.` with no `DamageSource`, `waveOutWrite` without `AudioManager.cvVolumeSfx`, and `ImageConversion.LoadImage(..., false)`.
- `forge audit` no longer fails `using R2API.Utils;` (and `MiscHelpers`, `AutoVersionGen`): those namespaces ship in R2API.Core, so they need `R2API_Core`, not a nonexistent `R2API_Utils`. It was a false error on Ultron.
- `docs/RUNTIME.md`: item displays without an editor by sharing Commando's rule set through per-bone adapters (rotation frame, height ratio, build factor), rebuilding displays after every rig build, and the `SetEquipmentDisplay` null-inventory throw. Also: motor writes need `hasEffectiveAuthority`, attacks need a `DamageSource`, clear the cloned Commando `SfxLocator` death/bark cues, load textures non-readable, keep bake duplicates out of the package.
- `docs/AUDIO.md`: Route B code for the game's Master x SFX sliders (`AudioManager.cvVolumeMaster`/`cvVolumeSfx`) and camera-distance falloff, and scaling into the native buffer instead of a managed copy per shot.
- 5 regression tests.

# 1.9.0 — Audit catches silent audio and version drift (2026-11-03)

- `forge audit` fails every `"Play_..."` string in C# that is not a key in a shipped `events.txt`. A missing key plays nothing and throws nothing; Gnar's transform voice was silent for a release because of it.
- `forge audit` fails version drift between `manifest.json` `version_number`, any `.csproj` `<Version>` and any C# `const string ...Version`.
- `docs/AUDIO.md`: the shutdown order was wrong. Join the mixer thread before `waveOutReset`, or a buffer queued after the reset is freed while the device owns it. Five bugs now, with the event-map one added.
- `docs/CHARACTER_PIPELINE.md`: tooltip/README numbers drifting after a rebalance, %-max-health effects that need a cap against RoR2 boss pools, version-field drift, and the fact that dev runs write to the player's real Steam save.
- `docs/THUNDERSTORE.md`: ask the live API before calling a version unpublished.
- 2 regression tests (missing event key, version drift).

# 1.8.0 — Survivor runtime and the Thunderstore page (2026-11-01)

- Add `docs/RUNTIME.md`: lessons from the second played survivor. The live model is detached, so `GetComponentInParent` and `IsChildOf` miss the body. Companion aim belongs in `LateUpdate` and mesh +Z uses `LookRotation(aim)`, not the negated aim. `CharacterCameraParams.data` is a struct. A timed buff uses one stat-hook field (`moveSpeedMultAdd` or `armorAdd`) and must not stack vanilla `CloakSpeed`, vanilla `ArmorBoost`, or a second velocity multiply. Heal stays on the server.
- `docs/AUDIO.md` records that both shipped characters play 48 kHz stereo 16-bit PCM, and that the second character shipped the OS mixer without the game volume slider or pause-on-timescale. The player accepted that voice. The four mixer bugs are unchanged.
- `docs/CHARACTER_PIPELINE.md` no longer says a WAV cannot be heard. `AudioSource` still cannot. Route B can.
- Add `docs/THUNDERSTORE.md`: the zip rules `validate` already enforces, plus the page rules it cannot see. Dependency versions are minimums, the README in the zip is the page, gallery images are a separate upload, and an uploaded version cannot be edited. Records the R2API and BepInEx minimums that were active on 2026-11-01. The `forge new` pins are unchanged.
- `forge guide runtime` and `forge guide thunderstore` return the new docs.

# 1.7.0 — Extracting assets from other games (2026-11-01)

- Add `docs/EXTRACTION.md`: the route for pulling a character out of a UE4/UE5 game with CUE4Parse, the coordinate trap that twists a rig the moment it animates (mesh and animation exporters disagreeing), the `World * Bindpose == Identity` check that catches it before baking, and the 65k-vertex index limit.
- Records the measured reason Wwise banks do not transfer: RoR2 ships bank version **150 (2023.1)** while the Marvel Rivals banks extracted on this machine are **145 (2022.1)**. A bank is version-locked, so "extract a bank and drop it in" cannot work; the media can. Three honest routes are written down, including the two the shipped characters use.
- `forge guide extraction` returns it; `AGENT_GUIDE` and `AUDIO` link to it.

# 1.6.0 — Procedural geometry template (2026-11-01)

- `forge new NAME --template procedural`: a tested BepInEx plugin that generates geometry at runtime — a noise-displaced, flat-shaded icosphere with radius, subdivision and roughness exposed in the config. No Unity editor, no AssetBundle, no paid tool, no extractor. This is the same technique the Gnar boulder uses.
- Verified the way it matters: the scaffold compiles cleanly through `forge build` (0 warnings) and again in CI.
- Documented in `AGENT_GUIDE` and `CHARACTER_PIPELINE` as the first thing to try when a mod needs a shape but has no art pipeline.

# 1.5.0 — Project audit (2026-10-31)

- Add `forge audit <mod dir>`: cross-checks C# against the package manifest. Every `using R2API.<Module>` and every `[BepInDependency("com.bepis.r2api.<module>")]` must have a matching `RiskofThunder-R2API_<Module>` dependency, which is the silent "the plugin never loads for users" failure. It also warns when searchable/achievement attributes are used without `[assembly: HG.Reflection.SearchableAttribute.OptIn]`.
- Deliberately no GUID guessing for non-R2API dependencies: an early heuristic produced false positives, so those are skipped rather than reported.
- 3 regression tests, including the undeclared-module case and the namespace-import case.

# 1.4.1 — Install-layout validation (2026-10-31)

- `forge validate` now fails a package whose files sit in a top-level folder that is not an install route (`plugins`, `patchers`, `config`, `core`, `monomod`, optionally under `BepInEx/`). The Thunderstore manager empties those folders into the package root, so a ZIP that looks correct and unzips correctly can still install as loose files and break on a missing path. This shipped broken once in a character mod; the validator reported it valid.
- `docs/AGENT_GUIDE.md` states the rule and warns that a successful local unzip is not install proof.
- 4 regression tests: flat `assets/` rejected, `plugins/` route accepted, `BepInEx/plugins/` accepted, and the message names the offending folder.

# 1.4.0 — Audio route (2026-10-31)

- Add `docs/AUDIO.md`: the measured truth about audio in Risk of Rain 2 (Unity audio disabled, Wwise 2023.1 only), the two viable routes — a real Wwise sound bank with R2API.Sound, or an OS output stream with its spatialisation and mixer costs — and the four interop bugs that cause silence, noise bursts or a beeping exit. Includes a check-it-yourself snippet and a verification checklist that works without ears.
- `forge doctor` now reports installed Wwise authoring versions and whether a 2023.1 install is ready to generate sound banks.
- `forge guide audio` returns the new document.

# 1.3.0 — Character pipeline (2026-10-30)

- Add `docs/CHARACTER_PIPELINE.md`: the verified route for building a playable survivor from another game's assets without a Unity editor — source extraction, mesh/rig/clip conversion, baked runtime packs, the minimum working body (clone, hurtbox, camera, death state, skills, skins, `SurvivorDef`), the verification loop, failure modes and licensing. Proven on a 44-skin character shipped as a 45.9 MB package.
- Record the engine facts that cost the most time, measured on the baseline build: Unity's audio subsystem is disabled and cannot be revived (`AudioClip.Create` returns an empty clip; Wwise 2023.1 only), `CharacterModel` owns renderer visibility, skin application replaces `baseRendererInfos`, and the vanilla teardown `NullReferenceException`s that look like mod errors.
- Expose the route through the CLI as `forge guide character`; the recipes, agent guide, README, roadmap and reusable skill now route survivor work to it.
- Add a regression test that every guide topic resolves to an existing document.
- Align the reported version: `ror2forge.__version__` (what `doctor` and the MCP server report) is now locked to the `VERSION` file by a test, after the two drifted during the 1.3.0 bump.
- Voice lines remain **WIP**: the pipeline documents why custom audio needs a Wwise bank, and no runtime `AudioSource` path is recommended.

# 1.2.0 — Initial WIP prerelease (2026-10-29)

- Publish the first source-kit release with pinned tool setup, templates, agent guides, checksums and a build receipt. Third-party tools install locally; their binaries and game files are excluded.
- Add on-demand official-feed update checks with compatibility-scoped reference candidates and explicit partial failures; no automatic upgrades or background services.
- Repair stale MCP cache/lock handling when the desired SDK pin changes, preserving working data on failed downloads/offline mismatches.
- Correct doctor build readiness for NuGet-based template builds without an installed game, checking for an SDK that supports the template language.

# 1.1.0 — WIP / unreleased

- `symbols`: bounded, case-insensitive exact type discovery through pinned ILSpy, including nested types, interfaces, structs, enums and delegates; no background index.
- `bump`: validate and back up generated mod version fields, update them together and roll back failed writes. Preserve old release packages and require a fresh build.
- Extend clean Windows CI to search compiled fixtures, inspect nested types, bump/rebuild both templates and preserve old/new packages. Keep the optional MCP schema unchanged.

# 1.0.0 — WIP / unreleased

- Public MIT source repository, clean Windows CI, Dependabot, contribution/security policies and issue templates.
- Fresh-clone setup instructions; private runtime/tool caches excluded from publication. No stable binary release.

- Local, CLI-first Risk of Rain 2 mod workbench and reusable agent playbook.
- Pinned BepInEx/Unity/GameLibs templates, optional R2API stat template, locked/offline builds.
- Local ILSpy, Thunderstore CLI, optional official-SDK MCP adapter and offline setup caches.
- Read-only discovery/type inspection/log triage/Thunderstore lookup, guarded deterministic mod packaging and ZIP validation.
- Agent recipes for content/assets/networking; MCP remains opt-in and unregistered globally.
