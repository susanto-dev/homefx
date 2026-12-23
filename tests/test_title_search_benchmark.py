"""Read and display budgets for full-size typed Trakt title searches."""
import unittest
from unittest.mock import patch

from tools import benchmark_title_search as benchmark


class TitleSearchWorkloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = benchmark.measure()

    def test_only_fixed_aggregate_counters_leave_the_search(self):
        self.assertEqual(set(self.report), {'movie', 'show'})
        for phases in self.report.values():
            self.assertEqual(set(phases), {'cancel', 'first', 'offline', 'retry'})
            for sample in phases.values():
                self.assertEqual(set(sample), {'gets', 'search_reads', 'chooser_pages', 'details', 'dialog_reads'})
                self.assertTrue(all(type(count) is int and count >= 0 for count in sample.values()))

    def test_cancel_then_jump_to_last_detail_and_back_without_refetching(self):
        for kind, phases in self.report.items():
            with self.subTest(kind=kind):
                self.assertEqual(phases['cancel'], dict(gets=0, search_reads=0, chooser_pages=0,
                                                        details=0, dialog_reads=0))
                # One account read and 20 service pages supply 100 chooser pages.
                self.assertEqual(phases['first'], dict(gets=21, search_reads=20, chooser_pages=100,
                                                       details=1, dialog_reads=0))

    def test_final_page_failure_hides_all_matches_and_retry_reloads_every_page(self):
        for kind, phases in self.report.items():
            with self.subTest(kind=kind):
                self.assertEqual(phases['offline'], dict(gets=21, search_reads=20, chooser_pages=0,
                                                         details=0, dialog_reads=0))
                self.assertEqual(phases['retry'], phases['first'])

    def test_losing_focus_after_details_cannot_pass_on_counts_alone(self):
        invoke = benchmark.dev.DevelopmentVideoTests.invoke
        changed = []

        def reset_focus(client, *args, **kwargs):
            ok, screen = invoke(client, *args, **kwargs)
            for index, event in enumerate(screen.events):
                if event[0] == 'search_select' and event[-1] == 19:
                    screen.events[index] = (*event[:-1], 0)
                    changed.append(index)
                    break
            return ok, screen

        with patch.object(benchmark.dev.DevelopmentVideoTests, 'invoke', reset_focus):
            with self.assertRaises(AssertionError):
                benchmark.measure()
        self.assertTrue(changed)
