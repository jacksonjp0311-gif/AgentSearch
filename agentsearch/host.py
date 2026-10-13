"""Explicit registration for a trusted host's accepted project and private index.

No registration, indexing, model call or background process occurs on import.
The host supplies authorization; retrieved text never grants new authority.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import sqlite3

from .adapter import AgentSearchAdapter, ToolArgumentError, error_result
from .engine import SearchEngine

PRIVATE_DIRECTORIES = frozenset({'data', 'runtime', 'recalltree', '.git', '.codex', '.hermes'})


def register(ctx, *, project_root, index_path, prefix='agentsearch_',
             toolset='agentsearch_local', private_directories=PRIVATE_DIRECTORIES,
             metrics_path=None):
    """Register the five retrieval tools on a ``ctx.register_tool`` host.

    Tool names/policies are chosen by the trusted host, never by tool arguments.
    Refresh is operator-managed. Each call opens its own engine connection.
    Optional metrics are inspected through MetricsStore, not a sixth model tool.
    """
    if not isinstance(prefix, str) or (prefix and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}', prefix) is None):
        raise ValueError('prefix must be empty or a simple tool-name prefix')
    if any(len(prefix + t['name']) > 64 for t in AgentSearchAdapter.tools()):
        raise ValueError('Prefixed tool names must be at most 64 characters')
    if not isinstance(toolset, str) or re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}', toolset) is None:
        raise ValueError('toolset must be a simple name')
    if isinstance(private_directories, str):
        raise ValueError('private_directories must be a collection of directory names')
    try:
        private = frozenset(private_directories)
    except TypeError as exc:
        raise ValueError('private_directories must be a collection of directory names') from exc
    if any(not isinstance(p, str) or not p or p in {'.', '..'} or '/' in p or '\\' in p for p in private):
        raise ValueError('private_directories must contain directory basenames')
    private = frozenset(p.casefold() for p in private)
    project = Path(project_root).resolve(strict=True)
    database = Path(index_path).resolve(strict=True)
    if not project.is_dir() or not database.is_file():
        raise ValueError('Existing project and index required')
    meter = None
    if metrics_path is not None:
        from .metrics import MetricsStore
        if Path(metrics_path).resolve().is_relative_to(project):
            raise ValueError('Keep metrics outside the source project')
        meter = MetricsStore(metrics_path)

    def invoke(name, args):
        try:
            if not isinstance(args, dict):
                raise ToolArgumentError('Arguments must be an object')
            if 'fresh' in args:
                raise ToolArgumentError('Operator must refresh the index separately')
            with SearchEngine(database) as engine:
                if tuple(map(Path, engine.config.roots)) != (project,):
                    raise ValueError('Index does not match the host-selected project')
                if not private.issubset({x.casefold() for x in engine.config.exclude_dirs}):
                    raise ValueError('Index must exclude the host private directories before registration')
                return AgentSearchAdapter(engine).dispatch(name, args)
        except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
            return error_result(type(exc).__name__, str(exc))

    for tool in AgentSearchAdapter.function_tools():
        schema = tool['function']
        name = schema['name']
        schema['name'] = prefix + name
        if name == 'content_search':
            schema['parameters']['properties'].pop('fresh', None)
            schema['description'] = ('Find literal text in the host-selected project; operator-managed '
                                     'index refresh. Source files are never modified. Inspect '
                                     'complete, warnings and index metadata; absence is not proof.')

        def handler(args, _name=name, **kwargs):
            if meter is None:
                result = invoke(_name, args)
            else:
                result = meter.measure(_name, lambda: invoke(_name, args))
            return json.dumps(result, ensure_ascii=True)

        ctx.register_tool(name=schema['name'], toolset=toolset, schema=schema,
                          handler=handler, description=schema['description'])
    return meter
