"""Opt-in, bounded operation counters. No queries, paths or source text are stored.

This is administrative telemetry, not evidence of answer correctness or learning.
It does not register any model-facing tool or change the retrieval engine.
"""
from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import time

from .adapter import TOOL_DEFINITIONS
from .config import is_reparse

OPERATIONS = frozenset(t['name'] for t in TOOL_DEFINITIONS)


class MetricsStore:
    """One independent SQLite connection per write/read, with fixed retention.

    The caller explicitly chooses a local state path and protects it with OS
    permissions. Metrics contain operation names and numeric fields only.
    """
    def __init__(self, path, *, retention=10000, window=2000):
        if type(retention) is not int or not 1 <= retention <= 10000:
            raise ValueError('retention must be 1..10000')
        if type(window) is not int or not 1 <= window <= min(2000, retention):
            raise ValueError('window must be 1..min(2000, retention)')
        self.path = Path(path).expanduser().absolute()
        self.retention, self.window = retention, window
        self._check_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.execute('CREATE TABLE IF NOT EXISTS calls ('
                       'id INTEGER PRIMARY KEY, operation TEXT NOT NULL, elapsed_ms REAL NOT NULL, '
                       'ok INTEGER NOT NULL, complete INTEGER, verified INTEGER, '
                       'result_bytes INTEGER NOT NULL, hits INTEGER NOT NULL)')
            db.commit()

    def _check_path(self):
        for part in (self.path, *self.path.parents):
            if part.exists() or part.is_symlink():
                if is_reparse(part):
                    raise ValueError('Metrics state cannot use links or junctions')
        if self.path.exists() and (not self.path.is_file() or self.path.stat().st_nlink != 1):
            raise ValueError('Metrics database must be a regular non-linked file')

    def _connect(self):
        self._check_path()
        return sqlite3.connect(self.path, timeout=5)

    def record(self, operation, result, elapsed_ms):
        # Never persist caller-supplied unknown tool names or errors.
        operation = operation if operation in OPERATIONS else 'invalid_request'
        hits = result.get('hits', result.get('files', []))
        complete = result.get('complete')
        verified = result.get('verified')
        row = (operation, elapsed_ms,
               int(result.get('ok') is True and not result.get('error') and not result.get('refused')),
               int(complete) if type(complete) is bool else None,
               int(verified) if type(verified) is bool else None,
               len(json.dumps(result, ensure_ascii=True).encode('utf-8')),
               len(hits) if isinstance(hits, list) else 0)
        with closing(self._connect()) as db:
            db.execute('INSERT INTO calls(operation,elapsed_ms,ok,complete,verified,result_bytes,hits) '
                       'VALUES (?,?,?,?,?,?,?)', row)
            db.execute('DELETE FROM calls WHERE id NOT IN (SELECT id FROM calls ORDER BY id DESC LIMIT ?)',
                       (self.retention,))
            db.commit()

    def measure(self, operation, invoke):
        """Call retrieval once; telemetry failure remains explicit and non-fatal."""
        started = time.perf_counter()
        result = invoke()
        try:
            self.record(operation, result, (time.perf_counter() - started) * 1000)
        except (OSError, ValueError, RuntimeError, sqlite3.Error):
            return {**result, 'metrics_recorded': False,
                    'metrics_error': 'Metrics storage unavailable; retrieval result preserved.'}
        return {**result, 'metrics_recorded': True}

    def report(self):
        """Read counters without counting the report as a retrieval call."""
        with closing(self._connect()) as db:
            rows = db.execute('SELECT operation,elapsed_ms,ok,complete,verified,result_bytes,hits '
                              'FROM calls ORDER BY id DESC LIMIT ?', (self.window,)).fetchall()
        groups = {}
        for operation in sorted(OPERATIONS | {'invalid_request'}):
            values = [r for r in rows if r[0] == operation]
            if not values:
                continue
            times = sorted(r[1] for r in values)
            groups[operation] = {
                'calls': len(values), 'errors_or_refusals': sum(r[2] == 0 for r in values),
                'partial': sum(r[3] == 0 for r in values),
                'completeness_unavailable': sum(r[3] is None for r in values),
                'verified': sum(r[4] == 1 for r in values),
                'verification_mismatches': sum(r[4] == 0 for r in values),
                'p50_ms': round(times[(len(times) - 1) // 2], 3),
                'p95_ms': round(times[int((len(times) - 1) * .95)], 3),
                'result_bytes': sum(r[5] for r in values), 'hits': sum(r[6] for r in values),
            }
        return {'ok': True, 'schema': 'agentsearch-metrics/1', 'window_calls': len(rows),
                'retention_calls': self.retention, 'window_limit': self.window,
                'operations': groups, 'metrics_reads_counted': False,
                'privacy': 'No queries, paths, source text, model answers, run IDs or credentials stored.',
                'limitation': 'Operation latency and evidence matches do not measure answer correctness, tokens saved or intelligence.'}
