"""Measure guarded Video discovery without latency thresholds or live services."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.discovery_performance import _sample, measure
from tools.list_origin import ListOrigin
from tools.widget_source import WidgetSource


class DiscoveryPerformanceTests(TestCase):
    def test_scope_controls_reader_cost_even_with_other_personal_matches(self):
        report = measure()
        for name, reads, ms, choices, unavailable in (
                ('local', (1, 0, 0), 4, 20, ()),
                ('supplied', (0, 1, 0), 6, 20, ()),
                ('cloud', (0, 0, 1), 90, 20, ()),
                ('combined', (1, 1, 1), 100, 60, ()),
                ('empty', (1, 1, 1), 100, 0, ()),
                ('local_with_failure', (1, 1, 1), 510, 20, ('cloud',)),
                ('failed', (1, 1, 1), 510, 0, ('cloud',)),
                ('unknown', (1, 1, 1), 100, 0, ('supplied',)),
                ('scoped_empty', (0, 0, 1), 90, 0, ()),
                ('scoped_failure', (0, 0, 1), 500, 0, ('cloud',)),
                ('scoped_unknown', (0, 1, 0), 6, 0, ('supplied',))):
            with self.subTest(case=name):
                sample = report[name]
                self.assertEqual(sample['reads'], dict(zip(('local', 'supplied', 'cloud'), reads)))
                self.assertEqual(sample['external_reads'], 0)
                self.assertEqual(sample['choices'], choices)
                self.assertEqual(sample['unavailable'], unavailable)
                self.assertEqual(sample['reader_wait_ns'], ms * 1_000_000)
                self.assertEqual(sample['picker_opened'], bool(choices or unavailable))
                self.assertGreaterEqual(sample['median_wall_ns'], 0)
                expected = ms * 1_000_000 + sample['median_wall_ns'] if choices or unavailable else None
                self.assertEqual(sample['modeled_to_picker_ns'], expected)
                if not choices:
                    self.assertIsNone(sample['first_match_wait_ns'])
        self.assertEqual(report['combined']['first_match_wait_ns'], 4_000_000)
        self.assertEqual(report['local_with_failure']['first_match_wait_ns'], 4_000_000)

    def test_wall_sample_ends_at_picker_entry_before_back_and_cleanup(self):
        with patch('tools.discovery_performance.perf_counter_ns', side_effect=[100, 800, 30_000_000_800]):
            sample = _sample(matches=('local',))
        self.assertEqual(sample['wall_ns'], 700)
        self.assertEqual(sample['reader_wait_ns'], 100_000_000)

    def test_even_an_enabled_fixture_search_requires_confirmed_unscoped_absence(self):
        row = dict(item_ref='a' * 64, kind='movie', trakt_id=42, id='trakt:movie:42', playable=False, watched=None)
        origin = ListOrigin('b' * 64, dict(items=[row], unsupported_count=0, guard=lambda: None), 0)
        for scope in (None, 'cloud'):
            for outcome in ('failed', 'unknown', 'absent'):
                with self.subTest(scope=scope, outcome=outcome):
                    menu = WidgetSource(7, lambda: False, lambda: 7)
                    search = Mock(return_value=[])
                    cloud = Mock(return_value=[] if outcome == 'absent' else None,
                                 side_effect=TimeoutError if outcome == 'failed' else None)
                    status = menu.discover(origin, requested=True, scope=scope, local=lambda _: [],
                                           supplied=lambda _: [], cloud=cloud, picker=lambda *_: -1,
                                           search=search, reviewed=True, configured=True, enabled=True)
                    cloud.assert_called_once()
                    self.assertEqual(status, 'empty' if outcome == 'absent' else 'cancelled')
                    expected = int(scope is None and outcome == 'absent')
                    self.assertEqual(search.call_count, expected)
                    self.assertEqual((menu.timing.automatic_calls, menu.timing.manual_calls), (expected, 0))

    def test_first_picker_and_first_selectable_wait_exclude_deliberation_and_later_search(self):
        report = measure()
        for name, first, selectable, total, automatic, manual, initial, final in (
                ('enabled_match', 100, 100, 100, 0, 0, 20, 20),
                ('enabled_absent', 800, 800, 800, 1, 0, 20, 20),
                ('enabled_timeout', 510, None, 510, 0, 0, 0, 0),
                ('manual_match', 100, 100, 800, 0, 1, 60, 80),
                ('manual_timeout', 510, 1210, 1210, 0, 1, 0, 20)):
            with self.subTest(case=name):
                sample = report[name]
                self.assertEqual(sample['reads'], dict(local=1, supplied=1, cloud=1))
                self.assertEqual((sample['automatic_calls'], sample['manual_calls']), (automatic, manual))
                self.assertEqual(sample['waits_ns'].get('external'), 700_000_000 if automatic or manual else None)
                self.assertEqual((sample['choices'], sample['final_choices']), (initial, final))
                self.assertEqual(sample['first_picker_wait_ns'], first * 1_000_000)
                self.assertEqual(sample['first_selectable_wait_ns'], selectable and selectable * 1_000_000)
                self.assertEqual(sample['reader_wait_ns'], total * 1_000_000)
                self.assertEqual(sample['modeled_to_picker_ns'], first * 1_000_000 + sample['median_wall_ns'])
