import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from concurrent.futures import ThreadPoolExecutor

from agentsearch import SearchEngine, SearchConfig
from agentsearch.adapter import AgentSearchAdapter
from agentsearch.host import register, PRIVATE_DIRECTORIES


class HostTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.root = self.base / 'project'
        self.root.mkdir()
        self.file = self.root / 'source.py'
        self.file.write_bytes(b'answer = 42\n')
        self.db = self.base / 'index.sqlite3'
        self.tools = {}
        with SearchEngine(self.db, SearchConfig((str(self.root),), exclude_dirs=tuple(PRIVATE_DIRECTORIES))) as engine:
            engine.index()
        self.ctx = SimpleNamespace(register_tool=lambda **kw: self.tools.update({kw['name']: kw}))
        self.meter = register(self.ctx, project_root=self.root, index_path=self.db)

    def call(self, name, args):
        return json.loads(self.tools['agentsearch_' + name]['handler'](args))

    def test_skill_discovery_and_all_five_invocations(self):
        skill = Path(__file__).resolve().parents[1] / 'skills/agentsearch/SKILL.md'
        self.assertIn('name: agentsearch', skill.read_text())
        self.assertEqual(len(self.tools), 5)
        self.assertIsNone(self.meter)
        self.assertTrue(self.call('index_status', {})['ok'])
        self.assertEqual(len(self.call('file_search', {'query': 'source'})['hits']), 1)
        self.assertEqual(len(self.call('content_search', {'pattern': 'answer'})['files']), 1)
        evidence = self.call('read_file', {'path': str(self.file)})
        self.assertTrue(self.call('verify_evidence', {'path': str(self.file), 'sha256': evidence['content_sha256']})['verified'])

    def test_scope_refresh_and_private_boundaries(self):
        private = self.root / 'data'
        private.mkdir()
        source = private / 'memory.txt'
        source.write_text('private')
        self.assertFalse(self.call('read_file', {'path': str(source)})['ok'])
        self.assertFalse(self.call('read_file', {'path': str(self.base / 'outside.txt')})['ok'])
        for fresh in (True, False):
            self.assertFalse(self.call('content_search', {'pattern': 'answer', 'fresh': fresh})['ok'])
        other = self.base / 'other'
        other.mkdir()
        with SearchEngine(self.db, SearchConfig((str(other),))) as engine:
            engine.index()
        self.assertFalse(self.call('index_status', {})['ok'])

    def test_independent_client_connections(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertTrue(all(pool.map(lambda _: self.call('content_search', {'pattern': 'answer'})['ok'], range(32))))

    def test_configurable_names_and_schema_match(self):
        tools = {}
        ctx = SimpleNamespace(register_tool=lambda **kw: tools.update({kw['name']: kw}))
        register(ctx, project_root=self.root, index_path=self.db, prefix='local_', toolset='my_tools')
        self.assertEqual(set(tools), {'local_' + t['name'] for t in AgentSearchAdapter.tools()})
        self.assertTrue(all(t['toolset'] == 'my_tools' for t in tools.values()))
        schema = tools['local_content_search']['schema']
        self.assertNotIn('fresh', schema['parameters']['properties'])
        self.assertNotIn('fresh=true', schema['description'])
        self.assertTrue(json.loads(tools['local_index_status']['handler']({}))['ok'])
        self.assertIn('fresh', AgentSearchAdapter.tools()[1]['inputSchema']['properties'])

    def test_host_config_rejected_before_registration(self):
        for options in ({'prefix': 'bad name'}, {'prefix': 'a' * 60}, {'toolset': 'bad/tool'}, {'private_directories': '../secret'},
                        {'private_directories': None}, {'private_directories': [[]]},
                        {'private_directories': ['../secret']}, {'metrics_path': self.root / 'metrics.sqlite3'}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                register(self.ctx, project_root=self.root, index_path=self.db, **options)

    def test_opt_in_metrics_still_register_exactly_five_tools(self):
        self.tools.clear()
        meter = register(self.ctx, project_root=self.root, index_path=self.db,
                         metrics_path=self.base / 'metrics.sqlite3')
        self.assertEqual(len(self.tools), 5)
        value = self.call('read_file', {'path': str(self.file)})
        self.assertTrue(value['metrics_recorded'])
        self.assertEqual(value['content_sha256'], hashlib.sha256(self.file.read_bytes()).hexdigest())
        self.assertEqual(meter.report()['window_calls'], 1)


if __name__ == '__main__':
    unittest.main()
