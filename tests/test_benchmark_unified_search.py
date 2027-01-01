"""The offline comparison must preserve the result page and details focus."""
from collections import Counter
import json
import tracemalloc
from unittest import TestCase
from unittest.mock import patch

from tools import benchmark_unified_search as benchmark


class SearchBenchmarkTests(TestCase):
    def test_full_catalogue_and_explicit_fixture(self):
        report = benchmark.measure(timings=1, peaks=1)
        self.assertEqual((report['playlists'], report['titles'], report['fixture_titles']), (100, 10000, 2000))
        for label, matches in (('first', 20), ('last', 20), ('empty', 0)):
            case = report[label]
            self.assertEqual(case['matches'], matches)
            for path in ('existing', 'unified'):
                sample = case[path]
                self.assertGreater(sample['median_peak_bytes'], 0)
                self.assertGreaterEqual(sample['median_ns'], 0)
                self.assertGreaterEqual(sample['median_cpu_ns'], 0)
                self.assertEqual(sample['reads'], {'title_reads': 1, 'profile_probes': 2})
        cycle = report['filter_cycle']['reads']
        self.assertEqual((cycle['title_reads'], cycle['order_reads']), (1, 1))
        self.assertGreaterEqual(cycle['profile_probes'], 14)
        self.assertNotIn('fixture_scans', cycle)
        self.assertEqual(report['explicit']['matches'], 20)
        self.assertEqual(report['explicit']['reads'], {'fixture_scans': 1, 'profile_probes': 2})
        for label in ('local_details_back', 'fixture_details_back'):
            self.assertEqual(report[label]['restored_index'], 15)
            self.assertGreater(report[label]['reads']['profile_probes'], 0)
            self.assertNotIn('fixture_scans', report[label]['reads'])
        self.assertEqual(report['local_details_back']['reads']['title_reads'], 3)
        self.assertNotIn('title_reads', report['fixture_details_back']['reads'])
        self.assertNotIn('Title ', json.dumps(report))
        self.assertFalse(tracemalloc.is_tracing())

    def test_alternation_and_separate_memory_pass(self):
        calls = []
        counts = Counter()

        def sample(label):
            calls.append((label, tracemalloc.is_tracing()))
            counts['profile_probes'] += 1

        cases = {'a': lambda: sample('a'), 'b': lambda: sample('b')}
        with patch.object(benchmark, 'perf_counter_ns', side_effect=[10, 11, 12, 15, 20, 25, 30, 45]):
            result = benchmark._compare(cases, None, counts, 2, 1)
        self.assertEqual(calls, [('a', False), ('b', False), ('b', False), ('a', False), ('a', True), ('b', True)])
        self.assertEqual((result['a']['median_ns'], result['b']['median_ns']), (8, 4))

    def test_lost_focus_in_memory_pass_invalidates_results(self):
        details = benchmark.skin_unified_search.SearchDetails
        restore = details.return_focus

        def wrong_focus(selection, rows):
            page, index = restore(selection, rows)
            return page, 0 if tracemalloc.is_tracing() else index

        with patch.object(details, 'return_focus', wrong_focus):
            with self.assertRaisesRegex(ValueError, 'incomplete_search'):
                benchmark.measure(timings=1, peaks=1)
        self.assertFalse(tracemalloc.is_tracing())

    def test_repeated_reads_must_be_consistent(self):
        counts = Counter()

        def sample():
            counts['profile_probes'] += 1
            if tracemalloc.is_tracing():
                counts['title_reads'] += 1

        with self.assertRaisesRegex(ValueError, 'inconsistent_reads'):
            benchmark._compare({'visit': sample}, None, counts, 1, 1)
        self.assertFalse(tracemalloc.is_tracing())

    def test_existing_trace_stays_active(self):
        with patch.object(tracemalloc, 'is_tracing', return_value=True), patch.object(tracemalloc, 'stop') as stop:
            with self.assertRaisesRegex(RuntimeError, 'existing_memory_trace'):
                benchmark.measure()
        stop.assert_not_called()
