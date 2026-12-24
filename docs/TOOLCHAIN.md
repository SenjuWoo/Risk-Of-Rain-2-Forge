# Toolchain and recovery

Types, asset addresses and builds verified on 2026-12-22 against local Steam build 27247517, Unity 2021.3.45f2; the last load in the game was on build 26929763 (2026-12-03). Discovery is read-only; these observations are not promises about a future game patch.

| Component | Pin | Role |
|---|---|---|
| Python | Existing 3.14.10 here; CLI needs 3.11+ | Dependency-free CLI and local MCP environment |
| .NET SDK | 11.0.100 selected here (10.0.x in CI); setup needs 10+, the templates build with 8+ | netstandard2.1 compiler and official tools |
| ILSpy / ilspycmd | 11.3.0.10298 | Exact type/member decompilation |
| Thunderstore CLI / tcli | 0.2.4 | Official optional advanced packaging/publishing tooling; forge never invokes upload |
| MCP Python SDK | 2.4.1 | Optional stdio adapter; never loaded by CLI-only operations |
| BepInEx.Core | 5.4.21 | BepInEx 5 compile reference |
| RiskOfRain2.GameLibs | 1.5.0-r.1 | Publicized/stripped compile references |
| UnityEngine.Modules | 2021.3.45 | Compile references matching observed runtime family |
| R2API modules | RecalculateStats 1.7.0 (stats, item), Items 1.0.8 and Language 1.1.0 (item) | Stat event, item registration and text; transitive GameLibs/MMHOOK versions recorded by NuGet lock |
| Thunderstore minimums | bbepis-BepInExPack 5.4.2122, RiskofThunder-RoR2BepInExPack 1.50.1; stats adds R2API_RecalculateStats 1.7.0 and HookGenPatcher 1.2.9; item adds R2API_Items 1.0.8 and R2API_Language 1.1.0 to those | Written into every new mod's manifest |

NuGet sources are nuget.org and the BepInEx feed (`https://nuget.bepinex.dev/v3/index.json`). References are exact ranges; transitive resolutions live in each mod's `src/packages.lock.json`. Do not replace these with floating versions. Use only the R2API modules a mod needs. Pinned runtime package IDs are in each mod's manifest; the two package/version namespaces are different.

`tools/toolchain-receipt.json` records source URLs, versions, installed paths, smoke results and downloaded SHA256 digests. `tools/cache/python-requirements.lock` pins all Python wheels by version/hash. `tools/cache/wheels` and `tools/cache/nuget` retain the setup payload. Reference packages restore into `tools/cache/packages`; caches never become runtime ZIP content.

The hashes record bytes received over HTTPS from official package feeds; they are not an independently published vendor signature. NuGet/PyPI license metadata and the retained package license files remain authoritative. No personal NuGet sources, keys or provider configurations are copied into the forge.

`forge setup` is idempotent and detects conflicting local tool versions. It reuses the shared Python and .NET; no second interpreter, global tool, editor bridge, service or machine-wide MCP registration is installed. The launcher avoids this machine's inaccessible WindowsApps Python alias by probing a real executable. Dotnet cache/home/temp locations are scoped locally, telemetry/certificate generation are disabled for setup/build subprocesses. An initial direct dotnet provisioning command created an untrusted ASP.NET development certificate before that prevention was added; it was not trusted or used by the forge.

Offline setup has been tested from a fresh isolated root using the retained tool archives/wheels. Those caches match this Windows x64/Python build; another platform needs its own initial online setup. Offline mod builds require references to have been restored previously; template defaults are cached here. An added package needs one online restore before it can build offline.

The stats and item templates' transitive MMHOOK.RoR2 2026.10.8 package declares a .NET Framework asset, so NuGet reports NU1701 when referenced by netstandard2.1. The build succeeds; warnings remain visible in build logs/JSON receipts. This is not silently suppressed and runtime compatibility still needs a game session.

After game/tool updates: run doctor, inspect relevant changed APIs, resolve and deliberately update exact pins, restore a lock, build, package, then repeat runtime testing. Never replace a known-good release artifact with different bytes. Preserve old receipts/packages for rollback. Delete/reinstall only owned tool outputs if repair is needed; keep projects, lock files and artifacts.

## On-demand freshness and recovery (1.2.0 WIP)

`forge updates` reads official NuGet/PyPI/Thunderstore metadata without applying changes. Since 1.16.1 it also covers the pins `forge new` writes into every mod: the templates' R2API NuGet references and each Thunderstore dependency (`TEMPLATE_REFERENCES`, `SCAFFOLD_DEPENDENCIES` and `TEMPLATE_DEPENDENCIES` in `ror2forge/core.py`). For those it checks that the pinned version is still served and reports the latest; a Thunderstore pin is a minimum, so `update_available` is information, not a reason to change it. It discovers the BepInEx PackageBaseAddress from the configured official service index, orders version lists numerically, retains GameLibs r.N revisions, and keeps Unity/BepInEx reference candidates in their pinned line/generation. Unknown or unsupported metadata stays unknown and exits nonzero. A newer candidate is not proof of game or editor compatibility.

On 2026-12-23 the MCP Python SDK moved from 2.4.0 to 2.4.1 (on stdio only the log setup changed: messages are cut at 4,096 characters; the private stream helpers the bridge uses are untouched); online setup re-locked the wheels, and the stdio handshake and the agent-contract conformance test ran on it. On 2026-12-18 it moved from 2.3.0 to 2.4.0 (requires Python 3.11+, compact JSON text, no generated schema titles); online setup re-locked the wheels, and the stdio handshake, the agent-contract conformance test and `forge verify` ran on it before the pin changed. On 2026-12-17 `ilspycmd` moved from 11.2.0.10050 to 11.3.0.10298 (a security-fix release with the command-line contract pinned upstream); setup, `inspect` and `forge verify` ran on it before the pin changed. On 2026-12-03 all eleven reported pins were current, after the scaffold's `RoR2BepInExPack` minimum moved to 1.50.1 with in-game load evidence (a scaffold-built survivor loaded, registered and spawned under 1.50.1 on build 26929763). On 2026-11-15 the report covered eleven pins; all were current except `RiskofThunder-RoR2BepInExPack` (pin 1.49.0, latest 1.50.0), deliberately left as a minimum. The 2026-10-29 live audit found all six then-tracked pins current: ILSpy 11.2.0.10050, TCLI 0.2.4, MCP 2.3.0, BepInEx.Core 5.4.21, GameLibs 1.5.0-r.1 and Unity modules 2021.3.45. The current [R2Wiki Unity guidance](https://risk-of-thunder.github.io/R2Wiki/Mod-Creation/Unity-Version/) also agrees with the observed 2021.3.45f2 runtime. No pin was changed merely to increase a version number.

When the desired MCP pin changes, online setup downloads into a fresh staging cache and creates a hash lock before swapping the retained cache. Prior wheels/lock remain in tools/cache/backups; failed downloads or cache swaps preserve/restore them. A stale/missing offline lock fails before changing the working environment/tools. Healthy Python+pip is reused rather than recreating the environment. Pip's cache is scoped to tools/cache/pip. Pip installation itself is not a transaction for the entire environment; an installation failure can still require repair. Exact pin-changing download/failure cases are tested with fixtures rather than installing an unrequested SDK release.

Expansion priorities are rows in `PLAN.md`: runtime and host/client proof, verified content templates, then a matching editor import/bundle workflow. These remain separately scoped work rather than silently adding large editors or global bridges.
