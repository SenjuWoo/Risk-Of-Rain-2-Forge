"""Small JSON CLI shared by human launchers and MCP tools.

Every command prints one JSON object on stdout (compact when stdout is not a terminal) and leaves stderr empty.
A failure prints one JSON error envelope (`error`, `fix`, `next`, a working `example`) on stderr, or on stdout
with stderr empty when `--json` is passed; --debug adds a traceback on stderr. Exit codes: 0 done, 1 the operation
failed or reported `valid`/`complete` false, 2 the command line itself was wrong. No command installs mods or
publishes to a remote service.

Operation modules are imported inside the branch that needs them: `--help` and usage errors never load the core.
"""
import argparse
import difflib
import json
import sys

from . import __version__

EXIT_CODES = {"0": "done", "1": "the operation failed, or reported valid/complete false",
              "2": "the command line was wrong; the error carries usage and a working example"}

# One working call per command. Shown only on request (`capabilities --examples`) and attached to every
# error, so a failed call always comes back with the right shape to copy — without printing worked toy
# calls into every default listing (context rot: default-seen examples anchor the next task).
EXAMPLES = {
    "plan": 'forge plan "add a lunar item that doubles attack speed"',
    "doctor": "forge doctor",
    "capabilities": "forge capabilities",
    "verify": "forge verify --quick",
    "updates": "forge updates",
    "setup": "forge setup",
    "new": "forge new MyMod --author MyTeam --template plugin",
    "build": "forge build MyMod --locked",
    "symbols": "forge symbols CharacterBody --limit 10",
    "bump": "forge bump MyMod patch",
    "inspect": "forge inspect RoR2.CharacterBody --outline --find moveSpeed",
    "assets": 'forge assets "Mithrix" --type GameObject',
    "package": "forge package MyMod",
    "validate": "forge validate artifacts/MyTeam-MyMod-1.0.0.zip",
    "release-check": "forge release-check --mode prerelease",
    "audit": "forge audit projects/MyMod",
    "logs": "forge logs --lines 200",
    "lookup": "forge lookup RiskofThunder R2API_Items",
    "guide": "forge guide runtime",
}


class UsageError(Exception):
    def __init__(self, message: str, usage: str, command: str | None):
        super().__init__(message)
        self.usage, self.command = usage, command


class Parser(argparse.ArgumentParser):
    """argparse that reports a bad command line as data instead of printing prose and exiting."""

    def error(self, message):
        words = self.prog.split()
        raise UsageError(message, self.format_usage().strip(), words[-1] if len(words) > 1 else None)


