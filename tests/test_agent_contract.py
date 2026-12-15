"""Agent contract: the checks every forge CLI and its MCP bridge must pass.

Shared shape across forges; only BASE (how to start this CLI) differs. Runs under
unittest and pytest, standard library only.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ["forge.py"]
PYTHONPATH = []
BRIDGE = ROOT / "forge_mcp.py"


def cli(*args: str, timeout: float = 180) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    if PYTHONPATH:
        env["PYTHONPATH"] = os.pathsep.join([str(ROOT / p) for p in PYTHONPATH] + [env.get("PYTHONPATH", "")])
    return subprocess.run([sys.executable, *BASE, *args], cwd=ROOT, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)


class AgentContract(unittest.TestCase):
    def test_version_exits_zero(self):
        r = cli("--version")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"\d+\.\d+\.\d+")

    def test_capabilities_and_plan_accept_json(self):
        for args in (("capabilities", "--json"), ("plan", "make a new thing", "--json")):
            r = cli(*args)
            self.assertNotEqual(r.returncode, 2, f"{args}: usage error\n{r.stdout}\n{r.stderr}")
            json.loads(r.stdout[r.stdout.index("{") if "{" in r.stdout else 0:] or "null")

    def test_unknown_command_fails_with_usage(self):
        r = cli("no-such-command-xyz")
        self.assertNotEqual(r.returncode, 0)

    def test_json_usage_error_is_one_envelope_on_stdout(self):
        for args, command_next in ((("no-such-command-xyz", "--json"), "forge capabilities"),
                                   (("buidl", "X", "--json"), "forge build --help"),
                                   (("new", "--json"), "forge new --help")):
            r = cli(*args)
            self.assertEqual(r.returncode, 2, args)
            self.assertEqual(r.stderr, "", args)
            envelope = json.loads(r.stdout)
            for key in ("error", "fix", "next", "example"):
                self.assertTrue(envelope.get(key), (args, key, envelope))
            self.assertEqual(envelope["next"], command_next, args)

    def test_json_runtime_error_is_one_envelope_on_stdout(self):
        r = cli("build", "NoSuchProjectXyz", "--json")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stderr, "")
        envelope = json.loads(r.stdout)
        self.assertIn("NoSuchProjectXyz", envelope["error"])
        self.assertEqual(envelope["next"], "forge build --help")

    def test_without_json_errors_stay_on_stderr(self):
        # The MCP adapter and the skill read errors from stderr when --json is not passed.
        r = cli("build", "NoSuchProjectXyz")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "")
        self.assertIn("NoSuchProjectXyz", json.loads(r.stderr)["error"])

    def test_listings_stay_under_the_byte_ceiling(self):
        for args in (("capabilities",), ("doctor",), ("plan", "add a survivor with custom audio and skins"), ("--help",)):
            r = cli(*args)
            self.assertIn(r.returncode, (0, 1), args)
            self.assertLess(len(r.stdout.encode("utf-8")), 8192, args)
        self.assertTrue(json.loads(cli("capabilities", "--full").stdout)["commands"]["build"]["example"])

    def test_help_and_version_start_nothing(self):
        for args in (("--help",), ("--version",), ("build", "--help"), ("setup", "--help"), ("verify", "--help")):
            r = cli(*args, timeout=30)
            self.assertEqual(r.returncode, 0, args)
            self.assertEqual(r.stderr, "", args)

    def test_mcp_bridge_is_shipped_while_documented(self):
        # AGENTS.md documents the bridge, so a missing forge_mcp.py is a failure, never a skip.
        self.assertIn("forge_mcp.py", (ROOT / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertTrue(BRIDGE.is_file(), "AGENTS.md documents forge_mcp.py but it is missing")

    def test_mcp_bridge_stdio_handshake(self):
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
                 "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "x_capabilities", "arguments": {}}},
                {"jsonrpc": "2.0", "id": 4, "method": "no/such"}]
        feed = "".join(json.dumps(m) + "\n" for m in msgs)
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT / x) for x in PYTHONPATH] + [os.environ.get("PYTHONPATH", "")]))
        r = subprocess.run([sys.executable, str(BRIDGE)], input=feed, capture_output=True, text=True,
                           encoding="utf-8", timeout=240, cwd=ROOT, env=env)
        replies = {m["id"]: m for m in map(json.loads, r.stdout.splitlines())}
        init = replies[1]["result"]
        self.assertEqual(init["protocolVersion"], "2025-06-18")
        tid = init["serverInfo"]["name"]
        names = [t["name"] for t in replies[2]["result"]["tools"]]
        for k in ("plan", "capabilities", "doctor", "run"):  # a richer server may add tools; these four are the contract
            self.assertIn(f"{tid}_{k}", names)
        # A wrong prefix is refused, not guessed. The official SDK (mcp 2.3.0) answers an unknown tool with an
        # isError result instead of a JSON-RPC error; both are refusals and neither runs a tool.
        wrong = replies[3]
        self.assertTrue("error" in wrong or wrong.get("result", {}).get("isError") is True, wrong)
        self.assertNotIn("structuredContent", wrong.get("result", {}), wrong)
        self.assertEqual(replies[4]["error"]["code"], -32601)
        # The official SDK (mcp 2.3.0) answers a tools/call sent before `initialize` with -32602, as the
        # 2025-06-18 lifecycle requires, so the single-call check opens the session first.
        call = [msgs[0], msgs[1],
                {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": f"{tid}_capabilities", "arguments": {}}}]
        r = subprocess.run([sys.executable, str(BRIDGE)], input="".join(json.dumps(m) + "\n" for m in call),
                           capture_output=True, text=True, encoding="utf-8", timeout=240, cwd=ROOT, env=env)
        res = {m["id"]: m for m in map(json.loads, r.stdout.splitlines())}[5]["result"]
        self.assertFalse(res["isError"], res)
        self.assertTrue(res["structuredContent"]["commands"])


if __name__ == "__main__":
    unittest.main()
