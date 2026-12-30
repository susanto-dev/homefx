"""Distinguish first match, picker access and complete reader cost."""
import unittest

from tools.benchmark_personal_sources import measure


class PersonalTimingTests(unittest.TestCase):
    def test_menu_waits_exclude_picker_think_time_and_separate_manual_discovery(self):
        actual = measure()
        # Times in ms. An empty picker with a search option isn't a source.
        for name, match, personal, selectable, total, automatic, manual in (
                ('local_only', 4, 4, 4, 4, 0, 0),
                ('supplied_only', 6, 6, 6, 6, 0, 0),
                ('supplied_full', 10, 100, 100, 100, 0, 0),
                ('cloud_only', 90, 90, 90, 90, 0, 0),
                ('cloud_full', 100, 100, 100, 100, 0, 0),
                ('personal', 4, 100, 100, 100, 0, 0),
                ('alternatives', 4, 100, 100, 800, 0, 1),
                ('absent', None, None, 800, 800, 1, 0),
                ('refreshed', None, None, None, 100, 0, 0),
                ('refreshed_manual', None, None, 800, 800, 0, 1),
                ('cloud_timeout', None, None, None, 510, 0, 0),
                ('timeout_manual', None, None, 1210, 1210, 0, 1)):
            with self.subTest(scenario=name):
                expected = dict(first_match_ns=match, first_personal_ns=personal,
                                first_selectable_ns=selectable, total_ns=total)
                times = {key: None if ms is None else ms * 1_000_000 for key, ms in expected.items()}
                self.assertEqual(actual[name], dict(times, automatic_calls=automatic, manual_calls=manual))