def parser() -> argparse.ArgumentParser:
    result = Parser(prog="forge", description="Agent-first Risk of Rain 2 Forge; JSON output, local source only.")
    result.add_argument("--debug", action="store_true", help="Include a diagnostic traceback on stderr")
    result.add_argument("--version", action="store_true", help="Print the forge version as JSON and exit")
    commands = result.add_subparsers(dest="command")
    plan = commands.add_parser("plan", help="Classify a mod request and list only the guidance it needs")
    plan.add_argument("request", nargs="+", help="Plain-language description of the mod to build")
    doctor = commands.add_parser("doctor", help="Health by cause (toolchain, game discovery, own payload, installed skill copies), each problem with its fix")
    doctor.add_argument("--full", action="store_true",
                        help="Add every profile's package manifests and the searched game folders (off by default)")
    caps = commands.add_parser("capabilities", help="Every command, argument, exit code and guide topic in this version (--examples adds one working call per command)")
    caps.add_argument("--examples", action="store_true", help="Add one working call per command (off by default)")
    caps.add_argument("--full", action="store_true", help="Everything this listing has (today: the same as --examples)")
    verify = commands.add_parser("verify", help="Run every check and end with a failures list (check, file, cause)")
    verify.add_argument("--quick", action="store_true",
                        help="Seconds, for iterating: skips the unit tests and the real template builds, and says so")
    commands.add_parser("updates", help="Check official package feeds on demand without changing pins or installing updates")
    setup = commands.add_parser("setup", help="Install pinned tools locally, reusing existing Python/.NET")
    setup.add_argument("--offline", action="store_true", help="Use only tools/cache; no network")
    new = commands.add_parser("new", help="Create an owned mod in projects/NAME as its own Git repository")
    new.add_argument("name", help="Letters, digits, underscores; starts with a letter")
    new.add_argument("--author", required=True, help="Thunderstore team name")
    new.add_argument("--template", choices=["plugin", "stats", "item", "procedural"], default="plugin")
    new.add_argument("--description", default="A Risk of Rain 2 mod.")
    new.add_argument("--no-git", action="store_true", help="Do not create a Git repository for the project")
    build = commands.add_parser("build", help="Restore pinned references and compile; never deploy")
    build.add_argument("name")
    build.add_argument("--locked", action="store_true", help="Require an unchanged existing packages.lock.json")
    build.add_argument("--offline", action="store_true", help="Use only the locally restored NuGet package cache")
    symbols = commands.add_parser("symbols", help="Find exact type names without decompiling an entire assembly")
    symbols.add_argument("query")
    symbols.add_argument("--assembly", help="Path to a managed DLL (default: the installed RoR2.dll)")
    symbols.add_argument("--limit", type=int, default=20)
    bump = commands.add_parser("bump", help="Back up and update a mod's version fields together; keeps one rollback")
    bump.add_argument("name")
    bump.add_argument("target", help="patch, minor, major, or an explicit increasing X.Y.Z")
    inspect = commands.add_parser("inspect", help="Decompile one exact type with official ILSpy")
    inspect.add_argument("type_name")
    inspect.add_argument("--assembly", help="Path to a managed DLL (default: found by type: RoR2.dll, other game DLLs, R2API modules)")
    inspect.add_argument("--member", help="Only this member: a plain name (every overload) or an exact XML member ID")
    inspect.add_argument("--outline", action="store_true",
                         help="Member signatures only, no bodies; whole types run to hundreds of KB")
    inspect.add_argument("--find", help="With the outline: only signatures containing this text, private ones included")
    assets = commands.add_parser("assets", help="Find exact Addressables addresses, types and GUIDs in the installed game; takes in-game names too")
    assets.add_argument("query", nargs="+", help="Part of an address, or an English in-game name (Mithrix, Soldier's Syringe)")
    assets.add_argument("--type", dest="kind", help="Only this asset type, e.g. GameObject, SkinDef, ItemDef, Material")
    assets.add_argument("--limit", type=int, default=20)
    package = commands.add_parser("package", help="Package only this mod's own DLL and package metadata; keeps one rollback")
    package.add_argument("name")
    package.add_argument("--skip-audit", action="store_true",
                         help="Package even if the project audit reports blocking findings (recorded in the result)")
    package.add_argument("--keep-all", action="store_true",
                         help="Do not delete this mod's release archives older than the previous one")
    validate = commands.add_parser("validate", help="Inspect a Thunderstore ZIP without extracting it")
    validate.add_argument("archive")
    release = commands.add_parser("release-check", help="Compare VERSION, package version, changelog heading and HEAD tag")
    release.add_argument("--mode", choices=["prerelease", "release"], default="prerelease",
                         help="prerelease: tag optional (PR/main). release: tag required and assets verified")
    release.add_argument("--assets", help="Folder holding SHA256SUMS and BUILD-RECEIPT.json to verify")
    release.add_argument("--require-verified", action="store_true",
                         help="Fail unless the tag, the published bytes and independent CI evidence all verify")
    audit = commands.add_parser("audit", help="Cross-check R2API usage and BepInDependency GUIDs against the manifest")
    audit.add_argument("project", help="Path to a mod directory (any layout, inside or outside projects/)")
    audit.add_argument("--findings-limit", type=int, default=12,
                       help="How many per-frame findings to return (default 12; the total is always reported)")
    logs = commands.add_parser("logs", help="Read and triage a profile log (latest log by default)")
    logs.add_argument("--path")
    logs.add_argument("--lines", type=int, default=250)
    lookup = commands.add_parser("lookup", help="Read authoritative Thunderstore package metadata")
    lookup.add_argument("namespace")
    lookup.add_argument("name")
    lookup.add_argument("--version")
    guide = commands.add_parser("guide", help="Read the agent workflow or a modding recipe")
    guide.add_argument("topic", nargs="?", default="overview")
    return result


def capabilities(examples: bool = False) -> dict:
    """What this version can do, read from the parser that runs it: a listing that cannot drift from the code."""
    from .core import GUIDE_TOPICS, TEMPLATES
    actions = next(action for action in parser()._actions if isinstance(action, argparse._SubParsersAction))
    summaries = {choice.dest: choice.help for choice in actions._choices_actions}
    commands = {}
    for name, sub in actions.choices.items():
        arguments = []
        for action in sub._actions:
            if isinstance(action, argparse._HelpAction):
                continue
            entry = {"name": action.option_strings[0] if action.option_strings else action.dest,
                     "required": action.required if action.option_strings else action.nargs not in ("?", "*")}
            if action.choices:
                entry["choices"] = list(action.choices)
            if action.default not in (None, False) and action.default != argparse.SUPPRESS:
                entry["default"] = action.default
            if action.help:
                entry["help"] = action.help
            arguments.append(entry)
        entry = {"summary": summaries.get(name), "arguments": arguments}
        if examples:
            entry["example"] = EXAMPLES[name]
        commands[name] = entry
    return {"forge": __version__, "commands": commands, "exit_codes": EXIT_CODES,
            "output": "one JSON object on stdout; on failure one JSON error (error, fix, next, example) on stderr, "
                      "or on stdout with stderr empty under --json",
            "guide_topics": dict(GUIDE_TOPICS), "templates": list(TEMPLATES),
            "mcp": "opt-in, never started automatically: `python forge_mcp.py` (stdio, server `forge`); tools "
                   "forge_plan, forge_capabilities, forge_doctor, forge_run (any command) and forge_new, forge_build, "
                   "forge_inspect, forge_assets, forge_package, forge_validate, forge_logs, forge_lookup",
            "evidence_tiers": {"compile": "build", "package": "package + validate", "load": "not performed by the forge",
                               "gameplay": "not performed by the forge", "multiplayer": "not performed by the forge"}}


