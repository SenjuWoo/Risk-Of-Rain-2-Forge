Read AGENTS.md; load docs/AGENT_GUIDE.md (`forge guide`) when you start a mod. Use forge.cmd as the default interface. The optional MCP adapter is disabled by default and must stay scoped to Risk of Rain 2 work.

## Agent contract (all forges)

- Every command accepts `--json` (JSON on stdout; errors are one JSON envelope on stdout, stderr stays empty, exit 2 = usage). `--version` exits 0.
- ``forge.cmd <cmd>` (forge.py)` — `capabilities` is brief by default (full dump behind its flag); `doctor` and `plan "<task>"` exist on every forge.
- MCP: native MCP server (forge.py): tools `plan` / `capabilities` / `doctor` / `run`, stdio, never auto-started.
- Conformance: this repo's `test_agent_contract.py` runs in its suite/CI.
