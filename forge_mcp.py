"""Opt-in stdio MCP bridge for the Risk of Rain 2 Forge. Nothing starts or registers it automatically.

    python forge_mcp.py          (or mcp.ps1)

Server `forge`, tools forge_plan / forge_capabilities / forge_doctor / forge_run plus typed shortcuts for the mod
loop; see ror2forge/mcp_server.py. It needs the official MCP SDK from the forge's own .venv (`forge setup`); when
started with another Python it re-runs itself under that .venv.
"""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def _venv_python() -> Path | None:
    for candidate in (ROOT / ".venv" / "Scripts" / "python.exe", ROOT / ".venv" / "bin" / "python"):
        if candidate.is_file():
            return candidate
    return None


if __name__ == "__main__":
    if importlib.util.find_spec("mcp") is None:
        venv = _venv_python()
        if venv is not None and Path(sys.executable).resolve() != venv.resolve():
            raise SystemExit(subprocess.call([str(venv), str(Path(__file__).resolve()), *sys.argv[1:]], cwd=ROOT))
        print(json.dumps({"error": "the MCP SDK is not installed for this Python", "fix": "run `forge setup`",
                          "next": "forge setup"}), file=sys.stderr)
        raise SystemExit(1)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from ror2forge.mcp_server import main
    main()
