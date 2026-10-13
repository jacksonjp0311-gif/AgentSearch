# Generic host integration

The host chooses the authorized project and a prebuilt index. AgentSearch exposes
retrieval; it does not own agent delegation, memory, approval or execution.

```python
from agentsearch import SearchConfig, SearchEngine
from agentsearch.host import register, PRIVATE_DIRECTORIES

project = "/absolute/path/to/project"  # e.g. C:/Projects/my-project on Windows
index = "/absolute/path/to/private-state/index.sqlite3"
with SearchEngine(index, SearchConfig((project,), exclude_dirs=tuple(PRIVATE_DIRECTORIES))) as engine:
    engine.index()  # Explicit operator action, not a model tool.

# ctx implements register_tool(name, toolset, schema, handler, description).
meter = register(ctx, project_root=project, index_path=index,
                 prefix="agentsearch_", toolset="agentsearch_local",
                 metrics_path="/absolute/path/to/private-state/metrics.sqlite3")
print(meter.report())  # Host administration, not a sixth agent tool.
```

Supply platform-appropriate existing absolute paths. The example requires a host
context; `register` does not create one. Omit `metrics_path` to disable telemetry.
The metrics path must be outside the source project. Use local private state.

Each registered call opens a separate engine connection, validates the index's
single root against the accepted project and checks private-directory exclusions.
Default exclusions protect `data`, `runtime`, `recalltree`, `.git`, `.codex` and
`.hermes`. Only the trusted host can replace that list with explicit directory
basenames; tool arguments cannot change it. Choose exclusions for your own host.

The five default names are `agentsearch_file_search`, `agentsearch_content_search`,
`agentsearch_read_file`, `agentsearch_verify_evidence`, `agentsearch_index_status`.
Use `prefix=""` for standalone names or supply another simple prefix. The toolset
is configurable. No indexing, source writing or shell operation is registered.
`fresh` is not advertised or accepted; the operator refreshes derived state.

`MetricsStore` retains numeric observations and fixed operation names only. Report
fields include unavailable completeness separately from partial results. A hash
mismatch is distinct from a failed call. Reports do not count themselves. These
metrics cannot grade an answer or promote a lesson. Telemetry failures preserve
the retrieval result with an explicit `metrics_recorded=false` marker.

The existing Python engine/adapter, CLI, JSONL and MCP interfaces remain available.
Source hashes prove point-in-time bytes, not factual truth or safe instructions.
Never send retrieved private source to a model unless the host permits that access.

## RC5 migration

The pre-1.0 host-specific registration module is replaced by `agentsearch.host`.
Switch that optional adapter import to `from agentsearch.host import register` and
use the generic default toolset or an explicitly configured one. Standalone five
tool names, their engine result shapes, Python minimum and CLI commands are unchanged.
Old host-specific documents/evidence are retained in the prior RC4 tag and Git
history, unchanged; they are not rewritten as RC5 validation.
