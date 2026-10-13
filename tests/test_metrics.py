import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

from agentsearch.metrics import MetricsStore


class MetricsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.store = MetricsStore(self.base / 'metrics.sqlite3', retention=5, window=3)

    def test_bounded_retention_and_window(self):
        for i in range(8):
            self.store.record('content_search', {'ok': True, 'complete': True, 'files': [1]}, i)
        report = self.store.report()
        self.assertEqual(report['window_calls'], 3)
        with closing(sqlite3.connect(self.store.path)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM calls').fetchone()[0], 5)
        self.assertEqual(report['operations']['content_search']['hits'], 3)
        self.assertEqual(self.store.report(), report)

    def test_no_queries_paths_source_errors_or_unknown_names_persisted(self):
        secret = 'SENSITIVE_QUERY_OR_PATH_7928'
        self.store.record(secret, {'ok': False, 'error': secret, 'path': secret, 'text': secret}, 1)
        with closing(sqlite3.connect(self.store.path)) as db:
            rows = db.execute('SELECT * FROM calls').fetchall()
            columns = [r[1] for r in db.execute('PRAGMA table_info(calls)')]
        self.assertNotIn(secret, json.dumps(rows))
        self.assertEqual(columns, ['id', 'operation', 'elapsed_ms', 'ok', 'complete', 'verified', 'result_bytes', 'hits'])
        self.assertEqual(self.store.report()['operations']['invalid_request']['errors_or_refusals'], 1)

    def test_unavailable_completeness_is_not_zero_partial(self):
        self.store.record('read_file', {'ok': True}, 1)
        stats = self.store.report()['operations']['read_file']
        self.assertEqual(stats['partial'], 0)
        self.assertEqual(stats['completeness_unavailable'], 1)

    def test_verified_mismatch_and_partial_are_distinct(self):
        self.store.record('verify_evidence', {'ok': True, 'complete': True, 'verified': False}, 1)
        stats = self.store.report()['operations']['verify_evidence']
        self.assertEqual(stats['errors_or_refusals'], 0)
        self.assertEqual(stats['verification_mismatches'], 1)
        self.assertEqual(stats['partial'], 0)

    def test_metrics_failure_preserves_actual_retrieval(self):
        result = {'ok': True, 'complete': False, 'text': 'source', 'warnings': ['partial']}
        calls = []
        with patch.object(self.store, 'record', side_effect=sqlite3.OperationalError('unavailable')):
            value = self.store.measure('read_file', lambda: calls.append(1) or result)
        self.assertEqual(calls, [1])
        self.assertFalse(value['metrics_recorded'])
        self.assertEqual({key: value[key] for key in result}, result)

    def test_independent_concurrent_metrics_connections(self):
        store = MetricsStore(self.base / 'concurrent.sqlite3', retention=100, window=100)
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda _: store.record('file_search', {'ok': True, 'complete': True}, 1), range(32)))
        self.assertEqual(store.report()['window_calls'], 32)

    def test_bad_limits_or_linked_database_refused(self):
        for options in ({'retention': True}, {'retention': 10001}, {'retention': 5, 'window': 6}, {'window': 0}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                MetricsStore(self.base / 'bad.sqlite3', **options)
        link = self.base / 'hardlink.sqlite3'
        try:
            link.hardlink_to(self.store.path)
        except OSError as exc:
            self.skipTest('hard links unavailable: ' + str(exc))
        with self.assertRaises(ValueError):
            MetricsStore(link)


if __name__ == '__main__':
    unittest.main()
