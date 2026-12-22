# Agent entrypoint

Read root `AGENTS.md`, `STATE.md`, and `WORKSPACE_OWNERSHIP.md` before writing. The forge is a local modding workbench, not a runtime compatibility certificate. Work in `projects/<Name>`; installed games, mod-manager profiles/caches and saves are reference inputs.

## Fast path

1. Run `forge.cmd doctor`. It reports toolchain, game discovery and the forge's own files separately, each failure with its fix; resolve them before proceeding. `forge.cmd capabilities` lists every command, argument and a working example for this version. Read the game build, Unity runtime and installed packages; never infer compatibility from a package name.

   When refreshing tooling or diagnosing version drift, run `forge.cmd updates`. It queries official feeds only on demand, reports compatibility-scoped candidates and unknown failures, and never changes pins. Do not upgrade Unity/BepInEx major lines simply because a feed has a larger number. Doctor build readiness needs a compatible SDK, not an installed game; inspection/testing still needs the actual game or an explicit DLL.
1b. Run `forge plan "<request>"` first: it picks the route (`docs/TASKS.md`), the documents to read and the
    frameworks that actually apply, and lists what to avoid.

2. Choose `forge.cmd new MyMod --author MyTeam --template plugin` for plain code/config or `--template stats` for the tested R2API stat-event example, `--template item` for a working common item (definition, text, stat effect), or `--template procedural` for runtime-generated geometry - shapes, props and boulders with no Unity editor, no AssetBundle and no paid tool. Open the generated source, manifest and lock files. For a **new survivor/character**, read `docs/SURVIVOR_CHECKLIST.md` (`forge guide checklist`) first: the defaults a weaker model skips and a definition of done. Then `docs/CHARACTER_PIPELINE.md` before writing code, `docs/EXTRACTION.md` before touching another game's files, `docs/RUNTIME.md` before aiming a companion or writing a timed buff, and `docs/AUDIO.md` before adding sound. Read `docs/THUNDERSTORE.md` before packing a page. Those docs are also `forge guide character`, `extraction`, `runtime`, `audio` and `thunderstore`.
3. Find types with `forge.cmd symbols CharacterBody --limit 10`, then read the API with `forge.cmd inspect RoR2.CharacterBody --outline` (signatures only, obsolete ones marked) or `--find moveSpeed`, and one body with `--member RecalculateStats` (a plain name returns every overload; an XML-doc-ID returns exactly one). Without `--outline` or `--member` the whole type comes back: CharacterBody is 278 KB. `inspect` finds the DLL by type (RoR2.dll, other game assemblies, R2API modules from the build cache or a manager profile); `--assembly <path-to-dll>` names one. Take every Addressables address from `forge.cmd assets "Mithrix" --type GameObject`: it reads the installed game's own catalog, accepts in-game names (Mithrix is `Brother`, MUL-T is `Toolbot`) and returns type and GUID. Respect the symbol result's truncation flag; refine the query instead of requesting a whole-game source dump. Inspection output remains private.
4. Use the smallest R2API module needed; align its NuGet reference, `[BepInDependency]`, and Thunderstore manifest dependency. Add an exact version, restore once, then retain `packages.lock.json` and use `forge.cmd build MyMod --locked`.
5. Run `forge.cmd audit <mod dir>`: it compares every `using R2API.<Module>` and `[BepInDependency("com.bepis.r2api.<module>")]` against the manifest, which is where the silent "plugin never loads for users" bug lives; it also fails version-field drift and audio events missing from `events.txt`, warns about `RoR2/...` asset addresses the installed game does not have, and warns on survivor gaps a solo run hides: no item display rule set, attacks without a `DamageSource`, waveOut audio that ignores the volume slider, and `LoadImage(..., false)`. Then build, inspect errors, fix the cause, `forge.cmd package MyMod` and `forge.cmd validate <zip>`. `package` now runs that audit itself and refuses to write an archive while it reports blocking findings; `--skip-audit` overrides deliberately and the result records that it was skipped. It also refuses when the manifest, README, icon or `content/` changed after the build, so rebuild before repackaging. Packaged inputs must live inside their own `projects/<Name>/` and must not be links or junctions: a link into
another mod, or out of the workspace, fails packaging. A valid ZIP still proves packaging only, never that the mod
loads. The receipt must carry `package_sha256`:
a legacy receipt is refused rather than trusted, and the fix is always to rebuild.

