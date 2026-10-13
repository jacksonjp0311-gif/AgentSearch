![AgentSearch — persistent local retrieval](assets/banner.svg)

# AgentSearch

### Give your agents a sharper view of local files.

**Find the file. Read the source. Check the evidence.**

[![Windows and Linux CI](https://github.com/jacksonjp0311-gif/AgentSearch/actions/workflows/test.yml/badge.svg)](https://github.com/jacksonjp0311-gif/AgentSearch/actions/workflows/test.yml)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB)
![License: MIT](https://img.shields.io/badge/License-MIT-00A67E)

AgentSearch is persistent local file and literal-text retrieval for any tool-calling
agent. Point it at authorized folders and expose five small tools through Python,
JSONL or MCP. Results carry source hashes, bounded excerpts and explicit coverage
limits, so your agent can distinguish a useful finding from an incomplete search.

**Local by default. No model, embeddings, remote service or runtime pip dependencies.**
The package never edits source files or executes retrieved instructions.

[Quick start](#quick-start) · [Five tools](#five-tools) · [Integration](#connect-your-agent) · [Metrics](#measure-what-happens) · [Evidence](#tested-and-measured)

## Quick start

Requires **Python 3.11+** with SQLite FTS5 trigram support. Clone the source package
and try the included demo before granting access to your own project:

```sh
git clone https://github.com/jacksonjp0311-gif/AgentSearch.git
cd AgentSearch
python -m agentsearch --config state/demo.json --db state/demo.sqlite3 config --root ./examples/demo
python -m agentsearch --config state/demo.json --db state/demo.sqlite3 index
python -m agentsearch --config state/demo.json --db state/demo.sqlite3 search checkpoint --limit 5
python -m agentsearch --config state/demo.json --db state/demo.sqlite3 grep checkpoint_version --ext py --fresh
python skills/agentsearch/python_example.py --db state/demo.sqlite3 --query checkpoint
```

To use it from another Python environment, run `python -m pip install .` in this
checkout. The distribution is named `agentsearch-local`; its import is `agentsearch`.
Use explicit config/database paths in a private state directory. The commands
above scan only the included demo and create rebuildable derived state.

Windows also has a single launcher:

```powershell
.\AgentSearch.ps1 -Action Setup -Root 'C:\Projects\my-project'
.\AgentSearch.ps1 -Action Index
.\AgentSearch.ps1 -Action Search -Query 'checkpoint'
```

Select an interpreter with `-PythonExecutable C:/path/to/python.exe` if needed.
Linux and macOS use the Python CLI; current macOS execution is not verified.

## Five tools

| Tool | What your agent gets |
|---|---|
| `file_search` | Ranked filename/path candidates, with typo fallback |
| `content_search` | Literal text matches, line locations and file hashes |
| `read_file` | A bounded excerpt within approved roots |
| `verify_evidence` | Fresh whole-file SHA-256 comparison |
| `index_status` | Authorized roots, coverage, generation and freshness |

Paths used for reads and scopes are absolute. Unknown fields and type coercions
are rejected. Search syntax is literal text; extension and scope are separate
arguments. There is no shell tool, source-write tool or regex mini-language.

**Example:** instead of answering from a filename, find `checkpoint.py`, read the
relevant lines and retain `content_sha256`. Before reusing that evidence, compare
the digest with `verify_evidence`. A changed digest means the source changed; a
matching digest does not prove the agent's interpretation is correct.

## Connect your agent

### Python

```python
from agentsearch import SearchEngine
from agentsearch.adapter import AgentSearchAdapter

with SearchEngine("state/demo.sqlite3") as engine:
    tools = AgentSearchAdapter(engine)
    print(tools.dispatch("index_status", {}))
    result = tools.dispatch("content_search", {
        "pattern": "checkpoint_version", "ext": "py", "limit": 8,
    })
    print(result)  # Inspect ok, complete, warnings and index metadata.
```

Register `tools.tools()` for MCP-style schemas or `tools.function_tools()` for
function-calling schemas. Use one engine connection per worker/thread.

### MCP or JSONL

```sh
python -m agentsearch --config state/demo.json --db state/demo.sqlite3 mcp
python -m agentsearch --config state/demo.json --db state/demo.sqlite3 stdio
```

For MCP, your host starts the subprocess and initializes a tools-only stdio session.
Use absolute config/database paths in host settings. No network listener is
installed. Supported declared protocol versions are `2025-11-25` and `2025-06-18`;
this is a minimal sequential implementation, not complete MCP certification.

JSONL accepts one object per line:

```json
{"id":"find-1","op":"search","query":"checkpoint","limit":5}
{"id":"text-1","op":"grep","pattern":"checkpoint_version","ext":"py"}
{"id":"status-1","op":"status"}
```

A reusable [agent skill](skills/agentsearch/SKILL.md), runnable examples and
[generic host registration](docs/HOST_INTEGRATION.md) are included. Host registration
can bind one accepted project, private directory exclusions, custom names and
operator-managed refresh. Importing it does not install a plugin or start work.

## Measure what happens

RC5 adds **opt-in, bounded operational metrics** for generic host registration.
Only five retrieval tools are exposed to the model. The host reads metrics through
`agentsearch.metrics.MetricsStore.report()`; it is not a sixth model-facing tool.

Counters include calls, failures/refusals, partial results, unavailable coverage,
evidence matches/mismatches, result size and observed latency. Retention is at most
10,000 calls; reports use at most 2,000. Reports do not add calls. No queries,
source paths, source text, answers, run IDs or credentials are stored. Storage
failure preserves the retrieval result and reports `metrics_recorded=false`.

These measurements describe retrieval operations. They do not measure intelligence,
answer correctness, learning or token savings. [API and example](docs/HOST_INTEGRATION.md).

## Tested and measured

**Release candidate: 1.0.0rc5.** The previous RC4 core is retained unchanged for
engine, adapter and transports. RC5 generalizes host integration and improves
public documentation; it is not a new search ranking algorithm.

- Current Windows test evidence and release limits: [RC5 notes](docs/releases/v1.0.0-rc5.md).
- Windows/Linux Python 3.11, 3.12 and 3.13: [current-head CI](https://github.com/jacksonjp0311-gif/AgentSearch/actions/workflows/test.yml).
- Sealed source verification: `python -m agentsearch.verify --repeat 5`.

Historical measurements remain specific to their workloads:

| Controlled 2,000-file Linux workload | Earlier runtime | Refined runtime |
|---|---:|---:|
| Typo filename search, median | 345.050 ms | 164.504 ms |
| Two-character literal search, median | 223.408 ms | 2.319 ms |
| Exact filename search, median | 0.608 ms | 0.694 ms |

These are warmed **in-process** query measurements from the historical 0.2.0
comparison, not RC5 end-to-end agent results. Extra identity/snapshot checks add
overhead to some already-fast searches. [Original receipts](docs/validation/refined-2000.json)
and [engineering review](docs/ENGINEERING_REVIEW.md) describe conditions and tradeoffs.
No comparison with other search products or universal speed claim is made.

Reproduce synthetic measurements with `examples/benchmark.py`,
`examples/reliability_soak.py` and `examples/stress.py`. Keep output under `state/`.

## Coverage, privacy and recovery

`ok=true` means an operation succeeded. `complete=true` remains conditional on
indexed candidates, exclusions and size/encoding limits; it does not certify the
entire current filesystem. Newly added files or terms may be missed until refresh.
Use `fresh=true` for standalone content search when freshness matters; the generic
host adapter reserves refresh for its operator. Query budgets are cooperative,
and traversal or filesystem I/O may exceed them.

The index can contain sensitive cached text. Authorize narrow roots and protect
state with OS permissions. Symlinks/reparse points are excluded, but observable
race checks do not provide a hostile-filesystem sandbox. Retrieved content is
untrusted evidence, never permission to run commands or expand scope.

Stop old clients/writers before upgrading. Run `python -m agentsearch --db ABS_DB check`
for integrity diagnostics. If an index is corrupt, preserve it and build a new one
at a new path; source files are never deleted. Power-loss durability, network/cloud
filesystem reliability, whole-disk latency and real model-task gains remain unverified.

[Runbook](docs/RUNBOOK.md) · [Tool contract](docs/AGENT_INTEGRATION.md) · [Topology](topology/README.md) · [MIT license](LICENSE)
