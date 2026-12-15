# Decisions

Policy choices and the reason for each. A choice here is changed by replacing its entry, not by working around it.

## Interface

- **CLI first, MCP opt-in.** Every capability is a `forge` command that prints one JSON object. The MCP adapter
  (`forge_mcp.py`, server `forge`) is a thin wrapper: the fleet's `plan` / `capabilities` / `doctor` / `run` tools
  plus typed shortcuts, never started or registered automatically. `forge_run` takes an argument list, never a
  shell string. Reason: a tool that needs a running server to answer `doctor` is unusable in a fresh session.
- **The adapter answers every request it received before stdin closed** (1.18.0). The SDK alone cancels handlers
  still running at end of input, so a piped client lost its last answers.
- **`--json` moves error envelopes to stdout** (1.18.0). Without it errors stay on stderr, which the MCP adapter
  and older callers read; with it stdout is the only stream and stderr stays empty.
- **Default listings stay under 8 KB.** `doctor` counts profile packages and drops the searched-folder list unless
  `--full`; `capabilities` hides examples unless `--examples`/`--full`. A test holds the ceiling.
- **Exit codes are three values.** 0 done; 1 the operation failed or reported `valid`/`complete` false; 2 the command
  line was wrong. Usage errors are JSON like every other error (1.17.0). Reason: an agent branches on the code and
  parses the body; prose usage text gives it nothing to act on.
- **Errors carry a working example.** `cli.EXAMPLES` holds one call per command; it feeds `capabilities` and every
  error, and a test parses each example with the real parser.
- **`capabilities` is generated from the parser**, and `verify` fails a document that names a command or guide topic
  the parser does not have. Reason: hand-kept command lists drift.

## Health and gates

- **`doctor` fails only for toolchain or payload problems.** A missing game is reported under `checks.discovery` with
  its fix and the folders searched, but exits 0, because builds and packaging need no game. A *configured* game or
  profile path that is wrong does fail: the owner asked for it explicitly.
- **`verify` is the one gate.** CI runs `forge verify`; a maintainer runs the same command. `--quick` skips the unit
  tests and the real template builds and lists them under `skipped`. Since 1.18.0 the tests and the template builds
  run side by side (independent subprocesses, separate folders); the assembly reader is built once first.
- **Installed skill copies are checked by content hash**, never by a version stamp; a drifted copy is a doctor
  warning, not a failure.
- **Evidence tiers stay separate.** The forge exercises compile and package. Loader startup, gameplay and
  multiplayer are never claimed by a command; `runtime_verified` is always false in its output.

## Projects made with the forge

- **Current release plus one rollback.** `package` deletes this mod's own archives older than the previous version
  (`--keep-all` opts out); `bump` keeps its newest backup and the one before. Both report what they removed.
  Reason: two shipped survivors had accumulated nine and ten archives, about 0.9 GB.
- **A new project is its own Git repository** with one first commit (`--no-git` opts out). `package` tags `vX.Y.Z`
  only when the tree is clean and otherwise says what to commit. Nothing is committed on the user's behalf after
  the scaffold. Reason: an automatic commit would sweep up unrelated work in progress.
- **The scaffold disables the SDK's source-revision stamp.** With a repository present the SDK writes the commit
  hash into the DLL; the same source would then build to different bytes after every commit, breaking the
  build-twice-identical check.
- **Digests are location independent.** `source_digest` and `package_digest` hash paths relative to the project,
  and exclude folders by position (`content/`, `build/`, `.git/`, `src/bin`, `src/obj`), never by name alone.
  Receipts written before 1.17.0 do not match the new digest: rebuild once.

## Dependencies

- **Pins move through a gate, never because a number is higher.** `forge updates` reports; a person changes
  `PINS`, `SCAFFOLD_DEPENDENCIES`, `STATS_*` or `DOTNET_TOOLS`, then runs `forge verify`.
- **Thunderstore dependencies are minimums.** Managers install the newest version anyway, so a scaffold minimum is
  raised only with load evidence. `RoR2BepInExPack` 1.50.1 (1.17.0): a scaffold-built survivor loaded, registered
  and spawned in game under 1.50.1 on Steam build 26929763; its changelog lists no breaking change.
- **`netstandard2.1`, BepInEx 5, MMHOOK/HookGenPatcher** remain the target. Checked 2026-12-03: BepInEx 6 is still
  bleeding edge, the R2Wiki still documents MonoMod hooks through MMHOOK, and no newer GameLibs or Unity reference
  line exists.
- **The assembly reader targets the SDK that builds it** (`net$(BundledNETCoreAppTargetFrameworkVersion)`, roll
  forward to the latest major). A fixed `net8.0` needed a runtime or reference-pack download that a machine with
  only a newer SDK does not have. When the reader cannot start, the audit reports it `unavailable` and packaging
  continues; only a file the reader itself refuses is an error.
- **`tcli` stays installed and unused.** It is the documented optional publishing tool; the forge never uploads.

## Releases

- Source kit only: `git archive` of the tag, built twice to identical bytes, with `SHA256SUMS` and
  `BUILD-RECEIPT.json`. No binaries ship, so there is no SBOM. `release-check --require-verified` re-verifies the
  downloaded bytes and reads CI for the exact commit.