`forge audit` reads source through a comment/string stripper. It understands `using R2API.X;`,
`global using R2API.X;`, `using A = R2API.X.Y;`, `using static R2API.X.Y;`, `using global::R2API.X;` and
qualified `R2API.X.…` references against a known namespace/type map; unknown qualified names are ignored, not
guessed. It is a regex pass, not a C# parser — generated code, `#if` blocks and preprocessor tricks are outside
what it can see, so a clean audit is evidence of absence only for those forms. `forge release-check` compares
`VERSION`, the package version, the newest changelog heading and the HEAD tag. **Ship the DLL and any data folders under `plugins/`** (or `BepInEx/plugins/`): the Thunderstore manager empties every other top-level folder into the package root, so `assets/` beside the DLL installs as loose files and the plugin dies on a missing path. `validate` now fails such a ZIP; manual extraction hides the problem, so never treat a successful local unzip as install proof. For an update, `forge.cmd bump MyMod patch` (or minor/major/increasing X.Y.Z) backs up and aligns the four version fields, keeps the previous package as the one rollback (older archives of the same mod are deleted and reported under `pruned`) and invalidates the old build. Inspect its backup receipt, rebuild and review every runtime payload file. The tool refuses inconsistent/custom declarations instead of silently changing them.
6. For runtime testing, prepare a separate disposable r2modman profile and have the human select/import the package. The forge does not write to profiles, install mods, launch games, upload packages, or change personal agent settings. Record loader version, game build, package versions, log evidence and host/client test result.

The CLI returns one JSON object per command and is the default for every host; a failure is a JSON error with `fix`, `next` and a working example on stderr, or on stdout with `--json` (exit 1), and a wrong command line is the same with `usage` (exit 2). No MCP is started or globally registered. The optional adapter (`python forge_mcp.py`, server `forge`) exposes `forge_plan`, `forge_capabilities`, `forge_doctor`, `forge_run` (any command) and typed shortcuts plus two guide resources, only when explicitly launched for an RoR2 task. Setup uses the official SDK; never recreate MCP framing or replace ILSpy with guessed signature parsing.

## Evidence and versions

On 2026-12-03 the inspected Steam install was build `26929763`, Unity `2021.3.45f2` (build `25921972` on 2026-10-27; the Unity line did not change). These are observations, not defaults to impose on another machine. Current reference pins were selected against that installation; rerun discovery after game updates. Older boilerplates still reference Unity `2021.3.33`, older GameLibs/MMHOOK packages and floating dependencies. Do not copy their pins or preview language choices blindly.

`netstandard2.1` is the plugin target. A modern .NET SDK compiles it; the game still executes the Mono/BepInEx 5 plugin. BepInEx 6/IL2CPP templates are a different target. Publicized/stripped NuGet game references are compile-time inputs: they do not make private members accessible in the actual game. Use supported events, verified hooks, reflection/access tooling only when deliberately needed, and verify runtime access.

## Completion and recovery

Keep each mod's changelog and state current. Separate evidence into restore/build, package validation, loader startup, gameplay, multiplayer and save compatibility. An absent exception in a short log tail proves only that inspected tail. After a new load crash, restore the last working package and isolate the smallest change. Do not keep piling patches onto a failed baseline.

No API keys are needed for the normal workflow. External paid APIs and Unity editor bridges are optional, task-specific additions; confirm their host/authentication and actual callable capability before claiming they work. Never include game DLLs, decompiled source, caches, credentials or personal profiles in a distributed mod.

## Primary sources

- [R2Wiki](https://risk-of-thunder.github.io/R2Wiki/) and [assembly references](https://risk-of-thunder.github.io/R2Wiki/Mod-Creation/C%23-Programming/Assembly-References/).
- [Current Unity version](https://risk-of-thunder.github.io/R2Wiki/Mod-Creation/Unity-Version/) and [1.5.0 API migration](https://risk-of-thunder.github.io/R2Wiki/Mod-Creation/Updating-Your-Mods/Updating-Core-API-Changelog-1.5.0/).
- [R2API source](https://github.com/risk-of-thunder/R2API), [BepInEx 5 documentation](https://docs.bepinex.dev/v5.4.21/), [ILSpy](https://github.com/icsharpcode/ILSpy).
- [Thunderstore package requirements](https://wiki.thunderstore.io/mods/creating-a-package) and [official TCLI](https://github.com/thunderstore-io/thunderstore-cli).