def _dumps(value) -> str:
    """Indented for a person at a terminal, compact for a pipe (what an agent reads)."""
    try:
        interactive = sys.stdout.isatty()
    except (AttributeError, ValueError):
        interactive = False
    return json.dumps(value, ensure_ascii=True, indent=2 if interactive else None,
                      separators=None if interactive else (",", ":"))


def _fail(payload: dict, code: int, json_mode: bool = False) -> int:
    # Without --json the error goes to stderr (the MCP adapter and the skill read it there); with --json the
    # envelope is the only output, on stdout, and stderr stays empty.
    print(_dumps(payload), file=sys.stdout if json_mode else sys.stderr)
    return code


def _usage_next(error: "UsageError", argv: list[str]) -> tuple[str, str]:
    """`fix` and `next` for a bad command line: the exact command to run next, naming a subcommand."""
    if error.command:
        return f"call it as: {error.usage}", f"forge {error.command} --help"
    words = [word for word in argv if not word.startswith("-")]
    known = list(EXAMPLES)
    if words and words[0] not in known:
        close = difflib.get_close_matches(words[0], known, n=1, cutoff=0.5)
        if close:
            return f"`{words[0]}` is not a command; did you mean `{close[0]}`?", f"forge {close[0]} --help"
        return f"`{words[0]}` is not a command; pick one from the capabilities listing", "forge capabilities"
    return "name a command first, e.g. `forge doctor`", "forge doctor"


def _run(args) -> dict:
    command = args.command
    if command == "plan":
        from .tasks import plan
        return plan(" ".join(args.request))
    if command == "capabilities":
        return capabilities(examples=args.examples or args.full)
    if command == "setup":
        from .toolchain import setup
        return setup(offline=args.offline)
    if command == "updates":
        from .updates import check_updates
        return check_updates()
    if command == "verify":
        from .verify import verify
        return verify(quick=args.quick)
    if command == "bump":
        from .project_ops import bump
        return bump(args.name, args.target)
    from . import core
    if command == "doctor":
        return core.doctor(full=args.full)
    if command == "new":
        return core.new_mod(args.name, args.author, args.template, args.description, git=not args.no_git)
    if command == "build":
        return core.build(args.name, args.locked, args.offline)
    if command == "inspect":
        if args.outline or args.find:
            if args.member:
                raise ValueError("Use --member for one body or --outline/--find for signatures, not both.")
            return core.outline(args.type_name, args.assembly, args.find)
        return core.inspect(args.type_name, args.assembly, args.member)
    if command == "assets":
        from .assets import search
        return search(" ".join(args.query), args.kind, args.limit)
    if command == "symbols":
        return core.symbols(args.query, args.assembly, args.limit)
    if command == "package":
        return core.package_mod(args.name, skip_audit=args.skip_audit, keep_all=args.keep_all)
    if command == "release-check":
        return core.release_check(args.mode, args.assets, args.require_verified)
    if command == "audit":
        return core.audit_project(args.project, args.findings_limit)
    if command == "validate":
        return core.validate(args.archive)
    if command == "logs":
        return core.logs(args.path, args.lines)
    if command == "lookup":
        return core.lookup(args.namespace, args.name, args.version)
    return core.guide(args.topic)


def main(argv=None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    json_mode = "--json" in raw
    # Output is always JSON; --json is accepted on every command and moves error envelopes to stdout.
    argv = [x for x in raw if x != "--json"]
    try:
        root = parser()
        args, extra = root.parse_known_args(argv)
        if extra:
            # argparse reports leftovers from the root parser; answer with the usage of the command being called.
            subparsers = next(a for a in root._actions if isinstance(a, argparse._SubParsersAction)).choices
            raise UsageError(f"unrecognized arguments: {' '.join(extra)}",
                             subparsers.get(args.command, root).format_usage().strip(), args.command)
        if args.version:
            print(_dumps({"forge": __version__}))
            return 0
        if not args.command:
            raise UsageError("a command is required", parser().format_usage().strip(), None)
    except UsageError as error:
        fix, following = _usage_next(error, argv)
        return _fail({"error": str(error), "command": error.command, "type": "UsageError", "usage": error.usage,
                      "fix": fix, "next": following, "example": EXAMPLES.get(error.command, EXAMPLES["doctor"]),
                      "help": f"forge {error.command} --help" if error.command else "forge capabilities"}, 2, json_mode)
    try:
        value = _run(args)
        print(_dumps(value))
        return 1 if value.get("valid") is False or value.get("complete") is False else 0
    except Exception as exc:
        code = _fail({"error": str(exc), "command": args.command, "type": type(exc).__name__,
                      "fix": f"correct the call; `example` is a working one and `forge {args.command} --help` lists every option",
                      "next": f"forge {args.command} --help", "example": EXAMPLES[args.command],
                      "help": f"forge {args.command} --help"}, 1, json_mode)
        if args.debug:
            import traceback
            traceback.print_exc(file=sys.stderr)
        return code
