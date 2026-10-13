# Installation and use

Requires Python 3.11+ and SQLite FTS5 trigram, with no runtime pip dependencies.
Run in the source checkout or install using `python -m pip install .` in your chosen
environment. Do not silently alter an existing agent host's environment.

```sh
python -m agentsearch --config state/demo.json --db state/demo.sqlite3 config --root ./examples/demo
python -m agentsearch --config state/demo.json --db state/demo.sqlite3 index
python skills/agentsearch/python_example.py --db state/demo.sqlite3 --query checkpoint
python skills/agentsearch/mcp_example.py --db state/demo.sqlite3
```

For MCP, configure an explicit Python executable with arguments
`-m agentsearch --config ABS_CONFIG --db ABS_DB mcp`. Use the checkout as cwd if not
installed. Each client owns its own stdio subprocess/connection. The finite example
initializes, lists five tools, reads status and closes its child. No network listener
or automatic host-setting modification occurs.

For Python hosts implementing `ctx.register_tool`, use
[generic registration](../../docs/HOST_INTEGRATION.md). Default names have the
`agentsearch_` prefix; standalone names remain unchanged. The host supplies the
accepted project and policy. A copied skill alone does not grant filesystem access.

## Troubleshooting

- No index: configure explicit roots and run the operator index command.
- Scope mismatch: use the current accepted project's index, not another project's.
- `complete=false`: inspect warnings and narrow scope or request authorized refresh.
- Changed hash: read current evidence; do not reuse an old quote silently.
- SQLite BUSY: preserve the error and stop duplicate writers before a later attempt.
- Windows interpreter: use `-PythonExecutable C:/path/python.exe` or `AGENTSEARCH_PYTHON`.
- Corruption: preserve the database and rebuild at a new path, then run `check`.
- Keep cached text private. Local stdio is not an authenticated remote API.

Point-in-time hashes do not grade answers, approve lessons or certify a sandbox.
